"""Testes da revisão de UI: bloco cinza (expand em Wrap), contraste,
dropdown com item arquivado, celebração de hábito, finanças visíveis,
lembretes ao arquivar/desfazer e botão voltar do Android."""

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import (agenda, busca, componentes as comp, estatisticas,  # noqa: E402
                 flashcards, hoje, layout, materias, seletores, tarefas,
                 tema, vida)
from app.db import Banco  # noqa: E402


class PaginaFalsa:
    def __init__(self, width=390, height=844, theme_mode=None,
                 platform_brightness=None):
        self.width = width
        self.height = height
        self.web = True
        self.platform = None
        self.theme_mode = theme_mode
        self.platform_brightness = platform_brightness
        self.services = []
        self.dialogos = []

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self):
        pass


class ServicoFalso:
    def __init__(self):
        self.chamadas = []

    def agendar_lembrete(self, tipo, registro_id, titulo, quando):
        self.chamadas.append(("agendar", tipo, registro_id, quando))

    def cancelar_lembrete(self, tipo, registro_id=0):
        self.chamadas.append(("cancelar", tipo, registro_id))

    def reagendar_tudo(self):
        self.chamadas.append(("reagendar_tudo",))


class AudioFalso:
    def __init__(self):
        self.avisos = 0

    def avisar_fim(self):
        self.avisos += 1


def arvore(controle):
    yield controle
    for atributo in ("controls", "content", "label", "items", "segments",
                     "options", "trailing", "leading", "actions", "title",
                     "action"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                if hasattr(item, "_c"):
                    yield from arvore(item)
        elif hasattr(filho, "_c"):
            yield from arvore(filho)


def textos(tela):
    return [c.value for c in arvore(tela)
            if isinstance(c, ft.Text) and c.value]


def rotulos_botoes(tela):
    rotulos = []
    for controle in arvore(tela):
        if isinstance(controle, (ft.FilledButton, ft.OutlinedButton,
                                 ft.TextButton)):
            conteudo = getattr(controle, "content", None)
            if isinstance(conteudo, str):
                rotulos.append(conteudo)
    return rotulos


def problemas_layout(raiz):
    """Padrões que viram bloco cinza (ErrorWidget) no Flutter."""
    problemas = []

    def andar(controle, em_scroll=False):
        tipo = type(controle).__name__
        scroll = getattr(controle, "scroll", None)
        if tipo == "Row" and getattr(controle, "wrap", False):
            for filho in controle.controls or []:
                if getattr(filho, "expand", None) is not None:
                    problemas.append(
                        f"Row(wrap) com filho {type(filho).__name__} "
                        f"expand={filho.expand!r}")
        if tipo == "Column" and scroll:
            for filho in controle.controls or []:
                if getattr(filho, "expand", None):
                    problemas.append(
                        f"Column(scroll) com filho "
                        f"{type(filho).__name__} expand")
        if em_scroll and tipo == "Column" and \
                not getattr(controle, "tight", False):
            problemas.append("Column não-tight dentro de scroll")
        for filho in arvore_filhos(controle):
            andar(filho, em_scroll or bool(scroll))

    def arvore_filhos(controle):
        filhos = []
        for atributo in ("controls", "content", "label", "items",
                         "segments", "trailing", "leading"):
            valor = getattr(controle, atributo, None)
            if isinstance(valor, (list, tuple)):
                filhos += [v for v in valor if hasattr(v, "_c")]
            elif hasattr(valor, "_c"):
                filhos.append(valor)
        return filhos

    andar(raiz)
    return problemas


def luminancia(hexa):
    h = hexa.lstrip("#")
    canais = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    canais = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
              for c in canais]
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def contraste(a, b):
    la, lb = luminancia(a), luminancia(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "teste.db"))
        self.hoje = date.today()

    def tearDown(self):
        self.banco.fechar()
        self.tmp.cleanup()

    def semear(self):
        b = self.banco
        ingles = b.criar_materia("Inglês", tema.CORES_MATERIA[2], "idioma")
        baralho = b.criar_baralho("Verbos", materia_id=ingles,
                                  cor=tema.CORES_MATERIA[1])
        b.criar_flashcard("go?", "went", baralho_id=baralho)
        b.criar_flashcard("solto?", "sim")
        b.criar_habito("Beber água", meta_valor=8, meta_unidade="copos",
                       icone="WATER_DROP", cor=tema.CORES_MATERIA[5])
        conta = b.criar_conta("Carteira", "carteira", 100)
        b.criar_conta("Poupança", "poupanca", 500)
        b.criar_transacao("despesa", 10, descricao="Café",
                          categoria="Comida", conta_id=conta)
        b.criar_tarefa("Tarefa com lembrete",
                       lembrete=(self.hoje + timedelta(days=1)).isoformat()
                       + "T09:00")
        b.criar_objetivo("Ler livros", valor_alvo=12, unidade="livros")
        b.criar_aniversario("Maria", self.hoje.day, self.hoje.month)
        b.criar_vencimento("Remédio", self.hoje + timedelta(days=5))
        b.criar_evento("Aula", self.hoje, "10:00")
        return baralho

    def telas(self, page):
        atu = lambda: None  # noqa: E731
        nav = lambda rota: None  # noqa: E731
        return {
            "flashcards_baralhos": flashcards.tela_flashcards(
                page, self.banco, atu, {"vista": "baralhos"}),
            "flashcards_detalhe": flashcards.tela_flashcards(
                page, self.banco, atu,
                {"vista": "baralho", "baralho_id": 1}),
            "flashcards_revisar": flashcards.tela_flashcards(
                page, self.banco, atu, {}),
            "habitos": vida.tela_habitos(page, self.banco, atu),
            "financas": vida.tela_financas(page, self.banco, atu, {}, nav),
            "objetivos": vida.tela_objetivos(page, self.banco, atu, nav),
            "humor": vida.tela_humor(page, self.banco, atu, {}),
            "aniversarios": vida.tela_aniversarios(page, self.banco, atu),
            "vencimentos": vida.tela_vencimentos(page, self.banco, atu),
            "hoje": hoje.tela_hoje(page, self.banco, nav, atu),
            "tarefas": tarefas.tela_tarefas(page, self.banco, atu, None,
                                            {}, nav),
            "agenda": agenda.tela_agenda(page, self.banco, atu, None, {},
                                         nav),
            "materias": materias.tela_materias(page, self.banco, atu, nav,
                                               {}),
            "busca": busca.tela_busca(page, self.banco, nav, {}),
            "estatisticas": estatisticas.cartao_semana(self.banco, nav,
                                                       page),
        }


