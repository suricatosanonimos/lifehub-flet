"""Review regressions: AI (model/error/timeout), Pomodoro (light
tick and phase end with a deleted task), notes autosave, backup
on screen, noise off the UI and AI listing ceiling.
"""

import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import assistente, audio, foco, ia, notas, telas  # noqa: E402
from app.db import Banco  # noqa: E402
from app.tools import LIMITE_LISTAGEM, registro  # noqa: E402


class PaginaFalsa:
    width = 390
    height = 844
    theme_mode = None

    def __init__(self):
        self.services = []
        self.dialogos = []
        self.atualizacoes = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self, *controles):
        self.atualizacoes.append(controles)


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


def achar(tela, tipo, texto):
    for controle in arvore(tela):
        if isinstance(controle, tipo) and \
                getattr(controle, "content", None) == texto:
            return controle
    return None


class BaseBanco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.page = PaginaFalsa()

    def tearDown(self):
        self.banco.conexao.close()
        self.tmp.cleanup()


def erro_http(codigo, corpo=b'{"error": {"message": "detalhe cru"}}'):
    return urllib.error.HTTPError(
        "https://exemplo.invalid", codigo, "erro", {}, io.BytesIO(corpo))


class TestModeloIA(unittest.TestCase):
    def test_modelo_padrao_novo(self):
        self.assertEqual(ia.MODELOS["gemini"], "gemini-3.8-flash")
        self.assertEqual(ia.MODELOS["gpt"], "gpt-6-luna")

    def test_normalizar_modelo(self):
        self.assertEqual(ia.normalizar_modelo("gemini", ""),
                         "gemini-3.8-flash")
        self.assertEqual(
            ia.normalizar_modelo("gemini", "models/gemini-3.8-flash"),
            "gemini-3.8-flash")
        self.assertEqual(ia.normalizar_modelo("gpt", " meu-modelo.1 "),
                         "meu-modelo.1")
        with self.assertRaises(ia.ErroIA):
            ia.normalizar_modelo("gemini", "modelo com espaço")

    def test_404_vira_mensagem_clara_sem_json_cru(self):
        with patch("urllib.request.urlopen",
                   side_effect=erro_http(404)):
            with self.assertRaises(ia.ErroIA) as ctx:
                ia.perguntar("gemini", "chave-fake", "oi")
        mensagem = str(ctx.exception)
        self.assertIn("gemini-3.8-flash", mensagem)
        self.assertIn("não foi encontrado", mensagem)
        self.assertIn("Configurações", mensagem)
        self.assertNotIn("detalhe cru", mensagem)
        self.assertNotIn("{", mensagem)

    def test_erros_http_conhecidos(self):
        for codigo, trecho in ((401, "chave"), (429, "Limite"),
                               (503, "problema")):
            with patch("urllib.request.urlopen",
                       side_effect=erro_http(codigo)):
                with self.assertRaises(ia.ErroIA) as ctx:
                    ia.perguntar("gpt", "chave-fake", "oi")
            self.assertIn(trecho, str(ctx.exception))

    def test_timeout_e_rede_viram_erro_claro(self):
        for falha in (socket.timeout("timed out"),
                      urllib.error.URLError(socket.timeout("timed out"))):
            with patch("urllib.request.urlopen", side_effect=falha):
                with self.assertRaises(ia.ErroIA) as ctx:
                    ia.perguntar("gemini", "chave-fake", "oi")
            self.assertIn("demorou demais", str(ctx.exception))
        with patch("urllib.request.urlopen",
                   side_effect=urllib.error.URLError("sem rota")):
            with self.assertRaises(ia.ErroIA) as ctx:
                ia.perguntar("gemini", "chave-fake", "oi")
        self.assertIn("Sem conexão", str(ctx.exception))

    def test_formato_inesperado_nao_quebra(self):
        class Resposta:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b"isto nao e json"

        with patch("urllib.request.urlopen", return_value=Resposta()):
            with self.assertRaises(ia.ErroIA):
                ia.perguntar("gemini", "chave-fake", "oi")
        # Valid JSON, but no candidates (blocked response).
        with patch.object(ia, "_post_json", return_value={"candidates": []}):
            with self.assertRaises(ia.ErroIA):
                ia.perguntar("gemini", "chave-fake", "oi")


