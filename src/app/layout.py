"""Layout responsivo + navegação do Meu Dia.

Regras puras (testáveis, sem tela): rail lateral no tablet deitado /
tela larga, barra inferior com 5 destinos no vertical, largura máxima
do conteúdo e colunas de grade. Pensado para celular Android e para o
tablet Huawei MatePad SE (~10,4"): em pé ~800dp, deitado ~1280dp.

Navegação: 5 destinos fixos (Hoje · Tarefas · Estudar · Vida · Mais);
sub-telas empilham numa pilha simples (PilhaNavegacao) com voltar
visível. Estado que precisa sobreviver à troca de aba/rotação vive em
EstadoApp, fora da árvore de controles.
"""

from dataclasses import dataclass, field

# Todas as orientações liberadas no Android empacotado: o app gira
# livremente entre vertical e horizontal (fullUser no Android).
ORIENTACOES_LIVRES = [
    "portrait_up",
    "portrait_down",
    "landscape_left",
    "landscape_right",
]

# A partir desta largura (dp) o layout é de tablet/tela larga.
LARGURA_TABLET = 700
# A partir desta largura a navegação vira lateral (rail), liberando
# altura para o conteúdo — essencial no tablet deitado.
LARGURA_RAIL = 840
LARGURA_MAX_CONTEUDO = 1100
LARGURA_RAIL_PX = 88


def horizontal(largura: float, altura: float) -> bool:
    """True quando a tela está deitada (mais larga que alta)."""
    return bool(largura and altura and largura > altura)


def usar_rail(largura: float, altura: float) -> bool:
    """Rail no horizontal/tablet largo; barra inferior no vertical.

    Tablet deitado (~1280dp) e celular deitado (~800x360dp) ganham
    altura de conteúdo; celular/tablet em pé usam a barra inferior
    de 5 destinos (legível mesmo em 360dp).
    """
    if not largura:
        return False
    if largura >= LARGURA_RAIL:
        return True
    return horizontal(largura, altura) and largura >= LARGURA_TABLET


def largura_conteudo(largura: float, altura: float):
    """Largura máxima do conteúdo, ou None para ocupar a tela toda."""
    if not largura or largura < LARGURA_TABLET:
        return None
    disponivel = largura - 32  # padding da página
    if usar_rail(largura, altura):
        disponivel -= LARGURA_RAIL_PX
    return min(disponivel, LARGURA_MAX_CONTEUDO)


def colunas_grade(largura: float) -> int:
    """Colunas das grades de cartões: 2 no tablet, 1 no celular."""
    return 2 if largura and largura >= LARGURA_TABLET else 1


# ------------------------------------------------------------ navegação
# (chave, ícone inativo, ícone ativo, rótulo) — nomes de ícone do
# ft.Icons resolvidos em main.py para este módulo continuar puro.
DESTINOS = [
    ("hoje", "TODAY_OUTLINED", "TODAY", "Hoje"),
    ("tarefas", "CHECK_CIRCLE_OUTLINE", "CHECK_CIRCLE", "Tarefas"),
    ("estudar", "SCHOOL_OUTLINED", "SCHOOL", "Estudar"),
    ("vida", "FAVORITE_OUTLINE", "FAVORITE", "Vida"),
    ("mais", "MORE_HORIZ", "MORE_HORIZ", "Mais"),
]

CHAVES_DESTINOS = [d[0] for d in DESTINOS]

# Destinos antigos (8 abas) → rota nova, para atalhos legados não quebrarem.
ROTAS_LEGADAS = {
    0: "hoje", 1: "tarefas", 2: "objetivos", 3: "notas",
    4: "flashcards", 5: "calendario", 6: "pomodoro", 7: "ia",
}

# Em qual destino principal cada sub-tela mora (para destacar a barra).
DESTINO_DA_ROTA = {
    "hoje": "hoje",
    "tarefas": "tarefas",
    "estudar": "estudar", "flashcards": "estudar", "pomodoro": "estudar",
    "notas": "estudar", "materias": "estudar",
    "vida": "vida", "objetivos": "vida", "habitos": "vida",
    "financas": "vida", "humor": "vida", "aniversarios": "vida",
    "vencimentos": "vida",
    "mais": "mais", "calendario": "mais", "ia": "mais",
    "busca": "hoje", "config_hoje": "mais",
    "configuracoes": "mais", "config_aparencia": "mais",
    "config_notificacoes": "mais", "config_ia": "mais",
    "config_dados": "mais", "config_sobre": "mais",
    "config_permissoes": "mais", "apresentacao": "mais",
}


