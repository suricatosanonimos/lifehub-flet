"""Reusable base components for Meu Dia (rebuild foundation).

Every screen builds from here: 1px-border/radius-12 card, lean
header, empty state with action (and templates), primary button,
text field whose error CLEARS while typing, filter chip, progress
bar/ring and list item. Colors come from the theme (semantic
ft.Colors fed by app/tema.py tokens) — no loose hex on screens.
"""

import math

import flet as ft

from app import tema

RAIO = tema.RAIO


def _atualizar_seguro(controle):
    try:
        controle.update()
    except Exception:
        pass  # control not mounted yet (tests/dialog opening)


# --------------------------------------------------------------- feedback
def notificar(page, mensagem: str, icone=ft.Icons.CHECK_CIRCLE):
    """Quick in-app feedback (floating SnackBar)."""
    if page is None:
        return
    try:
        page.show_dialog(
            ft.SnackBar(
                ft.Semantics(
                    label=mensagem, live_region=True,
                    content=ft.Row(
                        controls=[
                            ft.Icon(icone, color=ft.Colors.ON_SURFACE),
                            ft.Text(mensagem,
                                    color=ft.Colors.ON_SURFACE,
                                    expand=True),
                        ],
                        spacing=10,
                    )),
                duration=3500,
                behavior=ft.SnackBarBehavior.FLOATING,
                show_close_icon=True,
                margin=16,
                shape=ft.RoundedRectangleBorder(radius=RAIO),
            )
        )
    except Exception:
        pass


def fechar_dialogo(page):
    try:
        page.pop_dialog()
    except Exception:
        pass


def confirmar_exclusao(page, o_que: str, ao_confirmar):
    """Confirmation dialog before deleting anything."""
    def confirmar(e):
        fechar_dialogo(page)
        ao_confirmar()

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            icon=ft.Icon(ft.Icons.DELETE_OUTLINE, color=ft.Colors.ERROR,
                         size=32),
            title=ft.Text("Excluir?"),
            content=ft.Text(
                f"Você vai excluir {o_que}. Essa ação não tem volta."
            ),
            actions=[
                ft.TextButton("Cancelar",
                              on_click=lambda e: fechar_dialogo(page)),
                ft.FilledButton(
                    "Excluir",
                    icon=ft.Icons.DELETE,
                    bgcolor=ft.Colors.ERROR,
                    color=ft.Colors.ON_ERROR,
                    on_click=confirmar,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
    )


def confirmar(page, titulo: str, texto: str, rotulo_confirmar: str,
              ao_confirmar, destrutivo: bool = False):
    """Generic confirmation (import backup, leave without saving, etc.)."""
    def confirmar(e):
        fechar_dialogo(page)
        ao_confirmar()

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(titulo),
            content=ft.Text(texto),
            actions=[
                ft.TextButton("Cancelar",
                              on_click=lambda e: fechar_dialogo(page)),
                ft.FilledButton(
                    rotulo_confirmar,
                    bgcolor=ft.Colors.ERROR if destrutivo else None,
                    color=ft.Colors.ON_ERROR if destrutivo else None,
                    on_click=confirmar,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
    )



def notificar_acao(page, mensagem: str, rotulo_acao: str, ao_clicar,
                   icone=ft.Icons.CHECK_CIRCLE):
    """SnackBar with an action (e.g. complete task -> Undo)."""
    if page is None:
        return
    try:
        page.show_dialog(
            ft.SnackBar(
                ft.Semantics(
                    label=mensagem, live_region=True,
                    content=ft.Row(
                        controls=[
                            ft.Icon(icone, color=ft.Colors.ON_SURFACE),
                            ft.Text(mensagem,
                                    color=ft.Colors.ON_SURFACE,
                                    expand=True),
                        ],
                        spacing=10,
                    )),
                action=ft.SnackBarAction(rotulo_acao, on_click=ao_clicar),
                duration=6000,
                behavior=ft.SnackBarBehavior.FLOATING,
                show_close_icon=True,
                margin=16,
                shape=ft.RoundedRectangleBorder(radius=RAIO),
            )
        )
    except Exception:
        pass


def largura_dialogo(page) -> float:
    """Dialog width: comfortable on tablet, not clipped on phone."""
    largura = getattr(page, "width", None) or 560
    return max(260, min(560, largura - 48))


def dialogo(page, titulo: str, conteudo, acoes):
    """Default screen AlertDialog (scrollable, responsive width)."""
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            scrollable=True,
            inset_padding=ft.Padding.symmetric(horizontal=16, vertical=24),
            title=ft.Text(titulo, size=20, weight=ft.FontWeight.W_600),
            content=ft.Container(width=largura_dialogo(page),
                                 content=conteudo),
            actions=acoes,
            actions_alignment=ft.MainAxisAlignment.END,
        )
    )


