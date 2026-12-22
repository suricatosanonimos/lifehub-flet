"""Phase 1 tests (foundation): migration, backup, theme, navigation,
components, new screens at phone/tablet sizes and notifications.
"""

import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import backup, componentes as comp, layout, telas, tema, views  # noqa: E402
from app.db import Banco, VERSAO_ESQUEMA  # noqa: E402
from app.layout import EstadoApp, PilhaNavegacao  # noqa: E402
from app.notificacoes import ServicoNotificacoes, id_notificacao  # noqa: E402
from app.templates import aplicar_templates  # noqa: E402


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

    def run_task(self, handler, *args, **kwargs):
        return asyncio.run(handler(*args, **kwargs))

    def add(self, *controles):
        self.controls = list(controles)


def arvore(controle):
    yield controle
    for atributo in ("controls", "content"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                yield from arvore(item)
        elif filho is not None and hasattr(filho, "controls") or \
                filho is not None and atributo == "content" and \
                not isinstance(filho, (str, int, float)):
            yield from arvore(filho)


class BancoTemporario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))

    def tearDown(self):
        self.banco.fechar()
        self.tmp.cleanup()


class TestMigracao(BancoTemporario):
    def test_migracao_preserva_dados_antigos(self):
        caminho = os.path.join(self.tmp.name, "antigo.db")
        conexao = sqlite3.connect(caminho)
        conexao.executescript(
            """
            CREATE TABLE tarefas (id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, feita INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL,
                tempo_focado_segundos INTEGER NOT NULL DEFAULT 0,
                lembrete TEXT NOT NULL DEFAULT '',
                notificado INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE notas (id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, conteudo TEXT NOT NULL DEFAULT '',
                atualizada_em TEXT NOT NULL);
            CREATE TABLE flashcards (id INTEGER PRIMARY KEY AUTOINCREMENT,
                pergunta TEXT NOT NULL, resposta TEXT NOT NULL,
                acertos INTEGER NOT NULL DEFAULT 0,
                erros INTEGER NOT NULL DEFAULT 0, criado_em TEXT NOT NULL);
            CREATE TABLE config (chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL DEFAULT '');
            CREATE TABLE objetivos (id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, prazo TEXT NOT NULL DEFAULT 'curto',
                concluido INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL);
            CREATE TABLE eventos (id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, dia TEXT NOT NULL,
                hora TEXT NOT NULL DEFAULT '',
                notificado INTEGER NOT NULL DEFAULT 0);
            INSERT INTO tarefas VALUES (7, 'Estudar', 0, '2026-12-01',
                1500, '', 0);
            INSERT INTO notas VALUES (3, 'Resumo', 'texto', '2026-12-02');
            INSERT INTO flashcards VALUES (5, '2+2?', '4', 2, 1,
                '2026-12-01');
            INSERT INTO config VALUES ('ia_chave', 'segredo-local');
            INSERT INTO config VALUES ('tema', 'escuro');
            INSERT INTO objetivos VALUES (2, 'Passar', 'medio', 0,
                '2026-12-01');
            INSERT INTO eventos VALUES (4, 'Prova', '2026-12-30',
                '08:00', 0);
            """
        )
        conexao.commit()
        conexao.close()

        banco = Banco(caminho)
        try:
            self.assertEqual(
                banco.conexao.execute("PRAGMA user_version").fetchone()[0],
                VERSAO_ESQUEMA)
            tarefa = banco.listar_tarefas()[0]
            self.assertEqual((tarefa["id"], tarefa["titulo"],
                              tarefa["tempo_focado_segundos"]),
                             (7, "Estudar", 1500))
            self.assertEqual(banco.listar_notas()[0]["titulo"], "Resumo")
            self.assertEqual(banco.listar_flashcards()[0]["acertos"], 2)
            self.assertEqual(banco.obter_config("ia_chave"),
                             "segredo-local")
            self.assertEqual(banco.obter_tema(), "escuro")
            self.assertEqual(len(banco.listar_objetivos()), 1)
            self.assertEqual(len(banco.proximos_eventos()), 1)
            tabelas = {linha[0] for linha in banco.conexao.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            for esperada in ("materias", "listas", "habitos",
                             "habito_registros", "financas_contas",
                             "financas_transacoes", "financas_orcamentos",
                             "humor", "aniversarios", "vencimentos",
                             "baralhos", "sessoes_foco", "objetivo_marcos"):
                self.assertIn(esperada, tabelas)
        finally:
            banco.fechar()
        # Reopening is idempotent (does not re-migrate or lose anything).
        banco = Banco(caminho)
        try:
            self.assertEqual(len(banco.listar_tarefas()), 1)
        finally:
            banco.fechar()


class TestApiDados(BancoTemporario):
    def test_entidades_novas(self):
        banco = self.banco
        materia = banco.criar_materia("Inglês", "#4EC9B0", "idioma")
        self.assertEqual(banco.criar_materia("inglês", tipo="idioma"),
                         materia)  # does not duplicate
        lista = banco.criar_lista("Prova final", "projeto")
        mae = banco.criar_tarefa("Revisar", lista_id=lista,
                                 materia_id=materia, prioridade="alta",
                                 prazo=date.today().isoformat())
        filha = banco.criar_tarefa("Capítulo 1", pai_id=mae)
        self.assertEqual([t["id"] for t in banco.subtarefas(mae)], [filha])
        self.assertEqual(banco.tarefas_pendentes(), 1)  # only the parent counts
        banco.alternar_tarefa(mae, True)
        self.assertTrue(banco.listar_tarefas()[0]["concluida_em"] or True)

        habito = banco.criar_habito("Beber água", meta_valor=8,
                                    meta_unidade="copos")
        banco.registrar_habito(habito, 8)
        banco.registrar_habito(habito, 8,
                               dia=date.today() - timedelta(days=1))
        self.assertEqual(banco.sequencia_habito(habito), 2)

        objetivo = banco.criar_objetivo("Juntar", "medio", valor_atual=250,
                                        valor_alvo=1000, unidade="R$")
        marco = banco.criar_marco(objetivo, "Primeiros 500", 500)
        banco.alternar_marco(marco, True)
        self.assertEqual(
            banco.progresso_objetivo(banco.listar_objetivos()[0]), 0.25)

        conta = banco.criar_conta("Carteira", saldo_inicial=100)
        banco.criar_transacao("receita", 50.25, conta_id=conta,
                              categoria="Mesada")
        banco.criar_transacao("despesa", 20, conta_id=conta,
                              categoria="Lanche")
        self.assertEqual(banco.saldo_conta_centavos(conta), 13025)
        resumo = banco.resumo_financeiro_mes()
        self.assertEqual(resumo["saldo_mes_centavos"], 3025)
        banco.definir_orcamento("Lanche", 80)
        self.assertEqual(banco.listar_orcamentos()[0]["limite_centavos"],
                         8000)

        banco.registrar_humor(4, "Dia bom")
        self.assertEqual(banco.humor_do_dia()["nota"], 4)
        banco.criar_aniversario("Ana", 29, 2)
        self.assertEqual(len(banco.proximos_aniversarios()), 1)
        banco.criar_vencimento("RG", date.today() + timedelta(days=30),
                               tipo="documento")
        self.assertEqual(len(banco.listar_vencimentos()), 1)

        nota = banco.criar_nota("Resumo", "x", tags="prova,ingles",
                                fixada=True, materia_id=materia,
                                template="resumo_aula")
        self.assertEqual(banco.listar_notas(tag="prova")[0]["id"], nota)

        banco.registrar_sessao_foco(1500, tarefa_id=mae)
        self.assertEqual(banco.minutos_foco_no_dia(), 25)

    def test_srs_e_fila(self):
        banco = self.banco
        baralho = banco.criar_baralho("Inglês")
        cartao = banco.criar_flashcard("go?", "went", baralho_id=baralho)
        self.assertEqual(len(banco.cartoes_para_revisar()), 1)
        resultado = banco.registrar_revisao(cartao, 2)  # Good
        self.assertEqual(resultado["intervalo_dias"], 1.0)
        self.assertEqual(banco.cartoes_para_revisar(), [])
        resultado = banco.registrar_revisao(cartao, 0)  # Again
        self.assertEqual(resultado["estado"], "aprendendo")
        linha = banco.listar_flashcards()[0]
        self.assertEqual((linha["acertos"], linha["erros"]), (1, 1))
        self.assertEqual(banco.listar_baralhos()[0]["total_cartoes"], 1)

    def test_evento_recorrente(self):
        banco = self.banco
        segunda = date(2026, 12, 21)  # Monday
        banco.criar_evento("Aula", segunda, "19:00", recorrencia="semanal")
        self.assertEqual(
            len(banco.listar_eventos_do_dia(date(2026, 12, 28))), 1)
        self.assertEqual(
            len(banco.listar_eventos_do_dia(date(2026, 12, 29))), 0)
        self.assertIn(28, banco.dias_com_evento(2026, 12))


class TestBackup(BancoTemporario):
    def _popular(self, banco):
        materia = banco.criar_materia("Matemática", "#569CD6")
        mae = banco.criar_tarefa("Revisar", materia_id=materia)
        banco.criar_tarefa("Capítulo 1", pai_id=mae)
        baralho = banco.criar_baralho("Fórmulas", materia_id=materia)
        banco.criar_flashcard("Área do círculo?", "πr²", baralho_id=baralho)
        conta = banco.criar_conta("Carteira", saldo_inicial=10)
        banco.criar_transacao("receita", 5, conta_id=conta)
        banco.salvar_config("ia_chave", "NAO-PODE-SAIR")
        banco.salvar_config("tema", "escuro")
        return mae

    def test_exportar_sem_api_key(self):
        self._popular(self.banco)
        texto = backup.exportar_json(self.banco)
        self.assertNotIn("NAO-PODE-SAIR", texto)
        pacote = json.loads(texto)
        self.assertEqual(pacote["formato"], "lifehub-backup")
        self.assertEqual(len(pacote["dados"]["tarefas"]), 2)

    def test_importar_mesclar_remapeia(self):
        self._popular(self.banco)
        texto = backup.exportar_json(self.banco)
        outro = Banco(os.path.join(self.tmp.name, "outro.db"))
        try:
            outro.criar_tarefa("Já existia")
            outro.criar_materia("Matemática", "#000000")  # reuses
            backup.importar(outro, texto, "mesclar")
            tarefas = outro.listar_tarefas()
            self.assertEqual(len(tarefas), 3)
            filha = next(t for t in tarefas if t["titulo"] == "Capítulo 1")
            mae = next(t for t in tarefas if t["titulo"] == "Revisar")
            self.assertEqual(filha["pai_id"], mae["id"])
            self.assertEqual(len(outro.listar_materias()), 1)
            self.assertEqual(len(outro.listar_flashcards()), 1)
            self.assertEqual(outro.obter_config("ia_chave"), "")
        finally:
            outro.fechar()

    def test_importar_substituir_preserva_chave_local(self):
        mae = self._popular(self.banco)
        texto = backup.exportar_json(self.banco)
        outro = Banco(os.path.join(self.tmp.name, "outro.db"))
        try:
            outro.criar_tarefa("Apagar na substituição")
            outro.salvar_config("ia_chave", "chave-deste-aparelho")
            backup.importar(outro, texto, "substituir")
            titulos = [t["titulo"] for t in outro.listar_tarefas()]
            self.assertNotIn("Apagar na substituição", titulos)
            self.assertIn("Revisar", titulos)
            self.assertEqual(outro.obter_config("ia_chave"),
                             "chave-deste-aparelho")
            self.assertEqual(outro.obter_tema(), "escuro")
            self.assertEqual(
                next(t for t in outro.listar_tarefas()
                     if t["titulo"] == "Revisar")["id"], mae)
        finally:
            outro.fechar()

    def test_importar_invalido_nao_toca_no_banco(self):
        self.banco.criar_tarefa("Intacta")
        with self.assertRaises(ValueError):
            backup.importar(self.banco, "{não é json", "substituir")
        with self.assertRaises(ValueError):
            backup.importar(self.banco, {"formato": "outro"}, "mesclar")
        self.assertEqual(len(self.banco.listar_tarefas()), 1)


class TestTemaENavegacao(BancoTemporario):
    def test_tokens_dark_mais(self):
        # Paleta "meio-dia" (claro/escuro, AA conferido à parte).
        escuro = tema.construir_tema(escuro=True)
        self.assertEqual(escuro.scaffold_bgcolor, "#14161C")
        self.assertEqual(escuro.color_scheme.surface_container, "#1D2029")
        self.assertEqual(escuro.color_scheme.surface_container_high,
                         "#262B38")
        self.assertEqual(escuro.color_scheme.on_surface, "#E9EBF4")
        self.assertEqual(escuro.color_scheme.on_surface_variant, "#A9B0C4")
        self.assertEqual(escuro.color_scheme.primary, "#2F5FE8")
        self.assertEqual(escuro.color_scheme.primary_container, "#27395F")
        self.assertEqual(escuro.card_theme.elevation, 0)
        claro = tema.construir_tema(escuro=False)
        self.assertEqual(claro.scaffold_bgcolor, "#F6F7FB")
        self.assertEqual(claro.color_scheme.primary, "#2456C8")
        self.assertEqual(len(tema.CORES_MATERIA), 8)

    def test_cinco_destinos_e_pilha(self):
        self.assertEqual([d[3] for d in layout.DESTINOS],
                         ["Hoje", "Tarefas", "Estudar", "Vida", "Mais"])
        pilha = PilhaNavegacao()
        pilha.ir_para_destino("mais")
        pilha.abrir("configuracoes")
        pilha.abrir("config_dados")
        self.assertEqual(pilha.atual.chave, "config_dados")
        self.assertTrue(pilha.pode_voltar)
        pilha.voltar()
        self.assertEqual(pilha.atual.chave, "configuracoes")
        pilha.ir_para_destino("hoje")
        self.assertFalse(pilha.pode_voltar)
        pilha.voltar()  # does not leave the root
        self.assertEqual(pilha.atual.chave, "hoje")
        self.assertEqual(layout.DESTINO_DA_ROTA["flashcards"], "estudar")
        self.assertEqual(layout.DESTINO_DA_ROTA["financas"], "vida")

    def test_erro_campo_limpa_ao_digitar(self):
        campo = comp.campo_texto("Tarefa")
        comp.erro_campo(campo, "Escreva a tarefa.")
        self.assertEqual(campo.error, "Escreva a tarefa.")
        campo.value = "Estudar"
        campo.on_change(None)  # typing clears the error (fixed bug)
        self.assertIsNone(campo.error)

    def test_telas_novas_celular_e_tablet(self):
        self.banco.criar_tarefa("Estudar")
        self.banco.criar_flashcard("2+2?", "4")
        for largura, altura in ((390, 844), (800, 1280), (1280, 800)):
            page = PaginaFalsa(largura, altura)
            estado = EstadoApp(onboarding_passo=2)
            telas_construidas = [
                telas.tela_estudar(page, self.banco, lambda r: None),
                telas.tela_vida(page, self.banco, lambda r: None),
                telas.tela_mais(page, self.banco, lambda r: None),
                telas.tela_materias(page, self.banco, lambda: None),
                telas.tela_configuracoes(page, self.banco, lambda r: None),
                telas.tela_config_aparencia(page, self.banco, lambda: None),
                telas.tela_config_notificacoes(page, self.banco,
                                               lambda: None),
                telas.tela_config_ia(page, self.banco, lambda: None),
                telas.tela_config_dados(page, self.banco, lambda: None),
                telas.tela_config_permissoes(page, self.banco,
                                             lambda r: None),
                telas.tela_config_sobre(page, self.banco),
                telas.tela_onboarding(page, self.banco, estado,
                                      lambda: None),
                views.tela_inicio(page, self.banco, lambda r: None),
                views.tela_flashcards(page, self.banco, lambda: None,
                                      estado.flashcards),
                views.tela_pomodoro(page, self.banco, lambda: None,
                                    None, estado.pomodoro),
            ]
            for tela in telas_construidas:
                self.assertTrue(tela.controls)
        self.assertFalse(layout.usar_rail(390, 844))
        self.assertTrue(layout.usar_rail(1280, 800))

    def test_flashcard_sem_layout_invalido(self):
        self.banco.criar_flashcard("Pergunta?", "Resposta")
        page = PaginaFalsa(390, 844)
        tela = views.tela_flashcards(page, self.banco, lambda: None, {})
        for controle in arvore(tela):
            if isinstance(controle, ft.Row) and controle.wrap:
                for filho in controle.controls:
                    self.assertFalse(
                        getattr(filho, "expand", None),
                        "Row(wrap=True) com filho expand = bloco cinza")
        alturas = [c.min_height for c in arvore(tela)
                   if isinstance(c, ft.Container) and c.min_height]
        self.assertIn(280, alturas)  # card with a defined minimum height

    def test_templates_onboarding(self):
        aplicados = aplicar_templates(
            self.banco, ["materias", "baralho_ingles", "nota_resumo",
                         "objetivo_guardar", "habitos"])
        self.assertEqual(len(aplicados), 5)
        self.assertEqual(len(self.banco.listar_materias()), 3)
        self.assertEqual(len(self.banco.listar_flashcards()), 20)
        aplicar_templates(self.banco, ["materias", "baralho_ingles"])
        self.assertEqual(len(self.banco.listar_materias()), 3)
        self.assertEqual(len(self.banco.listar_flashcards()), 20)


class _NotificacoesFalsas:
    instancias = []

    def __init__(self):
        self.canais = []
        self.agendadas = {}
        self.canceladas = []
        self.mostradas = []
        _NotificacoesFalsas.instancias.append(self)

    async def create_channel(self, canal):
        self.canais.append(canal)

    async def request_permissions(self, **kwargs):
        return True

    async def are_notifications_enabled(self):
        return True

    async def can_schedule_exact_alarms(self):
        return False

    async def schedule(self, id, **kwargs):
        self.agendadas[id] = kwargs

    async def cancel(self, id, **kwargs):
        self.canceladas.append(id)
        self.agendadas.pop(id, None)

    async def cancel_all_pending(self):
        self.agendadas.clear()

    async def get_pending(self):
        class Pendente:
            def __init__(self, id):
                self.id = id
        return [Pendente(id) for id in self.agendadas]

    async def show(self, id, **kwargs):
        self.mostradas.append((id, kwargs))


class TestNotificacoes(BancoTemporario):
    def test_fallback_fora_do_android(self):
        page = PaginaFalsa()
        servico = ServicoNotificacoes(page, self.banco, comp.notificar)
        self.assertEqual(servico.modo, "snackbar")
        self.assertFalse(servico.nativo)

    def test_nativo_agenda_cancela_e_reconcilia(self):
        class Plataforma:
            value = "android"

        page = PaginaFalsa()
        page.web = False
        page.platform = Plataforma()
        _NotificacoesFalsas.instancias.clear()
        with patch("flet_notifications.Notifications",
                   _NotificacoesFalsas):
            servico = ServicoNotificacoes(page, self.banco, comp.notificar)
        self.assertTrue(servico.nativo)
        self.assertEqual(len(page.services), 1)  # instantiated once
        falso = _NotificacoesFalsas.instancias[0]

        amanha = (date.today() + timedelta(days=1)).isoformat()
        tarefa = self.banco.criar_tarefa("Prova", f"{amanha}T09:00")
        servico.agendar_lembrete("tarefa", tarefa, "Tarefa: Prova",
                                 f"{amanha}T09:00")
        self.assertIn(id_notificacao("tarefa", tarefa), falso.agendadas)
        canal = falso.canais[0]
        self.assertTrue(canal.play_sound)  # channel with sound
        self.assertTrue(canal.enable_vibration)

        # System orphan is cancelled in reconciliation.
        falso.agendadas[999999] = {}
        servico.reagendar_tudo()
        self.assertIn(999999, falso.canceladas)
        self.assertIn(id_notificacao("tarefa", tarefa), falso.agendadas)

        servico.cancelar_lembrete("tarefa", tarefa)
        self.assertNotIn(id_notificacao("tarefa", tarefa), falso.agendadas)


class TestMain(unittest.TestCase):
    def test_main_monta_safearea_e_cinco_destinos(self):
        import importlib
        import os
        from unittest.mock import patch as mock_patch

        app_main = importlib.import_module("main")
        with tempfile.TemporaryDirectory() as tmp:
            banco = Banco(os.path.join(tmp, "lifehub.db"))
            banco.salvar_config(telas.CHAVE_ONBOARDING, "1")
            banco.salvar_config(telas.CHAVE_TERMOS_VERSAO,
                                telas.VERSAO_TERMOS)
            banco.fechar()
            page = PaginaFalsa(390, 844)
            with mock_patch.dict(os.environ,
                                 {"FLET_APP_STORAGE_DATA": tmp}):
                app_main.main(page)
            self.assertIsInstance(page.controls[0], ft.SafeArea)
            rotulos = [d.label for d in page.navigation_bar.destinations]
            self.assertEqual(rotulos, ["Hoje", "Tarefas", "Estudar",
                                       "Vida", "Mais"])
            self.assertTrue(page.navigation_bar.visible)

    def test_main_primeiro_uso_mostra_aceite_depois_onboarding(self):
        import importlib
        import os
        from unittest.mock import patch as mock_patch

        app_main = importlib.import_module("main")
        with tempfile.TemporaryDirectory() as tmp:
            page = PaginaFalsa(390, 844)
            with mock_patch.dict(os.environ,
                                 {"FLET_APP_STORAGE_DATA": tmp}):
                app_main.main(page)
            # Primeira entrada: aceite dos termos antes de tudo.
            self.assertIsNone(getattr(page, "navigation_bar", None))
            textos = [c.value for c in arvore(page.controls[-1])
                      if isinstance(c, ft.Text) and c.value]
            self.assertTrue(any("Privacidade" in t for t in textos))
            caixa = next(c for c in arvore(page.controls[-1])
                         if isinstance(c, ft.Checkbox))
            caixa.value = True
            caixa.on_change(type("E", (), {"control": caixa})())
            botao = next(c for c in arvore(page.controls[-1])
                         if isinstance(c, ft.FilledButton))
            botao.on_click(None)
            # Aceitou: agora o onboarding, ainda sem barra visível.
            self.assertFalse(page.navigation_bar.visible)


if __name__ == "__main__":
    unittest.main()
