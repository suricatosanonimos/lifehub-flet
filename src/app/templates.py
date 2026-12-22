"""Optional starter templates (onboarding, empty states, studies).

Everything editable/deletable later; applying again does not
duplicate what already exists under the same name. No personal data.

Phase 3: template decks by subject/language, template notes (class
summary, exam mistakes, list, study plan…) and full-subject
templates (subject + template deck + template note in one tap).
"""

from app import tema

TEMPLATES = [
    ("materias", "Matérias de exemplo",
     "Matemática, Português e Inglês (idioma), cada uma com sua cor."),
    ("nota_resumo", "Nota “Resumo de aula”",
     "Estrutura pronta: o que caiu, conceitos, dúvidas e revisão."),
    ("baralho_ingles", "Baralho de inglês",
     "Verbos irregulares mais usados, para revisar no Estudar."),
    ("objetivo_guardar", "Objetivo de guardar dinheiro",
     "Juntar R$ 1.000 com barra de progresso."),
    ("habitos", "Hábitos básicos",
     "Beber água e revisar flashcards todo dia."),
]

_VERBOS = [
    ("go → ? (passado)", "went"),
    ("be → ? (passado)", "was / were"),
    ("have → ? (passado)", "had"),
    ("do → ? (passado)", "did"),
    ("say → ? (passado)", "said"),
    ("get → ? (passado)", "got"),
    ("make → ? (passado)", "made"),
    ("know → ? (passado)", "knew"),
    ("take → ? (passado)", "took"),
    ("see → ? (passado)", "saw"),
    ("come → ? (passado)", "came"),
    ("think → ? (passado)", "thought"),
    ("buy → ? (passado)", "bought"),
    ("write → ? (passado)", "wrote"),
    ("speak → ? (passado)", "spoke"),
    ("eat → ? (passado)", "ate"),
    ("drink → ? (passado)", "drank"),
    ("run → ? (passado)", "ran"),
    ("give → ? (passado)", "gave"),
    ("find → ? (passado)", "found"),
]

# key -> (deck name, subject, type, cor_idx, description, cards)
BARALHOS_MODELO = {
    "ingles_verbos": (
        "Inglês — verbos irregulares", "Inglês", "idioma", 2,
        "Passado dos verbos mais usados.", _VERBOS),
    "ingles_dia_a_dia": (
        "Inglês — frases do dia a dia", "Inglês", "idioma", 2,
        "Frases úteis para conversar.", [
            ("How are you?", "Como você está?"),
            ("Nice to meet you", "Prazer em conhecer você"),
            ("Can you help me?", "Você pode me ajudar?"),
            ("How much is it?", "Quanto custa?"),
            ("Where is the bathroom?", "Onde fica o banheiro?"),
            ("I don't understand", "Eu não entendo"),
            ("Could you repeat that?", "Você pode repetir?"),
            ("See you tomorrow", "Até amanhã"),
            ("Thank you very much", "Muito obrigado(a)"),
            ("Excuse me", "Com licença / desculpe"),
        ]),
    "espanhol_cumprimentos": (
        "Espanhol — cumprimentos", "Espanhol", "idioma", 3,
        "Primeiras palavras para conversar.", [
            ("Hola", "Olá"),
            ("Buenos días", "Bom dia"),
            ("Buenas tardes", "Boa tarde"),
            ("Buenas noches", "Boa noite"),
            ("Gracias", "Obrigado(a)"),
            ("Por favor", "Por favor"),
            ("¿Cómo estás?", "Como você está?"),
            ("Muy bien, gracias", "Muito bem, obrigado(a)"),
            ("Hasta luego", "Até logo"),
            ("Perdón", "Desculpe / com licença"),
        ]),
    "matematica_formulas": (
        "Matemática — fórmulas", "Matemática", "estudo", 0,
        "Fórmulas que caem na prova.", [
            ("Área do círculo", "A = π · r²"),
            ("Comprimento da circunferência", "C = 2 · π · r"),
            ("Área do triângulo", "A = (base · altura) / 2"),
            ("Teorema de Pitágoras", "a² = b² + c²"),
            ("Fórmula de Bhaskara", "x = (-b ± √(b²-4ac)) / 2a"),
            ("Soma dos ângulos internos do triângulo", "180°"),
            ("Velocidade média", "v = Δs / Δt"),
            ("Juros simples", "J = C · i · t"),
            ("Porcentagem: 25% de 200", "50"),
            ("Raiz quadrada de 144", "12"),
        ]),
    "biologia_organelas": (
        "Biologia — organelas", "Biologia", "estudo", 2,
        "Função de cada organela da célula.", [
            ("Mitocôndria", "Produz energia (ATP) — respiração celular"),
            ("Ribossomo", "Produz proteínas"),
            ("Núcleo", "Guarda o DNA e comanda a célula"),
            ("Lisossomo", "Digestão intracelular"),
            ("Complexo de Golgi", "Empacota e secreta substâncias"),
            ("Retículo endoplasmático rugoso",
             "Produz e transporta proteínas (tem ribossomos)"),
            ("Cloroplasto", "Fotossíntese (célula vegetal)"),
            ("Vacúolo", "Armazena água e substâncias"),
            ("Membrana plasmática",
             "Controla o que entra e sai da célula"),
            ("Citoesqueleto", "Forma e movimento da célula"),
        ]),
    "portugues_gramatica": (
        "Português — gramática rápida", "Português", "estudo", 1,
        "Conceitos que mais caem.", [
            ("O que é um substantivo?", "Palavra que nomeia seres, "
             "objetos, lugares e ideias"),
            ("O que é um verbo?", "Palavra que indica ação, estado "
             "ou fenômeno"),
            ("O que é um adjetivo?", "Palavra que caracteriza o "
             "substantivo"),
            ("Sujeito da frase", "Quem pratica ou sofre a ação"),
            ("Predicado", "O que se diz do sujeito"),
            ("'Mas' x 'mais'", "Mas = porém; mais = quantidade"),
            ("'A gente' x 'agente'", "A gente = nós; agente = pessoa "
             "que age (ex.: agente de saúde)"),
            ("Crase é a fusão de…", "a (preposição) + a (artigo) = à"),
            ("Plural de 'cidadão'", "cidadãos"),
            ("Sinônimo de 'rápido'", "veloz, ágil, ligeiro"),
        ]),
}

