"""LifeHub em Flet (Python) — tarefas, notas, flashcards e calendário.

Dados salvos em SQLite local (ver app/db.py).
Rodar no navegador/Codespace:  python main.py   (porta 8550)
Build Android:                  flet build apk
"""

import flet as ft

from app.db import Banco
from app import views

ABAS = [
    (ft.Icons.HOME, "Início"),
    (ft.Icons.CHECK_CIRCLE, "Tarefas"),
    (ft.Icons.FLAG, "Objetivos"),
    (ft.Icons.NOTE, "Notas"),
    (ft.Icons.SCHOOL, "Flashcards"),
    (ft.Icons.CALENDAR_MONTH, "Calendário"),
    (ft.Icons.TIMER, "Pomodoro"),
    (ft.Icons.SMART_TOY, "IA"),
]


MODOS_TEMA = {
    "sistema": ft.ThemeMode.SYSTEM,
    "claro": ft.ThemeMode.LIGHT,
    "escuro": ft.ThemeMode.DARK,
}


def main(page: ft.Page):
    banco = Banco()
    page.title = "LifeHub"
    # Tema escolhido nas Configurações (claro/escuro/sistema), salvo no SQLite.
    page.theme_mode = MODOS_TEMA[banco.obter_tema()]
    # Otimizado para Android: celular e tablet (ex.: MatePad SE ~10,4").
    # No tablet o conteúdo usa até 900px de largura, centralizado;
    # no celular ocupa a tela toda. Alvos de toque grandes via tema.
    page.padding = 16
    page.theme = ft.Theme(
        visual_density=ft.VisualDensity.COMFORTABLE,
        color_scheme_seed=ft.Colors.TEAL,
    )
    page.dark_theme = ft.Theme(
        visual_density=ft.VisualDensity.COMFORTABLE,
        color_scheme_seed=ft.Colors.TEAL,
    )

    conteudo = ft.Container(expand=True, alignment=ft.Alignment.TOP_CENTER)

    def ajustar_largura():
        largura = page.width or 400
        # Tablet (>= 700px): aproveita a tela sem esticar demais.
        conteudo.width = min(largura - 32, 900) if largura >= 700 else None

    page.on_resize = lambda e: (ajustar_largura(), page.update())
    ajustar_largura()
    estado = {"aba": 0}

    def mostrar(indice: int):
        estado["aba"] = indice
        page.navigation_bar.selected_index = indice
        if indice == 0:
            conteudo.content = views.tela_inicio(banco, mostrar)
        elif indice == 1:
            conteudo.content = views.tela_tarefas(banco, lambda: mostrar(1))
        elif indice == 2:
            conteudo.content = views.tela_objetivos(banco, lambda: mostrar(2))
        elif indice == 3:
            conteudo.content = views.tela_notas(page, banco, lambda: mostrar(3))
        elif indice == 4:
            conteudo.content = views.tela_flashcards(page, banco, lambda: mostrar(4))
        elif indice == 5:
            conteudo.content = views.tela_calendario(page, banco, lambda: mostrar(5))
        elif indice == 6:
            conteudo.content = views.tela_pomodoro(page, banco, lambda: mostrar(6))
        else:
            conteudo.content = views.tela_ia(page, banco, lambda: mostrar(7))
        page.update()

    page.navigation_bar = ft.NavigationBar(
        destinations=[
            ft.NavigationBarDestination(icon=icone, label=rotulo)
            for icone, rotulo in ABAS
        ],
        on_change=lambda e: mostrar(e.control.selected_index),
    )
    page.add(conteudo)
    mostrar(0)

    # Verificador de lembretes: enquanto o app está aberto, avisa tarefas
    # e compromissos cujo horário chegou (uma vez só, marcado no SQLite).
    import threading
    import time

    def verificar_lembretes():
        while True:
            try:
                if banco.notificacoes_ativas():
                    for lembrete in banco.lembretes_vencidos():
                        views.notificar(page, lembrete["titulo"])
                        banco.marcar_notificado(
                            lembrete["tipo"], lembrete["id"]
                        )
                    page.update()
            except Exception:
                pass
            time.sleep(30)

    threading.Thread(target=verificar_lembretes, daemon=True).start()


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
