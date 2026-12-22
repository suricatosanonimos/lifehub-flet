"""Tests for the reviewer's data-layer findings.

Backup (empty/partial/types/merge 2x), recurrence with several
occurrences, notification that fails and retries, parse_valor
nan/inf, ICS with timezone, invalid date and goal that recalculates.
"""

import asyncio
import copy
import json
import math
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import backup, ics, util  # noqa: E402
from app.db import Banco, OCORRENCIAS_LEMBRETE  # noqa: E402
from app.notificacoes import ServicoNotificacoes, id_notificacao  # noqa: E402


class BancoTemporario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.hoje = date.today()

    def tearDown(self):
        self.banco.fechar()
        self.tmp.cleanup()

    def outro_banco(self, nome="outro.db"):
        outro = Banco(os.path.join(self.tmp.name, nome))
        self.addCleanup(outro.fechar)
        return outro

    def popular(self, banco=None):
        banco = banco or self.banco
        mae = banco.criar_tarefa("Revisar")
        banco.criar_tarefa("Capítulo 1", pai_id=mae)
        materia = banco.criar_materia("Matemática")
        baralho = banco.criar_baralho("Fórmulas", materia_id=materia)
        banco.criar_flashcard("Área do círculo?", "πr²",
                              baralho_id=baralho)
        conta = banco.criar_conta("Carteira", saldo_inicial=10)
        banco.criar_transacao("receita", 5, conta_id=conta)
        banco.salvar_config("ia_chave", "NAO-PODE-SAIR")
        banco.salvar_config("tema", "escuro")
        banco.salvar_config("chave_desconhecida", "tambem-nao-sai")
        return mae


class TestBackupSeguro(BancoTemporario):
    def test_exportar_so_config_permitida(self):
        self.popular()
        texto = backup.exportar_json(self.banco)
        self.assertNotIn("NAO-PODE-SAIR", texto)
        self.assertNotIn("tambem-nao-sai", texto)
        pacote = json.loads(texto)
        chaves = [linha["chave"] for linha in pacote["dados"]["config"]]
        self.assertEqual(chaves, ["tema"])

    def test_substituir_vazio_ou_parcial_nao_apaga_nada(self):
        self.popular()
        pacote = backup.exportar(self.banco)
        for dados in ({}, {"tarefas": []},
                      {t: [] for t in list(pacote["dados"])[:-1]}):
            invalido = {**pacote, "dados": dados}
            with self.assertRaises(ValueError):
                backup.importar(self.banco, invalido, "substituir")
            with self.assertRaises(ValueError):
                backup.importar(self.banco, invalido, "mesclar")
        self.assertEqual(len(self.banco.listar_tarefas()), 2)

    def test_tipos_invalidos_recusados_sem_tocar_no_banco(self):
        self.popular()
        pacote = backup.exportar(self.banco)
        casos = []
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"][0]["titulo"] = 123  # text became a number
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"][0]["feita"] = "sim"  # int became text
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"][0]["feita"] = True  # bool is not int
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"][0]["id"] = "1"
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"].append(
            dict(caso["dados"]["tarefas"][0]))  # repeated id
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"][0]["coluna_inventada"] = 1
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["tarefas"][1]["pai_id"] = 99999  # orphan FK
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["versao"] = "1"
        casos.append(caso)
        caso = copy.deepcopy(pacote)
        caso["dados"]["objetivos"] = [{
            "id": 1, "titulo": "X", "valor_atual": float("nan"),
            "criado_em": "2026-01-01"}]
        casos.append(caso)
        for invalido in casos:
            with self.assertRaises(ValueError):
                backup.importar(self.banco, invalido, "substituir")
        self.assertEqual(len(self.banco.listar_tarefas()), 2)
        self.assertEqual(self.banco.obter_config("ia_chave"),
                         "NAO-PODE-SAIR")

    def test_erro_sqlite_vira_value_error_e_desfaz_substituir(self):
        # DB CHECK (transaction type) only shows on insert:
        # the "replace" delete must be undone by the transaction.
        self.popular()
        pacote = backup.exportar(self.banco)
        pacote["dados"]["financas_transacoes"][0]["tipo"] = "invalido"
        with self.assertRaises(ValueError):
            backup.importar(self.banco, pacote, "substituir")
        self.assertEqual(len(self.banco.listar_tarefas()), 2)
        self.assertEqual(len(self.banco.listar_transacoes()), 1)

    def test_mesclar_duas_vezes_nao_duplica_nem_quebra(self):
        self.popular()
        habito = self.banco.criar_habito("Ler", lembrete_hora="20:00")
        self.banco.registrar_habito(habito, 1, self.hoje)
        self.banco.registrar_humor(4, "bem", self.hoje)
        self.banco.definir_orcamento("Mercado", 500)
        pacote = backup.exportar(self.banco)
        outro = self.outro_banco()
        primeira = backup.importar(outro, pacote, "mesclar")
        self.assertGreater(sum(primeira.values()), 0)
        segunda = backup.importar(outro, pacote, "mesclar")
        self.assertEqual(sum(segunda.values()), 0, segunda)
        self.assertEqual(len(outro.listar_tarefas()), 2)
        self.assertEqual(len(outro.listar_flashcards()), 1)
        self.assertEqual(len(outro.listar_transacoes()), 1)
        self.assertEqual(len(outro.listar_humor()), 1)
        filha = next(t for t in outro.listar_tarefas()
                     if t["titulo"] == "Capítulo 1")
        mae = next(t for t in outro.listar_tarefas()
                   if t["titulo"] == "Revisar")
        self.assertEqual(filha["pai_id"], mae["id"])

    def test_mesclar_upsert_chave_natural(self):
        habito = self.banco.criar_habito("Ler")
        self.banco.registrar_habito(habito, 1, self.hoje)
        pacote = backup.exportar(self.banco)
        pacote["dados"]["habito_registros"][0]["valor"] = 3
        outro = self.outro_banco()
        backup.importar(outro, backup.exportar(self.banco), "mesclar")
        backup.importar(outro, pacote, "mesclar")  # same day, new value
        registros = outro.registros_habito(
            outro.listar_habitos()[0]["id"])
        self.assertEqual(len(registros), 1)
        self.assertEqual(registros[0]["valor"], 3)

    def test_contar_registros_para_confirmacao(self):
        self.popular()
        pacote = backup.exportar(self.banco)
        contagem = backup.contar_registros(self.banco, pacote)
        self.assertEqual(contagem["tarefas"], 2)
        self.assertEqual(contagem["config"], 1)  # only the allowlisted one
        with self.assertRaises(ValueError):
            backup.contar_registros(self.banco, {"formato": "outro"})

    def test_importar_config_fora_da_lista_e_ignorada(self):
        self.popular()
        pacote = backup.exportar(self.banco)
        pacote["dados"]["config"].append(
            {"chave": "ia_chave", "valor": "chave-do-backup"})
        outro = self.outro_banco()
        outro.salvar_config("ia_chave", "chave-deste-aparelho")
        backup.importar(outro, pacote, "substituir")
        self.assertEqual(outro.obter_config("ia_chave"),
                         "chave-deste-aparelho")
        self.assertEqual(outro.obter_tema(), "escuro")


