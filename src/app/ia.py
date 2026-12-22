"""Conexão de IA do LifeHub via API key (Gemini ou GPT/OpenAI).

A chave fica guardada só no SQLite local do aparelho (tabela config),
nunca no código nem no repositório. As chamadas são HTTPS com urllib
(biblioteca padrão), sem dependência extra.

Estrutura preparada para MCP: as funções do app estão registradas em
app/tools.py como ferramentas chamáveis (nome, descrição, parâmetros e
função). Nesta versão o assistente usa essas ferramentas diretamente
(ex.: salvar flashcards gerados); um servidor MCP completo fica para
uma próxima versão.
"""

import json
import urllib.error
import urllib.request

MODELOS = {
    "gemini": "gemini-2.0-flash",
    "gpt": "gpt-4o-mini",
}


class ErroIA(Exception):
    pass


def _post_json(url: str, corpo: dict, cabecalhos: dict) -> dict:
    dados = json.dumps(corpo).encode("utf-8")
    requisicao = urllib.request.Request(
        url,
        data=dados,
        headers={"Content-Type": "application/json", **cabecalhos},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=60) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "ignore")[:300]
        raise ErroIA(f"A API respondeu {erro.code}: {detalhe}") from erro
    except urllib.error.URLError as erro:
        raise ErroIA(f"Sem conexão com a API: {erro.reason}") from erro


def perguntar(provedor: str, chave: str, prompt: str) -> str:
    """Envia um prompt ao provedor escolhido e devolve o texto da resposta."""
    if not chave:
        raise ErroIA("Cole sua API key nas Configurações da aba IA.")
    if provedor == "gemini":
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{MODELOS['gemini']}:generateContent?key={chave}"
        )
        dados = _post_json(
            url,
            {"contents": [{"parts": [{"text": prompt}]}]},
            {},
        )
        try:
            return dados["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as erro:
            raise ErroIA("Resposta inesperada do Gemini.") from erro
    # GPT (OpenAI)
    dados = _post_json(
        "https://api.openai.com/v1/chat/completions",
        {
            "model": MODELOS["gpt"],
            "messages": [{"role": "user", "content": prompt}],
        },
        {"Authorization": f"Bearer {chave}"},
    )
    try:
        return dados["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as erro:
        raise ErroIA("Resposta inesperada do GPT.") from erro


def gerar_flashcards(provedor: str, chave: str, texto: str, quantidade: int = 5):
    """Pede cartões pergunta/resposta a partir de um texto. Devolve [(p, r)]."""
    prompt = (
        f"Crie {quantidade} flashcards de estudo em português a partir do "
        "texto abaixo. Responda SOMENTE com um JSON válido, uma lista de "
        'objetos {"pergunta": "...", "resposta": "..."}, sem texto fora '
        f"do JSON.\n\nTexto:\n{texto}"
    )
    resposta = perguntar(provedor, chave, prompt)
    inicio, fim = resposta.find("["), resposta.rfind("]")
    if inicio < 0 or fim < 0:
        raise ErroIA("A IA não devolveu os cartões no formato esperado.")
    try:
        cartoes = json.loads(resposta[inicio : fim + 1])
    except json.JSONDecodeError as erro:
        raise ErroIA("A IA devolveu um JSON inválido.") from erro
    return [
        (str(c["pergunta"]).strip(), str(c["resposta"]).strip())
        for c in cartoes
        if c.get("pergunta") and c.get("resposta")
    ]


def conversar_com_ferramentas(provedor: str, chave: str, mensagem: str,
                              ferramentas: dict) -> str:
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
    historico = (
        "Você é o assistente do aplicativo LifeHub, em português. "
        "Você pode usar estas ferramentas do app:\n"
        f"{catalogo}\n\n"
        "Se precisar de uma ferramenta, responda SOMENTE com um JSON "
        '{"ferramenta": "nome", "argumentos": {...}}. '
        "Se não precisar, responda normalmente em português.\n\n"
        f"Usuário: {mensagem}"
    )
    for _ in range(4):  # no máximo 4 chamadas de ferramenta por conversa
        resposta = perguntar(provedor, chave, historico)
        inicio, fim = resposta.find("{"), resposta.rfind("}")
        chamada = None
        if inicio >= 0 and fim > inicio:
            try:
                chamada = json.loads(resposta[inicio : fim + 1])
            except json.JSONDecodeError:
                chamada = None
        if not chamada or chamada.get("ferramenta") not in ferramentas:
            return resposta.strip()
        nome = chamada["ferramenta"]
        argumentos = chamada.get("argumentos") or {}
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
