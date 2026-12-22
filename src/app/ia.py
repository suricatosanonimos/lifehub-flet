"""Conexão de IA do Meu Dia via API key (Gemini, GPT, Groq ou Grok).

A chave fica guardada só no SQLite local do aparelho (tabela config),
nunca no código, no backup nem em log/erro. As chamadas são HTTPS com
urllib (biblioteca padrão), sem dependência extra.

Cada provedor tem a SUA chave (``ia_chave_gemini``, ``ia_chave_gpt``,
``ia_chave_groq``, ``ia_chave_grok``) e o SEU modelo editável
(``ia_modelo_<provedor>``; vazio = padrão daqui). Antes havia uma
chave única (``ia_chave``) para todos: trocar de provedor mostrava —
e podia salvar — a chave do provedor errado, e a IA "não funcionava"
sem explicação. A chave antiga é migrada para o provedor dono dela
(pelo formato, ex.: ``AIza...``/``AQ....`` = Gemini, ``gsk_...`` =
Groq) ou, se o formato for desconhecido, para o provedor que estava
selecionado. Modelo salvo já aposentado pelo provedor (ex.:
``gemini-2.0-flash``) é migrado para o padrão atual.

Colar a chave no celular costuma trazer espaço, quebra de linha ou
aspas junto: a chave é limpa (``limpar_chave``) antes de salvar e de
usar, porque espaço/quebra no cabeçalho HTTP quebrava a chamada com
um erro técnico em inglês que ainda ecoava a chave na tela.

Erro da API nunca é JSON cru: o corpo do erro é lido só para
classificar a causa (chave inválida × modelo aposentado × cota ×
permissão) e a tela recebe a explicação em pt-BR. Isso importa
porque, por exemplo, o Gemini responde chave inválida com HTTP 400
— que antes virava "confira o nome do modelo" e mandava a pessoa
procurar o problema no lugar errado.

Estrutura preparada para MCP: as funções do app estão registradas em
app/tools.py como ferramentas chamáveis (nome, descrição, parâmetros e
função). Nesta versão o assistente usa essas ferramentas diretamente
(ex.: salvar flashcards gerados); um servidor MCP completo fica para
uma próxima versão.
"""

import http.client
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request

# Provedores suportados. "url" é a base OpenAI-compatível (None =
# Gemini, que tem formato próprio). Padrões conferidos em 22/12/2026:
# o Gemini aposentou o gemini-2.0-flash (a API indica
# models/gemini-3.8-flash) e o gpt-4o-mini está depreciado, com
# desligamento em 14/01/2027 e substituto indicado gpt-6-luna. O
# modelo é editável na tela, então padrão velho não trava o app.
PROVEDORES = {
    "gemini": {
        "nome": "Gemini (Google)",
        "modelo": "gemini-3.8-flash",
        "url": None,
        "prefixos": ("AIza", "AQ."),
        "formato": "AIza… ou AQ.…",
        "onde_criar": "Google AI Studio (aistudio.google.com)",
    },
    "gpt": {
        "nome": "GPT (OpenAI)",
        "modelo": "gpt-6-luna",
        "url": "https://api.openai.com/v1",
        "prefixos": ("sk-",),
        "formato": "sk-…",
        "onde_criar": "OpenAI (platform.openai.com)",
    },
    "groq": {
        "nome": "Groq",
        "modelo": "openai/gpt-oss-20b",
        "url": "https://api.groq.com/openai/v1",
        "prefixos": ("gsk_",),
        "formato": "gsk_…",
        "onde_criar": "Groq (console.groq.com)",
    },
    "grok": {
        "nome": "Grok (xAI)",
        "modelo": "grok-4.3",
        "url": "https://api.x.ai/v1",
        "prefixos": ("xai-",),
        "formato": "xai-…",
        "onde_criar": "xAI (console.x.ai)",
    },
}

# Compatibilidade: telas/testes antigos leem o padrão daqui.
MODELOS = {chave: info["modelo"] for chave, info in PROVEDORES.items()}

_ALIASES_PROVEDOR = {
    "google": "gemini",
    "openai": "gpt",
    "chatgpt": "gpt",
    "xai": "grok",
    "x.ai": "grok",
}