class TestAssistenteNaoTrava(unittest.TestCase):
    def test_timeout_libera_a_tela_e_ignora_resultado_tardio(self):
        estado = {"ocupado": False}
        terminou = []

        def trabalho_lento():
            time.sleep(0.4)
            return "tarde demais"

        assistente._executar_ia(
            PaginaFalsa(), estado, trabalho_lento,
            lambda r, e: terminou.append((r, e)), timeout=0.05)
        self.assertTrue(estado["ocupado"])
        prazo = time.time() + 2
        while estado["ocupado"] and time.time() < prazo:
            time.sleep(0.01)
        self.assertFalse(estado["ocupado"])
        self.assertEqual(len(terminou), 1)
        self.assertIn("demorou demais", str(terminou[0][1]))
        time.sleep(0.5)  # late result does not call again
        self.assertEqual(len(terminou), 1)
        self.assertFalse(estado["ocupado"])

    def test_erro_e_excecao_ao_salvar_liberam_a_tela(self):
        for trabalho, ao_terminar in (
                (lambda: (_ for _ in ()).throw(ia.ErroIA("404")),
                 lambda r, e: None),
                (lambda: "ok",
                 lambda r, e: (_ for _ in ()).throw(RuntimeError("db")))):
            estado = {"ocupado": False}
            pronto = threading.Event()

            def redesenhar():
                pronto.set()

            assistente._executar_ia(PaginaFalsa(), estado, trabalho,
                                    ao_terminar, redesenhar, timeout=5)
            self.assertTrue(pronto.wait(2))
            self.assertFalse(estado["ocupado"])

    def test_limpar_conversa_pede_confirmacao(self):
        with tempfile.TemporaryDirectory() as pasta:
            banco = Banco(os.path.join(pasta, "t.db"))
            banco.salvar_config("ia_chave", "chave-fake")
            estado = {"historico": [("Você", "oi"), ("IA", "olá")],
                      "ocupado": False}
            page = PaginaFalsa()
            tela = assistente.tela_ia(page, banco, lambda: None,
                                      estado=estado)
            botao = achar(tela, ft.TextButton, "Limpar conversa")
            self.assertIsNotNone(botao)
            botao.on_click(None)
            self.assertEqual(len(estado["historico"]), 2)  # not yet
            self.assertEqual(len(page.dialogos), 1)
            confirmar = achar(page.dialogos[0], ft.FilledButton, "Limpar")
            confirmar.on_click(None)
            self.assertEqual(estado["historico"], [])
            banco.conexao.close()


class AudioFalso:
    ruido_atual = "nenhum"

    def __init__(self):
        self.avisos = 0
        self.paradas = 0

    def parar_ruido(self):
        self.paradas += 1

    def iniciar_ruido(self, tipo, volume=0.5):
        self.ruido_atual = tipo

    def ajustar_volume_ruido(self, volume):
        pass

    def avisar_fim(self, som=True, vibracao=True):
        self.avisos += 1


class ServicoFalso:
    def __init__(self):
        self.agendados = []
        self.cancelados = 0

    def agendar_fim_pomodoro(self, segundos, fase):
        self.agendados.append((segundos, fase))

    def cancelar_fim_pomodoro(self):
        self.cancelados += 1


