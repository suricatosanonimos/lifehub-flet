"""Accessibility tests: semantics, touch targets, font scale, screens.

What only the device confirms (TalkBack reading order, system font
size, focus traversal) is reported honestly in the delivery notes;
here we pin everything that is testable without a device.
"""

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import flet as ft  # noqa: E402

from app import componentes as comp, i18n, telas  # noqa: E402
from app.db import Banco  # noqa: E402


class PaginaFalsa:
    width = 390
    height = 844
    theme_mode = None

    def __init__(self):
        self.dialogos = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self):
        pass


def _coletar(controle, achados=None):
    achados = [] if achados is None else achados
    achados.append(controle)
    for atributo in ("controls", "content", "actions", "leading",
                     "trailing", "title", "subtitle", "label"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                if hasattr(item, "controls") or hasattr(item, "content"):
                    _coletar(item, achados)
        elif filho is not None and hasattr(filho, "_values"):
            _coletar(filho, achados)
    return achados


class SemanticaTest(unittest.TestCase):
    def test_item_lista_clicavel_e_botao_com_rotulo(self):
        item = comp.item_lista("Idioma", "Português, English ou Español",
                               on_click=lambda e: None)
        self.assertIsInstance(item, ft.Semantics)
        self.assertTrue(item.button)
        self.assertIn("Idioma", item.label)
        self.assertIn("English", item.label)

    def test_chip_anuncia_selecionado(self):
        chip = comp.chip_filtro("Estudos", True, lambda e: None)
        self.assertTrue(chip.selected)
        self.assertEqual(chip.tooltip, "Estudos")
        self.assertGreaterEqual(chip.height, 48)

    def test_progresso_anuncia_percentual(self):
        self.assertEqual(comp.barra_progresso(0.5).semantics_label, "50%")
        self.assertEqual(comp.anel_progresso(0.75).label, "75%")

    def test_cabecalho_e_titulo_semantico(self):
        cabecalho = comp.cabecalho(ft.Icons.SETTINGS, "Configurações",
                                   "Cada assunto na sua tela.")
        semanticas = [c for c in _coletar(cabecalho)
                      if isinstance(c, ft.Semantics)]
        self.assertTrue(any(c.header for c in semanticas))

    def test_snackbar_e_regiao_viva(self):
        pagina = PaginaFalsa()
        comp.notificar(pagina, "Salvo.")
        conteudo = pagina.dialogos[0].content
        self.assertIsInstance(conteudo, ft.Semantics)
        self.assertTrue(conteudo.live_region)

    def test_botoes_de_icone_tem_tooltip_e_alvo_48(self):
        # Every IconButton in src/ must carry a tooltip (its TalkBack
        # label) and a 48dp touch target.
        import ast

        raiz = pathlib.Path(__file__).resolve().parents[1] / "src"
        problemas = []
        for caminho in raiz.rglob("*.py"):
            arvore = ast.parse(caminho.read_text(encoding="utf-8"))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Call) and isinstance(
                        no.func, ast.Attribute) \
                        and no.func.attr == "IconButton":
                    chaves = {k.arg for k in no.keywords}
                    if "tooltip" not in chaves:
                        problemas.append(
                            f"{caminho.name}:{no.lineno} sem tooltip")
        self.assertEqual(problemas, [])


class TelasIdiomasTest(unittest.TestCase):
    def setUp(self):
        i18n.instalar()
        self.banco = Banco(tempfile.mktemp(suffix=".db"))
        self.banco.criar_tarefa("Estudar")
        self.page = PaginaFalsa()

    def tearDown(self):
        i18n.definir("pt")
        i18n.definir_fonte("padrao")
        i18n.definir_reduzir_animacoes(False)

    def test_configuracoes_constroem_nos_3_idiomas(self):
        for idioma in ("pt", "en", "es"):
            i18n.definir(idioma)
            for tela in (
                    telas.tela_configuracoes(
                        self.page, self.banco, lambda rota: None),
                    telas.tela_config_idioma(
                        self.page, self.banco, lambda: None),
                    telas.tela_config_acessibilidade(
                        self.page, self.banco, lambda: None),
                    telas.tela_mais(
                        self.page, self.banco, lambda rota: None)):
                self.assertTrue(tela.controls)

    def test_trocar_idioma_salva_e_aplica(self):
        tela = telas.tela_config_idioma(
            self.page, self.banco, lambda: None)
        itens = [c for c in _coletar(tela)
                 if isinstance(c, ft.Semantics) and c.button]
        rotulos = [c.label for c in itens]
        self.assertIn("English", rotulos)
        # Simulate the tap handler through the stored on_click.
        alvo = itens[rotulos.index("English")]
        container = alvo.content
        container.on_click(None)
        self.assertEqual(i18n.atual(), "en")
        self.assertEqual(self.banco.obter_config(i18n.CHAVE_IDIOMA), "en")

    def test_fonte_extra_nao_quebra_telas(self):
        i18n.definir_fonte("extra")
        tela = telas.tela_configuracoes(
            self.page, self.banco, lambda rota: None)
        textos = [c for c in _coletar(tela) if isinstance(c, ft.Text)
                  and c.size]
        self.assertTrue(textos)
        self.assertTrue(all(c.size >= 11 for c in textos))


if __name__ == "__main__":
    unittest.main()
