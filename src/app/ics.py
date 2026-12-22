"""Simple ICS (iCalendar) calendar export/import.

Exports events (with basic RRULE recurrence) and birthdays as
yearly events. Imports common VEVENTs without duplicating what
already exists with the same title+day+time, all in one transaction.

Timezone: DTSTART with TZID=... or a Z suffix (UTC) is converted
to the device's local time (the DB stores local time); with no
timezone, the time is treated as local, as iCalendar mandates.
Recurrence: RRULE FREQ=DAILY/WEEKLY/MONTHLY/YEARLY with INTERVAL=1,
UNTIL and COUNT (COUNT becomes an end date). A rule the app cannot
represent (INTERVAL>1, multi-day BYDAY, EXDATE, hourly FREQ...) is
NOT imported wrong in silence: the event enters as a one-off and
the problem returns in the result's "avisos" for the screen to show.
"""

import calendar as _calendar
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_RECORRENCIA_ICS = {"diaria": "DAILY", "semanal": "WEEKLY",
                    "mensal": "MONTHLY", "anual": "YEARLY"}
_RECORRENCIA_APP = {v: k for k, v in _RECORRENCIA_ICS.items()}
_DIAS_SEMANA_ICS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def _escapar(texto: str) -> str:
    return (texto or "").replace("\\", "\\\\").replace(";", "\\;") \
        .replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n") \
        .replace("\r", "\\n")


_ESCAPES_ICS = {"n": "\n", "N": "\n", ",": ",", ";": ";", "\\": "\\"}


def _desescapar(texto: str) -> str:
    # Single pass: chained replaces corrupted a literal backslash+n
    # (exported as "\\n") into backslash+newline on the way back in.
    return re.sub(r"\\(.)",
                  lambda m: _ESCAPES_ICS.get(m.group(1), m.group(1)),
                  texto).strip()


def exportar(banco) -> str:
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0",
              "PRODID:-//Suricatos Anonimos//Meu Dia//PT-BR"]
    agora = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for evento in banco._consultar("SELECT * FROM eventos ORDER BY dia, hora"):
        dia = evento["dia"].replace("-", "")
        hora = (evento["hora"] or "").replace(":", "")
        linhas += ["BEGIN:VEVENT", f"UID:lifehub-evento-{evento['id']}",
                   f"DTSTAMP:{agora}"]
        if hora:
            linhas.append(f"DTSTART:{dia}T{hora}00")
            fim_dia = (evento["fim_dia"] or evento["dia"]).replace("-", "")
            fim_hora = (evento["fim_hora"] or "").replace(":", "")
            if fim_hora:
                linhas.append(f"DTEND:{fim_dia}T{fim_hora}00")
        else:
            linhas.append(f"DTSTART;VALUE=DATE:{dia}")
        if evento["recorrencia"] in _RECORRENCIA_ICS:
            regra = f"RRULE:FREQ={_RECORRENCIA_ICS[evento['recorrencia']]}"
            if evento["recorrencia_ate"]:
                regra += ";UNTIL=" + evento["recorrencia_ate"][:10] \
                    .replace("-", "")
            linhas.append(regra)
        linhas.append(f"SUMMARY:{_escapar(evento['titulo'])}")
        if evento["descricao"]:
            linhas.append(f"DESCRIPTION:{_escapar(evento['descricao'])}")
        if evento["local"]:
            linhas.append(f"LOCATION:{_escapar(evento['local'])}")
        linhas.append("END:VEVENT")
    ano = date.today().year
    for aniversario in banco.listar_aniversarios():
        try:
            dia = date(ano, aniversario["mes"], aniversario["dia"])
        except ValueError:
            dia = date(ano, aniversario["mes"], 28)
        linhas += [
            "BEGIN:VEVENT",
            f"UID:lifehub-aniversario-{aniversario['id']}",
            f"DTSTAMP:{agora}",
            f"DTSTART;VALUE=DATE:{dia:%Y%m%d}",
            "RRULE:FREQ=YEARLY",
            f"SUMMARY:{_escapar('Aniversário: ' + aniversario['nome'])}",
            "END:VEVENT",
        ]
    linhas.append("END:VCALENDAR")
    return "\r\n".join(_dobrar(linha) for linha in linhas) + "\r\n"


def _dobrar(linha: str) -> str:
    """Fold a content line at 75 octets (RFC 5545), never splitting
    a multi-byte character; continuations start with one space."""
    if len(linha.encode("utf-8")) <= 75:
        return linha
    partes, atual, tamanho = [], "", 0
    limite = 75
    for caractere in linha:
        peso = len(caractere.encode("utf-8"))
        if tamanho + peso > limite:
            partes.append(atual)
            atual, tamanho, limite = " ", 1, 75
        atual += caractere
        tamanho += peso
    partes.append(atual)
    return "\r\n".join(partes)