# Modelos que o provedor já aposentou/desligou: se estiverem salvos
# nas configurações, a chamada só daria erro de modelo — então o app
# migra para o padrão atual em vez de insistir no nome morto.
# Prefixo (terminado em "-") casa a família inteira de snapshots.
_MODELOS_APOSENTADOS = {
    "gemini": (
        "gemini-pro", "gemini-1.0-", "gemini-1.5-", "gemini-2.0-",
        "gemini-exp-", "learnlm-",
    ),
    "gpt": (
        "gpt-3.5-", "gpt-4o-mini", "gpt-4-turbo", "gpt-4-0314",
        "gpt-4-0613", "gpt-4-1106-", "gpt-4-0125-", "text-davinci-",
        "davinci", "babbage",
    ),
    "groq": (
        "llama3-8b-", "llama3-70b-", "llama-3.2-1b-preview",
        "llama-3.2-3b-preview", "llama-3.2-11b-vision-preview",
        "llama-3.2-90b-vision-preview", "mixtral-8x7b-",
        "gemma-7b-", "gemma2-9b-", "deepseek-r1-distill-llama-70b",
    ),
    "grok": (
        "grok-beta", "grok-2", "grok-2-", "grok-3", "grok-3-",
        "grok-4-0709", "grok-4-fast", "grok-4-1-fast",
        "grok-code-fast-",
    ),
}

# Tempo máximo de UMA chamada de rede. Sem isso, rede pendurada
# deixava a tela em "ocupada" para sempre.
TIMEOUT_SEGUNDOS = 45
TIMEOUT_TESTE_SEGUNDOS = 30

# Sem User-Agent próprio, o urllib se apresenta como
# "Python-urllib/3.x" e o Groq (atrás do Cloudflare) bloqueia a
# chamada com 403 antes mesmo de olhar a chave — conferido com
# chave falsa: sem UA, 403/corte de conexão; com UA, 401
# invalid_api_key, que é a resposta certa.
USER_AGENT = "MeuDia/0.6.0 (Android; Flet)"

# Nome de modelo: letras/números e . _ - , com "/" separando trechos
# (o Groq usa nomes como "openai/gpt-oss-20b"). Espaço não entra.
_NOME_MODELO = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._\-]*"
    r"(/[A-Za-z0-9][A-Za-z0-9._\-]*)*$")

# Espaços de verdade e invisíveis que a cópia no celular traz junto.
_ESPACOS = re.compile(r"[\s​‌‍﻿⁠]+")
_ASPAS = "\"'`“”‘’"


class ErroIA(Exception):
    pass


# ------------------------------------------------------------ provedores

def normalizar_provedor(valor: str | None) -> str:
    """Provedor válido a partir do salvo (desconhecido = Gemini)."""
    nome = (valor or "").strip().lower()
    nome = _ALIASES_PROVEDOR.get(nome, nome)
    return nome if nome in PROVEDORES else "gemini"


def nome_provedor(provedor: str) -> str:
    return PROVEDORES[normalizar_provedor(provedor)]["nome"]


def modelo_padrao(provedor: str) -> str:
    return PROVEDORES[normalizar_provedor(provedor)]["modelo"]


def modelo_aposentado(provedor: str, modelo: str | None) -> bool:
    nome = (modelo or "").strip().lower()
    if nome.startswith("models/"):
        nome = nome[len("models/"):]
    if not nome:
        return False
    return any(nome == morto or nome.startswith(morto)
               for morto in _MODELOS_APOSENTADOS.get(
                   normalizar_provedor(provedor), ()))


def normalizar_modelo(provedor: str, modelo: str | None) -> str:
    """Nome do modelo pronto para a API (vazio/aposentado = padrão).

    Aceita o formato que a própria API sugere ("models/gemini-...")
    e recusa nome com espaço/caractere estranho com erro claro, em
    vez de montar uma URL quebrada e despejar o erro cru da API.
    """
    provedor = normalizar_provedor(provedor)
    nome = (modelo or "").strip().strip(_ASPAS).strip()
    if provedor == "gemini" and nome.lower().startswith("models/"):
        nome = nome[len("models/"):]
    if not nome or modelo_aposentado(provedor, nome):
        return modelo_padrao(provedor)
    if not _NOME_MODELO.match(nome):
        raise ErroIA(
            f"O nome do modelo “{nome}” não parece válido. Confira em "
            "Mais → Configurações → IA e API (ex.: "
            f"{modelo_padrao(provedor)}), ou deixe o campo vazio para "
            "usar o padrão.")
    return nome


# ------------------------------------------------------------------ chave

