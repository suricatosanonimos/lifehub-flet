"""Testes do layout vertical/horizontal (celular e tablet)."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from app import layout  # noqa: E402


class TestLayout(unittest.TestCase):
    def test_orientacoes_livres(self):
        self.assertEqual(
            set(layout.ORIENTACOES_LIVRES),
            {
                "portrait_up",
                "portrait_down",
                "landscape_left",
                "landscape_right",
            },
        )

    def test_sem_trava_de_retrato_no_pyproject(self):
        pyproject = (
            pathlib.Path(__file__).resolve().parent.parent / "pyproject.toml"
        ).read_text(encoding="utf-8")
        self.assertNotIn("portrait", pyproject.lower())
        self.assertNotIn("orientation", pyproject.lower())

    def test_celular_em_pe_barra_inferior(self):
        self.assertFalse(layout.usar_rail(400, 800))
        self.assertIsNone(layout.largura_conteudo(400, 800))
        self.assertEqual(layout.colunas_grade(400), 1)

    def test_tablet_em_pe(self):
        # MatePad SE em pé: ~800dp de largura.
        self.assertFalse(layout.usar_rail(800, 1280))
        self.assertEqual(layout.largura_conteudo(800, 1280), 768)
        self.assertEqual(layout.colunas_grade(800), 2)

    def test_tablet_deitado_rail_e_conteudo_largo(self):
        # MatePad SE deitado: ~1280dp de largura.
        self.assertTrue(layout.horizontal(1280, 800))
        self.assertTrue(layout.usar_rail(1280, 800))
        self.assertEqual(layout.largura_conteudo(1280, 800), 1100)
        self.assertEqual(layout.colunas_grade(1280), 2)

    def test_celular_deitado_rail(self):
        self.assertTrue(layout.usar_rail(800, 360))


if __name__ == "__main__":
    unittest.main()
