"""Conexão de IA do Meu Dia via API key (Gemini ou GPT/OpenAI).

A chave fica guardada só no SQLite local do aparelho (tabela config),
nunca no código nem no repositório. As chamadas são HTTPS com urllib
(biblioteca padrão), sem dependência extra.

O modelo é editável em Mais → Configurações → IA e API (config
``ia_modelo_gemini`` / ``ia_modelo_gpt``; vazio = padrão daqui), porque
provedor aposenta modelo sem avisar o app: quando isso acontece, a API
responde 404 e a pessoa troca o nome na tela, sem atualizar o app.

Estrutura preparada para MCP: as funções do app estão registradas em
app/tools.py como ferramentas chamáveis (nome, descrição, parâmetros e
função). Nesta versão o assistente usa essas ferramentas diretamente
(ex.: salvar flashcards gerados); um servidor MCP completo fica para
uma próxima versão.
"""

import json
import re
import socket
import urllib.error
import urllib.request

# Padrões conferidos em 22/12/2026: o Gemini aposentou o
# gemini-2.0-flash (a API indica models/gemini-3.8-flash) e o
# gpt-4o-mini está depreciado, com desligamento em 14/01/2027 e
# substituto indicado gpt-6-luna.
MODELOS = {
    "gemini": "gemini-3.8-flash",
    "gpt": "gpt-6-luna",
}

# Tempo máximo de UMA chamada de rede. Sem isso, rede pendurada
# deixava a tela em "ocupada" para sempre.
TIMEOUT_SEGUNDOS = 45

_NOME_MODELO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]*$")


class ErroIA(Exception):
    pass


def modelo_padrao(provedor: str) -> str:
    return MODELOS.get(provedor, MODELOS["gemini"])


def normalizar_modelo(provedor: str, modelo: str | None) -> str:
    """Nome do modelo pronto para a API (vazio = padrão do provedor).

    Aceita o formato que a própria API sugere ("models/gemini-...")
    e recusa nome com espaço/caractere estranho com erro claro, em
    vez de montar uma URL quebrada e despejar o erro cru da API.
    """
    nome = (modelo or "").strip()
    if nome.lower().startswith("models/"):
        nome = nome[len("models/"):]
    if not nome:
        return modelo_padrao(provedor)
    if not _NOME_MODELO.match(nome):
        raise ErroIA(
            f"O nome do modelo “{nome}” não parece válido. Confira em "
            "Mais → Configurações → IA e API (ex.: "
            f"{modelo_padrao(provedor)}), ou deixe o campo vazio para "
            "usar o padrão.")
    return nome


def modelo_configurado(banco, provedor: str) -> str:
    """Modelo salvo nas configurações (ou o padrão, se vazio)."""
    return normalizar_modelo(
        provedor, banco.obter_config(f"ia_modelo_{provedor}", ""))


def _mensagem_http(codigo: int, modelo: str) -> str:
    """Erro da API em pt-BR, sem despejar o JSON cru na tela."""
    if codigo == 404:
        return (f"O modelo “{modelo}” não foi encontrado — ele "
                "pode ter "
                "sido aposentado pelo provedor. Atualize o nome do "
                "modelo em Mais → Configurações → IA e API (ou deixe o "
                "campo vazio para usar o padrão do app).")
    if codigo in (401, 403):
        return ("A API recusou a chave (inválida ou sem permissão para "
                "este modelo). Confira a chave em Mais → Configurações "
                "→ IA e API.")
    if codigo == 400:
        return ("A API recusou o pedido (modelo ou formato não aceito). "
                "Confira o nome do modelo em Mais → Configurações → "
                "IA e API.")
    if codigo == 429:
        return ("Limite de uso da API atingido (cota ou muitas chamadas "
                "seguidas). Espere um pouco e tente de novo.")
    if codigo >= 500:
        return ("O serviço de IA está com problema agora. Tente de novo "
                "daqui a alguns minutos.")
    return f"A API de IA respondeu com erro ({codigo}). Tente de novo."