class TestBlocoCinza(Base):
    def test_botao_primario_sem_expand(self):
        botao = comp.botao_primario("Novo", ft.Icons.ADD, lambda e: None)
        self.assertIsNone(botao.expand)

    def test_telas_sem_padrao_cinza_vazias_e_com_dados(self):
        for largura, altura in ((390, 844), (1280, 800)):
            page = PaginaFalsa(largura, altura)
            for nome, tela in self.telas(page).items():
                self.assertEqual(problemas_layout(tela), [],
                                 f"{nome} vazia {largura}x{altura}")
            self.semear()
            for nome, tela in self.telas(page).items():
                self.assertEqual(problemas_layout(tela), [],
                                 f"{nome} com dados {largura}x{altura}")
            # limpa para a próxima largura não duplicar a semeadura
            self.banco.fechar()
            self.tmp.cleanup()
            self.setUp()


class TestFlashcards(Base):
    def test_baralhos_e_cartoes_visiveis(self):
        self.semear()
        page = PaginaFalsa()
        tela = flashcards.tela_flashcards(page, self.banco, lambda: None,
                                          {"vista": "baralhos"})
        rotulos = rotulos_botoes(tela)
        self.assertIn("Novo baralho", rotulos)
        self.assertIn("Novo cartão", rotulos)
        self.assertTrue(any(r.startswith("Ver cartões") for r in rotulos))
        self.assertIn("go?", textos(tela))  # todos os cartões visíveis
        self.assertIn("solto?", textos(tela))
        tooltips = [c.tooltip for c in arvore(tela)
                    if isinstance(c, ft.IconButton)]
        self.assertIn("Editar cartão", tooltips)
        self.assertIn("Excluir cartão", tooltips)

    def test_busca_detalhe_ao_digitar(self):
        baralho = self.semear()
        page = PaginaFalsa()
        estado = {"vista": "baralho", "baralho_id": baralho}
        tela = flashcards.tela_flashcards(page, self.banco, lambda: None,
                                          estado)
        campo = next(c for c in arvore(tela)
                     if isinstance(c, ft.TextField))
        campo.value = "go"
        campo.on_change(None)
        timer = estado["_timer_busca_cartao"]
        timer.cancel()
        timer.function()
        self.assertIn("go?", textos(tela))
        self.assertEqual(estado["busca_cartao"], "go")

    def test_cartao_texto_longo_altura_flexivel(self):
        baralho = self.banco.criar_baralho("Longo")
        self.banco.criar_flashcard("Pergunta " * 60, "Resposta " * 60,
                                   baralho_id=baralho)
        page = PaginaFalsa()
        tela = flashcards.tela_flashcards(page, self.banco, lambda: None,
                                          {})
        containers = [c for c in arvore(tela)
                      if isinstance(c, ft.Container)
                      and getattr(c, "min_height", None) == 280]
        self.assertTrue(containers)
        self.assertIsNone(containers[0].height)