def limpar_chave(chave: str | None) -> str:
    """Chave pronta para o cabeçalho HTTP, sem sujeira da cópia.

    Remove espaços/quebras/invisíveis em qualquer posição (colar no
    celular quebra a chave no meio), aspas em volta e um "Bearer "
    colado junto. Nenhuma chave de verdade tem espaço dentro.
    """
    texto = _ESPACOS.sub("", chave or "")
    texto = texto.strip(_ASPAS)
    if texto.lower().startswith("bearer"):
        texto = texto[len("bearer"):].strip(_ASPAS)
    return texto


def detectar_provedor_pela_chave(chave: str | None) -> str | None:
    """Dono provável da chave pelo prefixo (None = formato novo)."""
    limpa = limpar_chave(chave)
    if not limpa:
        return None
    if limpa.startswith("sk-ant-"):
        return None  # Anthropic: nenhum provedor daqui aceita
    for provedor, info in PROVEDORES.items():
        if limpa.startswith(info["prefixos"]):
            return provedor
    return None


def aviso_formato_chave(provedor: str, chave: str | None) -> str | None:
    """Aviso de formato da chave (None = tudo certo). Nunca bloqueia:
    formato novo do provedor pode salvar e testar mesmo assim."""
    provedor = normalizar_provedor(provedor)
    info = PROVEDORES[provedor]
    limpa = limpar_chave(chave)
    if not limpa:
        return (f"Cole a chave do {info['nome']} criada em "
                f"{info['onde_criar']}.")
    if not limpa.isascii():
        return ("A chave tem caracteres estranhos (acentos ou símbolos "
                "que não fazem parte de API key). Copie de novo, só a "
                "chave, sem texto junto.")
    dono = detectar_provedor_pela_chave(limpa)
    if dono is not None and dono != provedor:
        return (f"Essa chave parece ser do {nome_provedor(dono)} "
                f"(começa com {PROVEDORES[dono]['formato']}), mas o "
                f"provedor selecionado é {info['nome']}. Troque o "
                "provedor acima ou cole a chave certa — do jeito que "
                "está, a API vai recusar.")
    if limpa.startswith("sk-ant-"):
        return ("Essa chave parece ser da Anthropic (Claude), que o "
                "app ainda não usa. Escolha Gemini, GPT, Groq ou Grok "
                "e cole a chave desse provedor.")
    if dono is None:
        return (f"Essa chave não começa com {info['formato']}, como as "
                f"chaves atuais do {info['nome']}. Confira se copiou a "
                "chave inteira, do site certo. Se o provedor mudou o "
                "formato, pode salvar e usar “Testar conexão” mesmo "
                "assim.")
    if len(limpa) < 20:
        return ("A chave parece curta demais — pode ter faltado um "
                "pedaço ao copiar. Confira e, se estiver completa, "
                "teste a conexão mesmo assim.")
    return None


# ------------------------------------------------------- config no aparelho

def chave_configurada(banco, provedor: str) -> str:
    """Chave salva DESTE provedor (migrando a chave única antiga).

    A antiga ``ia_chave`` só é aproveitada por quem é dono dela:
    pelo formato da chave ou, se o formato for desconhecido, pelo
    provedor que estava selecionado quando ela foi salva. Assim uma
    chave do Gemini nunca é enviada para a OpenAI/Groq/xAI (nem o
    contrário) só porque o provedor salvo era outro.
    """
    provedor = normalizar_provedor(provedor)
    especifica = limpar_chave(
        banco.obter_config(f"ia_chave_{provedor}", ""))
    if especifica:
        return especifica
    legada = limpar_chave(banco.obter_config("ia_chave", ""))
    if not legada:
        return ""
    dono = detectar_provedor_pela_chave(legada)
    ativo = normalizar_provedor(banco.obter_config("ia_provedor", ""))
    if dono == provedor or (dono is None and ativo == provedor):
        banco.salvar_config(f"ia_chave_{provedor}", legada)
        banco.salvar_config("ia_chave", "")
        return legada
    return ""


def salvar_chave(banco, provedor: str, chave: str | None) -> str:
    """Salva a chave limpa na gaveta do provedor. Devolve a limpa."""
    provedor = normalizar_provedor(provedor)
    limpa = limpar_chave(chave)
    banco.salvar_config(f"ia_chave_{provedor}", limpa)
    # A gaveta antiga não pode ressuscitar uma chave já substituída:
    # limpa se ela era deste provedor (ou igual à que acabou de salvar).
    legada = limpar_chave(banco.obter_config("ia_chave", ""))
    if legada and (legada == limpa
                   or detectar_provedor_pela_chave(legada) == provedor):
        banco.salvar_config("ia_chave", "")
    return limpa