def _post_json(url: str, corpo: dict, cabecalhos: dict,
               modelo: str) -> dict:
    dados = json.dumps(corpo).encode("utf-8")
    requisicao = urllib.request.Request(
        url,
        data=dados,
        headers={"Content-Type": "application/json", **cabecalhos},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
                requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:
            bruto = resposta.read()
    except urllib.error.HTTPError as erro:
        # Lê e descarta o corpo: ele é JSON técnico (e pode ecoar
        # dados do pedido); a tela recebe só a mensagem clara.
        try:
            erro.read()
        except Exception:
            pass
        raise ErroIA(_mensagem_http(erro.code, modelo)) from erro
    except (TimeoutError, socket.timeout) as erro:
        raise ErroIA(
            "A IA demorou demais para responder e a chamada foi "
            "cancelada. Confira a conexão e tente de novo.") from erro
    except urllib.error.URLError as erro:
        if isinstance(erro.reason, (TimeoutError, socket.timeout)):
            raise ErroIA(
                "A IA demorou demais para responder e a chamada foi "
                "cancelada. Confira a conexão e tente de novo.") from erro
        raise ErroIA(
            "Sem conexão com a IA. Confira a internet do aparelho e "
            "tente de novo.") from erro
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


def perguntar(provedor: str, chave: str, prompt: str,
              modelo: str | None = None) -> str:
    """Envia um prompt ao provedor escolhido e devolve o texto da resposta."""
    if not chave:
        raise ErroIA("Cole sua API key em Mais → Configurações → IA e API.")
    try:
        return _perguntar(provedor, chave, prompt, modelo)
    except ErroIA as erro:
        # A chave nunca aparece em erro/log/tela.
        raise ErroIA(str(erro).replace(chave, "***")) from None


def _texto_gemini(dados: dict) -> str:
    try:
        partes = dados["candidates"][0]["content"]["parts"]
        texto = "".join(
            parte.get("text", "") for parte in partes
            if isinstance(parte, dict))
    except (KeyError, IndexError, TypeError) as erro:
        raise ErroIA(
            "O Gemini respondeu num formato inesperado (a resposta pode "
            "ter sido bloqueada). Tente reformular o pedido.") from erro
    if not texto.strip():
        raise ErroIA(
            "O Gemini devolveu uma resposta vazia (pode ter sido "
            "bloqueada). Tente reformular o pedido.")
    return texto


def _texto_gpt(dados: dict) -> str:
    try:
        texto = dados["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as erro:
        raise ErroIA(
            "O GPT respondeu num formato inesperado. Tente de novo."
        ) from erro
    if not isinstance(texto, str) or not texto.strip():
        raise ErroIA("O GPT devolveu uma resposta vazia. Tente de novo.")
    return texto


def _perguntar(provedor: str, chave: str, prompt: str,
               modelo: str | None = None) -> str:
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
            nome_modelo,
        )
        return _texto_gemini(dados)
    # GPT (OpenAI)
    dados = _post_json(
        "https://api.openai.com/v1/chat/completions",
        {
            "model": nome_modelo,
            "messages": [{"role": "user", "content": prompt}],
        },
        {"Authorization": f"Bearer {chave}"},
        nome_modelo,
    )
    return _texto_gpt(dados)


def gerar_flashcards(provedor: str, chave: str, texto: str,
                     quantidade: int = 5, modelo: str | None = None):
    """Pede cartões pergunta/resposta a partir de um texto. Devolve [(p, r)]."""
    prompt = (
        f"Crie {quantidade} flashcards de estudo em português a partir do "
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
        "Você é o assistente do aplicativo Meu Dia, em português. "
        "Você pode usar estas ferramentas do app:\n"
        f"{catalogo}\n\n"
        "Se precisar de uma ferramenta, responda SOMENTE com um JSON "
        '{"ferramenta": "nome", "argumentos": {...}}. '
        "Se não precisar, responda normalmente em português.\n\n"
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
            "\nAgora responda ao usuário em português, ou peça outra "
            "ferramenta em JSON se ainda precisar."
        )
    return "Não consegui concluir o pedido. Tente de novo, por favor."


def gerar_resumo(provedor: str, chave: str, texto: str,
                 modelo: str | None = None) -> tuple:
    """Nota-resumo a partir de um texto/tema. Devolve (titulo, corpo_md)."""
    prompt = (
        "Crie uma nota de estudo em português (Markdown leve) a partir "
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