class TestRecorrenciaLembretes(BancoTemporario):
    def test_evento_semanal_gera_varias_ocorrencias(self):
        self.banco.criar_evento(
            "Aula", self.hoje + timedelta(days=1), "10:00",
            recorrencia="semanal")
        futuros = [f for f in self.banco.lembretes_futuros()
                   if f["tipo"] == "evento"]
        self.assertEqual(len(futuros), OCORRENCIAS_LEMBRETE)
        self.assertEqual([f["ocorrencia"] for f in futuros],
                         list(range(OCORRENCIAS_LEMBRETE)))
        dias = [f["quando"][:10] for f in futuros]
        self.assertEqual(len(set(dias)), OCORRENCIAS_LEMBRETE)

    def test_habito_e_vencimento_recorrentes_geram_varias(self):
        self.banco.criar_habito("Ler", lembrete_hora="23:59")
        self.banco.criar_vencimento(
            "Remédio", self.hoje + timedelta(days=10),
            lembrete_dias_antes=1, recorrencia="mensal")
        futuros = self.banco.lembretes_futuros()
        for tipo in ("habito", "vencimento"):
            itens = [f for f in futuros if f["tipo"] == tipo]
            self.assertEqual(len(itens), OCORRENCIAS_LEMBRETE, tipo)

    def test_evento_unico_gera_uma_ocorrencia(self):
        self.banco.criar_evento("Prova", self.hoje + timedelta(days=3),
                                "09:00")
        futuros = [f for f in self.banco.lembretes_futuros()
                   if f["tipo"] == "evento"]
        self.assertEqual(len(futuros), 1)
        self.assertEqual(futuros[0]["ocorrencia"], 0)


class ServicoFalso:
    """Native extension double: fails on demand, keeps pendings."""

    def __init__(self):
        self.falhas_canal = 0
        self.pendentes = []
        self.agendadas = []
        self.canceladas = []

    async def create_channel(self, canal):
        if self.falhas_canal:
            self.falhas_canal -= 1
            raise RuntimeError("canal falhou")

    async def get_pending(self):
        return list(self.pendentes)

    async def schedule(self, identificador, when=None, title=None,
                       body=None, payload=None, options=None,
                       schedule_mode=None):
        self.agendadas.append(SimpleNamespace(
            id=identificador, title=title, payload=payload, when=when))
        self.pendentes = [p for p in self.pendentes
                          if p.id != identificador]
        self.pendentes.append(SimpleNamespace(
            id=identificador, title=title, payload=payload))

    async def cancel(self, identificador):
        self.canceladas.append(identificador)
        self.pendentes = [p for p in self.pendentes
                          if p.id != identificador]

    async def cancel_all_pending(self):
        self.pendentes = []

    async def can_schedule_exact_alarms(self):
        return True