def modelo_configurado(banco, provedor: str) -> str:
    """Modelo salvo (vazio/aposentado/quebrado = padrão, já migrado)."""
    provedor = normalizar_provedor(provedor)
    bruto = banco.obter_config(f"ia_modelo_{provedor}", "")
    try:
        modelo = normalizar_modelo(provedor, bruto)
    except ErroIA:
        modelo = modelo_padrao(provedor)
    if (bruto or "").strip() and modelo == modelo_padrao(provedor):
        # Aposentado, igual ao padrão ou inválido: grava vazio para
        # acompanhar o padrão do app nas próximas atualizações.
        banco.salvar_config(f"ia_modelo_{provedor}", "")
    return modelo


def configuracao(banco) -> tuple:
    """(provedor, chave, modelo) prontos para chamar a IA.

    Único caminho de leitura das telas (assistente, flashcards): é
    aqui que provedor antigo, chave da gaveta errada e modelo
    aposentado são corrigidos antes de qualquer chamada.
    """
    provedor = normalizar_provedor(banco.obter_config("ia_provedor", ""))
    return (provedor, chave_configurada(banco, provedor),
            modelo_configurado(banco, provedor))


def migrar_configuracao(banco) -> list:
    """Migra config antiga e devolve avisos em pt-BR para a tela."""
    avisos = []
    bruto = banco.obter_config("ia_provedor", "")
    provedor = normalizar_provedor(bruto)
    if bruto and bruto != provedor:
        banco.salvar_config("ia_provedor", provedor)
    legada = limpar_chave(banco.obter_config("ia_chave", ""))
    if legada:
        dono = detectar_provedor_pela_chave(legada) or provedor
        if not chave_configurada(banco, dono):
            salvar_chave(banco, dono, legada)
        else:
            banco.salvar_config("ia_chave", "")
        avisos.append(
            f"Sua chave que já estava salva foi guardada na gaveta do "
            f"{nome_provedor(dono)} (agora cada provedor tem a sua).")
    for nome in PROVEDORES:
        salvo = (banco.obter_config(f"ia_modelo_{nome}", "") or "").strip()
        if salvo and modelo_aposentado(nome, salvo):
            modelo_configurado(banco, nome)  # limpa e volta ao padrão
            avisos.append(
                f"O modelo “{salvo}” do {nome_provedor(nome)} foi "
                f"aposentado pelo provedor; voltei para o padrão "
                f"{modelo_padrao(nome)}.")
    return avisos


# ------------------------------------------------------------------- rede

def _detalhe_erro_http(corpo: bytes) -> str:
    """Código/status/mensagem do erro, só para classificar a causa.

    O texto nunca vai para a tela (pode ser JSON técnico e até ecoar
    dados do pedido); ele só escolhe a explicação em pt-BR.
    """
    try:
        dados = json.loads(corpo.decode("utf-8", "replace"))
    except (ValueError, AttributeError):
        return ""
    if not isinstance(dados, dict):
        return ""
    erro = dados.get("error")
    if isinstance(erro, str):
        return erro.lower()
    if not isinstance(erro, dict):
        return ""
    partes = [str(erro.get(campo) or "") for campo in
              ("code", "status", "type", "message")]
    for detalhe in erro.get("details") or []:
        if isinstance(detalhe, dict):
            partes.append(str(detalhe.get("reason") or ""))
    return " ".join(partes).lower()


