"""Second review pass regressions: ICS escapes/folding/COUNT, util
robustness, audio cache keys, malformed weather payloads, deep
subtask chains in backup merge, Feb 29 reminders, picker clamping,
progress fractions and AI-tool input handling.
"""

import asyncio
import io
import os
import sys
import tempfile
import unittest
import wave
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import (audio, backup, clima, componentes as comp, ics,  # noqa: E402
                 notificacoes, seletores, templates, util)
from app.db import Banco  # noqa: E402
from app.tools import registro  # noqa: E402


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.banco = Banco(tempfile.mktemp(suffix=".db"))

    def tearDown(self):
        self.banco.fechar()


class PaginaFalsa:
    def __init__(self):
        self.width = 390
        self.height = 844
        self.web = True
        self.platform = None
        self.services = []
        self.dialogos = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self):
        pass


class TestIcsEscapesEFolding(BaseBanco):
    def test_literal_backslash_round_trip(self):
        # A literal "\n" (backslash + n) in a title must survive
        # export/import; chained replaces corrupted it into a newline.
        for texto in (r"pasta\nova", r"a\,b", r"a\;b", "linha1\nlinha2",
                      r"fim\\"):
            self.assertEqual(ics._desescapar(ics._escapar(texto)), texto)

    def test_long_accented_title_folds_and_round_trips(self):
        titulo = "Reunião de revisão çãõé " * 12
        self.banco.criar_evento(titulo.strip(), date(2027, 1, 10), "14:30")
        texto = ics.exportar(self.banco)
        for linha in texto.split("\r\n"):
            self.assertLessEqual(len(linha.encode("utf-8")), 75)
        eventos, avisos = ics.interpretar_com_avisos(texto)
        self.assertEqual(avisos, [])
        self.assertEqual(eventos[0]["titulo"], titulo.strip())

    def test_huge_count_does_not_crash_import(self):
        texto = (
            "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:X\r\n"
            "DTSTART:20270110T143000\r\n"
            "RRULE:FREQ=DAILY;COUNT=999999999\r\n"
            "END:VEVENT\r\nEND:VCALENDAR\r\n")
        eventos, _ = ics.interpretar_com_avisos(texto)
        self.assertEqual(len(eventos), 1)
        self.assertTrue(eventos[0]["recorrencia_ate"])

    def test_monthly_count_near_year_9999(self):
        fim = ics._data_final_por_count(date(9999, 6, 15), "mensal", 24)
        self.assertIsNotNone(fim)
        self.assertLessEqual(fim.year, 9999)


class TestUtilRobustez(unittest.TestCase):
    def test_non_finite_money_and_number(self):
        self.assertEqual(util.formatar_moeda(float("inf")), "R$ 0,00")
        self.assertEqual(util.formatar_moeda_centavos(float("nan")),
                         "R$ 0,00")
        self.assertEqual(util.formatar_numero(float("inf")), "0")
        self.assertEqual(util.formatar_numero("abc"), "0")

    def test_parse_rejects_non_strings(self):
        self.assertIsNone(util.parse_data(20261222))
        self.assertIsNone(util.parse_data(None))
        self.assertIsNone(util.parse_data_hora(12345))
        self.assertEqual(util.parse_data("2026-12-22"), date(2026, 12, 22))

    def test_ritmo_with_non_finite_goal(self):
        self.assertEqual(util.ritmo_necessario(0, float("inf"), None), "")
        self.assertEqual(util.ritmo_necessario("x", 100, None), "")


class TestAudioCache(unittest.TestCase):
    def test_duration_is_part_of_cache_key(self):
        curto = audio.gerar_ruido("branco", duracao=2.0)
        longo = audio.gerar_ruido("branco", duracao=3.0)
        self.assertLess(len(curto), len(longo))
        sino_curto = audio.gerar_sino(0.4)
        self.assertLess(len(sino_curto), len(audio.gerar_sino()))

    def test_short_noise_duration_clamps_instead_of_crashing(self):
        dados = audio.gerar_ruido("rosa", duracao=0.5)
        with wave.open(io.BytesIO(dados)) as arquivo:
            # Clamped to 2s minus the 1s crossfade = 1s of frames.
            self.assertEqual(arquivo.getnframes(), audio.TAXA)
            self.assertEqual(arquivo.getsampwidth(), 2)


class TestClimaMalformado(BaseBanco):
    def test_interpretar_previsao_tolerates_bad_shapes(self):
        cidade = {"nome": "Ipiaú", "uf": "BA"}
        for dados in ({}, {"current": "x", "daily": []},
                      {"current": {}, "daily": {"temperature_2m_min": "9"}},
                      {"current": {"weather_code": "x"},
                       "daily": {"temperature_2m_max": []}}):
            previsao = clima.interpretar_previsao(dados, cidade)
            self.assertEqual(previsao["cidade"], "Ipiaú")
            self.assertIsNone(previsao["minima"])

    def test_buscar_cidade_tolerates_bad_results(self):
        with patch.object(clima, "_get_json",
                          return_value={"results": {"a": 1}}):
            self.assertIsNone(clima.buscar_cidade("Ipiaú"))

    def test_atualizar_survives_cache_write_failure(self):
        self.banco.salvar_config(clima.CHAVE_CIDADE, "Ipiaú")
        previsao = {"cidade": "Ipiaú"}
        with patch.object(clima, "buscar_cidade",
                          return_value={"nome": "Ipiaú"}), \
                patch.object(clima, "buscar_previsao",
                             return_value=previsao), \
                patch.object(self.banco, "salvar_config",
                             side_effect=RuntimeError("disk")):
            self.assertEqual(clima.atualizar(self.banco), previsao)


