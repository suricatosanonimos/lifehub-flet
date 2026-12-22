"""Atalho para rodar o Meu Dia a partir da raiz do projeto.

O código do app fica em src/ (estrutura que o `flet build` espera).
Rodar:  python main.py   (abre no navegador, porta 8550)
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from main import main  # noqa: E402,F401  (src/main.py)
import flet as ft  # noqa: E402

if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