def rotulo_campo(texto: str) -> ft.Text:
    """Label above visual pickers (date/time/chips)."""
    return ft.Text(texto, size=12.5, weight=ft.FontWeight.W_600,
                   color=ft.Colors.ON_SURFACE_VARIANT)

# ----------------------------------------------------------------- pieces
def _cor_sobre(cor_hex: str) -> str:
    """Black or white, whichever contrasts more on the given color."""
    try:
        h = str(cor_hex).lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return ft.Colors.WHITE
    luminancia = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#1E1E1E" if luminancia > 0.55 else ft.Colors.WHITE


def selo(icone, cor=None, tamanho=42) -> ft.Container:
    """Icon in a rounded square (subject/module color)."""
    return ft.Container(
        width=tamanho, height=tamanho,
        border_radius=RAIO,
        bgcolor=cor or ft.Colors.PRIMARY_CONTAINER,
        alignment=ft.Alignment.CENTER,
        content=ft.Icon(
            icone,
            color=_cor_sobre(cor) if cor
            else ft.Colors.ON_PRIMARY_CONTAINER,
            size=tamanho * 0.52),
    )


def pontinho(cor: str, tamanho: int = 10) -> ft.Container:
    """Subject-color dot (fixed identity across the app)."""
    return ft.Container(width=tamanho, height=tamanho,
                        border_radius=tamanho / 2, bgcolor=cor)


