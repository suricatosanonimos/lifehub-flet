"""Notificações dentro do app (lembretes de tarefas e compromissos).

O Flet não tem notificação local nativa embutida: no Android empacotado,
notificar com o app fechado exige uma extensão (ex.:
flet-android-notifications, sobre flutter_local_notifications) com
permissões POST_NOTIFICATIONS/SCHEDULE_EXACT_ALARM e patch de build.
Nesta versão, os lembretes disparam dentro do app enquanto ele está
aberto (verificador periódico em main.py) e ficam registrados no
SQLite para não repetir. A estrutura (lembrete + notificado) já está
pronta para ligar a extensão nativa depois sem mudar o banco.
"""

from datetime import datetime

CHAVE_ATIVAS = "notificacoes_ativas"


def parse_lembrete(texto: str, agora: datetime | None = None) -> str:
    """Converte '14:30', '22/12 14:30' ou '22/12/2026 14:30' para ISO.

    Devolve '' para texto vazio e levanta ValueError para formato inválido.
    """
    texto = (texto or "").strip()
    if not texto:
        return ""
    agora = agora or datetime.now()
    for formato in ("%d/%m/%Y %H:%M", "%d/%m %H:%M", "%H:%M"):
        try:
            quando = datetime.strptime(texto, formato)
        except ValueError:
            continue
        if formato == "%H:%M":
            quando = quando.replace(
                year=agora.year, month=agora.month, day=agora.day
            )
        elif formato == "%d/%m %H:%M":
            quando = quando.replace(year=agora.year)
        return quando.isoformat(timespec="minutes")
    raise ValueError(
        "Use o formato 14:30, 22/12 14:30 ou 22/12/2026 14:30."
    )


def formatar_quando(iso: str) -> str:
    quando = datetime.fromisoformat(iso)
    return quando.strftime("%d/%m às %H:%M")
