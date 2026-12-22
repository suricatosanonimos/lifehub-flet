"""Provedores de IA: chave por provedor, migração da config antiga,
limpeza/aviso de formato, modelo aposentado, tela de configurações
com "Testar conexão" e script de diagnóstico sem expor a chave."""

import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import backup, ia, telas  # noqa: E402
from app.db import Banco  # noqa: E402

CHAVE_GEMINI = "AIzaChaveDeTesteComTamanhoSuficiente123"
CHAVE_GPT = "sk-chave-de-teste-com-tamanho-suficiente"
CHAVE_GROQ = "gsk_chave_de_teste_com_tamanho_suficiente"
CHAVE_GROK = "xai-chave-de-teste-com-tamanho-suficiente"


class PaginaFalsa:
    width = 390
    height = 844
    theme_mode = None

    def __init__(self):
        self.services = []
        self.dialogos = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self, *controles):
        pass


def arvore(controle):
    yield controle
    for atributo in ("controls", "content", "actions", "items"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                if not isinstance(item, (str, int, float)):
                    yield from arvore(item)
        elif filho is not None and atributo == "content" and \
                not isinstance(filho, (str, int, float)):
            yield from arvore(filho)


def achar_botao(tela, texto):
    for controle in arvore(tela):
        if isinstance(controle, ft.FilledButton) and \
                getattr(controle, "content", None) == texto:
            return controle
    return None


def textos(tela):
    return [c.value for c in arvore(tela)
            if isinstance(c, ft.Text) and c.value]


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.page = PaginaFalsa()

    def tearDown(self):
        self.banco.conexao.close()
        self.tmp.cleanup()


class TestLimparEFormato(unittest.TestCase):
    def test_limpar_chave(self):
        self.assertEqual(ia.limpar_chave(f"  {CHAVE_GEMINI} \n"),
                         CHAVE_GEMINI)
        self.assertEqual(
            ia.limpar_chave(f'"{CHAVE_GEMINI[:15]}\n'
                            f'{CHAVE_GEMINI[15:]}"'),
            CHAVE_GEMINI)
        self.assertEqual(ia.limpar_chave(f"Bearer {CHAVE_GPT}"),
                         CHAVE_GPT)
        self.assertEqual(ia.limpar_chave(""), "")
        self.assertEqual(ia.limpar_chave(None), "")

    def test_detectar_dono_pelo_prefixo(self):
        self.assertEqual(ia.detectar_provedor_pela_chave(CHAVE_GEMINI),
                         "gemini")
        self.assertEqual(
            ia.detectar_provedor_pela_chave("AQ.AbCdEfGhIjKlMnOp"),
            "gemini")
        self.assertEqual(ia.detectar_provedor_pela_chave(CHAVE_GPT),
                         "gpt")
        self.assertEqual(ia.detectar_provedor_pela_chave(CHAVE_GROQ),
                         "groq")
        self.assertEqual(ia.detectar_provedor_pela_chave(CHAVE_GROK),
                         "grok")
        self.assertIsNone(
            ia.detectar_provedor_pela_chave("formato-novo-123456"))

    def test_aviso_formato(self):
        # Formatos atuais, incluindo o novo AQ. do AI Studio: sem aviso.
        self.assertIsNone(ia.aviso_formato_chave("gemini", CHAVE_GEMINI))
        self.assertIsNone(ia.aviso_formato_chave(
            "gemini", "AQ.AbCdEfGhIjKlMnOpQrStUvWxYz012345"))
        self.assertIsNone(ia.aviso_formato_chave("groq", CHAVE_GROQ))
        # Chave de outro provedor: aviso nomeia os dois.
        aviso = ia.aviso_formato_chave("gemini", CHAVE_GROQ)
        self.assertIn("parece ser do Groq", aviso)
        self.assertIn("Gemini", aviso)
        # Formato desconhecido: avisa, mas não bloqueia (pode ser novo).
        aviso = ia.aviso_formato_chave(
            "gemini", "formato-novo-com-tamanho-suficiente")
        self.assertIn("Testar conexão", aviso)
        # Vazia e com acento também avisam.
        self.assertIn("Cole a chave",
                      ia.aviso_formato_chave("grok", ""))
        self.assertIn("estranhos",
                      ia.aviso_formato_chave("gpt", "sk-chavé-acentuada"))


class TestModelo(unittest.TestCase):
    def test_padroes(self):
        self.assertEqual(ia.MODELOS, {
            "gemini": "gemini-3.8-flash",
            "gpt": "gpt-6-luna",
            "groq": "openai/gpt-oss-20b",
            "grok": "grok-4.3",
        })

    def test_aposentado_vira_padrao(self):
        for provedor, velho in (
                ("gemini", "gemini-2.0-flash"),
                ("gemini", "models/gemini-1.5-pro"),
                ("gpt", "gpt-4o-mini"),
                ("gpt", "gpt-3.5-turbo"),
                ("groq", "llama3-8b-8192"),
                ("grok", "grok-2-latest")):
            with self.subTest(provedor=provedor, modelo=velho):
                self.assertTrue(ia.modelo_aposentado(provedor, velho))
                self.assertEqual(
                    ia.normalizar_modelo(provedor, velho),
                    ia.modelo_padrao(provedor))

    def test_modelo_com_barra_e_editavel(self):
        self.assertEqual(
            ia.normalizar_modelo("groq", "openai/gpt-oss-120b"),
            "openai/gpt-oss-120b")
        self.assertEqual(ia.normalizar_modelo("grok", "grok-4.7"),
                         "grok-4.7")
        with self.assertRaises(ia.ErroIA):
            ia.normalizar_modelo("groq", "modelo com espaço")


class TestConfigPorProvedor(BaseBanco):
    def test_chave_legada_vai_para_o_dono_pelo_formato(self):
        # O bug original: provedor salvo era GPT, a chave colada era
        # do Gemini — ela não pode ir para a OpenAI.
        self.banco.salvar_config("ia_provedor", "gpt")
        self.banco.salvar_config("ia_chave", CHAVE_GEMINI)
        self.assertEqual(ia.chave_configurada(self.banco, "gpt"), "")
        self.assertEqual(
            ia.chave_configurada(self.banco, "gemini"), CHAVE_GEMINI)
        # Migrou de gaveta e a antiga foi limpa.
        self.assertEqual(
            self.banco.obter_config("ia_chave_gemini"), CHAVE_GEMINI)
        self.assertEqual(self.banco.obter_config("ia_chave"), "")

    def test_chave_legada_formato_novo_fica_com_o_ativo(self):
        self.banco.salvar_config("ia_provedor", "groq")
        self.banco.salvar_config("ia_chave", "formato-novo-123456789")
        self.assertEqual(ia.chave_configurada(self.banco, "gemini"), "")
        self.assertEqual(ia.chave_configurada(self.banco, "groq"),
                         "formato-novo-123456789")

    def test_cada_provedor_com_a_sua_chave(self):
        for provedor, chave in (("gemini", CHAVE_GEMINI),
                                ("gpt", CHAVE_GPT),
                                ("groq", CHAVE_GROQ),
                                ("grok", CHAVE_GROK)):
            ia.salvar_chave(self.banco, provedor, f" {chave}\n")
        for provedor, chave in (("gemini", CHAVE_GEMINI),
                                ("gpt", CHAVE_GPT),
                                ("groq", CHAVE_GROQ),
                                ("grok", CHAVE_GROK)):
            self.assertEqual(
                ia.chave_configurada(self.banco, provedor), chave)

    def test_configuracao_migra_modelo_aposentado(self):
        self.banco.salvar_config("ia_provedor", "gemini")
        ia.salvar_chave(self.banco, "gemini", CHAVE_GEMINI)
        self.banco.salvar_config("ia_modelo_gemini", "gemini-2.0-flash")
        provedor, chave, modelo = ia.configuracao(self.banco)
        self.assertEqual((provedor, chave, modelo),
                         ("gemini", CHAVE_GEMINI, "gemini-3.8-flash"))
        self.assertEqual(self.banco.obter_config("ia_modelo_gemini"),
                         "")

    def test_provedor_salvo_desconhecido_nao_manda_chave_errada(self):
        self.banco.salvar_config("ia_provedor", "provedor-que-nao-existe")
        ia.salvar_chave(self.banco, "gemini", CHAVE_GEMINI)
        provedor, chave, _ = ia.configuracao(self.banco)
        self.assertEqual((provedor, chave), ("gemini", CHAVE_GEMINI))
        with self.assertRaises(ia.ErroIA):
            ia.perguntar("provedor-que-nao-existe", CHAVE_GEMINI, "oi")

    def test_migrar_configuracao_avisa(self):
        self.banco.salvar_config("ia_provedor", "gpt")
        self.banco.salvar_config("ia_chave", CHAVE_GROQ)
        self.banco.salvar_config("ia_modelo_gemini", "gemini-2.0-flash")
        avisos = ia.migrar_configuracao(self.banco)
        self.assertEqual(
            self.banco.obter_config("ia_chave_groq"), CHAVE_GROQ)
        self.assertEqual(self.banco.obter_config("ia_chave"), "")
        self.assertTrue(any("Groq" in aviso for aviso in avisos))
        self.assertTrue(any("aposentado" in aviso for aviso in avisos))

    def test_backup_nunca_leva_chave_mas_leva_modelo(self):
        ia.salvar_chave(self.banco, "gemini", CHAVE_GEMINI)
        ia.salvar_chave(self.banco, "groq", CHAVE_GROQ)
        self.banco.salvar_config("ia_chave", CHAVE_GPT)
        self.banco.salvar_config("ia_modelo_groq",
                                 "openai/gpt-oss-120b")
        pacote = backup.exportar(self.banco)
        chaves = [linha["chave"]
                  for linha in pacote["dados"]["config"]]
        self.assertNotIn("ia_chave", chaves)
        self.assertNotIn("ia_chave_gemini", chaves)
        self.assertNotIn("ia_chave_groq", chaves)
        self.assertIn("ia_modelo_groq", chaves)
        self.assertNotIn(CHAVE_GEMINI, str(pacote))
        self.assertNotIn(CHAVE_GROQ, str(pacote))


class TestTelaConfigIA(BaseBanco):
    def _campos(self, tela):
        campos = [c for c in arvore(tela)
                  if isinstance(c, ft.TextField)]
        chave = next(c for c in campos if "Chave do" in (c.label or ""))
        modelo = next(c for c in campos
                      if (c.label or "").startswith("Modelo"))
        provedor = next(c for c in arvore(tela)
                        if isinstance(c, ft.Dropdown))
        return provedor, chave, modelo

    def test_quatro_provedores_e_troca_troca_chave_e_modelo(self):
        ia.salvar_chave(self.banco, "gemini", CHAVE_GEMINI)
        ia.salvar_chave(self.banco, "groq", CHAVE_GROQ)
        self.banco.salvar_config("ia_modelo_groq",
                                 "openai/gpt-oss-120b")
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        provedor, chave, modelo = self._campos(tela)
        self.assertEqual([o.key for o in provedor.options],
                         ["gemini", "gpt", "groq", "grok"])
        self.assertEqual(chave.value, CHAVE_GEMINI)
        # Digita sem salvar, troca e volta: rascunho preservado e a
        # chave do Groq não aparece no campo do Gemini (nem o contrário).
        chave.value = "rascunho-nao-salvo"
        provedor.value = "groq"
        provedor.on_select(None)
        self.assertEqual(chave.value, CHAVE_GROQ)
        self.assertEqual(modelo.value, "openai/gpt-oss-120b")
        self.assertIn("Groq", chave.label)
        provedor.value = "gemini"
        provedor.on_select(None)
        self.assertEqual(chave.value, "rascunho-nao-salvo")

    def test_salvar_limpa_chave_e_grava_na_gaveta_certa(self):
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        provedor, chave, modelo = self._campos(tela)
        provedor.value = "groq"
        provedor.on_select(None)
        chave.value = f'  "{CHAVE_GROQ[:12]}\n{CHAVE_GROQ[12:]}" '
        modelo.value = ""
        achar_botao(tela, "Salvar configuração").on_click(None)
        self.assertEqual(self.banco.obter_config("ia_provedor"), "groq")
        self.assertEqual(self.banco.obter_config("ia_chave_groq"),
                         CHAVE_GROQ)
        self.assertEqual(self.banco.obter_config("ia_chave"), "")
        self.assertEqual(chave.value, CHAVE_GROQ)

    def test_aviso_de_formato_nao_bloqueia_salvar(self):
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        _, chave, _ = self._campos(tela)
        chave.value = CHAVE_GROQ  # chave do Groq no provedor Gemini
        achar_botao(tela, "Salvar configuração").on_click(None)
        self.assertEqual(self.banco.obter_config("ia_chave_gemini"),
                         CHAVE_GROQ)
        self.assertTrue(any("parece ser do Groq" in texto
                            for texto in textos(tela)))

    def test_testar_conexao_sucesso_salva_e_mostra(self):
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        _, chave, _ = self._campos(tela)
        chave.value = f" {CHAVE_GEMINI} "
        with patch.object(
                ia, "testar_conexao",
                return_value="Conexão funcionando: o Gemini "
                             "respondeu.") as testar:
            achar_botao(tela, "Testar conexão").on_click(None)
            prazo = time.time() + 3
            while time.time() < prazo and not any(
                    "✅" in texto for texto in textos(tela)):
                time.sleep(0.01)
        testar.assert_called_once_with(
            "gemini", CHAVE_GEMINI, "gemini-3.8-flash")
        self.assertTrue(any("✅" in texto and "funcionando" in texto
                            for texto in textos(tela)))
        # Testar também salvou: o assistente já usa esta chave.
        self.assertEqual(self.banco.obter_config("ia_chave_gemini"),
                         CHAVE_GEMINI)

    def test_testar_conexao_falha_mostra_motivo_claro(self):
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        _, chave, _ = self._campos(tela)
        chave.value = CHAVE_GEMINI
        with patch.object(
                ia, "testar_conexao",
                side_effect=ia.ErroIA(
                    "O Gemini (Google) recusou a chave: ela parece "
                    "inválida.")):
            achar_botao(tela, "Testar conexão").on_click(None)
            prazo = time.time() + 3
            while time.time() < prazo and not any(
                    "❌" in texto for texto in textos(tela)):
                time.sleep(0.01)
        self.assertTrue(any("❌" in texto and "recusou a chave" in texto
                            for texto in textos(tela)))

    def test_testar_sem_chave_nao_chama_rede(self):
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        with patch.object(ia, "testar_conexao") as testar:
            achar_botao(tela, "Testar conexão").on_click(None)
        testar.assert_not_called()
        self.assertTrue(any("Cole a chave" in texto
                            for texto in textos(tela)))


class TestScriptDiagnostico(unittest.TestCase):
    def _carregar(self):
        caminho = os.path.join(os.path.dirname(__file__), "..",
                               "scripts", "diagnosticar_ia.py")
        spec = importlib.util.spec_from_file_location(
            "diagnosticar_ia", caminho)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo

    def test_diagnostico_sucesso_sem_expor_chave(self):
        modulo = self._carregar()
        saida = io.StringIO()
        with patch.object(ia, "listar_modelos",
                          return_value=["gemini-3.8-flash",
                                        "gemini-3.8-pro"]), \
                patch.object(ia, "testar_conexao",
                             return_value="Conexão funcionando."), \
                contextlib.redirect_stdout(saida):
            codigo = modulo.diagnosticar(
                "gemini", f" {CHAVE_GEMINI}\n", "teste", None,
                listar=True, limite_lista=40)
        self.assertEqual(codigo, 0)
        texto = saida.getvalue()
        self.assertIn("✅", texto)
        self.assertIn("gemini-3.8-flash", texto)
        self.assertNotIn(CHAVE_GEMINI, texto)

    def test_diagnostico_falha_e_modelo_fora_da_lista(self):
        modulo = self._carregar()
        saida = io.StringIO()
        with patch.object(ia, "listar_modelos",
                          return_value=["outro-modelo"]), \
                patch.object(ia, "testar_conexao",
                             side_effect=ia.ErroIA(
                                 "O modelo não foi encontrado.")), \
                contextlib.redirect_stdout(saida):
            codigo = modulo.diagnosticar(
                "groq", CHAVE_GROQ, "teste", None,
                listar=True, limite_lista=40)
        self.assertEqual(codigo, 2)
        texto = saida.getvalue()
        self.assertIn("NÃO está na lista", texto)
        self.assertIn("❌", texto)
        self.assertNotIn(CHAVE_GROQ, texto)


if __name__ == "__main__":
    unittest.main()