class TestHabitosFinancas(Base):
    def test_celebracao_ao_bater_meta(self):
        self.semear()
        page = PaginaFalsa()
        audio = AudioFalso()
        estado = {}
        tela = vida.tela_habitos(page, self.banco, lambda: None,
                                 audio=audio, estado=estado)
        botao = next(c for c in arvore(tela)
                     if isinstance(c, ft.FilledButton)
                     and c.content == "Feito hoje")
        botao.on_click(None)
        self.assertEqual(audio.avisos, 1)
        self.assertIn("celebrar_id", estado)
        tela2 = vida.tela_habitos(page, self.banco, lambda: None,
                                  audio=audio, estado=estado)
        self.assertIn("Meta batida! Parabéns pelo dia!", textos(tela2))
        self.assertIn("Meta batida", rotulos_botoes(tela2))

    def test_financas_botoes_e_lancamento(self):
        self.semear()
        page = PaginaFalsa()
        tela = vida.tela_financas(page, self.banco, lambda: None, {},
                                  lambda rota: None)
        rotulos = rotulos_botoes(tela)
        for esperado in ("Nova conta", "Receita", "Despesa",
                         "Transferência"):
            self.assertIn(esperado, rotulos)
        self.assertTrue(any("saldo inicial" in t for t in textos(tela)))
        tooltips = [c.tooltip for c in arvore(tela)
                    if isinstance(c, ft.IconButton)]
        self.assertIn("Editar lançamento", tooltips)
        self.assertIn("Excluir lançamento", tooltips)
        self.assertIn("Editar conta", tooltips)
        # Nova conta abre o editor com saldo inicial
        botao = next(c for c in arvore(tela)
                     if isinstance(c, ft.FilledButton)
                     and c.content == "Nova conta")
        botao.on_click(None)
        self.assertTrue(page.dialogos)
        self.assertIn("Saldo inicial (R$)",
                      [c.label for c in arvore(page.dialogos[-1])
                       if isinstance(c, ft.TextField)])


class TestContrasteDropdown(Base):
    def test_contraste_tokens(self):
        for escuro in (True, False):
            t = tema.tokens(escuro)
            for frente in ("texto", "texto_secundario", "acento_texto",
                           "sucesso", "erro", "aviso", "laranja"):
                for fundo in ("fundo", "superficie"):
                    self.assertGreaterEqual(
                        contraste(t[frente], t[fundo]), 4.5,
                        f"{frente} sobre {fundo} escuro={escuro}")
            self.assertGreaterEqual(
                contraste(t["sobre_acento"], t["acento"]), 4.5)
            self.assertGreaterEqual(
                contraste(t["sobre_selecao"], t["selecao"]), 4.5)
            esquema = tema.construir_tema(escuro).color_scheme
            self.assertGreaterEqual(
                contraste(esquema.on_error, esquema.error), 4.5)
            self.assertGreaterEqual(
                contraste(esquema.on_secondary, esquema.secondary), 4.5)
            self.assertGreaterEqual(
                contraste(esquema.on_tertiary, esquema.tertiary), 4.5)
            cores = tema.cores_materia(escuro)
            for cor in cores:
                self.assertGreaterEqual(contraste(cor, t["fundo"]), 4.5)
                self.assertGreaterEqual(
                    contraste(cor, t["superficie"]), 4.5)

    def test_dropdown_item_arquivado(self):
        materia = self.banco.criar_materia("História")
        self.banco.atualizar_materia(materia, arquivada=True)
        campo = seletores.dropdown_materia(self.banco, materia)
        chaves = [o.key for o in campo.options]
        self.assertIn(str(materia), chaves)
        self.assertEqual(campo.value, str(materia))
        generico = seletores.dropdown("Lista", [("", "Entrada")], 99)
        self.assertIn("99", [o.key for o in generico.options])

    def test_dialogo_responsivo_e_alvos(self):
        self.assertLessEqual(comp.largura_dialogo(PaginaFalsa(390, 844)),
                             390 - 48)
        self.assertEqual(comp.largura_dialogo(PaginaFalsa(1280, 800)), 560)
        chip = comp.chip_filtro("Filtro", False, lambda e: None)
        self.assertGreaterEqual(chip.height, 48)
        caixa = comp.caixa("Concluir tarefa X", False, lambda e: None)
        self.assertEqual(caixa.semantics_label, "Concluir tarefa X")
        self.assertGreaterEqual(caixa.height, 48)
        seletor = comp.seletor_cor(tema.CORES_MATERIA[0],
                                   lambda c: None)
        self.assertIn("Azul", textos(seletor))
        circulos = [c for c in arvore(seletor)
                    if isinstance(c, ft.Container) and c.width == 48]
        self.assertEqual(len(circulos), len(tema.CORES_MATERIA))

    def test_lista_itens_paginada(self):
        itens = [ft.Text(f"item {i}") for i in range(60)]
        cartao = comp.lista_itens(itens, limite=50)
        self.assertIn("item 49", textos(cartao))
        self.assertNotIn("item 59", textos(cartao))
        botao = next(c for c in arvore(cartao)
                     if isinstance(c, ft.TextButton))
        botao.on_click(None)
        self.assertIn("item 59", textos(cartao))