def _fuso_local():
    return datetime.now().astimezone().tzinfo


def _parse_momento_ics(valor: str, parametros: dict, fuso_local,
                       avisos: list) -> tuple[date | None, str]:
    """'20270110T143000' (+TZID/Z) -> (local day, local 'HH:MM').
    
    A date with no time returns time ''. An unknown timezone yields a
    warning and the time is treated as local (better than dropping it).
    """
    valor = (valor or "").strip()
    utc = valor.endswith(("Z", "z"))
    if utc:
        valor = valor[:-1]
    for formato in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
        try:
            momento = datetime.strptime(valor, formato)
            break
        except ValueError:
            momento = None
    if momento is None:
        try:
            return datetime.strptime(valor[:8], "%Y%m%d").date(), ""
        except ValueError:
            return None, ""
    fuso = None
    if utc:
        fuso = timezone.utc
    elif parametros.get("TZID"):
        nome = parametros["TZID"].strip().strip('"')
        try:
            fuso = ZoneInfo(nome)
        except (ZoneInfoNotFoundError, ValueError):
            avisos.append(
                f"Fuso horário desconhecido ({nome}): horário "
                "importado como se fosse local.")
    if fuso is not None:
        momento = momento.replace(tzinfo=fuso).astimezone(fuso_local) \
            .replace(tzinfo=None)
    return momento.date(), momento.strftime("%H:%M")


def _somar_meses(dia: date, meses: int) -> date | None:
    total = (dia.year * 12 + dia.month - 1) + meses
    ano, mes = divmod(total, 12)
    mes += 1
    if ano > 9999 or dia.day > _calendar.monthrange(ano, mes)[1]:
        return None
    return date(ano, mes, dia.day)


def _data_final_por_count(inicio: date, recorrencia: str,
                          count: int) -> date | None:
    """Date of the last occurrence of an RRULE with COUNT."""
    if count < 1:
        return None
    # A corrupt/hostile COUNT must not overflow date arithmetic and
    # crash the import; cap at ~200 years of occurrences.
    count = min(count, 366 * 200)
    try:
        if recorrencia == "diaria":
            return inicio + timedelta(days=count - 1)
        if recorrencia == "semanal":
            return inicio + timedelta(weeks=count - 1)
    except OverflowError:
        return None
    passo = 1 if recorrencia == "mensal" else 12
    restantes, meses, ultima = count, 0, None
    while restantes > 0 and meses <= 12 * 200:
        dia = _somar_meses(inicio, meses)
        if dia is not None:
            ultima = dia
            restantes -= 1
        meses += passo
    return ultima


def _interpretar_rrule(valor: str, evento: dict, avisos: list,
                       fuso_local=None):
    partes = {}
    for pedaco in valor.split(";"):
        if "=" in pedaco:
            chave, conteudo = pedaco.split("=", 1)
            partes[chave.strip().upper()] = conteudo.strip()
    freq = partes.get("FREQ", "").upper()
    recorrencia = _RECORRENCIA_APP.get(freq)
    titulo = evento.get("titulo") or "evento"
    if recorrencia is None:
        avisos.append(
            f"Recorrência não suportada em “{titulo}” "
            f"(FREQ={freq or '?'}): importado como evento único.")
        return
    # What the app model cannot represent becomes warning + one-off event,
    # never a silently different recurrence from the original.
    nao_suportado = []
    intervalo = partes.get("INTERVAL", "1")
    if intervalo != "1":
        nao_suportado.append(f"a cada {intervalo} períodos")
    for chave in ("BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS",
                  "BYHOUR", "BYMINUTE", "BYWEEKNO", "BYYEARDAY"):
        if chave in partes:
            # Single-day BYDAY equal to the start day is the weekly
            # pattern the app already does; the rest is not representable.
            if chave == "BYDAY" and recorrencia == "semanal" \
                    and evento.get("dia") is not None \
                    and partes[chave].upper() == _DIAS_SEMANA_ICS[
                        evento["dia"].weekday()]:
                continue
            nao_suportado.append(chave)
    if nao_suportado:
        avisos.append(
            f"Recorrência complexa em “{titulo}” "
            f"({', '.join(nao_suportado)}): importado como evento único.")
        return
    evento["recorrencia"] = recorrencia
    if partes.get("UNTIL"):
        ate, _ = _parse_momento_ics(
            partes["UNTIL"], {}, fuso_local or _fuso_local(), avisos)
        if ate:
            evento["recorrencia_ate"] = ate.isoformat()
    elif partes.get("COUNT"):
        try:
            count = int(partes["COUNT"])
        except ValueError:
            count = 0
        fim = _data_final_por_count(
            evento["dia"], recorrencia, count) \
            if evento.get("dia") else None
        if fim:
            evento["recorrencia_ate"] = fim.isoformat()
        else:
            avisos.append(
                f"COUNT inválido na recorrência de “{titulo}”.")


