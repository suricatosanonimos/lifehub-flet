"""Preferência de tema do LifeHub: claro, escuro ou seguir o sistema.

A escolha fica salva na tabela `config` do SQLite (chave "tema"),
então vale em todas as telas e continua valendo ao reabrir o app.
"""

CHAVE = "tema"
PADRAO = "sistema"

OPCOES = [
    ("sistema", "Seguir o sistema"),
    ("claro", "Claro"),
    ("escuro", "Escuro"),
]

_VALIDOS = {chave for chave, _ in OPCOES}


def normalizar(valor: str | None) -> str:
    """Devolve uma opção válida; qualquer valor estranho vira o padrão."""
    return valor if valor in _VALIDOS else PADRAO
