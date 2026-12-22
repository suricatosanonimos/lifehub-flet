"""Tema e identidade visual do LifeHub — VS Code Dark+ (escuro) e claro coerente.

Preferência (claro/escuro/sistema) salva na tabela `config` do SQLite,
chave "tema". Os tokens abaixo são a ÚNICA fonte de cores do app:
nenhuma tela deve usar hex solto; use `TOKENS_ESCURO`/`TOKENS_CLARO`,
as constantes semânticas ou `ft.Colors.*` (que o ColorScheme alimenta).

Escuro = VS Code Dark+ exato:
  fundo #1E1E1E · superfície #252526 · elevada #2D2D30 · campo #3C3C3C
  texto #D4D4D4 · secundário #9D9D9D · acento #007ACC · azul-texto #3794FF
  seleção #264F78 · borda 1px, raio 12, sem sombra (separação por borda).
Claro = mesma estrutura (VS Code Light): fundo #FFFFFF, superfície #F3F3F3,
texto #1E1E1E, acento #0078D4.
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
    "fundo": "#1E1E1E",
    "superficie": "#252526",
    "superficie_elevada": "#2D2D30",
    "superficie_baixa": "#1E1E1E",
    "campo": "#3C3C3C",
    "texto": "#D4D4D4",
    "texto_secundario": "#9D9D9D",
    "acento": "#007ACC",
    "acento_texto": "#3794FF",
    "sobre_acento": "#FFFFFF",
    "selecao": "#264F78",
    "sobre_selecao": "#FFFFFF",
    "borda": "#3E3E42",
    "borda_suave": "#2D2D2D",
    "sucesso": "#4EC9B0",
    "erro": "#F48771",
    "aviso": "#DCDCAA",
    "laranja": "#CE9178",
}

TOKENS_CLARO = {
    "fundo": "#FFFFFF",
    "superficie": "#F3F3F3",
    "superficie_elevada": "#E8E8E8",
    "superficie_baixa": "#FFFFFF",
    "campo": "#FFFFFF",
    "texto": "#1E1E1E",
    "texto_secundario": "#616161",
    "acento": "#0078D4",
    "acento_texto": "#006AB1",
    "sobre_acento": "#FFFFFF",
    "selecao": "#CCE5FF",
    "sobre_selecao": "#1E1E1E",
    "borda": "#CECECE",
    "borda_suave": "#E5E5E5",
    "sucesso": "#16825D",
    "erro": "#C72E0F",
    "aviso": "#8A6D00",
    "laranja": "#A85B2A",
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


def cor_materia(indice: int) -> str:
    return CORES_MATERIA[indice % len(CORES_MATERIA)]


RAIO = 12
RAIO_PEQUENO = 8

# Constantes legadas (telas antigas importavam daqui). Mantidas apontando
# para os tokens novos para não quebrar import nenhum.
PRIMARIA = TOKENS_ESCURO["acento"]
PRIMARIA_ESCURA = TOKENS_ESCURO["selecao"]
ACENTO = TOKENS_ESCURO["laranja"]
ACENTO_SUAVE = TOKENS_ESCURO["selecao"]
VERDE_OK = TOKENS_ESCURO["sucesso"]
VERMELHO = TOKENS_ESCURO["erro"]


def construir_tema(escuro: bool):
    """Tema Material 3 do LifeHub a partir dos tokens Dark+/claro."""
    import flet as ft

    t = tokens(escuro)
    esquema = ft.ColorScheme(
        primary=t["acento"], on_primary=t["sobre_acento"],
        primary_container=t["selecao"], on_primary_container=t["sobre_selecao"],
        secondary=t["acento_texto"], on_secondary="#FFFFFF",
        secondary_container=t["selecao"],
        on_secondary_container=t["sobre_selecao"],
        tertiary=t["sucesso"], on_tertiary="#1E1E1E",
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
        error=t["erro"], on_error="#FFFFFF",
        error_container=t["superficie_elevada"],
        on_error_container=t["erro"],
        inverse_surface=t["texto"], on_inverse_surface=t["fundo"],
        inverse_primary=t["acento_texto"],
        shadow="#000000", scrim="#000000",
    )
    forma = ft.RoundedRectangleBorder(radius=RAIO)
    return ft.Theme(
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