def cabecalho(icone, titulo_texto: str, subtitulo: str = "",
              cor=None, acoes=None) -> ft.Row:
    """Screen title: 24 semibold + gray subtitle; discreet badge."""
    textos = [ft.Semantics(
        label=titulo_texto, header=True,
        content=ft.Text(titulo_texto, size=24,
                        weight=ft.FontWeight.W_600))]
    if subtitulo:
        textos.append(
            ft.Text(subtitulo, size=13.5,
                    color=ft.Colors.ON_SURFACE_VARIANT)
        )
    controles = [
        selo(icone, cor),
        ft.Column(controls=textos, spacing=1, expand=True, tight=True),
    ]
    if acoes:
        controles.extend(acoes)
    return ft.Row(
        controls=controles, spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def titulo_secao(texto: str) -> ft.Text:
    """Section header: 13 spaced uppercase in gray."""
    return ft.Text(texto.upper(), size=13, weight=ft.FontWeight.BOLD,
                   color=ft.Colors.ON_SURFACE_VARIANT)


def cartao(conteudo, col=None, padding=16, on_click=None) -> ft.Card:
    """Dark+ card: #252526 surface, 1px border, radius 12, no shadow."""
    return ft.Card(
        col=col,
        elevation=0,
        shape=ft.RoundedRectangleBorder(
            radius=RAIO,
            side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        content=ft.Container(
            padding=padding, content=conteudo, on_click=on_click,
            ink=bool(on_click), border_radius=RAIO,
        ),
    )


def estado_vazio(icone, titulo_texto: str, texto: str,
                 rotulo_botao: str = "", ao_clicar=None,
                 templates=None) -> ft.Container:
    """Empty state is never a dead end: benefit + 1 action (+ templates)."""
    controles = [
        ft.Container(
            width=72, height=72, border_radius=36,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(icone, size=36,
                            color=ft.Colors.ON_SURFACE_VARIANT),
        ),
        ft.Text(titulo_texto, size=17, weight=ft.FontWeight.W_600,
                text_align=ft.TextAlign.CENTER),
        ft.Text(texto, size=14, color=ft.Colors.ON_SURFACE_VARIANT,
                text_align=ft.TextAlign.CENTER),
    ]
    if rotulo_botao and ao_clicar:
        controles.append(botao_primario(rotulo_botao, ft.Icons.ADD,
                                        ao_clicar))
    if templates:
        # templates: list of (label, on_click)
        controles.append(
            ft.Row(
                controls=[
                    chip_filtro(rotulo, False, ao)
                    for rotulo, ao in templates
                ],
                wrap=True, spacing=8, run_spacing=8,
                alignment=ft.MainAxisAlignment.CENTER,
            )
        )
    return ft.Container(
        padding=ft.Padding.symmetric(vertical=28, horizontal=20),
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            controls=controles, spacing=10, tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def campo_texto(rotulo: str, **kwargs) -> ft.TextField:
    """Filled field (`campo` token) whose ERROR CLEARS while typing.
    
    Fixes the persistent red-error bug: any caller on_change is
    preserved and runs after the clearing.
    """
    kwargs.setdefault("border_radius", RAIO)
    kwargs.setdefault("filled", True)
    ao_mudar = kwargs.pop("on_change", None)
    campo = ft.TextField(label=rotulo, **kwargs)

    def _ao_mudar(e):
        if campo.error:
            campo.error = None
            _atualizar_seguro(campo)
        if ao_mudar:
            ao_mudar(e)

    campo.on_change = _ao_mudar
    return campo


def erro_campo(campo: ft.TextField, mensagem: str):
    """Show a validation error (clears itself when the person types)."""
    campo.error = mensagem
    _atualizar_seguro(campo)
    # focus() is a coroutine in Flet 1.1.4; without page.run_task here, the
    # visible error + clear-on-type already fixes it without stealing focus.


def botao_primario(rotulo: str, icone, on_click, expand=None):
    # NEVER pass expand=False: the Flet client wraps any
    # non-null expand in Expanded (flex 0), which is invalid inside
    # Row(wrap=True) and becomes the giant gray block (ErrorWidget).
    kwargs = {"expand": expand} if expand else {}
    return ft.FilledButton(rotulo, icon=icone, on_click=on_click,
                           height=50, **kwargs)


# Compatibility with the old name used by screens.
botao_principal = botao_primario


def chip_filtro(rotulo: str, selecionado: bool, on_click,
                cor=None) -> ft.Chip:
    # Flutter announces a Chip as a button with its selected state;
    # tooltip carries the same label for TalkBack/long-press.
    return ft.Chip(
        label=ft.Text(rotulo), tooltip=rotulo,
        leading=pontinho(cor, 12) if cor else None,
        selected=selecionado,
        show_checkmark=False,
        height=48,
        on_click=on_click,
    )


def _fracao(valor) -> float:
    try:
        numero = float(valor or 0)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(numero):
        return 1.0 if numero > 0 else 0.0
    return max(0.0, min(1.0, numero))


def barra_progresso(valor: float, cor=None, altura: int = 8) -> ft.ProgressBar:
    """value between 0 and 1 (clamped here so layout never breaks)."""
    valor = _fracao(valor)
    return ft.ProgressBar(
        value=valor, bar_height=altura, border_radius=altura / 2,
        color=cor, semantics_label=f"{round(valor * 100)}%",
        semantics_value=f"{round(valor * 100)}%")


def anel_progresso(valor: float, rotulo: str = "", tamanho: int = 64,
                   cor=None) -> ft.Stack:
    """Progress ring with a center label (e.g. '75%')."""
    valor = _fracao(valor)
    return ft.Semantics(
        label=rotulo or f"{round(valor * 100)}%",
        value=f"{round(valor * 100)}%",
        content=ft.Stack(
        controls=[
            ft.ProgressRing(value=valor, width=tamanho, height=tamanho,
                            stroke_width=max(5, tamanho // 10), color=cor),
            ft.Container(
                width=tamanho, height=tamanho,
                alignment=ft.Alignment.CENTER,
                content=ft.Text(rotulo or f"{round(valor * 100)}%",
                                size=max(11, tamanho // 5),
                                weight=ft.FontWeight.W_600),
            ),
        ],
            width=tamanho, height=tamanho,
        ))


def item_lista(titulo: str, subtitulo: str = "", icone=None, cor=None,
               trailing=None, on_click=None, leading=None) -> ft.Container:
    """Clickable list row (hubs, settings): icon, texts, chevron."""
    if leading is None and icone is not None:
        leading = selo(icone, cor, 42)
    textos = [ft.Text(titulo, size=15.5, weight=ft.FontWeight.W_600)]
    if subtitulo:
        textos.append(ft.Text(subtitulo, size=12.5,
                              color=ft.Colors.ON_SURFACE_VARIANT))
    controles = []
    if leading is not None:
        controles.append(leading)
    controles.append(ft.Column(controls=textos, spacing=1, expand=True,
                               tight=True))
    controles.append(
        trailing if trailing is not None else ft.Icon(
            ft.Icons.CHEVRON_RIGHT, color=ft.Colors.ON_SURFACE_VARIANT)
    )
    linha = ft.Container(
        padding=ft.Padding.symmetric(vertical=10, horizontal=12),
        border_radius=RAIO,
        ink=bool(on_click),
        on_click=on_click,
        content=ft.Row(controls=controles, spacing=12,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )
    if on_click:
        # TalkBack: one button node with title + subtitle, instead of
        # reading icon, texts and chevron as separate stops.
        rotulo = titulo + (f". {subtitulo}" if subtitulo else "")
        return ft.Semantics(label=rotulo, button=True, content=linha)
    return linha


def lista_itens(itens, limite: int = 50) -> ft.Card:
    """Card with items split by a soft divider, paginated.
    
    Long lists show `limite` items and a "Mostrar mais" button
    (never dumps hundreds of controls on screen at once).
    """
    itens = list(itens)
    try:
        limite = 50 if limite is None else max(1, int(limite))
    except (TypeError, ValueError):
        limite = 50
    coluna = ft.Column(controls=[], spacing=0, tight=True)
    visiveis = {"quantidade": min(limite, len(itens))}

    def desenhar():
        controles = []
        for i, item in enumerate(itens[:visiveis["quantidade"]]):
            if i:
                controles.append(ft.Divider(height=1))
            controles.append(item)
        restantes = len(itens) - visiveis["quantidade"]
        if restantes > 0:
            controles.append(ft.TextButton(
                f"Mostrar mais ({restantes} restante(s))",
                icon=ft.Icons.EXPAND_MORE, height=48,
                on_click=lambda e: (
                    visiveis.update(
                        quantidade=min(len(itens),
                                       visiveis["quantidade"] + limite)),
                    desenhar(), _atualizar_seguro(coluna))))
        coluna.controls = controles

    desenhar()
    return cartao(coluna, padding=6)


def caixa(rotulo: str, value: bool = False, on_change=None,
          scale: float = 1.15) -> ft.Checkbox:
    """Checkbox with a 48 touch target and a screen-reader label."""
    return ft.Checkbox(value=value, on_change=on_change, scale=scale,
                       width=48, height=48, semantics_label=rotulo,
                       tooltip=rotulo)


def seletor_cor(atual: str, ao_escolher, cores=None) -> ft.Row:
    """Large colors (48dp) with a visible name and a mark on the chosen one.
    
    ao_escolher(cor) receives the palette color (value stored in the DB).
    """
    cores = cores or tema.CORES_MATERIA
    botoes = []
    for indice, cor in enumerate(cores):
        nome = (tema.NOMES_CORES[indice]
                if indice < len(tema.NOMES_CORES) else f"Cor {indice + 1}")
        escolhida = cor == atual
        botoes.append(ft.Column(controls=[
            ft.Semantics(
                label=f"Cor {nome}", button=True, selected=escolhida,
                content=ft.Container(
                    width=48, height=48, border_radius=24, bgcolor=cor,
                alignment=ft.Alignment.CENTER, ink=True,
                tooltip=f"Cor {nome}",
                border=ft.Border.all(
                    3 if escolhida else 1,
                    ft.Colors.ON_SURFACE if escolhida
                    else ft.Colors.OUTLINE_VARIANT),
                on_click=lambda e, c=cor: ao_escolher(c),
                    content=ft.Icon(ft.Icons.CHECK,
                                    color=_cor_sobre(cor),
                                    size=22) if escolhida else None)),
            ft.Text(nome, size=11,
                    color=ft.Colors.ON_SURFACE if escolhida
                    else ft.Colors.ON_SURFACE_VARIANT,
                    text_align=ft.TextAlign.CENTER),
        ], spacing=2, tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER))
    return ft.Row(controls=botoes, wrap=True, spacing=10, run_spacing=8)


def tela(controls, spacing=16) -> ft.Column:
    """Scrollable screen column (expand to fill the content area).
    
    Direct children never get expand (unbounded height in scroll) and
    inner columns are tight — pattern audited in tests.
    """
    return ft.Column(controls=controls, spacing=spacing,
                     scroll=ft.ScrollMode.AUTO, expand=True,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
