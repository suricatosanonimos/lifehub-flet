"""Exportar/importar calendário em ICS (iCalendar) simples.

Exporta eventos (com recorrência RRULE básica) e aniversários como
eventos anuais. Importa VEVENTs comuns (DTSTART com/sem hora, RRULE
DAILY/WEEKLY/MONTHLY/YEARLY, SUMMARY/DESCRIPTION/LOCATION) sem
duplicar o que já existe com mesmo título+dia+hora. Funções puras
sobre o banco — a tela só mostra/cola o texto ou salva arquivo.
"""

import re
from datetime import date, datetime

_RECORRENCIA_ICS = {"diaria": "DAILY", "semanal": "WEEKLY",
                    "mensal": "MONTHLY", "anual": "YEARLY"}
_RECORRENCIA_APP = {v: k for k, v in _RECORRENCIA_ICS.items()}


def _escapar(texto: str) -> str:
    return (texto or "").replace("\\", "\\\\").replace(";", "\\;") \
        .replace(",", "\\,").replace("\n", "\\n")


def _desescapar(texto: str) -> str:
    return texto.replace("\\n", "\n").replace("\\,", ",") \
        .replace("\\;", ";").replace("\\\\", "\\").strip()


def exportar(banco) -> str:
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0",
              "PRODID:-//Suricatos Anonimos//LifeHub//PT-BR"]
    agora = datetime.now().strftime("%Y%m%dT%H%M%S")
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


def _parse_data_ics(valor: str) -> tuple[date | None, str]:
    valor = valor.strip().rstrip("Z")
    for formato in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
        try:
            momento = datetime.strptime(valor, formato)
            return momento.date(), momento.strftime("%H:%M")
        except ValueError:
            continue
    try:
        return datetime.strptime(valor[:8], "%Y%m%d").date(), ""
    except ValueError:
        return None, ""


def interpretar(texto: str) -> list[dict]:
    """ICS -> lista de dicts prontos para banco.criar_evento."""
    # Desdobra linhas continuadas (começam com espaço/tab).
    texto = re.sub(r"\r?\n[ \t]", "", texto or "")
    eventos = []
    atual = None
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha == "BEGIN:VEVENT":
            atual = {}
        elif linha == "END:VEVENT" and atual is not None:
            if atual.get("titulo") and atual.get("dia"):
                eventos.append(atual)
            atual = None
        elif atual is not None and ":" in linha:
            chave, valor = linha.split(":", 1)
            chave = chave.split(";")[0].upper()
            if chave == "SUMMARY":
                atual["titulo"] = _desescapar(valor)
            elif chave == "DESCRIPTION":
                atual["descricao"] = _desescapar(valor)
            elif chave == "LOCATION":
                atual["local"] = _desescapar(valor)
            elif chave == "DTSTART":
                dia, hora = _parse_data_ics(valor)
                atual["dia"], atual["hora"] = dia, hora
            elif chave == "DTEND":
                dia, hora = _parse_data_ics(valor)
                if dia:
                    atual["fim_dia"] = dia.isoformat()
                    atual["fim_hora"] = hora
            elif chave == "RRULE":
                partes = dict(p.split("=", 1) for p in valor.split(";")
                              if "=" in p)
                atual["recorrencia"] = _RECORRENCIA_APP.get(
                    partes.get("FREQ", ""), "nenhuma")
                if partes.get("UNTIL"):
                    ate, _ = _parse_data_ics(partes["UNTIL"])
                    if ate:
                        atual["recorrencia_ate"] = ate.isoformat()
    return eventos


def importar(banco, texto: str) -> dict:
    """Importa sem duplicar (título+dia+hora iguais são pulados)."""
    existentes = {
        (e["titulo"].strip().lower(), e["dia"], e["hora"] or "")
        for e in banco._consultar("SELECT titulo, dia, hora FROM eventos")
    }
    criados = pulados = 0
    for evento in interpretar(texto):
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
    return {"criados": criados, "pulados": pulados}