class TestNotificacoes(BancoTemporario):
    def servico(self):
        page = SimpleNamespace(web=False, platform="android",
                               services=[])
        servico = ServicoNotificacoes(page, self.banco)
        servico._servico = ServicoFalso()
        return servico

    def test_ids_sem_colisao_acima_de_100_mil(self):
        ids = {id_notificacao(tipo, registro, ocorrencia)
               for tipo in ("tarefa", "evento", "vencimento",
                            "aniversario", "habito")
               for registro in (1, 100_000, 100_001, 500_000)
               for ocorrencia in range(12)}
        self.assertEqual(len(ids), 5 * 4 * 12)
        self.assertTrue(all(0 < i < 2**31 for i in ids))

    def test_falha_na_inicializacao_tenta_de_novo(self):
        self.banco.criar_evento("Aula", self.hoje + timedelta(days=1),
                                "10:00", recorrencia="semanal")
        servico = self.servico()
        servico._servico.falhas_canal = 1
        self.assertFalse(asyncio.run(servico.inicializar()))
        self.assertFalse(servico._inicializado)
        # Second attempt works and schedules the 12 occurrences.
        self.assertTrue(asyncio.run(servico.inicializar()))
        self.assertTrue(servico._inicializado)
        self.assertEqual(len(servico._servico.agendadas),
                         OCORRENCIAS_LEMBRETE)

    def test_reconciliacao_incremental_e_pula_invalido(self):
        self.banco.criar_evento("Aula", self.hoje + timedelta(days=1),
                                "10:00", recorrencia="semanal")
        servico = self.servico()
        primeiro = asyncio.run(servico.reconciliar())
        self.assertEqual(primeiro["agendadas"], OCORRENCIAS_LEMBRETE)
        # Nothing changed: keep everything, do not reschedule.
        servico._servico.agendadas.clear()
        segundo = asyncio.run(servico.reconciliar())
        self.assertEqual(segundo["agendadas"], 0)
        self.assertEqual(segundo["mantidas"], OCORRENCIAS_LEMBRETE)
        # Invalid record in the middle does not take the others down.
        original = self.banco.lembretes_futuros
        self.banco.lembretes_futuros = lambda: (
            [{"tipo": "evento", "id": 1, "titulo": "X",
              "quando": "não é data", "ocorrencia": 0}] + original())
        terceiro = asyncio.run(servico.reconciliar())
        self.assertEqual(terceiro["falhas"], 1)
        self.assertEqual(terceiro["mantidas"], OCORRENCIAS_LEMBRETE)


class TestParseValor(unittest.TestCase):
    def test_rejeita_nan_e_inf(self):
        for texto in ("nan", "NaN", "inf", "-inf", "Infinity", "1e999",
                      float("nan"), float("inf"), -float("inf"), True):
            with self.assertRaises(ValueError, msg=repr(texto)):
                util.parse_valor(texto)
        self.assertEqual(util.parse_valor("1.234,56"), 1234.56)
        self.assertTrue(math.isfinite(util.parse_valor(10)))