class TestPomodoro(BaseBanco):
    def test_fim_de_fase_com_tarefa_excluida_durante_o_foco(self):
        tarefa_id = self.banco.criar_tarefa("Estudar biologia")
        estado = {"fase": "foco", "ciclo": 1, "rodando": False,
                  "restante": 1, "tarefa_id": tarefa_id,
                  "foco_na_sessao": 120,
                  "inicio_sessao": "2026-12-22T10:00:00"}
        audio_falso, servico = AudioFalso(), ServicoFalso()
        tela = foco.tela_pomodoro(self.page, self.banco, lambda: None,
                                  servico, estado, audio_falso)
        iniciar = achar(tela, ft.FilledButton, "Continuar")
        self.assertIsNotNone(iniciar)
        iniciar.on_click(None)
        self.assertTrue(estado["rodando"])
        # Delete the associated task MID-focus (another tab).
        self.banco.excluir_tarefa(tarefa_id)
        prazo = time.time() + 5
        while estado["fase"] == "foco" and time.time() < prazo:
            time.sleep(0.05)
        self.assertEqual(estado["fase"], "pausa")       # phase switched
        self.assertFalse(estado["rodando"])
        self.assertEqual(audio_falso.avisos, 1)         # bell rang
        self.assertGreaterEqual(servico.cancelados, 1)
        self.assertTrue(self.page.dialogos)             # notification
        sessoes = self.banco.listar_sessoes_foco()
        self.assertEqual(len(sessoes), 1)               # session saved
        self.assertIsNone(sessoes[0]["tarefa_id"])      # without the deleted one
        self.assertGreaterEqual(sessoes[0]["duracao_segundos"], 120)

    def test_salvar_sessao_com_materia_excluida(self):
        materia_id = self.banco.criar_materia("História")
        self.banco.excluir_materia(materia_id)
        estado = {"foco_na_sessao": 600, "tarefa_id": None,
                  "materia_id": materia_id, "inicio_sessao": ""}
        self.assertTrue(foco.salvar_sessao_foco(self.banco, estado,
                                                concluida=True))
        sessoes = self.banco.listar_sessoes_foco()
        self.assertEqual(len(sessoes), 1)
        self.assertIsNone(sessoes[0]["materia_id"])

    def test_tick_so_atualiza_relogio_e_anel_sem_consultar_banco(self):
        estado = {"fase": "foco", "ciclo": 1, "rodando": True,
                  "deadline": time.time() + 90, "restante": 90}
        foco.tela_pomodoro(self.page, self.banco, lambda: None,
                           ServicoFalso(), estado, AudioFalso())

        class ControleFalso:
            def __init__(self, value):
                self.value = value
                self.page = object()  # mounted on the page

        relogio, anel = ControleFalso(""), ControleFalso(0)
        estado["_relogio"], estado["_anel"] = relogio, anel
        estado["_total_fase"] = 100
        with patch.object(self.banco, "config_foco",
                          side_effect=AssertionError("consultou")), \
                patch.object(self.banco, "listar_tarefas",
                             side_effect=AssertionError("consultou")):
            estado["_tick"]()
        self.assertIn(relogio.value, ("01:30", "01:29"))
        self.assertAlmostEqual(anel.value, 0.9, delta=0.02)
        self.assertEqual(self.page.atualizacoes[-1], (relogio, anel))
        # On another tab (control off-page): update nothing.
        class ForaDaPagina:
            value = "x"

            @property
            def page(self):
                raise RuntimeError("fora da página")

        estado["_relogio"] = ForaDaPagina()
        antes = len(self.page.atualizacoes)
        estado["_tick"]()
        self.assertEqual(len(self.page.atualizacoes), antes)


class TestAutosaveNotas(unittest.TestCase):
    def test_gravacao_vencida_nao_sobrescreve_edicao_nova(self):
        autosave = notas.AutosaveNota(atraso=0.05)
        gravado = []
        autosave.agendar(lambda: gravado.append("velho"))
        autosave.agendar(lambda: gravado.append("novo"))
        time.sleep(0.25)
        self.assertEqual(gravado, ["novo"])

    def test_gravacao_lenta_nao_sobrescreve_a_que_veio_depois(self):
        autosave = notas.AutosaveNota(atraso=0.01)
        banco_falso = {"texto": ""}

        def gravar_velho():
            time.sleep(0.2)
            banco_falso["texto"] = "velho"

        autosave.agendar(gravar_velho)
        time.sleep(0.05)  # old write already started (slow)
        ok = autosave.agora(
            lambda: banco_falso.update(texto="novo"))
        self.assertTrue(ok)
        self.assertEqual(banco_falso["texto"], "novo")

    def test_falha_de_autosave_e_reportada(self):
        autosave = notas.AutosaveNota(atraso=0.01)
        erros = []
        ok = autosave.agora(
            lambda: (_ for _ in ()).throw(RuntimeError("disco cheio")),
            ao_terminar=erros.append)
        self.assertFalse(ok)
        self.assertEqual(len(erros), 1)
        self.assertIn("disco cheio", str(erros[0]))


