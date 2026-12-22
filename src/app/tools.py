"""Ferramentas do LifeHub chamáveis pela IA (estrutura preparada p/ MCP).

Cada ferramenta tem nome, descrição, parâmetros e a função que a executa
sobre o banco local. Nesta versão o assistente de IA usa esse registro
diretamente; expor como servidor MCP completo é o próximo passo.
"""

from datetime import date


def registro(banco) -> dict:
    return {
        "criar_tarefa": {
            "descricao": "Cria uma tarefa na lista de tarefas.",
            "parametros": {"titulo": "texto da tarefa"},
            "executar": lambda titulo: banco.criar_tarefa(titulo),
        },
        "listar_tarefas": {
            "descricao": "Lista as tarefas (pendentes primeiro).",
            "parametros": {},
            "executar": lambda: [dict(t) for t in banco.listar_tarefas()],
        },
        "criar_nota": {
            "descricao": "Cria uma nota com título e conteúdo.",
            "parametros": {"titulo": "título", "conteudo": "texto da nota"},
            "executar": lambda titulo, conteudo="": banco.criar_nota(titulo, conteudo),
        },
        "criar_flashcard": {
            "descricao": "Cria um cartão de estudo pergunta/resposta.",
            "parametros": {"pergunta": "pergunta", "resposta": "resposta"},
            "executar": lambda pergunta, resposta: banco.criar_flashcard(
                pergunta, resposta
            ),
        },
        "criar_evento": {
            "descricao": "Marca um compromisso no calendário (dia AAAA-MM-DD).",
            "parametros": {"titulo": "título", "dia": "AAAA-MM-DD", "hora": "HH:MM"},
            "executar": lambda titulo, dia, hora="": banco.criar_evento(
                titulo, date.fromisoformat(dia), hora
            ),
        },
        "criar_objetivo": {
            "descricao": "Cria um objetivo de curto, médio (medio) ou longo prazo.",
            "parametros": {"titulo": "objetivo", "prazo": "curto|medio|longo"},
            "executar": lambda titulo, prazo="curto": banco.criar_objetivo(
                titulo, prazo
            ),
        },
        "listar_objetivos": {
            "descricao": "Lista os objetivos (curto, médio e longo prazo).",
            "parametros": {},
            "executar": lambda: [dict(o) for o in banco.listar_objetivos()],
        },
        "proximos_eventos": {
            "descricao": "Lista os próximos compromissos do calendário.",
            "parametros": {},
            "executar": lambda: [dict(e) for e in banco.proximos_eventos()],
        },
    }
