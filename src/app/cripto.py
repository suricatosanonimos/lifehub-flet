"""Criptografia local do Meu Dia: AES-256-GCM + chave do aparelho.

Por que implementação própria (só biblioteca padrão)?
- O Flet 1.1.4 não traz cifra para o banco; traz a extensão oficial
  `flet-secure-storage` 1.1.4 (Keystore/EncryptedSharedPreferences no
  Android), usada em main.py para GUARDAR a chave — nunca os dados.
- `cryptography` (AES-GCM/Fernet prontos), `pycryptodome` e SQLCipher
  (`sqlcipher3`/`pysqlcipher3`) não publicam wheels Android no PyPI
  (conferido em 2026-12-22): incluí-los quebraria o `flet build apk`.
  SQLCipher, portanto, não é viável sem compilar nativo no build.
- Resta AES-256-GCM em Python puro, validado contra vetores NIST
  (tests/test_cripto.py). É mais lento que nativo (~0,5 MB/s), mas o
  banco pessoal é pequeno e a persistência roda em thread de fundo
  com coalescência (app/db.py); a interface nunca espera a cifra.

Formato do envelope: MAGICO(5) + nonce(12) + texto cifrado + tag(16).
Nonce aleatório de 96 bits a cada gravação (nunca reutilizado com a
mesma chave na prática: 2^32 gravações ainda mantêm colisão ~2^-33).
O AAD amarra o envelope ao contexto ("banco" / "ia_chave"): trocar um
envelope de lugar faz a tag falhar.

A chave (32 bytes aleatórios) nasce no aparelho e nunca sai dele:
- Android empacotado: flet-secure-storage (main.py injeta);
- reserva (web/desktop/sem extensão): arquivo 0600 na pasta privada
  do app (ChaveArquivo abaixo) — mesmo nível de proteção do banco
  em claro de antes, mas o arquivo do banco em si vai cifrado.
Sem a chave certa, decifrar levanta ErroCriptografia e nada é lido.
"""

import base64
import hmac
import os
import secrets

MAGICO = b"MDIA1"
TAMANHO_CHAVE = 32
_TAMANHO_NONCE = 12
_TAMANHO_TAG = 16

# Contextos (AAD) dos envelopes.
CONTEXTO_BANCO = b"meu-dia/banco/v1"
CONTEXTO_IA = b"meu-dia/ia_chave/v1"
PREFIXO_SEGREDO = "enc:v1:"


class ErroCriptografia(Exception):
    """Chave errada, dado adulterado ou envelope inválido."""


# --------------------------------------------------------------- AES-256
def _gerar_sbox() -> list:
    def mul(a, b):
        r = 0
        while b:
            if b & 1:
                r ^= a
            a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
            b >>= 1
        return r

    sbox = []
    for i in range(256):
        inv = 0 if i == 0 else next(j for j in range(1, 256)
                                    if mul(i, j) == 1)
        s = inv
        for k in range(1, 5):
            s ^= ((inv << k) | (inv >> (8 - k))) & 0xFF
        sbox.append((s ^ 0x63) & 0xFF)
    return sbox


_SBOX = _gerar_sbox()


