"""pt-BR formatting and dates (pure functions, testable without a screen).

Money always from cents (integer) when coming from the DB, so float
error does not accumulate; typed values go through parse_valor,
which accepts "1.234,56", "1234,56", "1234.56" and "R$ 50".
"""

import math
import re
from datetime import date, datetime, timedelta

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
MESES_CURTO = ["jan", "fev", "mar", "abr", "mai", "jun",
               "jul", "ago", "set", "out", "nov", "dez"]
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
DIAS_SEMANA_LONGO = [
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
]

PRIORIDADES = {
    "nenhuma": "Sem prioridade",
    "baixa": "Baixa",
    "media": "Média",
    "alta": "Alta",
}


# ------------------------------------------------------------------ money
def formatar_moeda_centavos(centavos) -> str:
    try:
        valor = float(centavos or 0)
    except (TypeError, ValueError):
        valor = 0.0
    if not math.isfinite(valor):
        valor = 0.0
    centavos = int(round(valor))
    sinal = "-" if centavos < 0 else ""
    reais, resto = divmod(abs(centavos), 100)
    inteiro = f"{reais:,}".replace(",", ".")
    return f"{sinal}R$ {inteiro},{resto:02d}"


def formatar_moeda(reais) -> str:
    try:
        valor = float(reais or 0)
    except (TypeError, ValueError):
        valor = 0.0
    if not math.isfinite(valor):
        valor = 0.0
    return formatar_moeda_centavos(round(valor * 100))


def formatar_numero(valor) -> str:
    """1.234,5 with no pointless zeros (for a goal's current/target value)."""
    try:
        valor = float(valor or 0)
    except (TypeError, ValueError):
        valor = 0.0
    if not math.isfinite(valor):
        valor = 0.0
    if valor == int(valor):
        return f"{int(valor):,}".replace(",", ".")
    texto = f"{valor:,.2f}"  # 1,234.50
    inteiro, decimal = texto.split(".")
    return inteiro.replace(",", ".") + "," + decimal.rstrip("0")


def parse_valor(texto) -> float:
    """Typed text -> float. ValueError with a friendly message.
    
    Rejects nan/inf (typed or numeric): float() accepts "nan",
    "inf" and "1e999", and a stored non-finite value breaks sums,
    formatting and comparisons later.
    """
    if isinstance(texto, bool):
        raise ValueError("Valor inválido. Ex.: 1.234,56")
    if isinstance(texto, (int, float)):
        valor = float(texto)
    else:
        limpo = re.sub(r"[R$\s]", "", str(texto or ""))
        if not limpo:
            raise ValueError("Informe um valor.")
        if "," in limpo:  # 1.234,56 ou 1234,56
            limpo = limpo.replace(".", "").replace(",", ".")
        try:
            valor = float(limpo)
        except ValueError:
            raise ValueError("Valor inválido. Ex.: 1.234,56") from None
    if not math.isfinite(valor):
        raise ValueError("Valor inválido. Ex.: 1.234,56")
    return valor


# ------------------------------------------------------------------- dates
def parse_data(texto) -> date | None:
    if isinstance(texto, date) and not isinstance(texto, datetime):
        return texto
    if isinstance(texto, datetime):
        return texto.date()
    if not isinstance(texto, str):
        return None
    try:
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None


def parse_data_hora(texto) -> datetime | None:
    if isinstance(texto, datetime):
        return texto
    if not isinstance(texto, str):
        return None
    texto = texto.strip()
    if not texto:
        return None
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        dia = parse_data(texto)
        return datetime.combine(dia, datetime.min.time()) if dia else None


def formatar_data(dia, com_ano: bool = False, longo: bool = False) -> str:
    dia = parse_data(dia)
    if dia is None:
        return ""
    if longo:
        texto = (f"{DIAS_SEMANA_LONGO[dia.weekday()].capitalize()}, "
                 f"{dia.day} de {MESES[dia.month - 1]}")
        return texto + (f" de {dia.year}" if com_ano else "")
    texto = f"{dia.day:02d}/{dia.month:02d}"
    return texto + (f"/{dia.year}" if com_ano else "")


def formatar_data_curta(dia) -> str:
    """'22 dez' — for strips and compact lists."""
    dia = parse_data(dia)
    return f"{dia.day} {MESES_CURTO[dia.month - 1]}" if dia else ""


def formatar_quando(iso: str, hoje: date | None = None) -> str:
    """UI label like 'Hoje às 19:00', 'Amanhã', 'sex, 26/12 às 09:30'."""
    momento = parse_data_hora(iso)
    if momento is None:
        return ""
    hoje = hoje or date.today()
    dia = momento.date()
    tem_hora = "T" in str(iso) or isinstance(iso, datetime)
    hora = f" às {momento:%H:%M}" if tem_hora else ""
    if dia == hoje:
        return f"Hoje{hora}"
    if dia == hoje + timedelta(days=1):
        return f"Amanhã{hora}"
    if dia == hoje - timedelta(days=1):
        return f"Ontem{hora}"
    return f"{DIAS_SEMANA[dia.weekday()]}, {formatar_data(dia)}{hora}"


def rotulo_contagem(dia, hoje: date | None = None) -> str:
    """UI label like 'hoje', 'amanhã', 'em 5 dias', 'há 3 dias'."""
    dia = parse_data(dia)
    if dia is None:
        return ""
    faltam = (dia - (hoje or date.today())).days
    if faltam == 0:
        return "hoje"
    if faltam == 1:
        return "amanhã"
    if faltam > 1:
        return f"em {faltam} dias"
    if faltam == -1:
        return "ontem"
    return f"há {-faltam} dias"


def saudacao(agora: datetime | None = None) -> str:
    hora = (agora or datetime.now()).hour
    if hora < 6:
        return "Boa madrugada"
    if hora < 12:
        return "Bom dia"
    if hora < 18:
        return "Boa tarde"
    return "Boa noite"


def inicio_semana(dia: date) -> date:
    """Monday of the day's week."""
    return dia - timedelta(days=dia.weekday())


def semana_de(dia: date) -> list[date]:
    segunda = inicio_semana(dia)
    return [segunda + timedelta(days=i) for i in range(7)]


# --------------------------------------------------------------- goals
def ritmo_necessario(valor_atual, valor_alvo, data_alvo,
                     hoje: date | None = None) -> str:
    """UI label like 'faltam R$ 400,00 em 40 dias · ritmo: ...' (or '')."""
    try:
        alvo = float(valor_alvo or 0)
        atual = float(valor_atual or 0)
    except (TypeError, ValueError):
        return ""
    if not alvo or not math.isfinite(alvo) or not math.isfinite(atual):
        return ""
    falta = alvo - atual
    if falta <= 0:
        return "Meta atingida"
    dia = parse_data(data_alvo)
    if dia is None:
        return f"faltam {formatar_numero(falta)}"
    dias = (dia - (hoje or date.today())).days
    if dias < 0:
        return f"prazo vencido há {-dias} dia(s) · faltam " \
               f"{formatar_numero(falta)}"
    if dias == 0:
        return f"é hoje · faltam {formatar_numero(falta)}"
    por_semana = falta / max(dias, 1) * 7
    return (f"faltam {formatar_numero(falta)} em {dias} dia(s) · "
            f"ritmo: {formatar_numero(por_semana)}/semana")
