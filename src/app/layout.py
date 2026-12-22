"""Regras de layout responsivo (vertical/horizontal, celular/tablet).

Funções puras, sem depender da tela, para poderem ser testadas.
Pensado para celular Android e para o tablet Huawei MatePad SE
(~10,4"): em pé ele tem ~800dp de largura; deitado, ~1280dp.
"""

# Todas as orientações liberadas no Android empacotado: o app gira
# livremente entre vertical e horizontal (fullUser no Android).
ORIENTACOES_LIVRES = [
    "portrait_up",
    "portrait_down",
    "landscape_left",
    "landscape_right",
]

# A partir desta largura (dp) o layout é de tablet/tela larga.
LARGURA_TABLET = 700
# A partir desta largura a navegação vira lateral (rail), liberando
# altura para o conteúdo — essencial no tablet deitado.
LARGURA_RAIL = 840
LARGURA_MAX_CONTEUDO = 1100
LARGURA_RAIL_PX = 88


def horizontal(largura: float, altura: float) -> bool:
    """True quando a tela está deitada (mais larga que alta)."""
    return bool(largura and altura and largura > altura)


def usar_rail(largura: float, altura: float) -> bool:
    """Navegação lateral em tela larga ou deitada.

    Tablet deitado (~1280dp) e celular deitado (~800x360dp) ganham
    altura de conteúdo; celular/tablet em pé usam a barra inferior.
    """
    if not largura:
        return False
    if largura >= LARGURA_RAIL:
        return True
    return horizontal(largura, altura) and largura >= LARGURA_TABLET


def largura_conteudo(largura: float, altura: float):
    """Largura máxima do conteúdo, ou None para ocupar a tela toda."""
    if not largura or largura < LARGURA_TABLET:
        return None
    disponivel = largura - 32  # padding da página
    if usar_rail(largura, altura):
        disponivel -= LARGURA_RAIL_PX
    return min(disponivel, LARGURA_MAX_CONTEUDO)


def colunas_grade(largura: float) -> int:
    """Colunas das grades de cartões: 2 no tablet, 1 no celular."""
    return 2 if largura and largura >= LARGURA_TABLET else 1
