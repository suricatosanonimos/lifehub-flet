"""Estatísticas simples da semana (Hoje e Vida).

Números derivados do histórico real (tarefas concluídas, sessões de
foco, revisões de cartões, registros de hábitos) — sem pontos que
dessincroniza. Barras de foco por dia com Container, sem biblioteca
de gráfico.
"""

import flet as ft

from app import componentes as comp
from app import tema, util


def _numero(icone, cor, valor, rotulo):
    return ft.Column(controls=[
        ft.Icon(icone, color=cor, size=22),
        ft.Text(str(valor), size=19, weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER),
        ft.Text(rotulo, size=11.5, color=ft.Colors.ON_SURFACE_VARIANT,
                text_align=ft.TextAlign.CENTER),
    ], spacing=2, tight=True, expand=True,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER)


def cartao_semana(banco, navegar=None, page=None) -> ft.Card:
    """Resumo dos últimos 7 dias + barras de foco/dia."""
    stats = banco.estatisticas_semana()
    maximo = max([d["foco_minutos"] for d in stats["por_dia"]] + [1])
    barras = []
    for dia in stats["por_dia"]:
        altura = 6 + round(46 * dia["foco_minutos"] / maximo) \
            if dia["foco_minutos"] else 6
        barras.append(ft.Column(controls=[
            ft.Text(str(dia["foco_minutos"]) if dia["foco_minutos"] else "",
                    size=11, color=ft.Colors.ON_SURFACE_VARIANT,
                    text_align=ft.TextAlign.CENTER),
            ft.Container(
                height=altura, border_radius=4,
                bgcolor=tema.PRIMARIA if dia["foco_minutos"]
                else ft.Colors.SURFACE_CONTAINER_HIGH),
            ft.Text(util.DIAS_SEMANA[dia["data"].weekday()],
                    size=11.5, color=ft.Colors.ON_SURFACE_VARIANT,
                    text_align=ft.TextAlign.CENTER),
        ], spacing=3, tight=True, expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.END))
    controles = [
        ft.Row(controls=[
            ft.Text("SUA SEMANA", size=13, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
            ft.Text(f"{util.formatar_data_curta(stats['inicio'])} – "
                    f"{util.formatar_data_curta(stats['fim'])}",
                    size=12, color=ft.Colors.ON_SURFACE_VARIANT),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Row(controls=[
            _numero(ft.Icons.CHECK_CIRCLE, tema.VERDE_OK,
                    stats["tarefas_concluidas"], "tarefas feitas"),
            _numero(ft.Icons.TIMER, tema.VERMELHO,
                    f"{stats['minutos_foco']} min", "de foco"),
            _numero(ft.Icons.STYLE,
                    tema.cor_texto(tema.CORES_MATERIA[1], page),
                    stats["revisoes"], "revisões"),
            _numero(ft.Icons.REPEAT,
                    tema.cor_texto(tema.CORES_MATERIA[2], page),
                    stats["habitos_checkins"], "hábitos"),
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.START),
        ft.Row(controls=barras, spacing=8,
               vertical_alignment=ft.CrossAxisAlignment.END),
        ft.Text("Minutos de foco por dia (últimos 7 dias).",
                size=11.5, color=ft.Colors.ON_SURFACE_VARIANT),
    ]
    return comp.cartao(
        ft.Column(controls=controles, spacing=12, tight=True),
        padding=16,
        on_click=(lambda e: navegar("pomodoro")) if navegar else None)
