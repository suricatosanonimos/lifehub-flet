"""Full tasks (phase 2): inbox, lists/projects, on-screen subtasks,
priority, when × deadline, subject, edit, complete with undo and
archive. Date/time only via visual picker (iPhone-style wheel +
chips + calendar) — never by typing.
"""

from datetime import date

import flet as ft

from app import componentes as comp
from app import seletores, tema, templates, util

CORES_PRIORIDADE = {
    "alta": tema.VERMELHO,
    "media": tema.CORES_MATERIA[3],
    "baixa": tema.CORES_MATERIA[0],
    "nenhuma": None,
}


def _data_da_tarefa(tarefa) -> date | None:
    datas = [util.parse_data(tarefa[campo])
             for campo in ("quando", "prazo") if tarefa[campo]]
    datas = [d for d in datas if d]
    return min(datas) if datas else None


def classificar_tarefas(tarefas, hoje: date | None = None) -> dict:
    """Pending split into overdue / today / upcoming / no date."""
    hoje = hoje or date.today()
    grupos = {"atrasadas": [], "hoje": [], "proximas": [], "sem_data": []}
    for tarefa in tarefas:
        if tarefa["feita"]:
            continue
        dia = _data_da_tarefa(tarefa)
        if dia is None:
            grupos["sem_data"].append(tarefa)
        elif dia < hoje:
            grupos["atrasadas"].append(tarefa)
        elif dia == hoje:
            grupos["hoje"].append(tarefa)
        else:
            grupos["proximas"].append(tarefa)
    return grupos


def _agendar_lembrete(servico, tarefa_id, titulo, lembrete):
    if servico:
        if lembrete:
            servico.agendar_lembrete("tarefa", tarefa_id,
                                     f"Tarefa: {titulo}", lembrete)
        else:
            servico.cancelar_lembrete("tarefa", tarefa_id)