def interpretar_com_avisos(texto: str, fuso_local=None):
    """ICS -> (events ready for banco.criar_evento, warnings).
    
    `fuso_local` lets tests check timezone conversion without depending
    on the device; in the app it is the real local timezone.
    """
    fuso_local = fuso_local or _fuso_local()
    # Unfold continued lines (they start with space/tab).
    texto = re.sub(r"\r?\n[ \t]", "", texto or "")
    eventos, avisos = [], []
    atual = None
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha == "BEGIN:VEVENT":
            atual = {"_rrule": None, "_avisos": []}
        elif linha == "END:VEVENT" and atual is not None:
            if atual.get("_rrule"):
                _interpretar_rrule(atual.pop("_rrule"), atual,
                                   atual["_avisos"], fuso_local)
            else:
                atual.pop("_rrule", None)
            avisos.extend(atual.pop("_avisos"))
            if atual.get("titulo") and atual.get("dia"):
                eventos.append(atual)
            elif atual:
                avisos.append(
                    "Evento sem título ou sem data foi ignorado.")
            atual = None
        elif atual is not None and ":" in linha:
            chave_bruta, valor = linha.split(":", 1)
            pedacos = chave_bruta.split(";")
            chave = pedacos[0].upper()
            parametros = {}
            for pedaco in pedacos[1:]:
                if "=" in pedaco:
                    nome, conteudo = pedaco.split("=", 1)
                    parametros[nome.upper()] = conteudo
            if chave == "SUMMARY":
                atual["titulo"] = _desescapar(valor)
            elif chave == "DESCRIPTION":
                atual["descricao"] = _desescapar(valor)
            elif chave == "LOCATION":
                atual["local"] = _desescapar(valor)
            elif chave == "DTSTART":
                dia, hora = _parse_momento_ics(
                    valor, parametros, fuso_local, atual["_avisos"])
                atual["dia"], atual["hora"] = dia, hora
            elif chave == "DTEND":
                dia, hora = _parse_momento_ics(
                    valor, parametros, fuso_local, atual["_avisos"])
                if dia:
                    atual["fim_dia"] = dia.isoformat()
                    atual["fim_hora"] = hora
            elif chave == "RRULE":
                atual["_rrule"] = valor
            elif chave == "EXDATE":
                atual["_avisos"].append(
                    "Evento com exceções de recorrência (EXDATE): "
                    "as exceções não foram importadas.")
    return eventos, avisos


def interpretar(texto: str, fuso_local=None) -> list[dict]:
    """ICS -> list of dicts ready for banco.criar_evento."""
    eventos, _ = interpretar_com_avisos(texto, fuso_local=fuso_local)
    return eventos


def importar(banco, texto: str, fuso_local=None) -> dict:
    """Import without duplicating (same title+day+time are skipped).
    
    Returns {"criados", "pulados", "avisos"}; all in one transaction —
    failing midway does not leave half the calendar imported.
    """
    eventos, avisos = interpretar_com_avisos(texto, fuso_local=fuso_local)
    existentes = {
        (e["titulo"].strip().lower(), e["dia"], e["hora"] or "")
        for e in banco._consultar("SELECT titulo, dia, hora FROM eventos")
    }
    criados = pulados = 0
    with banco._transacao():
        for evento in eventos:
            chave = (evento["titulo"].strip().lower(),
                     evento["dia"].isoformat(), evento.get("hora", ""))
            if chave in existentes:
                pulados += 1
                continue
            banco.criar_evento(
                evento["titulo"], evento["dia"], evento.get("hora", ""),
                descricao=evento.get("descricao", ""),
                fim_dia=evento.get("fim_dia", ""),
                fim_hora=evento.get("fim_hora", ""),
                local=evento.get("local", ""),
                recorrencia=evento.get("recorrencia", "nenhuma"),
                recorrencia_ate=evento.get("recorrencia_ate", ""))
            existentes.add(chave)
            criados += 1
    return {"criados": criados, "pulados": pulados, "avisos": avisos}