# key -> (title, tags, markdown body)
NOTAS_MODELO = {
    "resumo_aula": (
        "Resumo de aula", "resumo", 
        "## O que caiu\n\n## Conceitos importantes\n\n"
        "## Exemplos\n\n## Dúvidas\n\n## Revisar em\n"),
    "erros_prova": (
        "Erros da prova", "prova,erros",
        "## Questão\n\n## Por que errei\n\n## Regra certa\n\n"
        "## Como não errar de novo\n"),
    "lista": (
        "Lista", "lista",
        "- [ ] Primeiro item\n- [ ] Segundo item\n- [ ] Terceiro item\n"),
    "plano_estudo": (
        "Plano de estudo", "plano",
        "## Meta\n\n## Matérias e horários\n\n"
        "| Dia | Matéria | Tempo |\n|---|---|---|\n"
        "| Seg |  |  |\n| Ter |  |  |\n| Qua |  |  |\n"
        "| Qui |  |  |\n| Sex |  |  |\n\n"
        "## Revisões\n\n- [ ] Revisar em 1 dia\n"
        "- [ ] Revisar em 1 semana\n- [ ] Simulado\n"),
    "ficha_leitura": (
        "Ficha de leitura", "leitura",
        "## Livro / texto\n\n## Autor\n\n## Ideia central\n\n"
        "## Trechos importantes\n\n> \n\n## O que aprendi\n"),
    "vocabulario": (
        "Vocabulário do dia", "idioma,vocabulário",
        "| Palavra | Significado | Exemplo |\n|---|---|---|\n"
        "|  |  |  |\n|  |  |  |\n|  |  |  |\n"),
    "reuniao": (
        "Anotações da reunião", "reunião",
        "## Pauta\n\n## Decisões\n\n## Tarefas combinadas\n\n"
        "- [ ] \n"),
}

# key -> (label, subject, type, cor_idx, template deck, template note)
MATERIAS_MODELO = {
    "ingles": ("Inglês completo", "Inglês", "idioma", 2,
               "ingles_verbos", "vocabulario"),
    "espanhol": ("Espanhol completo", "Espanhol", "idioma", 3,
                 "espanhol_cumprimentos", "vocabulario"),
    "matematica": ("Matemática completa", "Matemática", "estudo", 0,
                   "matematica_formulas", "erros_prova"),
    "biologia": ("Biologia completa", "Biologia", "estudo", 2,
                 "biologia_organelas", "resumo_aula"),
    "portugues": ("Português completo", "Português", "estudo", 1,
                  "portugues_gramatica", "resumo_aula"),
}


def aplicar_baralho_modelo(banco, chave: str) -> int | None:
    """Create the template's subject+deck+cards (without duplicating)."""
    modelo = BARALHOS_MODELO.get(chave)
    if modelo is None:
        return None
    nome, materia_nome, tipo, cor_idx, descricao, cartoes = modelo
    materia = banco.criar_materia(materia_nome,
                                  tema.CORES_MATERIA[cor_idx], tipo)
    for baralho in banco.listar_baralhos(incluir_arquivados=True):
        if baralho["nome"] == nome:
            return baralho["id"]
    baralho_id = banco.criar_baralho(nome, materia_id=materia,
                                     descricao=descricao)
    for pergunta, resposta in cartoes:
        banco.criar_flashcard(pergunta, resposta, baralho_id=baralho_id)
    return baralho_id


