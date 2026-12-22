"""Interface language (pt-BR default, English, Español) + display hook.

How it works
------------
The screens keep writing their labels in pt-BR (the source language).
A small display hook installed on Flet controls translates *display*
text (Text value, labels, hints, tooltips, button content, errors)
through the dictionaries in ``app/traducoes.py`` when the chosen
language is English or Spanish. Stored user data is never rewritten:
the database keeps exactly what the person typed, and input fields
(TextField value, dropdown keys, ...) are not touched by the hook.

Composite sentences built with f-strings are matched against the
translated templates (``{}`` placeholders, same order), so messages
like "Backup importado: 3 registro(s) (...)." come out whole in the
chosen language instead of fragment by fragment.

The same hook carries two accessibility preferences that must apply
everywhere without touching each screen: app font scale (multiplies
explicit Text sizes; the system font size already scales in Flutter)
and reduce animations (drops animate_* transitions).

Choice is saved in the encrypted DB config (key ``idioma``) and
applied immediately by rebuilding the current screen; no restart.
"""

import re

CHAVE_IDIOMA = "idioma"
CHAVE_FONTE = "acessibilidade_fonte"
CHAVE_REDUZIR_ANIMACOES = "acessibilidade_reduzir_animacoes"

# (code, label shown in Settings — always in its own language)
IDIOMAS = [
    ("pt", "Português (Brasil)"),
    ("en", "English"),
    ("es", "Español"),
]
_VALIDOS = {codigo for codigo, _ in IDIOMAS}
NOMES_IDIOMA_IA = {"pt": "português", "en": "English", "es": "español"}

# Font scale options (Settings -> Accessibility).
ESCALAS_FONTE = [("padrao", 1.0), ("grande", 1.15), ("extra", 1.3)]

_estado = {"idioma": "pt", "fonte": 1.0, "reduzir_animacoes": False}
_instalado = False
_tamanhos_base = {}  # id(Text) -> (base size, scaled size)


def normalizar(valor) -> str:
    return valor if valor in _VALIDOS else "pt"


def atual() -> str:
    return _estado["idioma"]


def definir(idioma: str) -> str:
    _estado["idioma"] = normalizar(idioma)
    return _estado["idioma"]


def nome_idioma_ia() -> str:
    """Language name used inside AI prompts (answer in this language)."""
    return NOMES_IDIOMA_IA[_estado["idioma"]]


def escala_fonte() -> float:
    return _estado["fonte"]


def definir_fonte(chave: str) -> float:
    for nome, escala in ESCALAS_FONTE:
        if nome == chave:
            _estado["fonte"] = escala
            return escala
    _estado["fonte"] = 1.0
    return 1.0


def chave_fonte() -> str:
    for nome, escala in ESCALAS_FONTE:
        if escala == _estado["fonte"]:
            return nome
    return "padrao"


def reduzir_animacoes() -> bool:
    return _estado["reduzir_animacoes"]


def definir_reduzir_animacoes(valor: bool):
    _estado["reduzir_animacoes"] = bool(valor)


def carregar_preferencias(banco):
    """Read language/accessibility from DB config and apply them."""
    definir(banco.obter_config(CHAVE_IDIOMA, "pt"))
    definir_fonte(banco.obter_config(CHAVE_FONTE, "padrao"))
    definir_reduzir_animacoes(
        banco.obter_config(CHAVE_REDUZIR_ANIMACOES, "0") == "1")


# ------------------------------------------------------------ translation
def _dicionarios():
    from app import traducoes

    return traducoes.TRADUCOES, traducoes.MODELOS


def traduzir(texto):
    """pt-BR source string -> chosen language (identity for pt)."""
    if not isinstance(texto, str) or not texto or _estado["idioma"] == "pt":
        return texto
    idioma = _estado["idioma"]
    dicionarios, modelos = _dicionarios()
    tabela = dicionarios.get(idioma, {})
    if texto in tabela:
        return tabela[texto]
    # Composite f-string sentence: match a translated template.
    for modelo_pt, modelo_traduzido in modelos.get(idioma, ()):  # ordered
        padrao = _padrao_modelo(modelo_pt)
        achado = padrao.fullmatch(texto)
        if achado:
            resultado = modelo_traduzido
            for grupo in achado.groups():
                resultado = resultado.replace("{}", grupo, 1)
            return resultado
    return texto


_cache_padroes = {}


def _padrao_modelo(modelo: str):
    padrao = _cache_padroes.get(modelo)
    if padrao is None:
        partes = modelo.split("{}")
        regex = "(.+?)".join(re.escape(parte) for parte in partes)
        padrao = re.compile(regex, re.DOTALL)
        _cache_padroes[modelo] = padrao
    return padrao


# ------------------------------------------------------------ display hook
# Attributes that carry display text on Flet controls. Input values and
# stored keys are deliberately absent (TextField.value, Dropdown.value,
# Radio.value, Switch/Checkbox/Slider.value keep the person's data).
_ATRIBUTOS_TEXTO = {
    "label", "tooltip", "hint_text", "helper_text", "error",
    "semantics_label", "prefix_text", "suffix_text", "counter_text",
}


def instalar():
    """Install the display hook once (safe to call repeatedly)."""
    global _instalado
    if _instalado:
        return
    _instalado = True
    import flet as ft

    original = ft.BaseControl.__setattr__

    def __setattr__(self, nome, valor):
        if isinstance(valor, str) and valor:
            if nome in _ATRIBUTOS_TEXTO:
                valor = traduzir(valor)
            elif nome == "value" and isinstance(self, ft.Text):
                valor = traduzir(valor)
            elif nome == "text" and isinstance(
                    self, (ft.dropdown.Option, ft.TextSpan)):
                valor = traduzir(valor)
            elif nome == "content" and isinstance(self, (
                    ft.FilledButton, ft.TextButton, ft.OutlinedButton,
                    ft.SnackBarAction)):
                valor = traduzir(valor)
            elif nome in ("title", "subtitle") and isinstance(
                    self, ft.ListTile):
                valor = traduzir(valor)
        elif nome == "size" and isinstance(self, ft.Text) \
                and isinstance(valor, (int, float)) and valor:
            valor = _tamanho_escalado(self, float(valor))
        elif nome.startswith("animate_") and _estado["reduzir_animacoes"]:
            valor = None
        return original(self, nome, valor)

    ft.BaseControl.__setattr__ = __setattr__


def _tamanho_escalado(texto, valor: float) -> float:
    """Multiply explicit Text size by the accessibility font scale.

    Remembers the base size per control so re-assigning the already
    scaled value (rebuilds/updates) never compounds the scale.
    """
    escala = _estado["fonte"]
    if escala == 1.0:
        _tamanhos_base.pop(id(texto), None)
        return valor
    base, escalado = _tamanhos_base.get(id(texto), (None, None))
    if escalado is not None and abs(valor - escalado) < 0.01:
        return valor
    novo = round(valor * escala, 2)
    _tamanhos_base[id(texto)] = (valor, novo)
    return novo
