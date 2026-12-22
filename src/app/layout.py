"""Responsive layout + Meu Dia navigation.

Pure rules (testable, no screen): side rail on landscape tablet /
wide screen, bottom bar with 5 destinations in portrait, maximum
content width and grid columns. Designed for Android phones and the
Huawei MatePad SE tablet (~10.4"): portrait ~800dp, landscape ~1280dp.

Navigation: 5 fixed destinations (Hoje · Tarefas · Estudar · Vida ·
Mais); sub-screens stack on a simple stack (PilhaNavegacao) with a
visible back. State that must survive tab switches/rotation lives
in EstadoApp, outside the control tree.
"""

from dataclasses import dataclass, field

# All orientations allowed on packaged Android: the app rotates
# freely between portrait and landscape (fullUser on Android).
ORIENTACOES_LIVRES = [
    "portrait_up",
    "portrait_down",
    "landscape_left",
    "landscape_right",
]

# From this width (dp) the layout is tablet/wide screen.
LARGURA_TABLET = 700
# From this width navigation becomes a side rail, freeing
# content height — essential on the landscape tablet.
LARGURA_RAIL = 840
LARGURA_MAX_CONTEUDO = 1100
LARGURA_RAIL_PX = 88


def horizontal(largura: float, altura: float) -> bool:
    """True when the screen is landscape (wider than tall)."""
    return bool(largura and altura and largura > altura)


def usar_rail(largura: float, altura: float) -> bool:
    """Rail on landscape/wide tablet; bottom bar in portrait.
    
    Landscape tablet (~1280dp) and landscape phone (~800x360dp) gain
    content height; portrait phone/tablet use the 5-destination
    bottom bar (readable even at 360dp).
    """
    if not largura:
        return False
    if largura >= LARGURA_RAIL:
        return True
    return horizontal(largura, altura) and largura >= LARGURA_TABLET


def largura_conteudo(largura: float, altura: float):
    """Maximum content width, or None to fill the whole screen."""
    if not largura or largura < LARGURA_TABLET:
        return None
    disponivel = largura - 32  # page padding
    if usar_rail(largura, altura):
        disponivel -= LARGURA_RAIL_PX
    return min(disponivel, LARGURA_MAX_CONTEUDO)


def colunas_grade(largura: float) -> int:
    """Card grid columns: 2 on tablet, 1 on phone."""
    return 2 if largura and largura >= LARGURA_TABLET else 1


# ------------------------------------------------------------ navigation
# (key, inactive icon, active icon, label) — ft.Icons icon names
# resolved in main.py so this module stays pure.
DESTINOS = [
    ("hoje", "TODAY_OUTLINED", "TODAY", "Hoje"),
    ("tarefas", "CHECK_CIRCLE_OUTLINE", "CHECK_CIRCLE", "Tarefas"),
    ("estudar", "SCHOOL_OUTLINED", "SCHOOL", "Estudar"),
    ("vida", "FAVORITE_OUTLINE", "FAVORITE", "Vida"),
    ("mais", "MORE_HORIZ", "MORE_HORIZ", "Mais"),
]

CHAVES_DESTINOS = [d[0] for d in DESTINOS]

# Old destinations (8 tabs) → new route, so legacy shortcuts do not break.
ROTAS_LEGADAS = {
    0: "hoje", 1: "tarefas", 2: "objetivos", 3: "notas",
    4: "flashcards", 5: "calendario", 6: "pomodoro", 7: "ia",
}

# Which main destination each sub-screen lives in (to highlight the bar).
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
    "config_privacidade": "mais", "config_termos": "mais",
    "config_permissoes": "mais", "apresentacao": "mais",
    "config_idioma": "mais", "config_acessibilidade": "mais",
}


@dataclass
class Rota:
    chave: str
    titulo: str = ""
    dados: dict = field(default_factory=dict)


class PilhaNavegacao:
    """Simple sub-screen stack: root = main destination.
    
    Switching destination resets the stack; opening a sub-screen pushes;
    back pops (never below the root). This is what the Android back
    button and the screen's "←" consume.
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
        # Opening the same route again only updates (no stack duplicate).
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
    """State outside the screen: survives tab switches and rotation."""

    pilha: PilhaNavegacao = field(default_factory=PilhaNavegacao)
    # Onboarding (current step; -1 = not showing)
    onboarding_passo: int = -1
    onboarding_templates: set = field(default_factory=set)
    # Flashcards: review session in progress
    flashcards: dict = field(
        default_factory=lambda: {"indice": 0, "virado": False})
    # Calendar: selected month/day (date or None)
    calendario: dict = field(default_factory=dict)
    # Pomodoro: phase/deadline/task (clock-based, not decrement)
    pomodoro: dict = field(default_factory=dict)
    # Per-screen subject filters (screen key -> materia_id or None)
    filtros_materia: dict = field(default_factory=dict)
    # Phase 2: new screens' state (survives tab/rotation)
    hoje: dict = field(default_factory=dict)
    tarefas: dict = field(default_factory=dict)
    financas: dict = field(default_factory=dict)
    habitos: dict = field(default_factory=dict)
    humor: dict = field(default_factory=dict)
    busca: dict = field(default_factory=dict)
    # Phase 3: studies (notes/subjects/AI) — session outside the tree
    notas: dict = field(default_factory=dict)
    materias: dict = field(default_factory=dict)
    ia: dict = field(default_factory=dict)


def tratar_voltar(estado: EstadoApp) -> bool:
    """Consume a "back" (Android button or screen arrow).
    
    Order: onboarding step, current screen's inner sub-view
    (deck/subject detail) and only then the route stack.
    Returns True if consumed; False = may leave the app.
    """
    if estado.onboarding_passo > 0:
        estado.onboarding_passo -= 1
        return True
    if estado.onboarding_passo == 0:
        return True  # onboarding open: back does not leave the app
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