# ------------------------------------------------------------------ editor
def abrir_editor_tarefa(page, banco, tarefa=None, atualizar=None,
                        servico=None, lista_id_padrao=None,
                        quando_padrao: str = ""):
    atualizar = atualizar or (lambda: None)
    estado = {
        "titulo": tarefa["titulo"] if tarefa else "",
        "descricao": tarefa["descricao"] if tarefa else "",
        "prioridade": tarefa["prioridade"] if tarefa else "media",
        "lista_id": (tarefa["lista_id"] if tarefa else lista_id_padrao),
        "materia_id": tarefa["materia_id"] if tarefa else None,
        "quando": tarefa["quando"] if tarefa else quando_padrao,
        "prazo": tarefa["prazo"] if tarefa else "",
        "lembrete": tarefa["lembrete"] if tarefa else "",
        "pomodoros": tarefa["pomodoros_estimados"] if tarefa else 0,
    }
    area = ft.Column(spacing=14, tight=True)
    campos = {}
    # Notion-style page: title + free writing first; every detail
    # (project included) is optional and starts collapsed for a new
    # task, expanded when editing one that already has details.
    detalhes_abertos = {"valor": bool(tarefa and (
        tarefa["lista_id"] or tarefa["materia_id"] or tarefa["quando"]
        or tarefa["prazo"] or tarefa["lembrete"]
        or tarefa["prioridade"] not in ("media", "nenhuma")))}

    def sincronizar():
        if "titulo" in campos:
            estado["titulo"] = campos["titulo"].value or ""
            estado["descricao"] = campos["descricao"].value or ""
            estado["lista_id"] = seletores.valor_dropdown(campos["lista"])
            estado["materia_id"] = seletores.valor_dropdown(
                campos["materia"])
            estado["pomodoros"] = int(campos["pomodoros"].value or 0)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def escolher(campo, titulo, com_hora=True):
        def abrir(e):
            sincronizar()

            def escolhido(valor):
                estado[campo] = valor
                redesenhar()
            seletores.abrir_data_hora(page, estado[campo] or None,
                                      escolhido, titulo, com_hora=com_hora)
        return abrir

    def desenhar():
        # Page-style title: big, borderless, just start typing.
        campo_titulo = comp.campo_texto(
            "", value=estado["titulo"], autofocus=not tarefa,
            hint_text="Título da tarefa", border=ft.InputBorder.NONE,
            filled=False, text_size=24,
            text_style=ft.TextStyle(size=24, weight=ft.FontWeight.W_700))
        campo_descricao = comp.campo_texto(
            "", value=estado["descricao"],
            hint_text="Escreva livremente aqui… (opcional)",
            border=ft.InputBorder.NONE, filled=False,
            multiline=True, min_lines=6, max_lines=14)
        campo_lista = seletores.dropdown(
            "Projeto (opcional)",
            [("", "Sem projeto")]
            + [(l["id"], l["nome"]) for l in banco.listar_listas()],
            estado["lista_id"])
        campo_materia = seletores.dropdown_materia(banco,
                                                   estado["materia_id"])
        campo_pomodoros = seletores.dropdown(
            "Pomodoros estimados",
            [(i, f"{i} pomodoro(s)" if i else "Sem estimativa") for i in range(9)],
            estado["pomodoros"])
        campos.update(titulo=campo_titulo, descricao=campo_descricao,
                      lista=campo_lista, materia=campo_materia,
                      pomodoros=campo_pomodoros)
        def alternar_detalhes(e):
            sincronizar()
            detalhes_abertos["valor"] = not detalhes_abertos["valor"]
            redesenhar()

        def aplicar_template(chave, titulo, descricao, prioridade):
            def aplicar(e):
                sincronizar()
                estado["titulo"] = titulo
                estado["descricao"] = descricao
                estado["prioridade"] = prioridade
                redesenhar()
            return aplicar

        linha_templates = []
        if not tarefa:
            linha_templates = [
                comp.rotulo_campo("Começar de um modelo (ou página em branco)"),
                ft.Row(controls=[
                    ft.Chip(label=ft.Text(nome), on_click=aplicar_template(
                        chave, titulo, descricao, prioridade))
                    for chave, nome, titulo, descricao, prioridade
                    in templates.TEMPLATES_TAREFA],
                    wrap=True, spacing=8, run_spacing=8),
            ]
        cabecalho = linha_templates + [
            campo_titulo,
            campo_descricao,
            ft.TextButton(
                "Ocultar detalhes" if detalhes_abertos["valor"]
                else "Detalhes (opcional): projeto, horário, lembrete…",
                icon=(ft.Icons.EXPAND_LESS if detalhes_abertos["valor"]
                      else ft.Icons.EXPAND_MORE),
                on_click=alternar_detalhes),
        ]
        if not detalhes_abertos["valor"]:
            area.controls = cabecalho
            return
        area.controls = cabecalho + [
            ft.Column(controls=[
                comp.rotulo_campo("Prioridade"),
                seletores.chips_escolha(
                    [(valor, util.PRIORIDADES[valor])
                     for valor in ("nenhuma", "baixa", "media", "alta")],
                    estado["prioridade"],
                    lambda v: (sincronizar(),
                               estado.update(prioridade=v), redesenhar())),
            ], spacing=6, tight=True),
            ft.Row(controls=[campo_lista], spacing=10),
            ft.Row(controls=[campo_materia], spacing=10),
            seletores.campo_visual(
                "Quando vou fazer",
                util.formatar_quando(estado["quando"])
                if estado["quando"] else "Não definido",
                ft.Icons.TODAY_OUTLINED,
                escolher("quando", "Quando vou fazer?")),
            seletores.campo_visual(
                "Prazo final",
                util.formatar_data(estado["prazo"], com_ano=True)
                if estado["prazo"] else "Não definido",
                ft.Icons.FLAG_OUTLINED,
                escolher("prazo", "Qual é o prazo?", com_hora=False)),
            seletores.campo_visual(
                "Lembrete com aviso",
                util.formatar_quando(estado["lembrete"])
                if estado["lembrete"] else "Não definido",
                ft.Icons.NOTIFICATIONS_OUTLINED,
                escolher("lembrete", "Avisar quando?")),
            ft.Row(controls=[campo_pomodoros], spacing=10),
        ]

    def salvar(e):
        sincronizar()
        if not estado["titulo"].strip():
            comp.erro_campo(campos["titulo"],
                            "Escreva a tarefa antes de salvar.")
            return
        dados = dict(
            descricao=estado["descricao"], lista_id=estado["lista_id"],
            materia_id=estado["materia_id"],
            prioridade=estado["prioridade"], quando=estado["quando"],
            prazo=estado["prazo"],
            pomodoros_estimados=estado["pomodoros"])
        if tarefa:
            banco.atualizar_tarefa(tarefa["id"], titulo=estado["titulo"],
                                   lembrete=estado["lembrete"], **dados)
            tarefa_id = tarefa["id"]
            mensagem = "Tarefa atualizada."
        else:
            tarefa_id = banco.criar_tarefa(
                estado["titulo"], estado["lembrete"], **dados)
            mensagem = "Tarefa criada."
        _agendar_lembrete(servico, tarefa_id, estado["titulo"].strip(),
                          estado["lembrete"])
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    def pedir_excluir(e):
        def excluir():
            banco.excluir_tarefa(tarefa["id"])
            if servico:
                servico.cancelar_lembrete("tarefa", tarefa["id"])
            comp.fechar_dialogo(page)
            atualizar()
            comp.notificar(page, "Tarefa excluída.",
                           ft.Icons.DELETE_OUTLINE)
        comp.confirmar_exclusao(page, f"a tarefa “{tarefa['titulo']}”",
                                excluir)

    desenhar()
    acoes = []
    if tarefa:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page, "Editar tarefa" if tarefa else "Nova tarefa",
                 area, acoes)


