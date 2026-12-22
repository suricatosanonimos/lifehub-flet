"""Meu Dia tools callable by the AI (structure ready for MCP).

Each tool has a name, description, parameters and the function that
executes it over the local database. In this version the AI
assistant uses this registry directly; exposing a full MCP server
is the next step.

Phase 3: decks/subjects/habits/week summary joined, and creating a
task/note/flashcard accepts subject/deck by NAME (the model does
not know ids). Returns are always JSON-serializable and never
include the API key or settings.
"""

from datetime import date

# Per-listing item ceiling: the result goes back to the model (costs
# tokens and can overflow context); whoever needs more, filters.
LIMITE_LISTAGEM = 30


def registro(banco) -> dict:
    def materia_por_nome(nome):
        if not str(nome or "").strip():
            return None
        for materia in banco.listar_materias(incluir_arquivadas=True):
            if materia["nome"].lower() == str(nome).strip().lower():
                return materia["id"]
        return banco.criar_materia(str(nome).strip())

    def baralho_por_nome(nome, materia_id=None):
        if not str(nome or "").strip():
            return None
        for baralho in banco.listar_baralhos(incluir_arquivados=True):
            if baralho["nome"].lower() == str(nome).strip().lower():
                return baralho["id"]
        return banco.criar_baralho(str(nome).strip(),
                                   materia_id=materia_id)

    def criar_tarefa(titulo, materia="", prazo=""):
        return banco.criar_tarefa(
            titulo, materia_id=materia_por_nome(materia),
            prazo=prazo or "")

    def criar_nota(titulo, conteudo="", materia="", tags=""):
        return banco.criar_nota(
            titulo, conteudo, tags=tags or "",
            materia_id=materia_por_nome(materia))

    def criar_flashcard(pergunta, resposta, baralho="", materia=""):
        materia_id = materia_por_nome(materia)
        return banco.criar_flashcard(
            pergunta, resposta,
            baralho_id=baralho_por_nome(baralho, materia_id),
            materia_id=materia_id)

    def resumo_semana():
        stats = banco.estatisticas_semana()
        return {
            "tarefas_concluidas": stats["tarefas_concluidas"],
            "minutos_foco": stats["minutos_foco"],
            "revisoes_flashcards": stats["revisoes"],
            "habitos_checkins": stats["habitos_checkins"],
            "sequencia_estudo_dias": stats["sequencia_estudo"],
            "fila_revisao_hoje": banco.resumo_fila()["fila"],
        }

    return {
        "criar_tarefa": {
            "descricao": "Cria uma tarefa (materia e prazo AAAA-MM-DD "
                         "opcionais).",
            "parametros": {"titulo": "texto da tarefa",
                           "materia": "nome da matéria (opcional)",
                           "prazo": "AAAA-MM-DD (opcional)"},
            "executar": criar_tarefa,
        },
        "listar_tarefas": {
            "descricao": "Lista até 30 tarefas (pendentes primeiro).",
            "parametros": {},
            "executar": lambda: [
                {"id": t["id"], "titulo": t["titulo"],
                 "feita": bool(t["feita"]), "prazo": t["prazo"]}
                for t in banco.listar_tarefas(
                    incluir_subtarefas=False)[:LIMITE_LISTAGEM]],
        },
        "criar_nota": {
            "descricao": "Cria uma nota (Markdown leve; materia e tags "
                         "opcionais).",
            "parametros": {"titulo": "título", "conteudo": "texto",
                           "materia": "nome (opcional)",
                           "tags": "separadas por vírgula (opcional)"},
            "executar": criar_nota,
        },
        "listar_notas": {
            "descricao": "Lista até 30 notas recentes (título e tags).",
            "parametros": {},
            "executar": lambda: [
                {"id": n["id"], "titulo": n["titulo"], "tags": n["tags"]}
                for n in banco.listar_notas()[:LIMITE_LISTAGEM]],
        },
        "criar_flashcard": {
            "descricao": "Cria um cartão de estudo (baralho/materia "
                         "pelo nome, opcionais; cria se não existir).",
            "parametros": {"pergunta": "frente", "resposta": "verso",
                           "baralho": "nome (opcional)",
                           "materia": "nome (opcional)"},
            "executar": criar_flashcard,
        },
        "criar_baralho": {
            "descricao": "Cria um baralho de flashcards.",
            "parametros": {"nome": "nome do baralho",
                           "materia": "nome da matéria (opcional)"},
            "executar": lambda nome, materia="": baralho_por_nome(
                nome, materia_por_nome(materia)),
        },
        "listar_baralhos": {
            "descricao": "Lista baralhos com novos/aprendendo/vencidos.",
            "parametros": {},
            "executar": lambda: [
                {"id": b["id"], "nome": b["nome"],
                 "novos": int(b["novos"] or 0),
                 "aprendendo": int(b["aprendendo"] or 0),
                 "vencidos": int(b["vencidos"] or 0),
                 "total": int(b["total_cartoes"] or 0)}
                for b in banco.listar_baralhos()[:LIMITE_LISTAGEM]],
        },
        "criar_materia": {
            "descricao": "Cria matéria (tipo estudo) ou idioma.",
            "parametros": {"nome": "nome",
                           "tipo": "estudo|idioma|outro"},
            "executar": lambda nome, tipo="estudo": banco.criar_materia(
                nome, tipo=tipo),
        },
        "listar_materias": {
            "descricao": "Lista matérias e idiomas.",
            "parametros": {},
            "executar": lambda: [
                {"id": m["id"], "nome": m["nome"], "tipo": m["tipo"]}
                for m in banco.listar_materias()[:LIMITE_LISTAGEM]],
        },
        "criar_evento": {
            "descricao": "Marca um compromisso no calendário "
                         "(dia AAAA-MM-DD).",
            "parametros": {"titulo": "título", "dia": "AAAA-MM-DD",
                           "hora": "HH:MM"},
            "executar": lambda titulo, dia, hora="": _criar_evento(
                banco, titulo, dia, hora),
        },
        "criar_objetivo": {
            "descricao": "Cria um objetivo de curto, médio (medio) ou "
                         "longo prazo.",
            "parametros": {"titulo": "objetivo",
                           "prazo": "curto|medio|longo"},
            "executar": lambda titulo, prazo="curto":
                banco.criar_objetivo(titulo, prazo),
        },
        "listar_objetivos": {
            "descricao": "Lista os objetivos (curto, médio e longo).",
            "parametros": {},
            "executar": lambda: [
                {"id": o["id"], "titulo": o["titulo"],
                 "prazo": o["prazo"], "concluido": bool(o["concluido"])}
                for o in banco.listar_objetivos()[:LIMITE_LISTAGEM]],
        },
        "proximos_eventos": {
            "descricao": "Lista os próximos compromissos do calendário.",
            "parametros": {},
            "executar": lambda: [
                {"titulo": e["titulo"], "dia": e["dia"],
                 "hora": e["hora"]}
                for e in banco.proximos_eventos(limite=LIMITE_LISTAGEM)],
        },
        "registrar_habito": {
            "descricao": "Marca um hábito como feito hoje (pelo nome).",
            "parametros": {"nome": "nome do hábito"},
            "executar": lambda nome: _registrar_habito(banco, nome),
        },
        "resumo_semana": {
            "descricao": "Números da semana: tarefas, foco, revisões, "
                         "hábitos e fila de hoje.",
            "parametros": {},
            "executar": resumo_semana,
        },
    }


def _criar_evento(banco, titulo, dia, hora=""):
    try:
        dia = date.fromisoformat(str(dia).strip())
    except (TypeError, ValueError):
        raise ValueError(
            "Data do compromisso inválida; use AAAA-MM-DD.") from None
    return banco.criar_evento(titulo, dia, hora)


def _registrar_habito(banco, nome):
    for habito in banco.listar_habitos():
        if habito["nome"].lower() == str(nome).strip().lower():
            banco.registrar_habito(habito["id"],
                                   float(habito["meta_valor"] or 1))
            return f"Hábito “{habito['nome']}” marcado hoje."
    return f"Não achei o hábito “{nome}”."
