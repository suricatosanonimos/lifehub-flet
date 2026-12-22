"""Som do Meu Dia: sino de fim de foco e ruído de fundo (foco).

Sem arquivo de áudio no repositório/APK: os sons são GERADOS em WAV
com a biblioteca padrão (wave + math + random com semente fixa) e
tocados pela extensão oficial `flet-audio` 1.1.4 (mesma versão do
Flet; `Audio(src=bytes, release_mode=LOOP)` conferido na .venv).
Isso permite ruído branco/rosa/marrom em loop local de verdade.

Limites honestos:
- Com o app FECHADO quem avisa o fim do Pomodoro é a notificação
  nativa agendada (app/notificacoes.py), com o som do sistema — o
  sino daqui toca com o app aberto/em segundo plano vivo.
- Se a extensão não estiver disponível (web sem suporte, teste),
  tudo vira no-op silencioso + vibração (ft.HapticFeedback) quando
  houver página de verdade. Nunca quebra a tela.
- Áudio de verdade só se valida no APK instalado (autoplay/política
  do Android); aqui a geração e as chamadas são testadas sem aparelho.
"""

import io
import math
import random
import struct
import threading
import wave

TAXA = 22050  # Hz — suficiente p/ sino/ruído e leve em memória
_cache: dict = {}
_cache_lock = threading.Lock()
# Serializa a GERAÇÃO (só threads de fundo geram; a UI nunca espera):
# dois pedidos do mesmo ruído não geram duas vezes.
_geracao_lock = threading.Lock()