@dataclass
class Rota:
    chave: str
    titulo: str = ""
    dados: dict = field(default_factory=dict)


class PilhaNavegacao:
    """Pilha simples de sub-telas: raiz = destino principal.

    Trocar de destino zera a pilha; abrir sub-tela empilha; voltar
    desempilha (nunca abaixo da raiz). É o que o botão voltar do
    Android e o "←" da tela consomem.
    """

    def __init__(self, raiz: str = "hoje"):
        self._pilha = [Rota(raiz)]

    @property
    def atual(self) -> Rota:
        return self._pilha[-1]

    @property
    def profundidade(self) -> int:
        return len(self._pilha)

    @property
    def pode_voltar(self) -> bool:
        return len(self._pilha) > 1

    def ir_para_destino(self, chave: str) -> Rota:
        self._pilha = [Rota(chave)]
        return self.atual

    def abrir(self, chave: str, titulo: str = "", **dados) -> Rota:
        # Abrir a mesma rota de novo só atualiza (sem duplicar na pilha).
        if self.atual.chave == chave:
            self.atual.titulo = titulo or self.atual.titulo
            self.atual.dados.update(dados)
            return self.atual
        self._pilha.append(Rota(chave, titulo, dados))
        return self.atual

    def voltar(self) -> Rota:
        if self.pode_voltar:
            self._pilha.pop()
        return self.atual

    def substituir(self, chave: str, titulo: str = "", **dados) -> Rota:
        self._pilha[-1] = Rota(chave, titulo, dados)
        return self.atual


@dataclass
class EstadoApp:
    """Estado fora da tela: sobrevive a troca de aba e rotação."""

    pilha: PilhaNavegacao = field(default_factory=PilhaNavegacao)
    # Onboarding (passo atual; -1 = não exibindo)
    onboarding_passo: int = -1
    onboarding_templates: set = field(default_factory=set)
    # Flashcards: sessão de revisão em andamento
    flashcards: dict = field(
        default_factory=lambda: {"indice": 0, "virado": False})
    # Calendário: mês/dia selecionados (date ou None)
    calendario: dict = field(default_factory=dict)
    # Pomodoro: fase/prazo/tarefa (conta por relógio, não decremento)
    pomodoro: dict = field(default_factory=dict)
    # Filtros por matéria por tela (chave da tela -> materia_id ou None)
    filtros_materia: dict = field(default_factory=dict)
    # Fase 2: estado das telas novas (sobrevive a aba/rotação)
    hoje: dict = field(default_factory=dict)
    tarefas: dict = field(default_factory=dict)
    financas: dict = field(default_factory=dict)
    habitos: dict = field(default_factory=dict)
    humor: dict = field(default_factory=dict)
    busca: dict = field(default_factory=dict)
    # Fase 3: estudos (notas/matérias/IA) — sessão fora da árvore
    notas: dict = field(default_factory=dict)
    materias: dict = field(default_factory=dict)
    ia: dict = field(default_factory=dict)


def tratar_voltar(estado: EstadoApp) -> bool:
    """Consome um "voltar" (botão do Android ou seta da tela).

    Ordem: passo do onboarding, sub-vista interna da tela atual
    (detalhe de baralho/matéria) e só então a pilha de rotas.
    Devolve True se consumiu; False = pode sair do app.
    """
    if estado.onboarding_passo > 0:
        estado.onboarding_passo -= 1
        return True
    if estado.onboarding_passo == 0:
        return True  # onboarding aberto: voltar não sai do app
    rota = estado.pilha.atual.chave
    if rota == "flashcards" and \
            estado.flashcards.get("vista") == "baralho":
        estado.flashcards["vista"] = "baralhos"
        return True
    if rota == "materias" and estado.materias.get("detalhe_id"):
        estado.materias["detalhe_id"] = None
        return True
    if estado.pilha.pode_voltar:
        estado.pilha.voltar()
        return True
    return False