class TestIcsFuso(BancoTemporario):
    FUSO = ZoneInfo("America/Sao_Paulo")

    def test_utc_e_tzid_convertidos_para_local(self):
        texto = (
            "BEGIN:VCALENDAR\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Reunião UTC\r\n"
            "DTSTART:20270110T173000Z\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Reunião NY\r\n"
            "DTSTART;TZID=America/New_York:20270110T123000\r\n"
            "END:VEVENT\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Local\r\n"
            "DTSTART:20270110T143000\r\nEND:VEVENT\r\n"
            "END:VCALENDAR\r\n")
        eventos = ics.interpretar(texto, fuso_local=self.FUSO)
        horas = {e["titulo"]: e["hora"] for e in eventos}
        # 17:30 UTC = 14:30 in São Paulo (UTC-3); 12:30 NY (UTC-5)
        # is also 14:30; with no timezone it stays as is.
        self.assertEqual(horas, {"Reunião UTC": "14:30",
                                 "Reunião NY": "14:30",
                                 "Local": "14:30"})

    def test_rrule_count_e_complexa_avisa(self):
        texto = (
            "BEGIN:VCALENDAR\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Treino\r\n"
            "DTSTART:20270104T070000\r\n"
            "RRULE:FREQ=WEEKLY;COUNT=4\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Quinzenal\r\n"
            "DTSTART:20270104T070000\r\n"
            "RRULE:FREQ=WEEKLY;INTERVAL=2\r\nEND:VEVENT\r\n"
            "END:VCALENDAR\r\n")
        eventos, avisos = ics.interpretar_com_avisos(
            texto, fuso_local=self.FUSO)
        treino, quinzenal = eventos
        self.assertEqual(treino["recorrencia"], "semanal")
        self.assertEqual(treino["recorrencia_ate"], "2027-01-25")
        self.assertNotIn("recorrencia", quinzenal)
        self.assertTrue(any("Quinzenal" in aviso for aviso in avisos))

    def test_importar_transacional_e_sem_duplicar(self):
        texto = (
            "BEGIN:VCALENDAR\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Dentista\r\n"
            "DTSTART:20270110T173000Z\r\nEND:VEVENT\r\n"
            "END:VCALENDAR\r\n")
        resultado = ics.importar(self.banco, texto, fuso_local=self.FUSO)
        self.assertEqual(resultado["criados"], 1)
        evento = self.banco.ocorrencias_entre(
            date(2027, 1, 10), date(2027, 1, 10))[0]["evento"]
        self.assertEqual(evento["hora"], "14:30")
        de_novo = ics.importar(self.banco, texto, fuso_local=self.FUSO)
        self.assertEqual(de_novo["criados"], 0)
        self.assertEqual(de_novo["pulados"], 1)


class TestDatasEObjetivo(BancoTemporario):
    def test_data_invalida_31_de_fevereiro(self):
        aniversario = self.banco.criar_aniversario("Ana", 31, 1)
        with self.assertRaises(ValueError):
            self.banco.atualizar_aniversario(aniversario, mes=2)
        with self.assertRaises(ValueError):
            self.banco.criar_aniversario("Bia", 31, 2)
        # Feb 29 stays valid.
        self.banco.criar_aniversario("Leo", 29, 2)
        registro = self.banco.obter_aniversario(aniversario)
        self.assertEqual((registro["dia"], registro["mes"]), (31, 1))
        evento = self.banco.criar_evento("Prova", self.hoje)
        with self.assertRaises(ValueError):
            self.banco.atualizar_evento(evento, dia="2026-02-31")

    def test_objetivo_financeiro_recalcula_ao_excluir_e_desvincular(self):
        objetivo = self.banco.criar_objetivo(
            "Notebook", valor_alvo=3000, unidade="R$")
        conta = self.banco.criar_conta("Carteira")
        lancamento = self.banco.criar_transacao(
            "receita", 500, conta_id=conta, objetivo_id=objetivo)
        self.assertEqual(
            self.banco.obter_objetivo(objetivo)["valor_atual"], 500)
        outro = self.banco.criar_transacao(
            "receita", 200, conta_id=conta, objetivo_id=objetivo)
        self.assertEqual(
            self.banco.obter_objetivo(objetivo)["valor_atual"], 700)
        # Unlinking recalculates.
        self.banco.atualizar_transacao(outro, objetivo_id=None)
        self.assertEqual(
            self.banco.obter_objetivo(objetivo)["valor_atual"], 500)
        # Deleting recalculates (before, a ghost value remained).
        self.banco.excluir_transacao(lancamento)
        self.assertEqual(
            self.banco.obter_objetivo(objetivo)["valor_atual"], 0)

    def test_busca_percentual_e_literal(self):
        self.banco.criar_tarefa("100% feito")
        self.banco.criar_tarefa("outra tarefa")
        resultados = self.banco.buscar("%")
        self.assertEqual([r["titulo"] for r in resultados],
                         ["100% feito"])
        self.assertEqual(self.banco.buscar("_"), [])


class TestMigracaoV4(BancoTemporario):
    def test_v3_para_v4_preserva_dados_e_cria_indices(self):
        self.banco.criar_tarefa("Não pode sumir")
        # Simulates the previous version's DB: without a v4 index.
        self.banco.conexao.execute(
            "DROP INDEX IF EXISTS idx_transacoes_objetivo")
        self.banco.conexao.execute("PRAGMA user_version = 3")
        self.banco.conexao.commit()
        self.banco.fechar()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        versao = self.banco.conexao.execute(
            "PRAGMA user_version").fetchone()[0]
        self.assertEqual(versao, 4)
        indices = {linha[0] for linha in self.banco.conexao.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index'")}
        self.assertIn("idx_transacoes_objetivo", indices)
        self.assertEqual(
            [t["titulo"] for t in self.banco.listar_tarefas()],
            ["Não pode sumir"])


if __name__ == "__main__":
    unittest.main()