class TestNotasBusca(BaseBanco):
    def test_busca_ao_digitar_com_dica(self):
        self.banco.criar_nota("Fotossíntese", "clorofila")
        self.banco.criar_nota("Revolução Francesa", "1789")
        estado = {}
        tela = notas.tela_notas(self.page, self.banco, lambda: None,
                                estado)
        campo = next(c for c in arvore(tela)
                     if isinstance(c, ft.TextField)
                     and c.label == "Buscar nas notas")
        self.assertIn("ao digitar", campo.hint_text)
        campo.value = "foto"
        campo.on_change(None)
        prazo = time.time() + 3
        while estado.get("busca") != "foto" and time.time() < prazo:
            time.sleep(0.02)
        self.assertEqual(estado["busca"], "foto")
        textos = [c.value for c in arvore(tela)
                  if isinstance(c, ft.Text) and c.value]
        self.assertIn("Fotossíntese", textos)
        self.assertNotIn("Revolução Francesa", textos)


class TestBackupNaTela(BaseBanco):
    def test_contagem_de_registros(self):
        pacote = {"formato": "lifehub-backup",
                  "dados": {"tarefas": [{}, {}], "notas": [{}],
                            "config": []}}
        self.assertEqual(
            telas._contar_registros_backup(json.dumps(pacote)), 3)
        with self.assertRaises(ValueError):
            telas._contar_registros_backup("{não é json")
        with self.assertRaises(ValueError):
            telas._contar_registros_backup('{"formato": "outro"}')

    def test_file_picker_nao_acumula(self):
        primeiro = telas._file_picker(self.page)
        for _ in range(3):
            self.assertIs(telas._file_picker(self.page), primeiro)
        self.assertEqual(len(self.page.services), 1)

    def test_config_ia_salva_modelo_editado(self):
        tela = telas.tela_config_ia(self.page, self.banco, lambda: None)
        campo = next(c for c in arvore(tela)
                     if isinstance(c, ft.TextField)
                     and c.label.startswith("Modelo"))
        self.assertIn("gemini-3.8-flash", campo.hint_text)
        campo.value = "models/meu-modelo-novo"
        salvar = achar(tela, ft.FilledButton, "Salvar configuração")
        salvar.on_click(None)
        self.assertEqual(self.banco.obter_config("ia_modelo_gemini"),
                         "meu-modelo-novo")
        # Invalid model does not save and warns in the field.
        campo.value = "modelo com espaço"
        salvar.on_click(None)
        self.assertEqual(self.banco.obter_config("ia_modelo_gemini"),
                         "meu-modelo-novo")
        self.assertTrue(campo.error)

    def test_sobre_mostra_instagram_e_github_clicaveis(self):
        tela = telas.tela_config_sobre(self.page, self.banco)
        botoes = [c for c in arvore(tela)
                  if isinstance(c, ft.OutlinedButton)]
        rotulos = [b.content for b in botoes]
        self.assertTrue(any("@suricatos_anonimos" in r for r in rotulos))
        self.assertTrue(any("suricatosanonimos" in r for r in rotulos))
        urls = [b.url for b in botoes]
        self.assertIn("https://www.instagram.com/suricatos_anonimos/",
                      urls)
        self.assertIn(
            "https://github.com/suricatosanonimos/lifehub-flet", urls)


class TestAudioForaDaUI(unittest.TestCase):
    def test_ruido_gera_em_thread_e_parar_invalida(self):
        page = PaginaFalsa()
        servico = audio.ServicoAudio(page, None)
        self.assertTrue(servico.disponivel)
        audio._cache.pop("ruido_rosa", None)
        def geracao_lenta(tipo):
            time.sleep(0.3)
            return b"wav-falso"
        with patch.object(audio, "gerar_ruido", geracao_lenta):
            inicio = time.time()
            servico.iniciar_ruido("rosa")
            self.assertLess(time.time() - inicio, 0.15)  # did not freeze
            servico.parar_ruido()  # before finishing generating
            time.sleep(0.5)
        self.assertEqual(servico.ruido_atual, "nenhum")
        self.assertIsNone(servico._ruido.src)  # stale request does not play


class TestToolsTeto(BaseBanco):
    def test_listagens_tem_teto(self):
        for i in range(LIMITE_LISTAGEM + 5):
            self.banco.criar_tarefa(f"Tarefa {i}")
            self.banco.criar_nota(f"Nota {i}", "x")
        ferramentas = registro(self.banco)
        self.assertEqual(
            len(ferramentas["listar_tarefas"]["executar"]()),
            LIMITE_LISTAGEM)
        self.assertEqual(
            len(ferramentas["listar_notas"]["executar"]()),
            LIMITE_LISTAGEM)


if __name__ == "__main__":
    unittest.main()