def _mensagem_http(codigo: int, modelo: str, provedor: str = "gemini",
                   detalhe: str = "") -> str:
    """Erro da API em pt-BR, sem despejar o JSON cru na tela."""
    provedor = normalizar_provedor(provedor)
    info = PROVEDORES[provedor]
    texto = detalhe or ""
    onde = "Mais → Configurações → IA e API"
    if any(marca in texto for marca in (
            "api_key_invalid", "api key not valid", "invalid_api_key",
            "incorrect api key", "invalid api key", "unauthorized",
            "authentication", "invalid authentication")) \
            or codigo == 401:
        return (f"O {info['nome']} recusou a chave: ela parece "
                "inválida, incompleta ou de outro provedor. Confira "
                f"se copiou a chave inteira de {info['onde_criar']} e "
                f"se o provedor selecionado em {onde} é "
                f"{info['nome']}; depois use “Testar conexão”.")
    if any(marca in texto for marca in (
            "model_not_found", "model not found", "not_found",
            "is not found", "does not exist", "decommissioned",
            "deprecated", "no longer available", "not supported")) \
            or codigo == 404:
        return (f"O modelo “{modelo}” não foi encontrado no "
                f"{info['nome']} — ele pode ter sido aposentado pelo "
                f"provedor. Atualize o nome do modelo em {onde} (ou "
                f"deixe o campo vazio para usar o padrão "
                f"{modelo_padrao(provedor)}).")
    if any(marca in texto for marca in (
            "insufficient_quota", "resource_exhausted", "quota",
            "billing", "credit", "payment required")) or codigo == 402:
        return (f"A conta do {info['nome']} ficou sem cota/créditos "
                "ou o faturamento não está ativo. Confira limites e "
                f"pagamento em {info['onde_criar']} e tente de novo.")
    if "rate" in texto and "limit" in texto or codigo == 429:
        return ("Limite de uso da API atingido (muitas chamadas "
                "seguidas). Espere um pouco e tente de novo.")
    if codigo == 403 and "1010" in texto:
        return (f"O {info['nome']} bloqueou a chamada antes de "
                "conferir a chave (proteção contra robôs do "
                "provedor). Tente de novo daqui a pouco; se repetir "
                "sempre, atualize o app.")
    if codigo == 403 or "permission" in texto or "forbidden" in texto:
        return (f"O {info['nome']} negou o acesso com essa chave "
                "(sem permissão para este modelo, API não ativada ou "
                f"conta restrita). Confira a chave e a conta em "
                f"{info['onde_criar']}.")
    if codigo == 400 or "invalid_argument" in texto:
        return (f"O {info['nome']} recusou o pedido. Confira o nome "
                f"do modelo em {onde} (padrão: "
                f"{modelo_padrao(provedor)}) e use “Testar conexão” "
                "para ver o resultado na hora.")
    if codigo >= 500:
        return (f"O serviço do {info['nome']} está com problema "
                "agora. Tente de novo daqui a alguns minutos.")
    return (f"A API do {info['nome']} respondeu com erro ({codigo}). "
            "Tente de novo; se repetir, use “Testar conexão” em "
            f"{onde}.")


def _requisitar(requisicao, modelo: str, provedor: str,
                timeout: int, _tentativa: int = 1) -> dict:
    try:
        with urllib.request.urlopen(requisicao, timeout=timeout) as resp:
            bruto = resp.read()
    except urllib.error.HTTPError as erro:
        try:
            corpo = erro.read()
        except Exception:
            corpo = b""
        raise ErroIA(_mensagem_http(
            erro.code, modelo, provedor,
            _detalhe_erro_http(corpo))) from None
    except (TimeoutError, socket.timeout) as erro:
        raise ErroIA(
            "A IA demorou demais para responder e a chamada foi "
            "cancelada. Confira a conexão e tente de novo.") from erro
    except urllib.error.URLError as erro:
        if isinstance(erro.reason, (TimeoutError, socket.timeout)):
            raise ErroIA(
                "A IA demorou demais para responder e a chamada foi "
                "cancelada. Confira a conexão e tente de novo.") from erro
        if _tentativa < 2:
            time.sleep(0.5)
            return _requisitar(requisicao, modelo, provedor, timeout,
                               _tentativa + 1)
        raise ErroIA(
            "Sem conexão com a IA. Confira a internet do aparelho e "
            "tente de novo.") from erro
    except (ssl.SSLError, ConnectionError, http.client.HTTPException,
            OSError) as erro:
        # Queda antes da resposta (ex.: Cloudflare do Groq cortando
        # a conexão): uma nova tentativa resolve a maioria dos casos.
        if _tentativa < 2:
            time.sleep(0.5)
            return _requisitar(requisicao, modelo, provedor, timeout,
                               _tentativa + 1)
        raise ErroIA(
            "A conexão com a IA caiu no meio do caminho. Confira a "
            "internet do aparelho e tente de novo.") from erro
    except (ValueError, UnicodeEncodeError) as erro:
        # Cabeçalho inválido (ex.: chave com caractere estranho que
        # escapou da limpeza). A mensagem original ecoa a chave —
        # nunca repassar.
        raise ErroIA(
            "A chave tem algum caractere que a API não aceita. Copie "
            "a chave de novo, só ela, em Mais → Configurações → "
            "IA e API.") from erro
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as erro:
        raise ErroIA(
            "A IA respondeu num formato inesperado. Tente de novo; se "
            "repetir, confira o modelo em Mais → Configurações → "
            "IA e API.") from erro
    if not isinstance(dados, dict):
        raise ErroIA("A IA respondeu num formato inesperado. Tente de novo.")
    return dados


