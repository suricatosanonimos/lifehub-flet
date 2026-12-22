"""Tema e identidade visual do LifeHub.

Preferência (claro/escuro/sistema) salva na tabela `config` do SQLite,
chave "tema". A paleta é própria: verde-petróleo como cor principal,
âmbar como acento quente e superfícies suaves nos dois modos.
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


# ------------------------------------------------------------------ paleta
PRIMARIA = "#0F766E"
PRIMARIA_ESCURA = "#115E59"
ACENTO = "#F59E0B"
ACENTO_SUAVE = "#FEF3C7"
VERDE_OK = "#16A34A"
VERMELHO = "#DC2626"


def construir_tema(escuro: bool):
    """Tema Material 3 do LifeHub para o modo claro ou escuro."""
    import flet as ft

    if escuro:
        esquema = ft.ColorScheme(
            primary="#2DD4BF", on_primary="#04211D",
            primary_container="#134E4A", on_primary_container="#99F6E4",
            secondary="#FBBF24", on_secondary="#451A03",
            secondary_container="#78350F", on_secondary_container="#FDE68A",
            surface="#0B1220", on_surface="#E5E7EB",
            on_surface_variant="#9CA3AF",
            surface_container="#111827", surface_container_high="#1F2937",
            surface_container_low="#0F172A",
            outline="#374151", outline_variant="#1F2937", error="#F87171",
        )
        fundo = "#0B1220"
    else:
        esquema = ft.ColorScheme(
            primary=PRIMARIA, on_primary="#FFFFFF",
            primary_container="#CCFBF1", on_primary_container="#134E4A",
            secondary="#D97706", on_secondary="#FFFFFF",
            secondary_container=ACENTO_SUAVE, on_secondary_container="#78350F",
            surface="#F8FAFC", on_surface="#0F172A",
            on_surface_variant="#64748B",
            surface_container="#FFFFFF", surface_container_high="#F1F5F9",
            surface_container_low="#FFFFFF",
            outline="#CBD5E1", outline_variant="#E2E8F0", error=VERMELHO,
        )
        fundo = "#F8FAFC"

    return ft.Theme(
        use_material3=True,
        visual_density=ft.VisualDensity.COMFORTABLE,
        color_scheme=esquema,
        scaffold_bgcolor=fundo,
        card_theme=ft.CardTheme(
            elevation=1, shape=ft.RoundedRectangleBorder(radius=20)),
        dialog_theme=ft.DialogTheme(
            shape=ft.RoundedRectangleBorder(radius=24)),
        navigation_bar_theme=ft.NavigationBarTheme(
            indicator_shape=ft.RoundedRectangleBorder(radius=16)),
        navigation_rail_theme=ft.NavigationRailTheme(
            indicator_shape=ft.RoundedRectangleBorder(radius=16)),
    )
