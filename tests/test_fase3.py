"""Phase 3 tests (studies): flashcards/decks/SRS with 4 buttons,
front;back import, configurable Pomodoro + generated audio, notes
with Markdown/autosave, subjects grouping everything, AI in a
thread with the new tools and week statistics.
"""

import io
import os
import sys
import tempfile
import unittest
import wave
from datetime import date, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import (assistente, audio, estatisticas, flashcards, foco,  # noqa: E402
                 ia, materias, notas, seletores, telas, templates, views)
from app.db import Banco  # noqa: E402
from app.layout import EstadoApp  # noqa: E402
from app.tools import registro  # noqa: E402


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
    for atributo in ("controls", "content", "label", "items",
                     "segments", "options"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                if not isinstance(item, (str, int, float)):
                    yield from arvore(item)
        elif filho is not None and atributo in ("content", "label") and \
                not isinstance(filho, (str, int, float)):
            yield from arvore(filho)


def textos(tela):
    return [c.value for c in arvore(tela)
            if isinstance(c, ft.Text) and c.value]


class BancoTemporario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.hoje = date.today()

    def tearDown(self):
        self.banco.fechar()
        self.tmp.cleanup()

    def semear(self):
        b = self.banco
        ingles = b.criar_materia("Inglês", "#4EC9B0", "idioma")
        baralho = b.criar_baralho("Inglês — verbos", materia_id=ingles)
        for frente, verso in (("go?", "went"), ("have?", "had"),
                              ("see?", "saw")):
            b.criar_flashcard(frente, verso, baralho_id=baralho)
        b.criar_flashcard("solto?", "sim")  # no deck
        b.criar_nota("Resumo verbos", "## Verbos\n\n- go → went",
                     tags="inglês,resumo", materia_id=ingles,
                     fixada=True)
        b.criar_nota("Ideia solta", "texto qualquer")
        tarefa = b.criar_tarefa("Estudar inglês", materia_id=ingles,
                                pomodoros_estimados=2)
        b.registrar_sessao_foco(1500, tarefa_id=tarefa,
                                materia_id=ingles)
        return {"ingles": ingles, "baralho": baralho, "tarefa": tarefa}


class TestFlashcardsBanco(BancoTemporario):
    def test_numeros_baralho_e_fila(self):
        ids = self.semear()
        baralho = self.banco.listar_baralhos()[0]
        self.assertEqual(
            (baralho["novos"], baralho["aprendendo"],
             baralho["vencidos"], baralho["total_cartoes"]),
            (3, 0, 0, 3))
        # Queue: new-card ceiling (10) covers the 4 new ones.
        self.assertEqual(len(self.banco.fila_do_dia()), 4)
        self.banco.salvar_config("flashcards_novos_dia", "2")
        self.assertEqual(len(self.banco.fila_do_dia()), 2)
        # Reviewing a new card consumes today's ceiling.
        cartao = self.banco.fila_do_dia()[0]
        self.banco.registrar_revisao(cartao["id"], 2)
        self.assertEqual(self.banco.novos_introduzidos_hoje(), 1)
        self.assertEqual(len(self.banco.fila_do_dia()), 1)
        resumo = self.banco.resumo_fila()
        self.assertEqual(resumo["revisados_hoje"], 1)
        self.assertEqual(resumo["amanha"], 1)
        self.assertTrue(ids)

    def test_previsao_intervalos_quatro_botoes(self):
        self.semear()
        cartao = self.banco.listar_flashcards()[0]
        previsao = self.banco.previsao_intervalos(cartao)
        self.assertEqual([previsao[q][1] for q in range(4)],
                         ["10 min", "1 d", "1 d", "4 d"])
        # Previewing records nothing.
        self.assertEqual(
            self.banco.obter_flashcard(cartao["id"])["estado"], "novo")
        # Mature card: intervals grow with quality.
        self.banco.registrar_revisao(cartao["id"], 3)
        self.banco.registrar_revisao(cartao["id"], 2)
        maduro = self.banco.obter_flashcard(cartao["id"])
        previsao = self.banco.previsao_intervalos(maduro)
        self.assertLess(previsao[1][0], previsao[2][0])
        self.assertLess(previsao[2][0], previsao[3][0])
        self.assertEqual(self.banco.rotulo_intervalo(45), "1,5 meses")
        self.assertEqual(self.banco.rotulo_intervalo(400), "1,1 ano")

    def test_importar_frente_verso(self):
        ids = self.semear()
        resultado = self.banco.importar_flashcards(
            "eat?;ate\n\n drink? ; drank \nsem separador\nsó frente;\n"
            "go?;went\ntab\taqui",
            baralho_id=ids["baralho"])
        self.assertEqual(resultado["criados"], 3)
        self.assertEqual(resultado["ignorados"], 2)
        self.assertEqual(resultado["duplicados"], 1)
        pares, ignoradas = Banco.interpretar_importacao("a;b;c")
        self.assertEqual(pares, [("a", "b;c")])
        self.assertEqual(ignoradas, 0)

    def test_editar_excluir_baralho_e_cartao(self):
        ids = self.semear()
        self.banco.atualizar_baralho(ids["baralho"], nome="Verbos",
                                     descricao="passado")
        baralho = self.banco.obter_baralho(ids["baralho"])
        self.assertEqual((baralho["nome"], baralho["descricao"]),
                         ("Verbos", "passado"))
        cartao = self.banco.listar_flashcards()[0]
        self.banco.atualizar_flashcard(cartao["id"], pergunta="go → ?")
        self.assertEqual(
            self.banco.obter_flashcard(cartao["id"])["pergunta"], "go → ?")
        # Deleting a deck keeping cards: they become loose.
        self.banco.excluir_baralho(ids["baralho"])
        self.assertEqual(len(self.banco.listar_flashcards()), 4)
        self.assertTrue(all(c["baralho_id"] is None
                            for c in self.banco.listar_flashcards()))


class TestFocoBanco(BancoTemporario):
    def test_config_foco_persiste_e_limita(self):
        self.banco.salvar_config_foco(
            foco_minutos=50, pausa_minutos=10, pausa_longa_minutos=20,
            ciclos_ate_pausa_longa=3, ruido="rosa", ruido_volume=0.7,
            auto_pausa=True, meta_minutos=90)
        cfg = self.banco.config_foco()
        self.assertEqual((cfg["foco_minutos"], cfg["pausa_minutos"],
                          cfg["pausa_longa_minutos"],
                          cfg["ciclos_ate_pausa_longa"]),
                         (50, 10, 20, 3))
        self.assertEqual((cfg["ruido"], cfg["auto_pausa"],
                          cfg["meta_minutos"]), ("rosa", True, 90))
        self.banco.salvar_config_foco(foco_minutos=99999, ruido="x")
        self.assertEqual(self.banco.config_foco()["foco_minutos"], 480)
        self.assertEqual(self.banco.config_foco()["ruido"], "rosa")

    def test_maquina_de_fases_e_presets(self):
        cfg = self.banco.config_foco()
        self.assertEqual(foco.PRESETS, [("Revisão", 15, 3),
                                        ("Clássico", 25, 5),
                                        ("Estudo", 50, 10),
                                        ("Profundo", 90, 20)])
        self.assertEqual(foco.duracao_fase(cfg, "foco"), 25 * 60)
        self.assertEqual(foco.proxima_fase("foco", 1, cfg), ("pausa", 1))
        self.assertEqual(foco.proxima_fase("pausa", 1, cfg), ("foco", 2))
        self.assertEqual(foco.proxima_fase("foco", 4, cfg),
                         ("pausa_longa", 4))
        self.assertEqual(foco.proxima_fase("pausa_longa", 4, cfg),
                         ("foco", 1))
        self.assertEqual(foco.formatar_relogio(3661), "1:01:01")
        self.assertEqual(foco.formatar_relogio(90), "01:30")

    def test_heatmap_e_historico(self):
        ids = self.semear()
        self.banco.registrar_sessao_foco(
            1800, materia_id=ids["ingles"],
            inicio=(self.hoje - timedelta(days=2)).isoformat()
            + "T10:00:00")
        dias = self.banco.minutos_foco_por_dia(84)
        self.assertEqual(len(dias), 84)
        self.assertEqual(dias[-1]["minutos"], 25)
        self.assertEqual(dias[-3]["minutos"], 30)
        sessoes = self.banco.sessoes_foco_detalhadas(
            materia_id=ids["ingles"])
        self.assertEqual(len(sessoes), 2)
        self.assertEqual(sessoes[0]["materia_nome"], "Inglês")


class TestAudio(unittest.TestCase):
    def test_sino_e_ruido_wav_validos(self):
        for dados in (audio.gerar_sino(), audio.gerar_ruido("branco"),
                      audio.gerar_ruido("rosa"),
                      audio.gerar_ruido("marrom")):
            with wave.open(io.BytesIO(dados)) as arquivo:
                self.assertEqual(arquivo.getnchannels(), 1)
                self.assertEqual(arquivo.getframerate(), audio.TAXA)
                self.assertGreater(arquivo.getnframes(), audio.TAXA)
        # Deterministic and cached.
        self.assertIs(audio.gerar_ruido("rosa"), audio.gerar_ruido("rosa"))

    def test_servico_sem_pagina_e_noop(self):
        servico = audio.ServicoAudio(None, None)
        self.assertFalse(servico.disponivel)
        servico.avisar_fim()          # does not break
        servico.iniciar_ruido("rosa")
        servico.parar_ruido()
        self.assertEqual(servico.ruido_atual, "nenhum")

    def test_servico_registra_na_pagina(self):
        page = PaginaFalsa()
        servico = audio.ServicoAudio(page, None)
        # flet-audio installed in the environment: bell+noise+haptic.
        self.assertTrue(servico.disponivel)
        self.assertGreaterEqual(len(page.services), 2)


class TestNotasBanco(BancoTemporario):
    def test_busca_tags_fixar_arquivar(self):
        self.semear()
        self.assertEqual(len(self.banco.buscar_notas("verbos")), 1)
        self.assertEqual(len(self.banco.buscar_notas(tag="resumo")), 1)
        self.assertEqual(self.banco.listar_tags_notas(),
                         ["inglês", "resumo"])
        nota = self.banco.listar_notas()[0]
        self.assertEqual(nota["titulo"], "Resumo verbos")  # pinned 1st
        self.banco.atualizar_nota_campos(nota["id"], arquivada=True)
        self.assertEqual(len(self.banco.listar_notas()), 1)
        self.assertEqual(len(self.banco.listar_notas(
            incluir_arquivadas=True)), 2)

    def test_templates_nota_e_materia(self):
        for chave in ("resumo_aula", "erros_prova", "lista",
                      "plano_estudo"):
            self.assertIn(chave, templates.NOTAS_MODELO)
        materia = templates.aplicar_materia_modelo(self.banco, "ingles")
        resumo = self.banco.resumo_materia(materia)
        self.assertEqual(resumo["baralhos"], 1)
        self.assertEqual(resumo["cartoes"], 20)
        self.assertEqual(resumo["notas"], 1)
        # Applying again does not duplicate.
        templates.aplicar_materia_modelo(self.banco, "ingles")
        self.assertEqual(self.banco.resumo_materia(materia)["cartoes"], 20)
        self.assertEqual(len(self.banco.listar_materias()), 1)


class TestEstatisticas(BancoTemporario):
    def test_semana(self):
        ids = self.semear()
        tarefa = self.banco.criar_tarefa("Feita hoje")
        self.banco.alternar_tarefa(tarefa, True)
        cartao = self.banco.listar_flashcards()[0]
        self.banco.registrar_revisao(cartao["id"], 2)
        habito = self.banco.criar_habito("Água")
        self.banco.registrar_habito(habito, 1, self.hoje)
        stats = self.banco.estatisticas_semana()
        self.assertEqual(stats["tarefas_concluidas"], 1)
        self.assertEqual(stats["minutos_foco"], 25)
        self.assertEqual(stats["revisoes"], 1)
        self.assertEqual(stats["habitos_checkins"], 1)
        self.assertEqual(len(stats["por_dia"]), 7)
        self.assertEqual(stats["por_dia"][-1]["foco_minutos"], 25)
        self.assertTrue(ids)
        cartao_semana = estatisticas.cartao_semana(self.banco)
        self.assertIn("SUA SEMANA", textos(cartao_semana))


class TestIAFase3(BancoTemporario):
    def test_ferramentas_novas_executam(self):
        ferramentas = registro(self.banco)
        ferramentas["criar_baralho"]["executar"](
            nome="Inglês", materia="Inglês")
        ferramentas["criar_flashcard"]["executar"](
            pergunta="go?", resposta="went", baralho="Inglês")
        ferramentas["criar_nota"]["executar"](
            titulo="Resumo", conteudo="x", materia="Inglês",
            tags="resumo")
        ferramentas["criar_tarefa"]["executar"](
            titulo="Estudar", materia="Inglês")
        baralhos = ferramentas["listar_baralhos"]["executar"]()
        self.assertEqual(baralhos[0]["total"], 1)
        self.assertEqual(len(ferramentas["listar_materias"]
                             ["executar"]()), 1)
        resumo = ferramentas["resumo_semana"]["executar"]()
        self.assertIn("fila_revisao_hoje", resumo)
        # No key/config in the tools.
        self.banco.salvar_config("ia_chave", "segredo-123")
        self.assertNotIn("segredo-123", str(resumo) + str(baralhos))

    def test_gerar_resumo_e_chave_fora_da_url(self):
        with patch.object(ia, "perguntar",
                          return_value="Fotossíntese\n## Resumo\nPlantas."):
            titulo, corpo = ia.gerar_resumo("gemini", "chave", "tema")
        self.assertEqual(titulo, "Fotossíntese")
        self.assertIn("## Resumo", corpo)
        fonte = (os.path.join(os.path.dirname(__file__), "..", "src",
                              "app", "ia.py"))
        with open(fonte, encoding="utf-8") as arquivo:
            codigo = arquivo.read()
        self.assertIn("x-goog-api-key", codigo)
        self.assertNotIn("?key=", codigo)

    def test_erro_nao_ecoa_chave(self):
        with patch.object(ia, "_post_json",
                          side_effect=ia.ErroIA("falhou chave-secreta")):
            with self.assertRaises(ia.ErroIA) as contexto:
                ia.perguntar("gpt", "chave-secreta", "oi")
        self.assertNotIn("chave-secreta", str(contexto.exception))


class TestTelasFase3(BancoTemporario):
    def _todas(self, page, estado_app):
        nav, atu = (lambda r: None), (lambda: None)
        return {
            "flashcards": flashcards.tela_flashcards(
                page, self.banco, atu, estado_app.flashcards, nav),
            "flashcards_baralhos": flashcards.tela_flashcards(
                page, self.banco, atu, {"vista": "baralhos"}, nav),
            "flashcards_detalhe": flashcards.tela_flashcards(
                page, self.banco, atu,
                {"vista": "baralho", "baralho_id": 1}, nav),
            "foco": foco.tela_pomodoro(
                page, self.banco, atu, None, estado_app.pomodoro,
                None, nav),
            "notas": notas.tela_notas(page, self.banco, atu,
                                      estado_app.notas, nav),
            "notas_editor": notas.tela_notas(
                page, self.banco, atu, {"editando_id": 1,
                                        "modo": "visualizar"}, nav),
            "materias": materias.tela_materias(
                page, self.banco, atu, nav, estado_app.materias,
                estado_app),
            "materia_detalhe": materias.tela_materias(
                page, self.banco, atu, nav, {"detalhe_id": 1},
                estado_app),
            "ia": assistente.tela_ia(page, self.banco, atu, nav,
                                     estado_app.ia),
            "hub_estudar": telas.tela_estudar(page, self.banco, nav),
            "hub_vida": telas.tela_vida(page, self.banco, nav),
            "views_flashcards": views.tela_flashcards(
                page, self.banco, atu, {}),
            "views_pomodoro": views.tela_pomodoro(page, self.banco, atu),
            "views_notas": views.tela_notas(page, self.banco, atu),
            "views_ia": views.tela_ia(page, self.banco, atu),
        }

    def test_telas_com_dados_celular_e_tablet(self):
        self.semear()
        for largura, altura in ((390, 844), (1280, 800)):
            page = PaginaFalsa(largura, altura)
            estado_app = EstadoApp()
            for nome, tela in self._todas(page, estado_app).items():
                self.assertTrue(tela.controls,
                                f"{nome} {largura}x{altura}")
                for controle in arvore(tela):
                    if isinstance(controle, ft.Row) and controle.wrap:
                        for filho in controle.controls:
                            self.assertFalse(
                                getattr(filho, "expand", None),
                                f"{nome}: Row(wrap) com filho expand")

    def test_telas_vazias(self):
        for largura, altura in ((390, 844), (1280, 800)):
            page = PaginaFalsa(largura, altura)
            estado_app = EstadoApp()
            for nome, tela in self._todas(page, estado_app).items():
                self.assertTrue(tela.controls, nome)
        # Flashcards empty state offers template decks.
        page = PaginaFalsa()
        tela = flashcards.tela_flashcards(page, self.banco,
                                          lambda: None, {"vista": "baralhos"})
        rotulos = textos(tela)
        self.assertTrue(any("verbos irregulares" in r for r in rotulos))

    def test_revisao_quatro_botoes_com_intervalo(self):
        self.semear()
        page = PaginaFalsa()
        estado = {}
        tela = flashcards.tela_flashcards(page, self.banco,
                                          lambda: None, estado)
        # Large card with a defined height (no gray block).
        alturas = [c.min_height for c in arvore(tela)
                   if isinstance(c, ft.Container) and c.min_height]
        self.assertIn(280, alturas)
        # Flip by tapping the button and check the 4 buttons + intervals.
        botoes = [c for c in arvore(tela)
                  if isinstance(c, ft.FilledButton)]
        virar = next(b for b in botoes
                     if isinstance(b.content, str)
                     and "Virar" in b.content)
        virar.on_click(None)
        # The area redraws in the same control: re-read the tree.
        rotulos = textos(tela)
        for esperado in ("De novo", "Difícil", "Bom", "Fácil",
                         "10 min", "1 d", "4 d"):
            self.assertIn(esperado, rotulos)
        # Answering Good schedules and advances the session.
        botoes = [c for c in arvore(tela)
                  if isinstance(c, ft.FilledButton)
                  and not isinstance(c.content, str)]
        self.assertEqual(len(botoes), 4)
        botoes[2].on_click(None)  # Good
        self.assertEqual(estado["revisados"], 1)
        self.assertEqual(estado["indice"], 1)

    def test_editor_nota_markdown_e_autosave(self):
        self.semear()
        page = PaginaFalsa()
        tela = notas.tela_notas(page, self.banco, lambda: None,
                                {"editando_id": 1, "modo": "visualizar"})
        markdowns = [c for c in arvore(tela)
                     if isinstance(c, ft.Markdown)]
        self.assertEqual(len(markdowns), 1)
        self.assertIn("Verbos", markdowns[0].value)
        tela = notas.tela_notas(page, self.banco, lambda: None,
                                {"editando_id": 1, "modo": "editar"})
        campos = [c for c in arvore(tela)
                  if isinstance(c, ft.TextField)]
        corpo = next(c for c in campos if "Verbos" in (c.value or ""))
        corpo.value = "## Novo conteúdo"
        corpo.on_change(None)  # typing schedules autosave
        import time
        time.sleep(1.4)
        self.assertEqual(self.banco.obter_nota(1)["conteudo"],
                         "## Novo conteúdo")

    def test_foco_presets_e_roda_duracao(self):
        self.semear()
        page = PaginaFalsa()
        tela = foco.tela_pomodoro(page, self.banco, lambda: None,
                                  None, {}, None)
        rotulos = textos(tela)
        for esperado in ("Revisão 15/3", "Clássico 25/5", "Estudo 50/10",
                         "Profundo 90/20", "DIAS FOCADOS",
                         "HISTÓRICO DE SESSÕES"):
            self.assertIn(esperado, rotulos)
        seletores.abrir_roda_duracao(page, 90, lambda m: None)
        rodas = [c for c in arvore(page.dialogos[-1])
                 if isinstance(c, ft.CupertinoPicker)]
        self.assertEqual(len(rodas), 2)
        self.assertEqual(rodas[0].selected_index, 1)   # 1 h
        self.assertEqual(rodas[1].selected_index, 30)  # 30 min


if __name__ == "__main__":
    unittest.main()
