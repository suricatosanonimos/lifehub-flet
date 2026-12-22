"""LifeHub em Flet (Python) — página inicial.

Estrutura mínima para começar: só a tela inicial, sem funcionalidades ainda.
Rode com: python main.py  (abre no navegador, porta 8550)
"""

import flet as ft


def cartao(icone, titulo, subtitulo):
    return ft.Card(
        content=ft.Container(
            padding=16,
            content=ft.Row(
                controls=[
                    ft.Icon(icone, size=32),
                    ft.Column(
                        controls=[
                            ft.Text(titulo, size=16, weight=ft.FontWeight.BOLD),
                            ft.Text(subtitulo, size=13),
                        ],
                        spacing=2,
                    ),
                ],
                spacing=12,
            ),
        )
    )


def main(page: ft.Page):
    page.title = "LifeHub"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 20

    page.navigation_bar = ft.NavigationBar(
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.HOME, label="Início"),
            ft.NavigationBarDestination(
                icon=ft.Icons.CALENDAR_MONTH, label="Agenda"
            ),
            ft.NavigationBarDestination(icon=ft.Icons.CHECK_CIRCLE, label="Tarefas"),
            ft.NavigationBarDestination(icon=ft.Icons.SETTINGS, label="Configurações"),
        ]
    )

    page.add(
        ft.Text("Olá! 👋", size=28, weight=ft.FontWeight.BOLD),
        ft.Text("Bem-vindo ao seu LifeHub em Python (Flet).", size=15),
        ft.Container(height=8),
        cartao(ft.Icons.CALENDAR_MONTH, "Agenda", "Seus compromissos do dia"),
        cartao(ft.Icons.CHECK_CIRCLE, "Tarefas", "O que precisa ser feito"),
        cartao(ft.Icons.NOTIFICATIONS, "Lembretes", "Nada importante esquecido"),
        cartao(ft.Icons.SETTINGS, "Configurações", "Ajustes do aplicativo"),
    )


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
