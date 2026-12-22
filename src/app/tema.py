"""Tema e identidade visual do Meu Dia — amanhecer calmo, claro e escuro.

Preferência (claro/escuro/sistema) salva na tabela `config` do SQLite,
chave "tema". Os tokens abaixo são a ÚNICA fonte de cores do app:
nenhuma tela deve usar hex solto; use `TOKENS_ESCURO`/`TOKENS_CLARO`,
as constantes semânticas ou `ft.Colors.*` (que o ColorScheme alimenta).

Paleta "meio-dia": azul-ardósia profundo com acento azul vivo e
âmbar de sol (o mesmo do ícone/splash). Escuro suave (não é preto
puro nem cinza de editor): fundo #14161C · superfície #1D2029 ·
elevada #262B38 · texto #E9EBF4 · secundário #A9B0C4 · acento
#2F5FE8 · azul-texto #93B4FF. Claro arejado: fundo #F6F7FB ·
superfície #FFFFFF · texto #1B1F2A · acento #2456C8.
Todos os pares texto/fundo, texto/superfície, sobre_acento/acento e
sobre_selecao/seleção passam em WCAG AA (>= 4,5:1) — conferido em
tests/test_revisor_ui.py. Separação por borda 1px, raio 12, sem sombra.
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


# ------------------------------------------------------------------ tokens
TOKENS_ESCURO = {
    "fundo": "#14161C",
    "superficie": "#1D2029",
    "superficie_elevada": "#262B38",
    "superficie_baixa": "#14161C",
    "campo": "#232733",
    "texto": "#E9EBF4",
    "texto_secundario": "#A9B0C4",
    "acento": "#2F5FE8",
    "acento_texto": "#93B4FF",
    "sobre_acento": "#FFFFFF",
    "selecao": "#27395F",
    "sobre_selecao": "#E9EBF4",
    "borda": "#343B4D",
    "borda_suave": "#262B38",
    "sucesso": "#3ECF9B",
    "erro": "#FF8A7A",
    "aviso": "#F2C14E",
    "laranja": "#F0A35E",
}

TOKENS_CLARO = {
    "fundo": "#F6F7FB",
    "superficie": "#FFFFFF",
    "superficie_elevada": "#EDF0F7",
    "superficie_baixa": "#F6F7FB",
    "campo": "#F1F3F9",
    "texto": "#1B1F2A",
    "texto_secundario": "#4C5468",
    "acento": "#2456C8",
    "acento_texto": "#1D4FB8",
    "sobre_acento": "#FFFFFF",
    "selecao": "#DCE6FF",
    "sobre_selecao": "#1B1F2A",
    "borda": "#C9D1E0",
    "borda_suave": "#E3E8F2",
    "sucesso": "#0C6B4A",
    "erro": "#B3261E",
    "aviso": "#7A5C00",
    "laranja": "#96501F",
}


def tokens(escuro: bool) -> dict:
    return TOKENS_ESCURO if escuro else TOKENS_CLARO


# Cores de matéria/idioma: sintaxe do Dark+ (uma cor fixa por matéria,
# a mesma em tarefas, notas, baralhos e objetivos).
CORES_MATERIA = [
    "#569CD6",  # azul (keyword)
    "#C586C0",  # roxo (control)
    "#4EC9B0",  # teal (type)
    "#CE9178",  # laranja (string)
    "#DCDCAA",  # amarelo (function)
    "#9CDCFE",  # ciano (variable)
    "#F48771",  # vermelho suave (error)
    "#B5CEA8",  # verde (number)
]


# Mesmas identidades no tema claro, escurecidas para texto legível
# (>= 4.5:1 sobre fundo e superfície claros). A cor gravada no banco
# continua sendo a da paleta escura; a exibição traduz pelo tema ativo.
CORES_MATERIA_CLARO = [
    "#0B5FA5",  # azul
    "#7B2D8B",  # roxo
    "#0F6B4A",  # verde-azulado
    "#96501F",  # laranja
    "#7A5C00",  # amarelo escuro
    "#006B7A",  # ciano escuro
    "#B3261E",  # vermelho
    "#2E7D32",  # verde
]

NOMES_CORES = ["Azul", "Roxo", "Verde-azulado", "Laranja", "Amarelo",
               "Ciano", "Vermelho", "Verde"]


def cores_materia(escuro: bool = True) -> list:
    return CORES_MATERIA if escuro else CORES_MATERIA_CLARO


def cor_materia(indice: int, escuro: bool = True) -> str:
    cores = cores_materia(escuro)
    return cores[indice % len(cores)]


def eh_escuro(page) -> bool:
    """Tema ativo da página (claro/escuro/sistema + brilho do sistema)."""
    modo = getattr(page, "theme_mode", None)
    valor = str(getattr(modo, "value", modo) or "").lower()
    if valor == "dark":
        return True
    if valor == "light":
        return False
    brilho = getattr(page, "platform_brightness", None)
    return str(getattr(brilho, "value", brilho) or "").lower() == "dark"


def cor_texto(cor, page=None, escuro: bool | None = None) -> str:
    """Cor de exibição legível no tema ativo.

    Traduz cores da paleta de matérias (gravadas no banco) para a
    variante clara quando o tema é claro; cores semânticas do tema
    (ex.: "primary") e cores personalizadas passam como estão.
    """
    if escuro is None:
        escuro = eh_escuro(page) if page is not None else True
    if not escuro and cor in CORES_MATERIA:
        return CORES_MATERIA_CLARO[CORES_MATERIA.index(cor)]
    return cor


# Fundo da splash (build) = fundo de cada tema: sem tela branca.
COR_SPLASH_CLARO = TOKENS_CLARO["fundo"]
COR_SPLASH_ESCURO = TOKENS_ESCURO["fundo"]

RAIO = 12
RAIO_PEQUENO = 8

# Constantes semânticas (telas importam daqui): nomes de cor do tema
# Material, resolvidos pelo ColorScheme ativo — nunca hex do tema
# escuro vazando para o claro. O laranja mora no slot tertiary_fixed
# (preenchido em construir_tema) por não haver slot "laranja".
PRIMARIA = "primary"
PRIMARIA_ESCURA = "primarycontainer"
ACENTO = "tertiaryfixed"
ACENTO_SUAVE = "primarycontainer"
VERDE_OK = "tertiary"
VERMELHO = "error"


def construir_tema(escuro: bool):
    """Tema Material 3 do Meu Dia a partir dos tokens claro/escuro."""
    import flet as ft

    t = tokens(escuro)
    esquema = ft.ColorScheme(
        primary=t["acento"], on_primary=t["sobre_acento"],
        primary_container=t["selecao"], on_primary_container=t["sobre_selecao"],
        secondary=t["acento_texto"],
        on_secondary=t["fundo"] if escuro else "#FFFFFF",
        secondary_container=t["selecao"],
        on_secondary_container=t["sobre_selecao"],
        tertiary=t["sucesso"],
        on_tertiary=t["fundo"] if escuro else "#FFFFFF",
        tertiary_fixed=t["laranja"],
        on_tertiary_fixed=t["fundo"] if escuro else "#FFFFFF",
        primary_fixed=t["acento_texto"],
        on_primary_fixed=t["fundo"] if escuro else "#FFFFFF",
        tertiary_container=t["superficie_elevada"],
        on_tertiary_container=t["texto"],
        surface=t["fundo"], on_surface=t["texto"],
        on_surface_variant=t["texto_secundario"],
        surface_container=t["superficie"],
        surface_container_high=t["superficie_elevada"],
        surface_container_highest=t["campo"],
        surface_container_low=t["superficie_baixa"],
        surface_container_lowest=t["fundo"],
        surface_bright=t["superficie_elevada"],
        surface_dim=t["fundo"],
        outline=t["borda"], outline_variant=t["borda_suave"],
        error=t["erro"],
        on_error=t["fundo"] if escuro else "#FFFFFF",
        error_container=t["superficie_elevada"],
        on_error_container=t["erro"],
        inverse_surface=t["texto"], on_inverse_surface=t["fundo"],
        inverse_primary=t["acento_texto"],
        shadow="#000000", scrim="#000000",
    )
    forma = ft.RoundedRectangleBorder(radius=RAIO)
    # Accessibility font scale (Settings): scales theme text styles;
    # explicit Text sizes are scaled by the display hook (app/i18n.py).
    # The system font size already scales in Flutter on top of this.
    try:
        from app import i18n

        escala = i18n.escala_fonte()
    except Exception:
        escala = 1.0
    base_texto = {
        "display_large": 57, "display_medium": 45, "display_small": 36,
        "headline_large": 32, "headline_medium": 28,
        "headline_small": 24, "title_large": 22, "title_medium": 16,
        "title_small": 14, "body_large": 16, "body_medium": 14,
        "body_small": 12, "label_large": 14, "label_medium": 12,
        "label_small": 11,
    }
    tema_texto = ft.TextTheme(**{
        nome: ft.TextStyle(size=round(tamanho * escala, 1))
        for nome, tamanho in base_texto.items()})
    return ft.Theme(
        text_theme=tema_texto,
        use_material3=True,
        visual_density=ft.VisualDensity.COMFORTABLE,
        color_scheme=esquema,
        scaffold_bgcolor=t["fundo"],
        card_bgcolor=t["superficie"],
        divider_color=t["borda_suave"],
        card_theme=ft.CardTheme(
            color=t["superficie"], elevation=0, shape=forma,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
        dialog_theme=ft.DialogTheme(
            bgcolor=t["superficie"],
            shape=ft.RoundedRectangleBorder(radius=RAIO + 4)),
        bottom_sheet_theme=ft.BottomSheetTheme(bgcolor=t["superficie"]),
        snackbar_theme=ft.SnackBarTheme(
            bgcolor=t["superficie_elevada"], content_text_style=ft.TextStyle(
                color=t["texto"])),
        navigation_bar_theme=ft.NavigationBarTheme(
            bgcolor=t["superficie"], elevation=0,
            indicator_color=t["selecao"],
            indicator_shape=ft.RoundedRectangleBorder(radius=RAIO)),
        navigation_rail_theme=ft.NavigationRailTheme(
            bgcolor=t["superficie"], elevation=0,
            indicator_color=t["selecao"],
            indicator_shape=ft.RoundedRectangleBorder(radius=RAIO),
            label_type=ft.NavigationRailLabelType.ALL),
        input_decoration_theme=ft.InputDecorationTheme(
            filled=True, fill_color=t["campo"],
            border=ft.OutlineInputBorder(
                border_radius=RAIO, side=ft.BorderSide(1, t["borda"])),
        ),
        chip_theme=ft.ChipTheme(
            bgcolor=t["campo"], selected_color=t["selecao"],
            shape=forma, border_side=ft.BorderSide(1, t["borda_suave"])),
        divider_theme=ft.DividerTheme(color=t["borda_suave"], thickness=1),
        progress_indicator_theme=ft.ProgressIndicatorTheme(
            color=t["acento"], linear_track_color=t["campo"],
            circular_track_color=t["campo"]),
        switch_theme=ft.SwitchTheme(
            thumb_color={
                ft.ControlState.SELECTED: t["sobre_acento"],
                ft.ControlState.DEFAULT: t["texto_secundario"],
            },
            track_color={
                ft.ControlState.SELECTED: t["acento"],
                ft.ControlState.DEFAULT: t["campo"],
            },
        ),
        checkbox_theme=ft.CheckboxTheme(
            fill_color={ft.ControlState.SELECTED: t["acento"]},
            check_color=t["sobre_acento"],
            border_side=ft.BorderSide(2, t["texto_secundario"]),
            shape=ft.RoundedRectangleBorder(radius=4),
        ),
        list_tile_theme=ft.ListTileTheme(
            icon_color=t["texto_secundario"], text_color=t["texto"],
            selected_tile_color=t["selecao"],
            shape=ft.RoundedRectangleBorder(radius=RAIO)),
        filled_button_theme=ft.FilledButtonTheme(style=ft.ButtonStyle(
            bgcolor=t["acento"], color=t["sobre_acento"], shape=forma)),
        outlined_button_theme=ft.OutlinedButtonTheme(style=ft.ButtonStyle(
            color=t["acento_texto"], shape=forma,
            side=ft.BorderSide(1, t["borda"]))),
        text_button_theme=ft.TextButtonTheme(style=ft.ButtonStyle(
            color=t["acento_texto"], shape=forma)),
    )