def _xt(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _gerar_tabelas():
    te0, te1, te2, te3 = [0] * 256, [0] * 256, [0] * 256, [0] * 256
    for i, s in enumerate(_SBOX):
        x2 = _xt(s)
        x3 = x2 ^ s
        te0[i] = (x2 << 24) | (s << 16) | (s << 8) | x3
        te1[i] = (x3 << 24) | (x2 << 16) | (s << 8) | s
        te2[i] = (s << 24) | (x3 << 16) | (x2 << 8) | s
        te3[i] = (s << 24) | (s << 16) | (x3 << 8) | x2
    return te0, te1, te2, te3


_TE0, _TE1, _TE2, _TE3 = _gerar_tabelas()
_RCON = (1, 2, 4, 8, 16, 32, 64)


def _expandir_chave(chave: bytes) -> list:
    w = [int.from_bytes(chave[i:i + 4], "big") for i in range(0, 32, 4)]
    for i in range(8, 60):
        t = w[i - 1]
        if i % 8 == 0:
            t = ((_SBOX[(t >> 16) & 0xFF] << 24)
                 | (_SBOX[(t >> 8) & 0xFF] << 16)
                 | (_SBOX[t & 0xFF] << 8)
                 | _SBOX[(t >> 24) & 0xFF]) ^ (_RCON[i // 8 - 1] << 24)
        elif i % 8 == 4:
            t = ((_SBOX[(t >> 24) & 0xFF] << 24)
                 | (_SBOX[(t >> 16) & 0xFF] << 16)
                 | (_SBOX[(t >> 8) & 0xFF] << 8)
                 | _SBOX[t & 0xFF])
        w.append(w[i - 8] ^ t)
    return w


def _aes_bloco(w: list, bloco: bytes) -> bytes:
    a0 = int.from_bytes(bloco[0:4], "big") ^ w[0]
    a1 = int.from_bytes(bloco[4:8], "big") ^ w[1]
    a2 = int.from_bytes(bloco[8:12], "big") ^ w[2]
    a3 = int.from_bytes(bloco[12:16], "big") ^ w[3]
    te0, te1, te2, te3 = _TE0, _TE1, _TE2, _TE3
    for r in range(1, 14):
        k = r * 4
        a0, a1, a2, a3 = (
            te0[a0 >> 24] ^ te1[(a1 >> 16) & 0xFF]
            ^ te2[(a2 >> 8) & 0xFF] ^ te3[a3 & 0xFF] ^ w[k],
            te0[a1 >> 24] ^ te1[(a2 >> 16) & 0xFF]
            ^ te2[(a3 >> 8) & 0xFF] ^ te3[a0 & 0xFF] ^ w[k + 1],
            te0[a2 >> 24] ^ te1[(a3 >> 16) & 0xFF]
            ^ te2[(a0 >> 8) & 0xFF] ^ te3[a1 & 0xFF] ^ w[k + 2],
            te0[a3 >> 24] ^ te1[(a0 >> 16) & 0xFF]
            ^ te2[(a1 >> 8) & 0xFF] ^ te3[a2 & 0xFF] ^ w[k + 3],
        )
    s = _SBOX
    saida = bytes((
        s[a0 >> 24], s[(a1 >> 16) & 0xFF], s[(a2 >> 8) & 0xFF], s[a3 & 0xFF],
        s[a1 >> 24], s[(a2 >> 16) & 0xFF], s[(a3 >> 8) & 0xFF], s[a0 & 0xFF],
        s[a2 >> 24], s[(a3 >> 16) & 0xFF], s[(a0 >> 8) & 0xFF], s[a1 & 0xFF],
        s[a3 >> 24], s[(a0 >> 16) & 0xFF], s[(a1 >> 8) & 0xFF], s[a2 & 0xFF],
    ))
    final = b"".join(w[56 + i].to_bytes(4, "big") for i in range(4))
    return bytes(x ^ y for x, y in zip(saida, final))


# ------------------------------------------------------------------ GHASH
_R = 0xE1000000000000000000000000000000


def _gf_mul(x: int, y: int) -> int:
    """Multiplicação GF(2^128) do GCM (algoritmo da especificação)."""
    z = 0
    v = y
    for i in range(128):
        if (x >> (127 - i)) & 1:
            z ^= v
        v = (v >> 1) ^ _R if v & 1 else v >> 1
    return z


class _Ghash:
    """GHASH com tabelas de 4 bits pré-computadas para H (por chave)."""

    def __init__(self, h: bytes):
        inteiro_h = int.from_bytes(h, "big")
        # tabela[posição do nibble][valor] = (valor << deslocamento) * H
        self._tabelas = [
            [_gf_mul(valor << (124 - 4 * pos), inteiro_h)
             for valor in range(16)]
            for pos in range(32)
        ]
        self._y = 0

    def _bloco(self, bloco: bytes):
        inteiro = int.from_bytes(bloco, "big") ^ self._y
        resultado = 0
        for pos in range(32):
            resultado ^= self._tabelas[pos][(inteiro >> (124 - 4 * pos))
                                            & 0xF]
        self._y = resultado

    def atualizar(self, dados: bytes):
        for i in range(0, len(dados), 16):
            bloco = dados[i:i + 16]
            if len(bloco) < 16:
                bloco = bloco + b"\x00" * (16 - len(bloco))
            self._bloco(bloco)

    def finalizar(self, tamanho_aad: int, tamanho_cifrado: int) -> bytes:
        self._bloco((tamanho_aad * 8).to_bytes(8, "big")
                    + (tamanho_cifrado * 8).to_bytes(8, "big"))
        return self._y.to_bytes(16, "big")


# ------------------------------------------------------------ AES-256-GCM
def _gcm(chave: bytes, nonce: bytes, dados: bytes, aad: bytes,
         cifrando: bool, tag_esperada: bytes = b"") -> bytes:
    if len(chave) != TAMANHO_CHAVE:
        raise ErroCriptografia("Chave deve ter 32 bytes.")
    if len(nonce) != _TAMANHO_NONCE:
        raise ErroCriptografia("Nonce deve ter 12 bytes.")
    w = _expandir_chave(chave)
    j0 = nonce + b"\x00\x00\x00\x01"
    # CTR a partir de J0+1 (inc32 só nos últimos 32 bits).
    contador = 2
    saida = bytearray()
    for i in range(0, len(dados), 16):
        fluxo = _aes_bloco(w, nonce + contador.to_bytes(4, "big"))
        contador += 1
        trecho = dados[i:i + 16]
        saida.extend(x ^ y for x, y in zip(trecho, fluxo))
    cifrado = bytes(saida) if cifrando else dados
    ghash = _Ghash(_aes_bloco(w, bytes(16)))
    ghash.atualizar(aad)
    ghash.atualizar(cifrado)
    s = ghash.finalizar(len(aad), len(cifrado))
    mascara = _aes_bloco(w, j0)
    tag = bytes(x ^ y for x, y in zip(s, mascara))
    if cifrando:
        return bytes(saida) + tag
    if not hmac.compare_digest(tag, tag_esperada):
        raise ErroCriptografia(
            "Não foi possível abrir os dados cifrados: chave diferente "
            "da usada para gravar, ou arquivo adulterado/corrompido.")
    return bytes(saida)


def cifrar_bytes(chave: bytes, dados: bytes, contexto: bytes) -> bytes:
    """Envelope MAGICO+nonce+cifrado+tag, nonce novo a cada chamada."""
    nonce = secrets.token_bytes(_TAMANHO_NONCE)
    return MAGICO + nonce + _gcm(chave, nonce, dados, contexto, True)


def decifrar_bytes(chave: bytes, envelope: bytes, contexto: bytes) -> bytes:
    minimo = len(MAGICO) + _TAMANHO_NONCE + _TAMANHO_TAG
    if len(envelope) < minimo or not envelope.startswith(MAGICO):
        raise ErroCriptografia("Arquivo cifrado inválido ou truncado.")
    nonce = envelope[len(MAGICO):len(MAGICO) + _TAMANHO_NONCE]
    corpo = envelope[len(MAGICO) + _TAMANHO_NONCE:]
    return _gcm(chave, nonce, corpo[:-_TAMANHO_TAG], contexto, False,
                corpo[-_TAMANHO_TAG:])


def eh_envelope(dados: bytes) -> bool:
    return dados.startswith(MAGICO)


# ------------------------------------------- segredo curto (API key de IA)
def cifrar_segredo(chave: bytes, texto: str) -> str:
    """Texto -> 'enc:v1:<base64>' para guardar na tabela config."""
    if not texto:
        return ""
    envelope = cifrar_bytes(chave, texto.encode("utf-8"), CONTEXTO_IA)
    return PREFIXO_SEGREDO + base64.b64encode(envelope).decode("ascii")


def decifrar_segredo(chave: bytes, guardado: str) -> str:
    """Inverso de cifrar_segredo; texto antigo em claro passa como está
    (a migração em db.py regrava cifrado na abertura)."""
    if not guardado or not guardado.startswith(PREFIXO_SEGREDO):
        return guardado or ""
    try:
        envelope = base64.b64decode(
            guardado[len(PREFIXO_SEGREDO):], validate=True)
    except ValueError as erro:
        raise ErroCriptografia("Segredo guardado inválido.") from erro
    return decifrar_bytes(chave, envelope, CONTEXTO_IA).decode("utf-8")


# ------------------------------------------------------------------- chave
def gerar_chave() -> bytes:
    return secrets.token_bytes(TAMANHO_CHAVE)


def chave_para_texto(chave: bytes) -> str:
    return base64.b64encode(chave).decode("ascii")


def chave_de_texto(texto: str | None) -> bytes | None:
    """base64 -> 32 bytes, ou None se ausente/inválida."""
    if not texto:
        return None
    try:
        chave = base64.b64decode(texto.strip(), validate=True)
    except ValueError:
        return None
    return chave if len(chave) == TAMANHO_CHAVE else None


class ChaveArquivo:
    """Reserva: chave em arquivo 0600 na pasta privada do app.

    Usada quando o armazenamento seguro não está disponível
    (web/desktop/sem a extensão). No Android empacotado quem guarda
    é o flet-secure-storage (Keystore) — ver main.py. A criação usa
    O_EXCL: duas aberturas simultâneas não geram chaves diferentes.
    """

    NOME = ".meu-dia-chave"

    def __init__(self, pasta: str):
        self.caminho = os.path.join(pasta, self.NOME)

    def obter_ou_criar(self) -> bytes:
        existente = self._ler()
        if existente is not None:
            return existente
        os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
        chave = gerar_chave()
        try:
            fd = os.open(self.caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
        except FileExistsError:
            # Outra abertura criou primeiro: usa a dela.
            existente = self._ler()
            if existente is None:
                raise ErroCriptografia(
                    "Arquivo de chave existe mas está ilegível.")
            return existente
        try:
            os.write(fd, chave_para_texto(chave).encode("ascii"))
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            os.chmod(self.caminho, 0o600)
        except OSError:
            pass
        return chave

    def _ler(self) -> bytes | None:
        registro = self.ler_registro()
        if registro is None or registro_protegido(registro):
            return None
        return chave_de_texto(registro.get("chave"))

    def ler_registro(self) -> dict | None:
        """Registro guardado (JSON) ou None. Aceita o formato antigo
        (só a chave em base64) como registro sem PIN."""
        import json

        try:
            with open(self.caminho, "r", encoding="utf-8") as arquivo:
                texto = arquivo.read().strip()
        except OSError:
            return None
        if not texto:
            return None
        try:
            registro = json.loads(texto)
        except ValueError:
            chave = chave_de_texto(texto)
            return registro_sem_pin(chave) if chave else None
        return registro if isinstance(registro, dict) else None

    def gravar_registro(self, registro: dict):
        """Grava o registro atomicamente (tmp 0600 + replace + fsync)."""
        import json

        pasta = os.path.dirname(self.caminho) or "."
        os.makedirs(pasta, exist_ok=True)
        temporario = self.caminho + ".tmp"
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                     0o600)
        try:
            os.write(fd, json.dumps(registro).encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, self.caminho)
        try:
            os.chmod(self.caminho, 0o600)
        except OSError:
            pass


# ------------------------------------------------- PIN (bloqueio do app)
# Com PIN ativado, a chave-mestra NÃO fica guardada em claro nem no
# armazenamento seguro: fica embrulhada (AES-256-GCM) por uma chave
# derivada do PIN com PBKDF2-HMAC-SHA256 (sal aleatório, 600 mil
# iterações — recomendação OWASP 2023 para PBKDF2-HMAC-SHA256).
# Sem o PIN, ninguém abre o banco, nem com o arquivo na mão.
# Consequência honesta, avisada na tela: esqueceu o PIN = os dados
# não têm recuperação; o caminho é apagar tudo e recomeçar.
CONTEXTO_CHAVE = b"meu-dia/chave-mestra/v1"
ITERACOES_PIN = 600_000
PIN_MIN = 4
PIN_MAX = 12


def validar_pin(pin: str) -> str:
    """PIN numérico de 4 a 12 dígitos; ValueError com mensagem clara."""
    pin = (pin or "").strip()
    if not pin.isdigit() or not (PIN_MIN <= len(pin) <= PIN_MAX):
        raise ValueError(
            f"O PIN deve ter de {PIN_MIN} a {PIN_MAX} números.")
    return pin


def _derivar_kek(pin: str, sal: bytes, iteracoes: int) -> bytes:
    import hashlib

    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), sal,
                               iteracoes, dklen=TAMANHO_CHAVE)


def registro_sem_pin(chave: bytes) -> dict:
    """Registro da chave sem PIN (protegida só pelo armazenamento)."""
    return {"v": 1, "protegido": False, "chave": chave_para_texto(chave)}


def registro_com_pin(chave: bytes, pin: str) -> dict:
    """Registro com a chave-mestra embrulhada pela KEK do PIN."""
    pin = validar_pin(pin)
    sal = secrets.token_bytes(16)
    kek = _derivar_kek(pin, sal, ITERACOES_PIN)
    envelope = cifrar_bytes(kek, chave, CONTEXTO_CHAVE)
    return {
        "v": 1,
        "protegido": True,
        "sal": base64.b64encode(sal).decode("ascii"),
        "iteracoes": ITERACOES_PIN,
        "envelope": base64.b64encode(envelope).decode("ascii"),
    }


def registro_protegido(registro: dict | None) -> bool:
    return bool(registro and registro.get("protegido"))


def abrir_registro(registro: dict, pin: str | None = None) -> bytes:
    """Registro -> chave-mestra. PIN errado/ausente: ErroCriptografia."""
    if not isinstance(registro, dict) or registro.get("v") != 1:
        raise ErroCriptografia("Registro de chave inválido.")
    if not registro.get("protegido"):
        chave = chave_de_texto(registro.get("chave"))
        if chave is None:
            raise ErroCriptografia("Registro de chave inválido.")
        return chave
    if not pin:
        raise ErroCriptografia("PIN necessário para abrir o app.")
    try:
        sal = base64.b64decode(registro["sal"], validate=True)
        envelope = base64.b64decode(registro["envelope"], validate=True)
        iteracoes = int(registro["iteracoes"])
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroCriptografia("Registro de chave inválido.") from erro
    if iteracoes < 100_000:  # registro adulterado enfraquecendo o KDF
        raise ErroCriptografia("Registro de chave inválido.")
    kek = _derivar_kek(pin.strip(), sal, iteracoes)
    return decifrar_bytes(kek, envelope, CONTEXTO_CHAVE)


def atraso_bloqueio(tentativas_erradas: int) -> int:
    """Segundos de espera após N PINs errados seguidos (anti-força-bruta
    na tela; o KDF já torna cada tentativa cara)."""
    if tentativas_erradas < 5:
        return 0
    return min(300, 30 * 2 ** (tentativas_erradas - 5))