def _post_json(url: str, corpo: dict, cabecalhos: dict,
               modelo: str, provedor: str = "gemini",
               timeout: int = TIMEOUT_SEGUNDOS) -> dict:
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Accept": "application/json",
                 "User-Agent": USER_AGENT, **cabecalhos},
        method="POST",
    )
    return _requisitar(requisicao, modelo, provedor, timeout)


def _get_json(url: str, cabecalhos: dict, modelo: str, provedor: str,
              timeout: int = TIMEOUT_TESTE_SEGUNDOS) -> dict:
    requisicao = urllib.request.Request(
        url,
        headers={"Accept": "application/json",
                 "User-Agent": USER_AGENT, **cabecalhos},
        method="GET")
    return _requisitar(requisicao, modelo, provedor, timeout)


def _sem_chave_no_erro(erro: Exception, chave: str) -> ErroIA:
    mensagem = str(erro)
    if chave:
        mensagem = mensagem.replace(chave, "***")
    return ErroIA(mensagem)


def perguntar(provedor: str, chave: str, prompt: str,
              modelo: str | None = None,
              timeout: int = TIMEOUT_SEGUNDOS) -> str:
    """Envia um prompt ao provedor escolhido e devolve o texto."""
    if (provedor or "").strip().lower() not in PROVEDORES \
            and (provedor or "").strip().lower() not in _ALIASES_PROVEDOR:
        raise ErroIA(
            "Provedor de IA desconhecido. Escolha Gemini, GPT, Groq "
            "ou Grok em Mais → Configurações → IA e API.")
    provedor = normalizar_provedor(provedor)
    limpa = limpar_chave(chave)
    if not limpa:
        raise ErroIA(
            f"Cole sua API key do {nome_provedor(provedor)} em Mais → "
            "Configurações → IA e API.")
    try:
        return _perguntar(provedor, limpa, prompt, modelo, timeout)
    except ErroIA as erro:
        # A chave nunca aparece em erro/log/tela.
        raise _sem_chave_no_erro(erro, limpa) from None
    except (ValueError, UnicodeEncodeError):
        raise ErroIA(
            "A chave tem algum caractere que a API não aceita. Copie "
            "a chave de novo, só ela, em Mais → Configurações → "
            "IA e API.") from None


def _texto_gemini(dados: dict) -> str:
    if isinstance(dados.get("promptFeedback"), dict) \
            and dados["promptFeedback"].get("blockReason"):
        raise ErroIA(
            "O Gemini bloqueou esse pedido. Tente reformular o texto.")
    try:
        partes = dados["candidates"][0]["content"]["parts"]
        texto = "".join(
            parte.get("text", "") for parte in partes
            if isinstance(parte, dict) and not parte.get("thought"))
    except (KeyError, IndexError, TypeError) as erro:
        raise ErroIA(
            "O Gemini respondeu num formato inesperado (a resposta "
            "pode ter sido bloqueada). Tente reformular o pedido."
        ) from erro
    if not texto.strip():
        raise ErroIA(
            "O Gemini devolveu uma resposta vazia (pode ter sido "
            "bloqueada). Tente reformular o pedido.")
    return texto


def _texto_compativel(dados: dict, provedor: str) -> str:
    """Texto de uma resposta estilo OpenAI (GPT/Groq/Grok)."""
    nome = nome_provedor(provedor)
    try:
        conteudo = dados["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as erro:
        raise ErroIA(
            f"O {nome} respondeu num formato inesperado. Tente de novo."
        ) from erro
    if isinstance(conteudo, list):  # partes [{type: text, text: ...}]
        conteudo = "".join(
            parte.get("text", "") for parte in conteudo
            if isinstance(parte, dict))
    if not isinstance(conteudo, str) or not conteudo.strip():
        raise ErroIA(f"O {nome} devolveu uma resposta vazia. "
                     "Tente de novo.")
    return conteudo


# Compatibilidade com o nome antigo.
def _texto_gpt(dados: dict) -> str:
    return _texto_compativel(dados, "gpt")


def _perguntar(provedor: str, chave: str, prompt: str,
               modelo: str | None = None,
               timeout: int = TIMEOUT_SEGUNDOS) -> str:
    nome_modelo = normalizar_modelo(provedor, modelo)
    if provedor == "gemini":
        # Chave no cabeçalho, nunca na URL (não vaza em log de proxy).
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{nome_modelo}:generateContent"
        )
        dados = _post_json(
            url,
            {"contents": [{"parts": [{"text": prompt}]}]},
            {"x-goog-api-key": chave},
            nome_modelo, provedor, timeout,
        )
        return _texto_gemini(dados)
    # GPT/Groq/Grok: mesmo formato OpenAI-compatível, base diferente.
    dados = _post_json(
        f"{PROVEDORES[provedor]['url']}/chat/completions",
        {
            "model": nome_modelo,
            "messages": [{"role": "user", "content": prompt}],
        },
        {"Authorization": f"Bearer {chave}"},
        nome_modelo, provedor, timeout,
    )
    return _texto_compativel(dados, provedor)