class TestBackupCadeiaProfunda(BaseBanco):
    def _pacote_com_cadeia(self, profundidade):
        self.banco.criar_tarefa("raiz")
        pacote = backup.exportar(self.banco)
        modelo = dict(pacote["dados"]["tarefas"][0])
        linhas = []
        for i in range(1, profundidade + 1):
            linha = dict(modelo, id=i, titulo=f"T{i}",
                         pai_id=i - 1 if i > 1 else None)
            linhas.append(linha)
        pacote["dados"]["tarefas"] = linhas
        return pacote

    def test_merge_deep_subtask_chain(self):
        # 1500-deep chain: recursion in ordering/validation used to
        # crash (RecursionError) or run quadratically.
        pacote = self._pacote_com_cadeia(1500)
        outro = Banco(tempfile.mktemp(suffix=".db"))
        try:
            contagem = backup.importar(outro, pacote, "mesclar")
            self.assertEqual(contagem["tarefas"], 1500)
        finally:
            outro.fechar()

    def test_cycle_still_rejected(self):
        pacote = self._pacote_com_cadeia(3)
        pacote["dados"]["tarefas"][0]["pai_id"] = 3
        with self.assertRaises(ValueError):
            backup.importar(self.banco, pacote, "mesclar")


class TestNotificacoesRobustez(BaseBanco):
    def test_parse_lembrete_feb_29(self):
        self.assertEqual(
            notificacoes.parse_lembrete("29/02 10:00",
                                        datetime(2028, 1, 1)),
            "2028-02-29T10:00")
        with self.assertRaises(ValueError):
            notificacoes.parse_lembrete("29/02 10:00",
                                        datetime(2027, 1, 1))

    def test_formatar_quando_invalid(self):
        self.assertEqual(notificacoes.formatar_quando("lixo"), "")
        self.assertEqual(notificacoes.formatar_quando(None), "")

    def test_agendar_tz_aware_does_not_raise(self):
        servico = notificacoes.ServicoNotificacoes(
            PaginaFalsa(), self.banco)
        quando = datetime.now(timezone.utc) + timedelta(hours=2)
        resultado = asyncio.run(
            servico.agendar("tarefa", 1, "X", quando))
        # No native extension on the fake page: fallback, no crash.
        self.assertFalse(resultado)


class TestSeletoresEComponentes(unittest.TestCase):
    def test_date_picker_clamps_out_of_range_value(self):
        page = PaginaFalsa()
        seletores.abrir_data(page, date(1990, 5, 1), lambda d: None)
        self.assertEqual(page.dialogos[0].value.year, 2000)
        seletores.abrir_data(page, date(2200, 5, 1), lambda d: None)
        self.assertEqual(page.dialogos[1].value.year, 2100)

    def test_progress_fraction_handles_nan_inf_text(self):
        self.assertEqual(comp._fracao(float("nan")), 0.0)
        self.assertEqual(comp._fracao(float("inf")), 1.0)
        self.assertEqual(comp._fracao(float("-inf")), 0.0)
        self.assertEqual(comp._fracao("x"), 0.0)
        self.assertEqual(comp.barra_progresso(2).value, 1.0)

    def test_lista_itens_zero_limit_still_paginates(self):
        import flet as ft
        cartao = comp.lista_itens(
            [ft.Text(str(i)) for i in range(3)], limite=0)
        coluna = cartao.content.content
        textos = [c.value for c in coluna.controls
                  if isinstance(c, ft.Text)]
        self.assertEqual(textos, ["0"])


class TestToolsEntrada(BaseBanco):
    def test_whitespace_subject_is_absent_not_created(self):
        ferramentas = registro(self.banco)
        ferramentas["criar_tarefa"]["executar"]("Estudar", materia="   ")
        self.assertEqual(self.banco.listar_materias(), [])
        tarefa = self.banco.listar_tarefas()[0]
        self.assertIsNone(tarefa["materia_id"])

    def test_create_event_invalid_date_clear_error(self):
        ferramentas = registro(self.banco)
        with self.assertRaises(ValueError) as ctx:
            ferramentas["criar_evento"]["executar"]("Prova", "10/01/2027")
        self.assertIn("AAAA-MM-DD", str(ctx.exception))


class TestTemplatesDesconhecidos(BaseBanco):
    def test_unknown_template_keys_are_ignored(self):
        self.assertIsNone(templates.aplicar_baralho_modelo(
            self.banco, "nao_existe"))
        self.assertIsNone(templates.aplicar_materia_modelo(
            self.banco, "nao_existe"))
        self.assertEqual(templates.aplicar_templates(
            self.banco, {"nao_existe"}), [])


if __name__ == "__main__":
    unittest.main()