class TestLembretesVoltar(Base):
    def test_tarefa_arquivar_e_desfazer_lembrete(self):
        self.semear()
        page = PaginaFalsa()
        servico = ServicoFalso()
        tela = tarefas.tela_tarefas(page, self.banco, lambda: None,
                                    servico, {"filtro": "todas"},
                                    lambda rota: None)
        arquivar = next(
            c for c in arvore(tela)
            if isinstance(c, ft.PopupMenuItem)
            and isinstance(c.content, ft.Text)
            and c.content.value == "Arquivar")
        arquivar.on_click(None)
        self.assertIn(("cancelar", "tarefa", 1), servico.chamadas)

        servico2 = ServicoFalso()
        tela = tarefas.tela_tarefas(page, self.banco, lambda: None,
                                    servico2, {"filtro": "arquivadas"},
                                    lambda rota: None)
        restaurar = next(
            c for c in arvore(tela)
            if isinstance(c, ft.PopupMenuItem)
            and isinstance(c.content, ft.Text)
            and c.content.value == "Restaurar")
        restaurar.on_click(None)
        self.assertTrue(any(c[0] == "agendar" for c in servico2.chamadas))

    def test_habito_arquivar_cancela_lembrete(self):
        self.semear()
        page = PaginaFalsa()
        servico = ServicoFalso()
        tela = vida.tela_habitos(page, self.banco, lambda: None, servico)
        arquivar = next(
            c for c in arvore(tela)
            if isinstance(c, ft.PopupMenuItem)
            and isinstance(c.content, ft.Text)
            and c.content.value == "Arquivar")
        arquivar.on_click(None)
        self.assertIn(("cancelar", "habito", 1), servico.chamadas)

    def test_voltar_android_pilha_e_subvistas(self):
        estado = layout.EstadoApp()
        self.assertFalse(layout.tratar_voltar(estado))  # raiz: sai
        estado.pilha.abrir("flashcards", "Flashcards")
        estado.flashcards["vista"] = "baralho"
        self.assertTrue(layout.tratar_voltar(estado))
        self.assertEqual(estado.flashcards["vista"], "baralhos")
        self.assertEqual(estado.pilha.atual.chave, "flashcards")
        self.assertTrue(layout.tratar_voltar(estado))
        self.assertEqual(estado.pilha.atual.chave, "hoje")
        estado.pilha.abrir("materias", "Matérias")
        estado.materias["detalhe_id"] = 3
        self.assertTrue(layout.tratar_voltar(estado))
        self.assertIsNone(estado.materias["detalhe_id"])

    def test_busca_debounce(self):
        self.semear()
        page = PaginaFalsa()
        estado = {}
        tela = busca.tela_busca(page, self.banco, lambda rota: None,
                                estado)
        campo = next(c for c in arvore(tela)
                     if isinstance(c, ft.TextField))
        campo.value = "caf"
        campo.on_change(None)
        timer = estado["_timer_busca"]
        timer.cancel()
        timer.function()
        self.assertEqual(estado["termo"], "caf")


if __name__ == "__main__":
    unittest.main()