def testar_conexao(provedor: str, chave: str,
                   modelo: str | None = None) -> str:
    """Chamada mínima de verdade; devolve o sucesso em pt-BR.

    Levanta ErroIA com a causa classificada (chave/modelo/cota/rede)
    quando falha — é o que o botão "Testar conexão" mostra na tela.
    Consome uma chamada curtinha da cota da pessoa.
    """
    provedor = normalizar_provedor(provedor)
    nome_modelo = normalizar_modelo(provedor, modelo)
    resposta = perguntar(
        provedor, chave, "Responda somente: OK", nome_modelo,
        timeout=TIMEOUT_TESTE_SEGUNDOS)
    trecho = " ".join(resposta.split())[:40]
    return (f"Conexão funcionando: o {nome_provedor(provedor)} "
            f"respondeu com o modelo {nome_modelo}"
            + (f" (“{trecho}”)." if trecho else "."))


def listar_modelos(provedor: str, chave: str) -> list:
    """Modelos que a API libera para esta chave (se ela permitir).

    Serve para diagnosticar "modelo aposentado": se o padrão não
    estiver na lista, a pessoa copia um nome da lista para o campo
    Modelo. Levanta ErroIA classificado quando a API recusa.
    """
    provedor = normalizar_provedor(provedor)
    limpa = limpar_chave(chave)
    if not limpa:
        raise ErroIA(
            f"Cole sua API key do {nome_provedor(provedor)} em Mais → "
            "Configurações → IA e API.")
    modelo = modelo_padrao(provedor)
    try:
        if provedor == "gemini":
            dados = _get_json(
                "https://generativelanguage.googleapis.com/v1beta/"
                "models?pageSize=200",
                {"x-goog-api-key": limpa}, modelo, provedor)
            nomes = []
            for item in dados.get("models") or []:
                if not isinstance(item, dict):
                    continue
                metodos = item.get("supportedGenerationMethods") or []
                if metodos and "generateContent" not in metodos:
                    continue
                nome = str(item.get("name") or "")
                if nome.startswith("models/"):
                    nome = nome[len("models/"):]
                if nome:
                    nomes.append(nome)
            return sorted(set(nomes))
        dados = _get_json(
            f"{PROVEDORES[provedor]['url']}/models",
            {"Authorization": f"Bearer {limpa}"}, modelo, provedor)
        nomes = [str(item.get("id") or "")
                 for item in dados.get("data") or []
                 if isinstance(item, dict)]
        return sorted({nome for nome in nomes if nome})
    except ErroIA as erro:
        raise _sem_chave_no_erro(erro, limpa) from None


def _idioma_ia() -> str:
    """Answer language for AI prompts = chosen interface language."""
    from app import i18n

    return i18n.nome_idioma_ia()


def gerar_flashcards(provedor: str, chave: str, texto: str,
                     quantidade: int = 5, modelo: str | None = None):
    """Pede cartões pergunta/resposta a partir de um texto. Devolve [(p, r)]."""
    prompt = (
        f"Crie {quantidade} flashcards de estudo em {_idioma_ia()} a partir do "
        "texto abaixo. Responda SOMENTE com um JSON válido, uma lista de "
        'objetos {"pergunta": "...", "resposta": "..."}, sem texto fora '
        f"do JSON.\n\nTexto:\n{texto}"
    )
    resposta = perguntar(provedor, chave, prompt, modelo)
    inicio, fim = resposta.find("["), resposta.rfind("]")
    if inicio < 0 or fim < 0:
        raise ErroIA("A IA não devolveu os cartões no formato esperado.")
    try:
        cartoes = json.loads(resposta[inicio : fim + 1])
    except json.JSONDecodeError as erro:
        raise ErroIA("A IA devolveu um JSON inválido.") from erro
    if not isinstance(cartoes, list):
        raise ErroIA("A IA não devolveu os cartões no formato esperado.")
    prontos = [
        (str(c["pergunta"]).strip(), str(c["resposta"]).strip())
        for c in cartoes
        if isinstance(c, dict) and c.get("pergunta") and c.get("resposta")
    ]
    if not prontos:
        raise ErroIA("A IA não devolveu nenhum cartão aproveitável. "
                     "Tente com um texto maior.")
    return prontos