def aplicar_nota_modelo(banco, chave: str, materia_id=None) -> int | None:
    modelo = NOTAS_MODELO.get(chave)
    if modelo is None:
        return None
    titulo, tags, corpo = modelo
    return banco.criar_nota(titulo, corpo, tags=tags,
                            materia_id=materia_id, template=chave)


def aplicar_materia_modelo(banco, chave: str) -> int | None:
    """Subject + template deck + template note linked, in one tap."""
    modelo = MATERIAS_MODELO.get(chave)
    if modelo is None:
        return None
    _, materia_nome, tipo, cor_idx, baralho_chave, nota_chave = modelo
    materia = banco.criar_materia(materia_nome,
                                  tema.CORES_MATERIA[cor_idx], tipo)
    aplicar_baralho_modelo(banco, baralho_chave)
    if not any(n["template"] == nota_chave
               and n["materia_id"] == materia
               for n in banco.listar_notas(incluir_arquivadas=True)):
        aplicar_nota_modelo(banco, nota_chave, materia_id=materia)
    return materia


def aplicar_templates(banco, quais) -> list:
    """Apply the chosen templates; return the applied names."""
    aplicados = []
    quais = set(quais or [])
    if "materias" in quais:
        banco.criar_materia("Matemática", tema.CORES_MATERIA[0], "estudo")
        banco.criar_materia("Português", tema.CORES_MATERIA[1], "estudo")
        banco.criar_materia("Inglês", tema.CORES_MATERIA[2], "idioma")
        aplicados.append("materias")
    if "nota_resumo" in quais:
        if not any(n["titulo"] == "Resumo de aula"
                   for n in banco.listar_notas()):
            banco.criar_nota(
                "Resumo de aula",
                "## O que caiu\n\n## Conceitos importantes\n\n"
                "## Dúvidas\n\n## Revisar em\n",
                tags="resumo", template="resumo_aula")
        aplicados.append("nota_resumo")
    if "baralho_ingles" in quais:
        aplicar_baralho_modelo(banco, "ingles_verbos")
        aplicados.append("baralho_ingles")
    if "objetivo_guardar" in quais:
        if not any(o["titulo"] == "Juntar R$ 1.000"
                   for o in banco.listar_objetivos()):
            banco.criar_objetivo("Juntar R$ 1.000", "medio",
                                 valor_alvo=1000, unidade="R$")
        aplicados.append("objetivo_guardar")
    if "habitos" in quais:
        existentes = {h["nome"] for h in banco.listar_habitos()}
        if "Beber água" not in existentes:
            banco.criar_habito("Beber água", meta_valor=8,
                               meta_unidade="copos", cor="#9CDCFE")
        if "Revisar flashcards" not in existentes:
            banco.criar_habito("Revisar flashcards", meta_valor=1,
                               meta_unidade="sessão", cor="#C586C0")
        aplicados.append("habitos")
    return aplicados

# ---------------------------------------------------------------- tasks
# Page/task templates per category: title + free-writing skeleton the
# person edits their way. "blank" is the empty customizable page.
TEMPLATES_TAREFA = [
    ("branco", "Página em branco", "", "", "nenhuma"),
    ("estudos", "Estudos", "Estudar: ",
     "O que vou estudar:\n\nMeta de hoje:\n\nDúvidas:\n\nRevisar depois:", "media"),
    ("trabalho", "Trabalho", "Trabalho: ",
     "Objetivo:\n\nPassos:\n1. \n2. \n\nPrazo combinado:", "alta"),
    ("casa", "Casa", "Casa: ",
     "O que fazer:\n\nPreciso comprar:\n\nQuem ajuda:", "media"),
    ("saude", "Saúde", "Saúde: ",
     "Consulta/exame:\n\nLevar:\n\nPerguntar ao médico:", "alta"),
    ("financas", "Finanças", "Finanças: ",
     "Valor:\n\nVencimento:\n\nComo vou pagar/guardar:", "media"),
    ("pessoal", "Pessoal", "",
     "Ideia:\n\nPor que importa:\n\nPrimeiro passo:", "nenhuma"),
    ("projeto", "Projeto novo", "Projeto: ",
     "Objetivo do projeto:\n\nEtapas:\n1. \n2. \n3. \n\nO que já tenho:\n\nO que falta:", "media"),
]