def abrir_editor_lista(page, banco, lista=None, atualizar=None):
    atualizar = atualizar or (lambda: None)
    estado = {"tipo": lista["tipo"] if lista else "lista",
              "cor": lista["cor"] if lista else tema.CORES_MATERIA[0]}
    campo = comp.campo_texto("Nome da lista ou projeto",
                             value=lista["nome"] if lista else "",
                             autofocus=True)
    area = ft.Column(spacing=14, tight=True)

    def desenhar():
        area.controls = [
            campo,
            ft.Column(controls=[
                comp.rotulo_campo("Tipo"),
                seletores.chips_escolha(
                    [("lista", "Lista"), ("projeto", "Projeto")],
                    estado["tipo"],
                    lambda v: (estado.update(tipo=v), desenhar(),
                               page.update())),
            ], spacing=6, tight=True),
            ft.Column(controls=[
                comp.rotulo_campo("Cor"),
                comp.seletor_cor(
                    estado["cor"],
                    lambda c: (estado.update(cor=c), desenhar(),
                               page.update())),
            ], spacing=6, tight=True),
        ]

    def salvar(e):
        if not (campo.value and campo.value.strip()):
            comp.erro_campo(campo, "Dê um nome para a lista.")
            return
        if lista:
            banco.atualizar_lista(lista["id"], nome=campo.value.strip(),
                                  tipo=estado["tipo"], cor=estado["cor"])
            mensagem = "Lista atualizada."
        else:
            banco.criar_lista(campo.value, estado["tipo"], estado["cor"])
            mensagem = "Lista criada."
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    desenhar()
    comp.dialogo(page, "Editar lista" if lista else "Nova lista", area, [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ])


