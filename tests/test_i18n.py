"""Interface language tests: coverage, display hook, dates/numbers.

Every pt-BR interface string extracted from src/ must have an English
and a Spanish entry in app/traducoes.py (identity allowed for code,
formats and proper nouns). User data must never be translated.
"""

import ast
import pathlib
import re
import sys
import unittest
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import flet as ft  # noqa: E402

from app import i18n, traducoes, util  # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parents[1]


def _strings_interface():
    strings = {}
    for caminho in sorted((RAIZ / "src").rglob("*.py")):
        if caminho.name == "traducoes.py":
            continue
        arvore = ast.parse(caminho.read_text(encoding="utf-8"))
        docstrings = set()
        for no in ast.walk(arvore):
            if isinstance(no, (ast.Module, ast.FunctionDef,
                               ast.AsyncFunctionDef, ast.ClassDef)):
                if no.body and isinstance(no.body[0], ast.Expr) \
                        and isinstance(no.body[0].value, ast.Constant):
                    docstrings.add(id(no.body[0].value))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Constant) \
                    and isinstance(no.value, str) \
                    and id(no) not in docstrings and no.value.strip():
                strings.setdefault(no.value, []).append(caminho.name)
    def eh_interface(s):
        t = s.strip()
        if re.fullmatch(r"#[0-9A-Fa-f]{3,8}", t):
            return False
        if re.fullmatch(r"[a-z0-9_./:\- %]+", t) and " " not in t:
            return False
        if t.startswith(("http", "SELECT", "INSERT", "UPDATE",
                         "DELETE", "CREATE", "PRAGMA", "ALTER")):
            return False
        return bool(re.search(r"[A-Za-zÀ-ÿ]{2,}", t))
    return {s for s in strings if eh_interface(s)}


class CoberturaTraducaoTest(unittest.TestCase):
    def test_toda_string_da_interface_tem_en_e_es(self):
        faltando = []
        for texto in sorted(_strings_interface()):
            for idioma in ("en", "es"):
                if texto not in traducoes.TRADUCOES[idioma]:
                    faltando.append(f"{idioma}: {texto!r}")
        self.assertEqual(faltando, [],
                         "strings sem tradução:\n" + "\n".join(faltando[:40]))

    def test_modelos_compostos_tem_en_e_es(self):
        modelos = set()
        for caminho in sorted((RAIZ / "src").rglob("*.py")):
            if caminho.name == "traducoes.py":
                continue
            arvore = ast.parse(caminho.read_text(encoding="utf-8"))
            for no in ast.walk(arvore):
                if isinstance(no, ast.JoinedStr):
                    modelo = "".join(
                        str(v.value) if isinstance(v, ast.Constant)
                        else "{}" for v in no.values)
                    if "{}" in modelo and re.search(
                            r"[A-Za-zÀ-ÿ]{2,}", modelo):
                        modelos.add(modelo)
        for idioma in ("en", "es"):
            cobertos = {m for m, _ in traducoes.MODELOS[idioma]}
            self.assertEqual(sorted(modelos - cobertos), [],
                             f"modelos sem tradução ({idioma})")


class GanchoExibicaoTest(unittest.TestCase):
    def setUp(self):
        i18n.instalar()

    def tearDown(self):
        i18n.definir("pt")
        i18n.definir_fonte("padrao")
        i18n.definir_reduzir_animacoes(False)

    def test_texto_e_rotulos_traduzem(self):
        i18n.definir("en")
        self.assertEqual(ft.Text("Configurações").value, "Settings")
        self.assertEqual(ft.Switch(label="Mostrar clima no Hoje").label,
                         "Show weather on Today")
        i18n.definir("es")
        self.assertEqual(ft.Text("Configurações").value, "Configuración")
        i18n.definir("pt")
        self.assertEqual(ft.Text("Configurações").value, "Configurações")

    def test_frase_composta_traduz_inteira(self):
        i18n.definir("en")
        texto = ft.Text("Backup importado: 3 registro(s) (mesclado).")
        self.assertTrue(texto.value.startswith("Backup imported: 3"))

    def test_dado_do_usuario_nao_traduz(self):
        i18n.definir("en")
        campo = ft.TextField(label="Seu nome (para a saudação)",
                             value="Configurações")
        self.assertEqual(campo.value, "Configurações")  # typed data
        self.assertNotEqual(campo.label, "Seu nome (para a saudação)")

    def test_fonte_grande_escala_texto_sem_compounding(self):
        i18n.definir_fonte("extra")
        texto = ft.Text("Hoje", size=20)
        self.assertAlmostEqual(texto.size, 26.0)
        texto.size = texto.size  # reassign scaled value: no compounding
        self.assertAlmostEqual(texto.size, 26.0)

    def test_reduzir_animacoes_remove_transicoes(self):
        i18n.definir_reduzir_animacoes(True)
        caixa = ft.Container(animate_opacity=300)
        self.assertIsNone(caixa.animate_opacity)


class DatasNumerosTest(unittest.TestCase):
    def tearDown(self):
        i18n.definir("pt")

    def test_data_por_idioma(self):
        dia = date(2026, 12, 22)
        i18n.definir("pt")
        self.assertEqual(util.formatar_data(dia, com_ano=True),
                         "22/12/2026")
        i18n.definir("en")
        self.assertEqual(util.formatar_data(dia, com_ano=True),
                         "12/22/2026")
        self.assertIn("December", util.formatar_data(dia, longo=True))
        i18n.definir("es")
        self.assertEqual(util.formatar_data(dia, com_ano=True),
                         "22/12/2026")
        self.assertIn("diciembre", util.formatar_data(dia, longo=True))

    def test_numero_e_moeda_por_idioma(self):
        i18n.definir("pt")
        self.assertEqual(util.formatar_numero(1234.5), "1.234,5")
        self.assertEqual(util.formatar_moeda_centavos(123456),
                         "R$ 1.234,56")
        i18n.definir("en")
        self.assertEqual(util.formatar_numero(1234.5), "1,234.5")
        self.assertEqual(util.formatar_moeda_centavos(123456),
                         "R$ 1,234.56")


if __name__ == "__main__":
    unittest.main()
