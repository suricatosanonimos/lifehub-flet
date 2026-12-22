"""Meu Dia sound: focus-end bell and background noise (focus).

No audio file in the repo/APK: sounds are GENERATED as WAV with the
standard library (wave + math + random with a fixed seed) and played
by the official `flet-audio` 1.1.4 extension (same version as Flet;
`Audio(src=bytes, release_mode=LOOP)` checked in .venv).
That enables real local white/pink/brown noise loops.

Honest limits:
- With the app CLOSED, the scheduled native notification
  (app/notificacoes.py) announces the Pomodoro end with the system
  sound — this bell plays with the app open/alive in background.
- If the extension is unavailable (unsupported web, tests),
  everything becomes a silent no-op + vibration (ft.HapticFeedback)
  when there is a real page. It never breaks the screen.
- Real audio is only validated in the installed APK (autoplay/Android
  policy); here generation and calls are tested without a device.
"""

import array
import io
import math
import random
import struct
import threading
import wave

TAXA = 22050  # Hz — enough for bell/noise and light in memory
_cache: dict = {}
_cache_lock = threading.Lock()
# Serializes GENERATION (only background threads generate; the UI never waits):
# two requests for the same noise do not generate twice.
_geracao_lock = threading.Lock()


def _wav(amostras: list[float], taxa: int = TAXA) -> bytes:
    """Float samples [-1,1] -> 16-bit mono PCM WAV."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        # array('h') packs ~660k samples far faster than struct.pack
        # per sample in a generator join.
        quadros = array.array(
            "h", (int(max(-1.0, min(1.0, a)) * 32767) for a in amostras))
        if struct.pack("<h", 1) != array.array("h", [1]).tobytes():
            quadros.byteswap()
        arquivo.writeframes(quadros.tobytes())
    return buffer.getvalue()


def gerar_sino(duracao: float = 1.6) -> bytes:
    """Soft two-note bell (E -> A) with exponential decay."""
    chave = "sino" if duracao == 1.6 else f"sino_{duracao}"
    with _cache_lock:
        if chave in _cache:
            return _cache[chave]
    total = max(0, int(TAXA * duracao))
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
        _cache[chave] = dados
    return dados


def gerar_ruido(tipo: str = "branco", duracao: float = 30.0) -> bytes:
    """Click-free looping noise: 1s crossfade between end and start.
    
    white: all frequencies; pink: approximate 1/f filter
    (Paul Kellet); brown: integration (low, like distant rain).
    """
    tipo = tipo if tipo in ("branco", "rosa", "marrom") else "branco"
    # The crossfade needs 1s of headroom; shorter requests clamp to 2s.
    duracao = max(2.0, float(duracao or 30.0))
    chave = f"ruido_{tipo}" if duracao == 30.0 \
        else f"ruido_{tipo}_{duracao}"
    with _cache_lock:
        if chave in _cache:
            return _cache[chave]
    rng = random.Random(20261222)  # deterministic (testable)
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
    else:  # brown
        acumulado = 0.0
        amostras = []
        for a in brutos:
            acumulado = (acumulado + 0.02 * a) / 1.02
            amostras.append(acumulado * 3.2)
    # Circular crossfade: the end blends into the start (pop-free loop).
    fade = TAXA  # 1 second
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
    """Generate the noise off the UI thread and call ao_pronto(bytes).
    
    Generating 30s of noise is ~660k samples in pure Python: on the UI
    thread that froze the focus screen visibly on every noise switch.
    If already cached, deliver immediately (no thread).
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
    """Play bell/noise via flet-audio; vibrate via HapticFeedback.
    
    Instantiate once (main.py) and pass to the focus screen.
    On a fake page/tests, `disponivel` is False and nothing is called.
    """

    def __init__(self, page=None, banco=None):
        self.page = page
        self.banco = banco
        self._sino = None
        self._ruido = None
        self._haptico = None
        self.ruido_atual = "nenhum"
        # Token of the current noise request: an old generation finishing
        # late must not play over a newer "stop"/switch.
        self._pedido_ruido = 0
        self._sino_pronto = False
        servicos = getattr(page, "services", None)
        if servicos is None:
            return
        try:
            from flet_audio import Audio, ReleaseMode

            # src comes later: generating the bell also leaves the UI thread
            # (app startup does not wait for generation).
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
                pass  # audio never crashes the app

        try:
            executar(_executar)
        except Exception:
            corrotina.close()

    def _preparar_sino(self, ao_pronto=None):
        """Generate the bell in a background thread; ao_pronto() when playable."""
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
        else:  # still generating: play as soon as ready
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
        """Start noise without freezing the UI: generation runs in a thread."""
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
            # Stale request (stopped/switched while generating): do not play.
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
        self._pedido_ruido += 1  # invalidate in-progress generation
        if self._ruido is not None:
            self._rodar(self._ruido.pause())