# -------------------------------------------------------------------- screen
def tela_tarefas(page, banco, atualizar, servico=None, estado=None,
                 navegar=None) -> ft.Column:
    estado = estado if estado is not None else {}
    estado.setdefault("filtro", "hoje")
    estado.setdefault("expandidas", set())
    estado.setdefault("limite_lista", 50)
    hoje = date.today()
    listas = banco.listar_listas()
    materias = banco.mapa_materias()
    mapa_listas = banco.mapa_listas()
    contagem_sub = banco.contagem_subtarefas()
    todas = banco.listar_tarefas(incluir_subtarefas=False)
    pendentes = [t for t in todas if not t["feita"]]
    grupos = classificar_tarefas(pendentes, hoje)
    ids_atrasadas = {t["id"] for t in grupos["atrasadas"]}
    entrada = [t for t in pendentes if t["lista_id"] is None]

    filtro = estado["filtro"]
    lista_atual = None
    if filtro.startswith("lista:"):
        lista_atual = mapa_listas.get(int(filtro.split(":")[1]))
        if lista_atual is None:
            filtro = estado["filtro"] = "hoje"

    def definir_filtro(valor):
        def ao_clicar(e):
            estado["filtro"] = valor
            estado["limite_lista"] = 50
            atualizar()
        return ao_clicar

    # ------------------------------------------------------------ row
    def linha(tarefa, arquivada=False):
        feita = bool(tarefa["feita"])
        detalhes = []
        cor_prio = CORES_PRIORIDADE.get(tarefa["prioridade"])
        if tarefa["prioridade"] in ("alta", "media"):
            detalhes.append(f"⚑ {util.PRIORIDADES[tarefa['prioridade']]}")
        if tarefa["quando"]:
            detalhes.append(f"Quando: {util.formatar_quando(tarefa['quando'], hoje)}")
        if tarefa["prazo"]:
            prazo = util.parse_data(tarefa["prazo"])
            detalhes.append(
                f"Prazo: {util.formatar_data(prazo)}"
                + (" (vencido)" if prazo and prazo < hoje and not feita
                   else ""))
        if tarefa["lista_id"] in mapa_listas:
            detalhes.append(mapa_listas[tarefa["lista_id"]]["nome"])
        if tarefa["lembrete"]:
            detalhes.append(f"Lembrete {util.formatar_quando(tarefa['lembrete'], hoje)}")
        if tarefa["tempo_focado_segundos"]:
            detalhes.append(f"{tarefa['tempo_focado_segundos'] // 60} min de foco")
        feitas_sub, total_sub = contagem_sub.get(tarefa["id"], (0, 0))
        if total_sub:
            detalhes.append(f"Subtarefas {feitas_sub}/{total_sub}")
        materia = materias.get(tarefa["materia_id"])

        def alternar(e, tid=tarefa["id"], titulo=tarefa["titulo"],
                     lembrete=tarefa["lembrete"]):
            banco.alternar_tarefa(tid, bool(e.control.value))
            if e.control.value:
                if servico:
                    servico.cancelar_lembrete("tarefa", tid)
                atualizar()

                def desfazer(ev):
                    banco.alternar_tarefa(tid, False)
                    _agendar_lembrete(servico, tid, titulo, lembrete)
                    atualizar()
                comp.notificar_acao(page, f"“{titulo}” concluída.",
                                    "Desfazer", desfazer)
            else:
                _agendar_lembrete(servico, tid, titulo, lembrete)
                atualizar()

        def pedir_excluir(e=None, tid=tarefa["id"],
                          titulo=tarefa["titulo"]):
            def excluir():
                banco.excluir_tarefa(tid)
                if servico:
                    servico.cancelar_lembrete("tarefa", tid)
                atualizar()
                comp.notificar(page, "Tarefa excluída.",
                               ft.Icons.DELETE_OUTLINE)
            comp.confirmar_exclusao(page, f"a tarefa “{titulo}”", excluir)

        def arquivar(e=None, tid=tarefa["id"], titulo=tarefa["titulo"],
                     lembrete=tarefa["lembrete"], feita=feita):
            banco.atualizar_tarefa(tid, arquivada=not arquivada)
            if servico:
                if arquivada and not feita:
                    _agendar_lembrete(servico, tid, titulo, lembrete)
                else:
                    servico.cancelar_lembrete("tarefa", tid)
            atualizar()
            comp.notificar(
                page, "Tarefa restaurada." if arquivada
                else "Tarefa arquivada.", ft.Icons.ARCHIVE_OUTLINED)

        expandida = tarefa["id"] in estado["expandidas"]

        def alternar_sub(e=None, tid=tarefa["id"]):
            if tid in estado["expandidas"]:
                estado["expandidas"].discard(tid)
            else:
                estado["expandidas"].add(tid)
            atualizar()

        menu = ft.PopupMenuButton(
            icon=ft.Icons.MORE_VERT, tooltip="Opções da tarefa",
            items=[
                ft.PopupMenuItem(
                    content=ft.Text("Editar"), icon=ft.Icons.EDIT_OUTLINED,
                    on_click=lambda e, t=tarefa: abrir_editor_tarefa(
                        page, banco, t, atualizar, servico)),
                ft.PopupMenuItem(
                    content=ft.Text("Subtarefas"),
                    icon=ft.Icons.CHECKLIST, on_click=alternar_sub),
                ft.PopupMenuItem(
                    content=ft.Text("Restaurar" if arquivada else "Arquivar"),
                    icon=ft.Icons.ARCHIVE_OUTLINED, on_click=arquivar),
                ft.PopupMenuItem(
                    content=ft.Text("Excluir"),
                    icon=ft.Icons.DELETE_OUTLINE, on_click=pedir_excluir),
            ])

        controles = [ft.Row(
            controls=[
                comp.caixa(f"Concluir tarefa {tarefa['titulo']}", feita,
                           alternar, scale=1.2),
                ft.Column(controls=[
                    ft.Row(controls=[
                        *([comp.pontinho(materia["cor"], 10)]
                          if materia else []),
                        ft.Text(
                            tarefa["titulo"], size=15.5,
                            weight=ft.FontWeight.W_500, expand=True,
                            style=ft.TextStyle(
                                decoration=(
                                    ft.TextDecoration.LINE_THROUGH
                                    if feita else None),
                                color=(ft.Colors.ON_SURFACE_VARIANT
                                       if feita else None))),
                    ], spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    *([ft.Text("  •  ".join(detalhes), size=12,
                               color=tema.VERMELHO
                               if tarefa["id"] in ids_atrasadas
                               else ft.Colors.ON_SURFACE_VARIANT)]
                      if detalhes else []),
                ], spacing=2, expand=True, tight=True),
                ft.IconButton(
                    ft.Icons.EXPAND_LESS if expandida
                    else ft.Icons.CHECKLIST,
                    tooltip="Subtarefas", width=48, height=48,
                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                    on_click=alternar_sub),
                menu,
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=4,
        )]
        if expandida:
            controles.append(_area_subtarefas(tarefa))
        return comp.cartao(
            ft.Column(controls=controles, spacing=8, tight=True),
            padding=10)

    def _area_subtarefas(tarefa):
        subtarefas = banco.subtarefas(tarefa["id"])
        campo = comp.campo_texto("Nova subtarefa", expand=True)
        linhas = []
        for sub in subtarefas:
            def alternar_sub(e, sid=sub["id"], titulo=sub["titulo"],
                             lembrete=sub["lembrete"]):
                banco.alternar_tarefa(sid, bool(e.control.value))
                if servico:
                    if e.control.value:
                        servico.cancelar_lembrete("tarefa", sid)
                    else:
                        _agendar_lembrete(servico, sid, titulo, lembrete)
                atualizar()

            def excluir_sub(e, sid=sub["id"], titulo=sub["titulo"]):
                def excluir():
                    banco.excluir_tarefa(sid)
                    if servico:
                        servico.cancelar_lembrete("tarefa", sid)
                    atualizar()
                    comp.notificar(page, "Subtarefa excluída.",
                                   ft.Icons.DELETE_OUTLINE)
                comp.confirmar_exclusao(
                    page, f"a subtarefa “{titulo}”", excluir)
            linhas.append(ft.Row(controls=[
                ft.Container(width=28),
                comp.caixa(f"Concluir subtarefa {sub['titulo']}",
                           bool(sub["feita"]), alternar_sub),
                ft.Text(sub["titulo"], size=14.5, expand=True,
                        style=ft.TextStyle(
                            decoration=(
                                ft.TextDecoration.LINE_THROUGH
                                if sub["feita"] else None),
                            color=(ft.Colors.ON_SURFACE_VARIANT
                                   if sub["feita"] else None))),
                ft.IconButton(ft.Icons.DELETE_OUTLINE,
                              tooltip="Excluir subtarefa", icon_size=20,
                              width=48, height=48,
                              icon_color=ft.Colors.ON_SURFACE_VARIANT,
                              on_click=excluir_sub),
            ], spacing=2,
                vertical_alignment=ft.CrossAxisAlignment.CENTER))

        def adicionar_sub(e):
            if not (campo.value and campo.value.strip()):
                comp.erro_campo(campo, "Escreva a subtarefa.")
                return
            banco.criar_tarefa(campo.value, pai_id=tarefa["id"],
                               lista_id=tarefa["lista_id"],
                               materia_id=tarefa["materia_id"])
            atualizar()
            comp.notificar(page, "Subtarefa adicionada.")

        campo.on_submit = adicionar_sub
        return ft.Column(controls=[
            *linhas,
            ft.Row(controls=[
                ft.Container(width=28), campo,
                ft.IconButton(ft.Icons.ADD_CIRCLE, tooltip="Adicionar",
                              width=48, height=48,
                              icon_color=ft.Colors.PRIMARY,
                              on_click=adicionar_sub),
            ], spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=2, tight=True)

    # -------------------------------------------------------- quick add
    campo_rapido = comp.campo_texto("O que você precisa fazer?",
                                    expand=True)
    campo_rapido.prefix_icon = ft.Icons.ADD_TASK

    def adicionar_rapido(e):
        if not (campo_rapido.value and campo_rapido.value.strip()):
            comp.erro_campo(campo_rapido,
                            "Escreva a tarefa antes de adicionar.")
            return
        banco.criar_tarefa(
            campo_rapido.value,
            lista_id=lista_atual["id"] if lista_atual else None,
            quando=hoje.isoformat() if filtro == "hoje" else "")
        atualizar()
        comp.notificar(page, "Tarefa adicionada.")

    campo_rapido.on_submit = adicionar_rapido

    def nova_com_detalhes(e):
        abrir_editor_tarefa(
            page, banco, None, atualizar, servico,
            lista_id_padrao=lista_atual["id"] if lista_atual else None,
            quando_padrao=hoje.isoformat() if filtro == "hoje" else "")

    # ------------------------------------------------------------- layout
    acoes_topo = []
    if navegar:
        acoes_topo.append(ft.IconButton(
            ft.Icons.SEARCH, tooltip="Buscar em tudo",
            width=48, height=48,
            on_click=lambda e: navegar("busca")))
    controles = [
        comp.cabecalho(
            ft.Icons.CHECK_CIRCLE, "Tarefas",
            f"{len(pendentes)} pendente(s) • "
            f"{len(grupos['atrasadas'])} atrasada(s) • "
            f"{len(entrada)} na caixa de entrada",
            acoes=acoes_topo),
        comp.cartao(ft.Column(controls=[
            ft.Row(controls=[campo_rapido], spacing=10),
            ft.Row(controls=[
                comp.botao_primario("Adicionar", ft.Icons.ADD,
                                    adicionar_rapido),
                ft.OutlinedButton("Com detalhes", icon=ft.Icons.TUNE,
                                  height=50, on_click=nova_com_detalhes),
            ], wrap=True, spacing=10, run_spacing=10),
        ], spacing=12, tight=True)),
        ft.Row(controls=[
            comp.chip_filtro(
                f"Hoje ({len(grupos['hoje']) + len(grupos['atrasadas'])})",
                filtro == "hoje", definir_filtro("hoje")),
            comp.chip_filtro(f"Caixa de entrada ({len(entrada)})",
                             filtro == "entrada",
                             definir_filtro("entrada")),
            comp.chip_filtro("Todas", filtro == "todas",
                             definir_filtro("todas")),
            *[comp.chip_filtro(
                lista["nome"], filtro == f"lista:{lista['id']}",
                definir_filtro(f"lista:{lista['id']}"), cor=lista["cor"])
              for lista in listas],
            comp.chip_filtro("Arquivadas", filtro == "arquivadas",
                             definir_filtro("arquivadas")),
            comp.chip_filtro(
                "+ Nova lista", False,
                lambda e: abrir_editor_lista(page, banco, None, atualizar)),
        ], wrap=True, spacing=8, run_spacing=8),
    ]

    def secao(titulo, tarefas, arquivadas=False):
        if not tarefas:
            return
        controles.append(comp.titulo_secao(f"{titulo} ({len(tarefas)})"))
        limite = estado["limite_lista"]
        controles.extend(linha(t, arquivadas) for t in tarefas[:limite])
        if len(tarefas) > limite:
            controles.append(ft.TextButton(
                f"Mostrar mais ({len(tarefas) - limite} restante(s))",
                icon=ft.Icons.EXPAND_MORE, height=48,
                on_click=lambda e: (
                    estado.update(limite_lista=limite + 50),
                    atualizar())))

    if filtro == "hoje":
        secao("Atrasadas", grupos["atrasadas"])
        secao("Hoje", grupos["hoje"])
        secao("Próximas", grupos["proximas"][:5])
        if not grupos["atrasadas"] and not grupos["hoje"]:
            controles.append(comp.estado_vazio(
                ft.Icons.TASK_ALT, "Nada para hoje",
                "Sem tarefas vencendo hoje. Adicione uma acima ou "
                "organize a caixa de entrada.",
                "Ver caixa de entrada", definir_filtro("entrada")))
    elif filtro == "entrada":
        secao("Caixa de entrada", entrada)
        if not entrada:
            controles.append(comp.estado_vazio(
                ft.Icons.INBOX, "Caixa de entrada vazia",
                "Tudo organizado: nenhuma tarefa sem lista esperando."))
    elif filtro == "arquivadas":
        arquivadas = banco.tarefas_arquivadas()
        secao("Arquivadas", arquivadas, arquivadas=True)
        if not arquivadas:
            controles.append(comp.estado_vazio(
                ft.Icons.ARCHIVE_OUTLINED, "Nada arquivado",
                "Tarefas arquivadas saem do caminho sem serem excluídas."))
    elif lista_atual is not None:
        da_lista = [t for t in todas if t["lista_id"] == lista_atual["id"]]
        controles.append(ft.Row(controls=[
            comp.pontinho(lista_atual["cor"], 14),
            ft.Text(lista_atual["nome"], size=18,
                    weight=ft.FontWeight.W_600, expand=True),
            ft.TextButton(
                "Editar lista", icon=ft.Icons.EDIT_OUTLINED, height=48,
                on_click=lambda e: abrir_editor_lista(
                    page, banco, lista_atual, atualizar)),
            ft.TextButton(
                "Arquivar lista", icon=ft.Icons.ARCHIVE_OUTLINED,
                height=48,
                on_click=lambda e: (
                    banco.atualizar_lista(lista_atual["id"],
                                          arquivada=True),
                    estado.update(filtro="hoje"), atualizar(),
                    comp.notificar(page, "Lista arquivada.",
                                   ft.Icons.ARCHIVE_OUTLINED))),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        secao("Para fazer", [t for t in da_lista if not t["feita"]])
        secao("Concluídas", [t for t in da_lista if t["feita"]])
        if not da_lista:
            controles.append(comp.estado_vazio(
                ft.Icons.PLAYLIST_ADD, "Lista vazia",
                "Adicione a primeira tarefa desta lista no campo acima."))
    else:  # all
        secao("Atrasadas", grupos["atrasadas"])
        secao("Hoje", grupos["hoje"])
        secao("Próximas", grupos["proximas"])
        secao("Sem data", grupos["sem_data"])
        secao("Concluídas", [t for t in todas if t["feita"]])

    if not todas and filtro in ("hoje", "todas"):
        def criar_lista_modelo(nome, tipo="lista"):
            def ao_clicar(e):
                banco.criar_lista(nome, tipo)
                atualizar()
                comp.notificar(page, f"Lista “{nome}” criada.")
            return ao_clicar
        controles.append(comp.estado_vazio(
            ft.Icons.TASK_ALT, "Comece por aqui",
            "Escreva a primeira tarefa acima — ou crie uma lista para "
            "organizar por área da vida.",
            templates=[("Lista Estudos", criar_lista_modelo("Estudos")),
                       ("Lista Casa", criar_lista_modelo("Casa")),
                       ("Projeto Trabalho",
                        criar_lista_modelo("Trabalho", "projeto"))]))
    return comp.tela(controles, spacing=12)
