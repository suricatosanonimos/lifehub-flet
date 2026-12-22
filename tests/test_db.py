"""LifeHub SQLite database tests (no UI)."""

import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app.db import Banco  # noqa: E402


class TestBanco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))

    def tearDown(self):
        self.banco.conexao.close()
        self.tmp.cleanup()

    def test_tarefas_e_pomodoro(self):
        self.banco.criar_tarefa("Estudar matemática")
        tarefa = self.banco.listar_tarefas()[0]
        self.assertEqual(self.banco.tarefas_pendentes(), 1)
        self.banco.registrar_foco(tarefa["id"], 1500)
        tarefa = self.banco.listar_tarefas()[0]
        self.assertEqual(tarefa["tempo_focado_segundos"], 1500)
        self.banco.alternar_tarefa(tarefa["id"], True)
        self.assertEqual(self.banco.tarefas_pendentes(), 0)
        self.banco.excluir_tarefa(tarefa["id"])
        self.assertEqual(self.banco.listar_tarefas(), [])

    def test_notas(self):
        nota_id = self.banco.criar_nota("Ideia", "conteúdo")
        self.banco.atualizar_nota(nota_id, "Ideia 2", "novo")
        nota = self.banco.listar_notas()[0]
        self.assertEqual(nota["titulo"], "Ideia 2")
        self.banco.excluir_nota(nota_id)
        self.assertEqual(self.banco.listar_notas(), [])

    def test_flashcards(self):
        self.banco.criar_flashcard("2+2?", "4")
        cartao = self.banco.listar_flashcards()[0]
        self.banco.registrar_resposta(cartao["id"], True)
        self.banco.registrar_resposta(cartao["id"], False)
        cartao = self.banco.listar_flashcards()[0]
        self.assertEqual((cartao["acertos"], cartao["erros"]), (1, 1))
        self.banco.excluir_flashcard(cartao["id"])
        self.assertEqual(self.banco.listar_flashcards(), [])

    def test_tema(self):
        # Default: follow the system.
        self.assertEqual(self.banco.obter_tema(), "sistema")
        # Save and read back (holds when reopening the app).
        self.assertEqual(self.banco.salvar_tema("escuro"), "escuro")
        self.assertEqual(self.banco.obter_tema(), "escuro")
        self.banco.salvar_tema("claro")
        self.assertEqual(self.banco.obter_tema(), "claro")
        # Invalid value falls back to the default, without breaking.
        self.assertEqual(self.banco.salvar_tema("roxo"), "sistema")
        self.assertEqual(self.banco.obter_tema(), "sistema")

    def test_notificacoes_e_lembretes(self):
        from app.notificacoes import parse_lembrete

        agora = datetime(2026, 12, 22, 15, 0)
        self.assertEqual(
            parse_lembrete("22/12 14:30", agora), "2026-12-22T14:30"
        )
        self.assertEqual(parse_lembrete("14:30", agora), "2026-12-22T14:30")
        self.assertEqual(parse_lembrete("", agora), "")
        with self.assertRaises(ValueError):
            parse_lembrete("amanhã cedo", agora)

        # On by default; turning off persists.
        self.assertTrue(self.banco.notificacoes_ativas())
        self.banco.salvar_notificacoes_ativas(False)
        self.assertFalse(self.banco.notificacoes_ativas())
        self.banco.salvar_notificacoes_ativas(True)

        # Overdue task + overdue appointment show up once only.
        self.banco.criar_tarefa("Estudar", "2026-12-22T14:30")
        self.banco.criar_tarefa("Futuro", "2026-12-23T09:00")
        self.banco.criar_evento("Prova", date(2026, 12, 22), "08:00")
        vencidos = self.banco.lembretes_vencidos(agora)
        self.assertEqual(
            sorted(v["tipo"] for v in vencidos), ["evento", "tarefa"]
        )
        for vencido in vencidos:
            self.banco.marcar_notificado(vencido["tipo"], vencido["id"])
        self.assertEqual(self.banco.lembretes_vencidos(agora), [])

    def test_objetivos(self):
        self.banco.criar_objetivo("Ler 10 páginas", "curto")
        self.banco.criar_objetivo("Passar no ENEM", "medio")
        self.banco.criar_objetivo("Comprar uma casa", "longo")
        self.banco.criar_objetivo("Prazo estranho", "ontem")  # becomes short
        self.assertEqual(len(self.banco.listar_objetivos()), 4)
        self.assertEqual(len(self.banco.listar_objetivos("curto")), 2)
        objetivo = self.banco.listar_objetivos("medio")[0]
        self.banco.alternar_objetivo(objetivo["id"], True)
        self.assertTrue(self.banco.listar_objetivos("medio")[0]["concluido"])
        self.banco.excluir_objetivo(objetivo["id"])
        self.assertEqual(self.banco.listar_objetivos("medio"), [])

    def test_eventos(self):
        hoje = date.today()
        self.banco.criar_evento("Prova", hoje + timedelta(days=1), "08:00")
        self.assertEqual(len(self.banco.proximos_eventos()), 1)
        self.assertEqual(
            len(self.banco.listar_eventos_do_dia(hoje + timedelta(days=1))), 1
        )
        evento = self.banco.proximos_eventos()[0]
        self.banco.excluir_evento(evento["id"])
        self.assertEqual(self.banco.proximos_eventos(), [])


if __name__ == "__main__":
    unittest.main()
