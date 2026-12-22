"""Regressão de UX/API: diálogos usam show_dialog/pop_dialog (Flet 1.1.4).

page.open/page.close não existem nesta versão e quebravam o APK ao
criar nota/flashcard. Estes testes constroem todas as telas e exercitam
notificação e confirmação de exclusão com uma página falsa.
"""

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from app import tema, views  # noqa: E402
from app.db import Banco  # noqa: E402


class PaginaFalsa:
    width = 1280
    height = 800
    theme_mode = None

    def __init__(self):
        self.dialogos = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self):
        pass


class TestViews(unittest.TestCase):
    def setUp(self):
        self.banco = Banco(tempfile.mktemp(suffix=".db"))
        self.banco.criar_tarefa("Estudar")
        self.banco.criar_nota("Resumo", "conteúdo")
        self.banco.criar_flashcard("2+2?", "4")
        self.banco.criar_objetivo("Passar na prova", "curto")
        self.page = PaginaFalsa()

    def test_todas_as_telas_constroem(self):
        telas = [
            views.tela_inicio(self.page, self.banco, lambda i: None),
            views.tela_tarefas(self.page, self.banco, lambda: None),
            views.tela_objetivos(self.page, self.banco, lambda: None),
            views.tela_notas(self.page, self.banco, lambda: None),
            views.tela_flashcards(self.page, self.banco, lambda: None),
            views.tela_calendario(self.page, self.banco, lambda: None),
            views.tela_pomodoro(self.page, self.banco, lambda: None),
            views.tela_ia(self.page, self.banco, lambda: None),
        ]
        for tela in telas:
            self.assertTrue(tela.controls)

    def test_notificar_e_confirmar_usam_show_dialog(self):
        views.notificar(self.page, "oi")
        self.assertEqual(len(self.page.dialogos), 1)
        chamado = []
        views.confirmar_exclusao(self.page, "a tarefa",
                                 lambda: chamado.append(True))
        self.assertEqual(len(self.page.dialogos), 2)

    def test_sem_page_open_no_codigo(self):
        fonte = (pathlib.Path(__file__).resolve().parents[1]
                 / "src" / "app" / "views.py").read_text()
        codigo = "\n".join(
            linha for linha in fonte.splitlines()
            if not linha.strip().startswith(("#", '"""'))
        )
        self.assertNotIn("page.open(", codigo)
        self.assertNotIn("page.close(", codigo)

    def test_tema_claro_e_escuro(self):
        self.assertIsNotNone(tema.construir_tema(escuro=False))
        self.assertIsNotNone(tema.construir_tema(escuro=True))


if __name__ == "__main__":
    unittest.main()
