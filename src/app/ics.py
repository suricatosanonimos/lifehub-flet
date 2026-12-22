"""Exportar/importar calendário em ICS (iCalendar) simples.

Exporta eventos (com recorrência RRULE básica) e aniversários como
eventos anuais. Importa VEVENTs comuns sem duplicar o que já existe
com mesmo título+dia+hora, tudo numa transação.

Fuso horário: DTSTART com TZID=... ou sufixo Z (UTC) é convertido
para o horário local do aparelho (o banco guarda horário local);
sem fuso, o horário é tratado como local, como manda o iCalendar.
Recorrência: RRULE FREQ=DAILY/WEEKLY/MONTHLY/YEARLY com INTERVAL=1,
UNTIL e COUNT (COUNT vira data final). Regra que o app não sabe
representar (INTERVAL>1, BYDAY com vários dias, EXDATE, FREQ por
hora...) NÃO é importada errada em silêncio: o evento entra único e
o problema volta em "avisos" do resultado para a tela mostrar.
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


def _desescapar(texto: str) -> str:
    return texto.replace("\\n", "\n").replace("\\N", "\n") \
        .replace("\\,", ",").replace("\\;", ";") \
        .replace("\\\\", "\\").strip()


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
    return "\r\n".join(linhas) + "\r\n"


def _fuso_local():
    return datetime.now().astimezone().tzinfo


def _parse_momento_ics(valor: str, parametros: dict, fuso_local,
                       avisos: list) -> tuple[date | None, str]:
    """'20270110T143000' (+TZID/Z) -> (dia local, 'HH:MM' local).

    Data sem hora devolve hora ''. Fuso desconhecido gera aviso e o
    horário é tratado como local (melhor que descartar o evento).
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
    if dia.day > _calendar.monthrange(ano, mes)[1]:
        return None
    return date(ano, mes, dia.day)


def _data_final_por_count(inicio: date, recorrencia: str,
                          count: int) -> date | None:
    """Data da última ocorrência de um RRULE com COUNT."""
    if count < 1:
        return None
    if recorrencia == "diaria":
        return inicio + timedelta(days=count - 1)
    if recorrencia == "semanal":
        return inicio + timedelta(weeks=count - 1)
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
    # O que o modelo do app não representa vira aviso + evento único,
    # nunca uma recorrência diferente da original em silêncio.
    nao_suportado = []
    intervalo = partes.get("INTERVAL", "1")
    if intervalo != "1":
        nao_suportado.append(f"a cada {intervalo} períodos")
    for chave in ("BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS",
                  "BYHOUR", "BYMINUTE", "BYWEEKNO", "BYYEARDAY"):
        if chave in partes:
            # BYDAY de um dia só, igual ao dia inicial, é o padrão
            # semanal que o app já faz; o resto não é representável.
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
    """ICS -> (eventos prontos para banco.criar_evento, avisos).

    `fuso_local` permite testar a conversão de fuso sem depender do
    aparelho; no app é o fuso local de verdade.
    """
    fuso_local = fuso_local or _fuso_local()
    # Desdobra linhas continuadas (começam com espaço/tab).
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
    """ICS -> lista de dicts prontos para banco.criar_evento."""
    eventos, _ = interpretar_com_avisos(texto, fuso_local=fuso_local)
    return eventos


def importar(banco, texto: str, fuso_local=None) -> dict:
    """Importa sem duplicar (título+dia+hora iguais são pulados).

    Devolve {"criados", "pulados", "avisos"}; tudo numa transação —
    falhar no meio não deixa metade do calendário importada.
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