def _wav(amostras: list[float], taxa: int = TAXA) -> bytes:
    """Amostras float [-1,1] -> WAV PCM 16 bits mono."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        quadros = b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, a)) * 32767))
            for a in amostras)
        arquivo.writeframes(quadros)
    return buffer.getvalue()


def gerar_sino(duracao: float = 1.6) -> bytes:
    """Sino suave de duas notas (mi -> lá) com decaimento exponencial."""
    with _cache_lock:
        if "sino" in _cache:
            return _cache["sino"]
    total = int(TAXA * duracao)
    amostras = []
    for i in range(total):
        t = i / TAXA
        valor = 0.0
        for inicio, frequencia, ganho in ((0.0, 659.25, 0.55),
                                          (0.35, 880.0, 0.45)):
            if t >= inicio:
                dt = t - inicio
                envelope = math.exp(-3.2 * dt)
                valor += ganho * envelope * (
                    math.sin(2 * math.pi * frequencia * dt)
                    + 0.35 * math.sin(2 * math.pi * frequencia * 2 * dt)
                    + 0.12 * math.sin(2 * math.pi * frequencia * 3 * dt))
        amostras.append(valor * 0.8)
    dados = _wav(amostras)
    with _cache_lock:
        _cache["sino"] = dados
    return dados


def gerar_ruido(tipo: str = "branco", duracao: float = 30.0) -> bytes:
    """Ruído em loop sem clique: crossfade de 1s entre fim e começo.

    branco: todas as frequências; rosa: filtro 1/f aproximado
    (Paul Kellet); marrom: integração (grave, tipo chuva distante).
    """
    tipo = tipo if tipo in ("branco", "rosa", "marrom") else "branco"
    chave = f"ruido_{tipo}"
    with _cache_lock:
        if chave in _cache:
            return _cache[chave]
    rng = random.Random(20261222)  # determinístico (testável)
    total = int(TAXA * duracao)
    brutos = [rng.uniform(-1.0, 1.0) for _ in range(total)]
    if tipo == "branco":
        amostras = [a * 0.32 for a in brutos]
    elif tipo == "rosa":
        b0 = b1 = b2 = 0.0
        amostras = []
        for a in brutos:
            b0 = 0.99765 * b0 + a * 0.0990460
            b1 = 0.96300 * b1 + a * 0.2965164
            b2 = 0.57000 * b2 + a * 1.0526913
            amostras.append((b0 + b1 + b2 + a * 0.1848) * 0.16)
    else:  # marrom
        acumulado = 0.0
        amostras = []
        for a in brutos:
            acumulado = (acumulado + 0.02 * a) / 1.02
            amostras.append(acumulado * 3.2)
    # Crossfade circular: o fim mistura no começo (loop sem estalo).
    fade = TAXA  # 1 segundo
    for i in range(fade):
        peso = i / fade
        amostras[i] = amostras[i] * peso + amostras[total - fade + i] \
            * (1 - peso)
    amostras = amostras[:total - fade]
    pico = max(0.001, max(abs(a) for a in amostras))
    alvo = {"branco": 0.30, "rosa": 0.42, "marrom": 0.55}[tipo]
    amostras = [a / pico * alvo for a in amostras]
    dados = _wav(amostras)
    with _cache_lock:
        _cache[chave] = dados
    return dados


def _em_cache(chave: str):
    with _cache_lock:
        return _cache.get(chave)


def gerar_ruido_async(tipo: str, ao_pronto):
    """Gera o ruído fora da thread da UI e chama ao_pronto(bytes).

    Gerar 30s de ruído são ~660 mil amostras em Python puro: na thread
    da UI isso congelava a tela do foco por um tempo visível a cada
    troca de ruído. Se já está em cache, entrega na hora (sem thread).
    """
    tipo = tipo if tipo in ("branco", "rosa", "marrom") else "branco"
    pronto = _em_cache(f"ruido_{tipo}")
    if pronto is not None:
        ao_pronto(pronto)
        return

    def gerar():
        with _geracao_lock:
            dados = gerar_ruido(tipo)
        ao_pronto(dados)

    threading.Thread(target=gerar, daemon=True).start()


class ServicoAudio:
    """Toca sino/ruído via flet-audio; vibra via HapticFeedback.

    Instanciar uma vez (main.py) e passar para a tela de foco.
    Em página falsa/teste, `disponivel` é False e nada é chamado.
    """

    def __init__(self, page=None, banco=None):
        self.page = page
        self.banco = banco
        self._sino = None
        self._ruido = None
        self._haptico = None
        self.ruido_atual = "nenhum"
        # Token do pedido de ruído vigente: geração antiga que termina
        # tarde não pode tocar por cima de um "parar"/troca mais novo.
        self._pedido_ruido = 0
        self._sino_pronto = False
        servicos = getattr(page, "services", None)
        if servicos is None:
            return
        try:
            from flet_audio import Audio, ReleaseMode

            # src entra depois: gerar o sino também sai da thread da UI
            # (a abertura do app não espera a geração).
            self._sino = Audio(volume=0.9)
            self._ruido = Audio(release_mode=ReleaseMode.LOOP, volume=0.5)
            servicos.append(self._sino)
            servicos.append(self._ruido)
            self._preparar_sino()
        except Exception:
            self._sino = self._ruido = None
        try:
            import flet as ft

            self._haptico = ft.HapticFeedback()
            servicos.append(self._haptico)
        except Exception:
            self._haptico = None

    @property
    def disponivel(self) -> bool:
        return self._sino is not None

    def _rodar(self, corrotina):
        executar = getattr(self.page, "run_task", None)
        if executar is None:
            corrotina.close()
            return

        async def _executar():
            try:
                await corrotina
            except Exception:
                pass  # áudio nunca derruba o app

        try:
            executar(_executar)
        except Exception:
            corrotina.close()

    def _preparar_sino(self, ao_pronto=None):
        """Gera o sino em thread de fundo; ao_pronto() quando der p/ tocar."""
        if self._sino is None:
            return
        if self._sino_pronto:
            if ao_pronto:
                ao_pronto()
            return

        def gerar():
            with _geracao_lock:
                dados = gerar_sino()
            if self._sino is None:
                return
            self._sino.src = dados
            self._sino_pronto = True
            try:
                self._sino.update()
            except Exception:
                pass
            if ao_pronto:
                ao_pronto()

        threading.Thread(target=gerar, daemon=True).start()

    def tocar_sino(self):
        if self._sino is None:
            return
        if self._sino_pronto:
            self._rodar(self._sino.play())
        else:  # ainda gerando: toca assim que ficar pronto
            self._preparar_sino(
                lambda: self._rodar(self._sino.play()))

    def vibrar(self):
        if self._haptico is not None:
            self._rodar(self._haptico.vibrate())

    def avisar_fim(self, som: bool = True, vibracao: bool = True):
        if som:
            self.tocar_sino()
        if vibracao:
            self.vibrar()

    def iniciar_ruido(self, tipo: str, volume: float = 0.5):
        """Começa o ruído sem travar a UI: a geração roda em thread."""
        if tipo not in ("branco", "rosa", "marrom"):
            self.parar_ruido()
            return
        self.ruido_atual = tipo
        self._pedido_ruido += 1
        pedido = self._pedido_ruido
        if self._ruido is None:
            return
        volume = max(0.0, min(1.0, float(volume)))

        def aplicar(dados):
            # Pedido vencido (parou/trocou enquanto gerava): não toca.
            if pedido != self._pedido_ruido or self._ruido is None:
                return
            self._ruido.src = dados
            self._ruido.volume = volume
            try:
                self._ruido.update()
            except Exception:
                pass
            self._rodar(self._ruido.play())

        gerar_ruido_async(tipo, aplicar)

    def ajustar_volume_ruido(self, volume: float):
        if self._ruido is not None:
            self._ruido.volume = max(0.0, min(1.0, float(volume)))
            try:
                self._ruido.update()
            except Exception:
                pass

    def parar_ruido(self):
        self.ruido_atual = "nenhum"
        self._pedido_ruido += 1  # invalida geração em andamento
        if self._ruido is not None:
            self._rodar(self._ruido.pause())
