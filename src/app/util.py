"""Formatação e datas em pt-BR (funções puras, testáveis sem tela).

Moeda sempre a partir de centavos (inteiro) quando vem do banco, para
não acumular erro de float; valores digitados passam por parse_valor,
que aceita "1.234,56", "1234,56", "1234.56" e "R$ 50".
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


# ------------------------------------------------------------------ moeda
def formatar_moeda_centavos(centavos) -> str:
    centavos = int(round(float(centavos or 0)))
    sinal = "-" if centavos < 0 else ""
    reais, resto = divmod(abs(centavos), 100)
    inteiro = f"{reais:,}".replace(",", ".")
    return f"{sinal}R$ {inteiro},{resto:02d}"


def formatar_moeda(reais) -> str:
    return formatar_moeda_centavos(round(float(reais or 0) * 100))


def formatar_numero(valor) -> str:
    """1.234,5 sem zeros à toa (para valor atual/alvo de objetivo)."""
    valor = float(valor or 0)
    if valor == int(valor):
        return f"{int(valor):,}".replace(",", ".")
    texto = f"{valor:,.2f}"  # 1,234.50
    inteiro, decimal = texto.split(".")
    return inteiro.replace(",", ".") + "," + decimal.rstrip("0")


def parse_valor(texto) -> float:
    """Texto digitado -> float. ValueError com mensagem amigável.

    Rejeita nan/inf (digitados ou numéricos): float() aceita "nan",
    "inf" e "1e999", e um valor não finito gravado quebra somas,
    formatação e comparações depois.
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


# ------------------------------------------------------------------- datas
def parse_data(texto) -> date | None:
    if isinstance(texto, date) and not isinstance(texto, datetime):
        return texto
    if isinstance(texto, datetime):
        return texto.date()
    texto = (texto or "")[:10]
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def parse_data_hora(texto) -> datetime | None:
    if isinstance(texto, datetime):
        return texto
    texto = (texto or "").strip()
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
    """'22 dez' — para faixas e listas compactas."""
    dia = parse_data(dia)
    return f"{dia.day} {MESES_CURTO[dia.month - 1]}" if dia else ""


def formatar_quando(iso: str, hoje: date | None = None) -> str:
    """'Hoje às 19:00', 'Amanhã', 'sex, 26/12 às 09:30', 'Atrasada…'."""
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
    """'hoje', 'amanhã', 'em 5 dias', 'há 3 dias'."""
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
    """Segunda-feira da semana do dia."""
    return dia - timedelta(days=dia.weekday())


def semana_de(dia: date) -> list[date]:
    segunda = inicio_semana(dia)
    return [segunda + timedelta(days=i) for i in range(7)]


# --------------------------------------------------------------- objetivos
def ritmo_necessario(valor_atual, valor_alvo, data_alvo,
                     hoje: date | None = None) -> str:
    """'faltam R$ 400,00 em 40 dias · ritmo: R$ 70,00/semana' (ou '')."""
    if not valor_alvo:
        return ""
    falta = float(valor_alvo) - float(valor_atual or 0)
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
