"""Testes das ferramentas MCP e do chat de IA (sem chamar API real)."""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import ia  # noqa: E402
from app.db import Banco  # noqa: E402
from app.tools import registro  # noqa: E402


class TestFerramentas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.ferramentas = registro(self.banco)

    def tearDown(self):
        self.banco.conexao.close()
        self.tmp.cleanup()

    def test_catalogo_completo(self):
        self.assertEqual(
            set(self.ferramentas),
            {
                "criar_tarefa", "listar_tarefas", "criar_nota",
                "listar_notas", "criar_flashcard", "criar_baralho",
                "listar_baralhos", "criar_materia", "listar_materias",
                "criar_evento", "proximos_eventos", "criar_objetivo",
                "listar_objetivos", "registrar_habito", "resumo_semana",
            },
        )
        for info in self.ferramentas.values():
            self.assertTrue(info["descricao"])
            self.assertTrue(callable(info["executar"]))

    def test_ferramentas_executam_no_banco(self):
        self.ferramentas["criar_tarefa"]["executar"](titulo="Ler capítulo 3")
        self.ferramentas["criar_nota"]["executar"](titulo="Resumo", conteudo="x")
        self.ferramentas["criar_flashcard"]["executar"](
            pergunta="Capital do Brasil?", resposta="Brasília"
        )
        self.ferramentas["criar_evento"]["executar"](
            titulo="Prova", dia="2099-01-10", hora="08:00"
        )
        self.assertEqual(len(self.ferramentas["listar_tarefas"]["executar"]()), 1)
        self.assertEqual(len(self.banco.listar_notas()), 1)
        self.assertEqual(len(self.banco.listar_flashcards()), 1)
        self.assertEqual(len(self.ferramentas["proximos_eventos"]["executar"]()), 1)


class TestChatComFerramentas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))

    def tearDown(self):
        self.banco.conexao.close()
        self.tmp.cleanup()

    def test_chat_cria_tarefa_via_ferramenta(self):
        respostas = iter([
            '{"ferramenta": "criar_tarefa", '
            '"argumentos": {"titulo": "Revisar biologia"}}',
            "Pronto! Criei a tarefa. ✅",
        ])
        with patch.object(ia, "perguntar", lambda *a: next(respostas)):
            texto = ia.conversar_com_ferramentas(
                "gemini", "chave-fake", "cria tarefa", registro(self.banco)
            )
        self.assertIn("Pronto", texto)
        self.assertEqual(
            [t["titulo"] for t in self.banco.listar_tarefas()],
            ["Revisar biologia"],
        )

    def test_chat_sem_ferramenta_responde_direto(self):
        with patch.object(ia, "perguntar", lambda *a: "Olá! Como posso ajudar?"):
            texto = ia.conversar_com_ferramentas(
                "gpt", "chave-fake", "oi", registro(self.banco)
            )
        self.assertEqual(texto, "Olá! Como posso ajudar?")

    def test_gerar_flashcards_parseia_json(self):
        falso = '[{"pergunta": "2+2?", "resposta": "4"}]'
        with patch.object(ia, "perguntar", lambda *a: falso):
            cartoes = ia.gerar_flashcards("gemini", "chave-fake", "texto")
        self.assertEqual(cartoes, [("2+2?", "4")])

    def test_sem_chave_erro_claro(self):
        with self.assertRaises(ia.ErroIA):
            ia.perguntar("gemini", "", "oi")


class TestConfig(unittest.TestCase):
    def test_salvar_e_ler_config(self):
        with tempfile.TemporaryDirectory() as pasta:
            banco = Banco(os.path.join(pasta, "t.db"))
            banco.salvar_config("ia_provedor", "gpt")
            banco.salvar_config("ia_provedor", "gemini")  # sobrescreve
            self.assertEqual(banco.obter_config("ia_provedor"), "gemini")
            self.assertEqual(banco.obter_config("nada", "padrao"), "padrao")
            banco.conexao.close()


if __name__ == "__main__":
    unittest.main()
