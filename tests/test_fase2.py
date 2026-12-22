"""Testes da fase 2: Hoje, Tarefas, Agenda, Hábitos, Objetivos,
Finanças, Humor, Aniversários, Vencimentos, busca global, clima
(Open-Meteo com cache), ICS e seletores visuais de data/hora.
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import (agenda, backup, busca, clima, hoje, ics, seletores,  # noqa: E402
                 tarefas, telas, util, vida)
from app.db import Banco  # noqa: E402
from app.layout import EstadoApp  # noqa: E402


class PaginaFalsa:
    def __init__(self, width=390, height=844):
        self.width = width
        self.height = height
        self.web = True
        self.platform = None
        self.theme_mode = None
        self.services = []
        self.dialogos = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self):
        pass


def arvore(controle):
    yield controle
    for atributo in ("controls", "content", "label"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                yield from arvore(item)
        elif filho is not None and atributo in ("content", "label") and \
                not isinstance(filho, (str, int, float)):
            yield from arvore(filho)


class BancoTemporario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.hoje = date.today()

    def tearDown(self):
        self.banco.fechar()
        self.tmp.cleanup()

    def semear(self):
        b, hoje = self.banco, self.hoje
        materia = b.criar_materia("Matemática")
        lista = b.criar_lista("Estudos", "projeto")
        tarefa = b.criar_tarefa(
            "Revisar frações", lista_id=lista, materia_id=materia,
            prioridade="alta", quando=hoje.isoformat(),
            prazo=(hoje + timedelta(days=1)).isoformat())
        b.criar_tarefa("Subtarefa", pai_id=tarefa)
        b.criar_tarefa("Atrasada",
                       prazo=(hoje - timedelta(days=2)).isoformat())
        b.criar_tarefa("Sem lista")
        b.criar_evento("Prova", hoje, "19:00", recorrencia="semanal",
                       lembrete_minutos_antes=60)
        habito = b.criar_habito("Beber água", meta_valor=8,
                                meta_unidade="copos", icone="WATER_DROP",
                                lembrete_hora="08:00")
        b.registrar_habito(habito, 3, hoje)
        objetivo = b.criar_objetivo(
            "Juntar R$ 1.000", "medio", valor_atual=250, valor_alvo=1000,
            unidade="R$",
            data_alvo=(hoje + timedelta(days=60)).isoformat())
        b.criar_marco(objetivo, "Primeiros R$ 250", 250)
        conta = b.criar_conta("Poupança", "poupanca", 100)
        b.criar_transacao("receita", 250, descricao="Guardado",
                          categoria="Estudos", conta_id=conta,
                          objetivo_id=objetivo)
        b.criar_transacao("despesa", 80, descricao="Mercado",
                          categoria="Alimentação", conta_id=conta)
        b.definir_orcamento("Alimentação", 300)
        b.registrar_humor(4, "bem", hoje, 3)
        aniversario = hoje + timedelta(days=3)
        b.criar_aniversario("Mãe", aniversario.day, aniversario.month,
                            1970, "mãe", 1)
        b.criar_vencimento("Vitamina D", hoje + timedelta(days=5),
                           "medicamento", lembrete_dias_antes=2,
                           recorrencia="mensal")
        baralho = b.criar_baralho("Inglês", materia_id=materia)
        b.criar_flashcard("go?", "went", baralho_id=baralho)
        b.criar_nota("Resumo frações", "conteúdo")
        b.registrar_sessao_foco(1800)
        return {"materia": materia, "lista": lista, "tarefa": tarefa,
                "habito": habito, "objetivo": objetivo, "conta": conta}


class TestUtil(unittest.TestCase):
    def test_moeda_e_parse(self):
        self.assertEqual(util.formatar_moeda_centavos(123456),
                         "R$ 1.234,56")
        self.assertEqual(util.formatar_moeda(-50), "-R$ 50,00")
        self.assertEqual(util.formatar_moeda_centavos(0), "R$ 0,00")
        self.assertEqual(util.parse_valor("1.234,56"), 1234.56)
        self.assertEqual(util.parse_valor("R$ 50"), 50.0)
        self.assertEqual(util.parse_valor("1234.56"), 1234.56)
        with self.assertRaises(ValueError):
            util.parse_valor("abc")
        self.assertEqual(util.formatar_numero(1000), "1.000")
        self.assertEqual(util.formatar_numero(2.5), "2,5")

    def test_datas_e_ritmo(self):
        hoje = date(2026, 12, 22)
        self.assertEqual(util.formatar_quando("2026-12-22T19:00", hoje),
                         "Hoje às 19:00")
        self.assertEqual(util.formatar_quando("2026-12-23", hoje),
                         "Amanhã")
        self.assertEqual(util.rotulo_contagem(date(2026, 12, 25), hoje),
                         "em 3 dias")
        ritmo = util.ritmo_necessario(250, 1000, "2027-01-21", hoje)
        self.assertIn("faltam 750", ritmo)
        self.assertIn("/semana", ritmo)
        self.assertEqual(util.ritmo_necessario(1000, 1000, ""), 
                         "Meta atingida")
        self.assertEqual(util.semana_de(hoje)[0].weekday(), 0)


class TestBancoFase2(BancoTemporario):
    def test_classificar_e_subtarefas(self):
        ids = self.semear()
        pendentes = [t for t in
                     self.banco.listar_tarefas(incluir_subtarefas=False)
                     if not t["feita"]]
        grupos = tarefas.classificar_tarefas(pendentes, self.hoje)
        self.assertEqual(len(grupos["atrasadas"]), 1)
        self.assertEqual(len(grupos["hoje"]), 1)
        self.assertEqual(len(grupos["sem_data"]), 1)
        self.assertEqual(
            self.banco.contagem_subtarefas()[ids["tarefa"]], (0, 1))
        self.banco.atualizar_tarefa(ids["tarefa"], arquivada=True)
        self.assertEqual(len(self.banco.tarefas_arquivadas()), 1)

    def test_agenda_ocorrencias_e_aniversarios(self):
        self.semear()
        ocorrencias = self.banco.ocorrencias_entre(
            self.hoje, self.hoje + timedelta(days=14))
        self.assertEqual(len(ocorrencias), 3)  # semanal: hoje, +7, +14
        aniversarios = self.banco.aniversarios_entre(
            self.hoje, self.hoje + timedelta(days=7))
        self.assertEqual(len(aniversarios), 1)
        evento = self.banco.obter_evento(1)
        self.banco.atualizar_evento(evento["id"], hora="20:00",
                                    local="Escola")
        atualizado = self.banco.obter_evento(1)
        self.assertEqual((atualizado["hora"], atualizado["local"]),
                         ("20:00", "Escola"))

    def test_habitos_estado_historico_e_streak(self):
        ids = self.semear()
        estado = self.banco.habitos_com_estado(self.hoje)[0]
        self.assertEqual(estado["valor_hoje"], 3)
        self.assertTrue(estado["feito_hoje"])
        historico = self.banco.historico_habito(ids["habito"], 28)
        self.assertEqual(len(historico), 28)
        self.assertEqual(historico[-1]["valor"], 3)
        # Streak de estudo: foco >= 10 min hoje.
        self.assertEqual(self.banco.sequencia_estudo(self.hoje), 1)

    def test_objetivo_revisao_e_juntado(self):
        ids = self.semear()
        self.assertEqual(
            self.banco.juntado_para_objetivo_centavos(ids["objetivo"]),
            25000)
        self.banco.registrar_revisao_objetivo(
            ids["objetivo"], "mensal", "indo bem", 300)
        revisoes = self.banco.listar_revisoes_objetivo(ids["objetivo"])
        self.assertEqual(revisoes[0]["tipo"], "mensal")
        self.assertEqual(
            self.banco.obter_objetivo(ids["objetivo"])["valor_atual"], 300)

    def test_financas_categorias_e_saldo(self):
        ids = self.semear()
        self.assertEqual(self.banco.saldo_total_centavos(),
                         10000 + 25000 - 8000)
        gastos = self.banco.gastos_por_categoria()
        self.assertEqual(gastos[0]["categoria"], "Alimentação")
        self.assertEqual(gastos[0]["total_centavos"], 8000)
        self.assertIn("Alimentação", self.banco.categorias_financeiras())
        transacao = self.banco.obter_transacao(2)
        self.banco.atualizar_transacao(transacao["id"],
                                       valor_centavos=9000)
        self.assertEqual(self.banco.obter_transacao(2)["valor_centavos"],
                         9000)

    def test_humor_mes_e_renovar_vencimento(self):
        self.semear()
        registros = self.banco.humor_do_mes(self.hoje.year, self.hoje.month)
        self.assertEqual(registros[self.hoje.day]["nota"], 4)
        vencimento = self.banco.listar_vencimentos()[0]
        novo = self.banco.renovar_vencimento(vencimento["id"])
        self.assertGreater(novo, vencimento["vence_em"])

    def test_lembretes_futuros_novos_tipos(self):
        self.semear()
        futuros = self.banco.lembretes_futuros(
            datetime.combine(self.hoje, datetime.min.time()))
        tipos = {item["tipo"] for item in futuros}
        self.assertTrue({"evento", "aniversario", "habito",
                         "vencimento"} <= tipos)

    def test_busca_agrupada(self):
        self.semear()
        resultados = self.banco.buscar("frações")
        tipos = {r["tipo"] for r in resultados}
        self.assertIn("tarefa", tipos)
        self.assertIn("nota", tipos)
        self.assertTrue(all("subtitulo" in r for r in resultados))
        self.assertEqual(self.banco.buscar(""), [])

    def test_backup_inclui_revisoes_objetivo(self):
        ids = self.semear()
        self.banco.registrar_revisao_objetivo(ids["objetivo"], "semanal",
                                              "ok", 250)
        pacote = backup.exportar(self.banco)
        self.assertIn("objetivo_revisoes", pacote["dados"])
        outro = Banco(os.path.join(self.tmp.name, "outro.db"))
        try:
            backup.importar(outro, json.dumps(pacote), "substituir")
            objetivos = outro.listar_objetivos()
            self.assertEqual(
                len(outro.listar_revisoes_objetivo(objetivos[0]["id"])), 1)
        finally:
            outro.fechar()


class TestIcs(BancoTemporario):
    def test_exportar_importar_sem_duplicar(self):
        self.semear()
        texto = ics.exportar(self.banco)
        self.assertIn("BEGIN:VCALENDAR", texto)
        self.assertIn("RRULE:FREQ=WEEKLY", texto)
        self.assertIn("Aniversário: Mãe", texto)
        resultado = ics.importar(self.banco, texto)
        # Prova já existe (pulada); aniversário vira evento anual novo.
        self.assertEqual(resultado["pulados"], 1)
        self.assertEqual(resultado["criados"], 1)
        de_novo = ics.importar(self.banco, texto)
        self.assertEqual(de_novo["criados"], 0)

    def test_interpretar_ics_externo(self):
        texto = (
            "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n"
            "SUMMARY:Dentista\r\nDTSTART:20270110T143000\r\n"
            "LOCATION:Clínica\\, centro\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nSUMMARY:Feriado\r\n"
            "DTSTART;VALUE=DATE:20270101\r\nEND:VEVENT\r\n"
            "END:VCALENDAR\r\n")
        eventos = ics.interpretar(texto)
        self.assertEqual(len(eventos), 2)
        self.assertEqual(eventos[0]["hora"], "14:30")
        self.assertEqual(eventos[0]["local"], "Clínica, centro")
        self.assertEqual(eventos[1]["hora"], "")


class TestClima(BancoTemporario):
    def test_descrever_e_interpretar(self):
        self.assertEqual(clima.descrever(0)[0], "Céu limpo")
        self.assertEqual(clima.descrever(95)[1], "THUNDERSTORM")
        previsao = clima.interpretar_previsao(
            {"current": {"temperature_2m": 29.4, "weather_code": 2},
             "daily": {"temperature_2m_min": [21],
                       "temperature_2m_max": [32],
                       "precipitation_probability_max": [20]}},
            {"nome": "Ipiaú", "uf": "Bahia"})
        self.assertEqual(previsao["cidade"], "Ipiaú")
        self.assertEqual(previsao["maxima"], 32)

    def test_offline_mostra_cache(self):
        self.banco.salvar_config(clima.CHAVE_CIDADE, "Ipiaú, BA")
        self.banco.salvar_config(clima.CHAVE_CACHE, json.dumps(
            {"cidade": "Ipiaú", "temperatura": 29, "descricao": "Nublado",
             "icone": "CLOUD"}))
        with patch.object(clima, "buscar_cidade",
                          side_effect=OSError("sem rede")):
            resultado = clima.atualizar(self.banco)
        self.assertEqual(resultado["cidade"], "Ipiaú")
        # Sem cidade configurada: não busca nada.
        self.banco.salvar_config(clima.CHAVE_CIDADE, "")
        self.assertIsNotNone(clima.atualizar(self.banco))

    def test_atualizar_grava_cache(self):
        self.banco.salvar_config(clima.CHAVE_CIDADE, "Ipiaú")
        with patch.object(clima, "buscar_cidade", return_value={
                "nome": "Ipiaú", "uf": "Bahia", "latitude": -14.1,
                "longitude": -39.7}), \
             patch.object(clima, "buscar_previsao", return_value={
                "cidade": "Ipiaú", "temperatura": 30,
                "descricao": "Céu limpo", "icone": "WB_SUNNY"}):
            resultado = clima.atualizar(self.banco)
        self.assertEqual(resultado["temperatura"], 30)
        self.assertEqual(clima.ler_cache(self.banco)["cidade"], "Ipiaú")


class TestSeletores(BancoTemporario):
    def test_roda_hora_bottom_sheet(self):
        page = PaginaFalsa()
        seletores.abrir_roda_hora(page, "19:30", lambda h: None)
        folha = page.dialogos[-1]
        self.assertIsInstance(folha, ft.BottomSheet)
        rodas = [c for c in arvore(folha)
                 if isinstance(c, ft.CupertinoPicker)]
        self.assertEqual(len(rodas), 2)
        self.assertEqual(rodas[0].selected_index, 19)
        self.assertEqual(rodas[1].selected_index, 30)

    def test_data_somente_calendario(self):
        page = PaginaFalsa()
        seletores.abrir_data(page, self.hoje, lambda d: None)
        seletor = page.dialogos[-1]
        self.assertIsInstance(seletor, ft.DatePicker)
        self.assertEqual(seletor.entry_mode,
                         ft.DatePickerEntryMode.CALENDAR_ONLY)

    def test_data_hora_com_chips(self):
        page = PaginaFalsa()
        seletores.abrir_data_hora(page, None, lambda v: None)
        textos = [c.value for c in arvore(page.dialogos[-1])
                  if isinstance(c, ft.Text) and c.value]
        self.assertIn("Hoje 19h", textos)
        self.assertIn("Amanhã 9h", textos)


class TestTelasFase2(BancoTemporario):
    def _todas(self, page, estado_app):
        nav, atu = (lambda r: None), (lambda: None)
        return {
            "hoje": hoje.tela_hoje(page, self.banco, nav, atu, None,
                                   estado_app),
            "tarefas": tarefas.tela_tarefas(
                page, self.banco, atu, None,
                {"filtro": "hoje", "expandidas": set()}, nav),
            "tarefas_entrada": tarefas.tela_tarefas(
                page, self.banco, atu, None, {"filtro": "entrada"}, nav),
            "tarefas_todas": tarefas.tela_tarefas(
                page, self.banco, atu, None, {"filtro": "todas"}, nav),
            "agenda_mes": agenda.tela_agenda(
                page, self.banco, atu, None,
                {"visao": "mes", "dia": self.hoje}, nav),
            "agenda_semana": agenda.tela_agenda(
                page, self.banco, atu, None,
                {"visao": "semana", "dia": self.hoje}, nav),
            "agenda_dia": agenda.tela_agenda(
                page, self.banco, atu, None,
                {"visao": "dia", "dia": self.hoje}, nav),
            "habitos": vida.tela_habitos(page, self.banco, atu),
            "objetivos": vida.tela_objetivos(page, self.banco, atu, nav),
            "financas": vida.tela_financas(page, self.banco, atu, {}, nav),
            "humor": vida.tela_humor(page, self.banco, atu, {}),
            "aniversarios": vida.tela_aniversarios(page, self.banco, atu),
            "vencimentos": vida.tela_vencimentos(page, self.banco, atu),
            "busca": busca.tela_busca(page, self.banco, nav,
                                      {"termo": "fra"}, estado_app),
            "config_hoje": telas.tela_config_hoje(page, self.banco, atu),
            "hub_vida": telas.tela_vida(page, self.banco, nav),
            "hub_mais": telas.tela_mais(page, self.banco, nav),
        }

    def test_telas_com_dados_celular_e_tablet(self):
        ids = self.semear()
        self.banco.salvar_config("clima_cidade", "Ipiaú, BA")
        self.banco.salvar_config(clima.CHAVE_CACHE, json.dumps(
            {"cidade": "Ipiaú", "temperatura": 29.4,
             "descricao": "Parcialmente nublado", "icone": "WB_CLOUDY",
             "minima": 21, "maxima": 32, "chuva_prob": 20,
             "atualizado_em": self.hoje.isoformat() + "T08:00"}))
        for largura, altura in ((390, 844), (1280, 800)):
            page = PaginaFalsa(largura, altura)
            estado_app = EstadoApp()
            estado_app.hoje["clima_tentou"] = True  # sem rede no teste
            for nome, tela in self._todas(page, estado_app).items():
                self.assertTrue(tela.controls, f"{nome} {largura}x{altura}")
                for controle in arvore(tela):
                    if isinstance(controle, ft.Row) and controle.wrap:
                        for filho in controle.controls:
                            self.assertFalse(
                                getattr(filho, "expand", None),
                                f"{nome}: Row(wrap) com filho expand")
        self.assertTrue(ids)

    def test_telas_vazias_tem_estado_vazio(self):
        page = PaginaFalsa()
        estado_app = EstadoApp()
        estado_app.hoje["clima_tentou"] = True
        for nome, tela in self._todas(page, estado_app).items():
            self.assertTrue(tela.controls, nome)

    def test_editores_abrem_dialogo(self):
        ids = self.semear()
        page = PaginaFalsa()
        atu = lambda: None  # noqa: E731
        tarefas.abrir_editor_tarefa(
            page, self.banco, self.banco.obter_tarefa(ids["tarefa"]), atu)
        agenda.abrir_editor_evento(
            page, self.banco, self.banco.obter_evento(1), atu)
        vida.abrir_editor_habito(
            page, self.banco, self.banco.obter_habito(ids["habito"]), atu)
        vida.abrir_editor_objetivo(
            page, self.banco, self.banco.obter_objetivo(ids["objetivo"]),
            atu)
        vida.abrir_editor_conta(
            page, self.banco, self.banco.obter_conta(ids["conta"]), atu)
        vida.abrir_editor_transacao(
            page, self.banco, self.banco.obter_transacao(1), atu)
        vida.abrir_editor_aniversario(
            page, self.banco, self.banco.obter_aniversario(1), atu)
        vida.abrir_editor_vencimento(
            page, self.banco, self.banco.obter_vencimento(1), atu)
        self.assertEqual(len(page.dialogos), 8)
        for dialogo in page.dialogos:
            self.assertIsInstance(dialogo, ft.AlertDialog)

    def test_sem_campo_digitavel_de_data_hora(self):
        """Nenhuma tela da fase 2 pede data/hora digitada."""
        import pathlib
        raiz = pathlib.Path(__file__).resolve().parents[1] / "src" / "app"
        for nome in ("tarefas.py", "agenda.py", "vida.py", "hoje.py"):
            fonte = (raiz / nome).read_text(encoding="utf-8")
            self.assertNotIn("parse_lembrete", fonte, nome)
            self.assertNotIn("14:30", fonte, nome)


if __name__ == "__main__":
    unittest.main()