def conversar_com_ferramentas(provedor: str, chave: str, mensagem: str,
                              ferramentas: dict,
                              historico_chat: list | None = None,
                              modelo: str | None = None) -> str:
    """Chat com chamadas de ferramenta (estilo MCP) sobre o app.

    O modelo recebe o catálogo de ferramentas (nome, descrição e
    parâmetros — o mesmo registro de app/tools.py, pronto para virar
    um servidor MCP) e pode responder pedindo uma chamada em JSON:
    {"ferramenta": "criar_tarefa", "argumentos": {"titulo": "..."}}
    A ferramenta é executada localmente, o resultado volta para o
    modelo e ele responde ao usuário em português.
    """
    catalogo = "\n".join(
        f"- {nome}: {info['descricao']} Parâmetros: "
        f"{', '.join(info['parametros']) or 'nenhum'}"
        for nome, info in ferramentas.items()
    )
    conversa_anterior = ""
    for autor, texto in (historico_chat or [])[-8:]:
        conversa_anterior += f"{autor}: {texto}\n"
    historico = (
        f"Você é o assistente do aplicativo Meu Dia, em {_idioma_ia()}. "
        "Você pode usar estas ferramentas do app:\n"
        f"{catalogo}\n\n"
        "Se precisar de uma ferramenta, responda SOMENTE com um JSON "
        '{"ferramenta": "nome", "argumentos": {...}}. '
        f"Se não precisar, responda normalmente em {_idioma_ia()}.\n\n"
        + (f"Conversa até aqui:\n{conversa_anterior}\n"
           if conversa_anterior else "")
        + f"Usuário: {mensagem}"
    )
    for _ in range(4):  # no máximo 4 chamadas de ferramenta por conversa
        resposta = perguntar(provedor, chave, historico, modelo)
        inicio, fim = resposta.find("{"), resposta.rfind("}")
        chamada = None
        if inicio >= 0 and fim > inicio:
            try:
                chamada = json.loads(resposta[inicio : fim + 1])
            except json.JSONDecodeError:
                chamada = None
        if not isinstance(chamada, dict) \
                or chamada.get("ferramenta") not in ferramentas:
            return resposta.strip()
        nome = chamada["ferramenta"]
        argumentos = chamada.get("argumentos") or {}
        if not isinstance(argumentos, dict):
            argumentos = {}
        try:
            resultado = ferramentas[nome]["executar"](**argumentos)
            resultado_txt = json.dumps(resultado, ensure_ascii=False,
                                       default=str)
        except Exception as erro:  # devolve o erro para o modelo corrigir
            resultado_txt = f"Erro ao executar {nome}: {erro}"
        historico += (
            f"\nAssistente (chamada de ferramenta): {resposta.strip()}"
            f"\nResultado da ferramenta {nome}: {resultado_txt}"
            f"\nAgora responda ao usuário em {_idioma_ia()}, ou peça outra "
            "ferramenta em JSON se ainda precisar."
        )
    return "Não consegui concluir o pedido. Tente de novo, por favor."


def gerar_resumo(provedor: str, chave: str, texto: str,
                 modelo: str | None = None) -> tuple:
    """Nota-resumo a partir de um texto/tema. Devolve (titulo, corpo_md)."""
    prompt = (
        f"Crie uma nota de estudo em {_idioma_ia()} (Markdown leve) a partir "
        "do texto/tema abaixo, com as seções: ## Resumo, ## Conceitos "
        "importantes (lista), ## Exemplos, ## Para revisar (perguntas "
        "curtas). Na PRIMEIRA linha, escreva só o título da nota, sem "
        f"#.\n\nTexto/tema:\n{texto}"
    )
    resposta = perguntar(provedor, chave, prompt, modelo).strip()
    if not resposta:
        raise ErroIA("A IA devolveu um resumo vazio. Tente de novo.")
    linhas = resposta.splitlines()
    titulo = linhas[0].strip().lstrip("#").strip() if linhas else "Resumo"
    corpo = "\n".join(linhas[1:]).strip()
    return (titulo[:120] or "Resumo da IA", corpo or resposta)
