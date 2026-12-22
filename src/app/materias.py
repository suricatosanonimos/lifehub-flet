"""Matérias e idiomas (fase 3): lista agrupada + tela da matéria
agrupando baralhos, notas, tarefas pendentes e sessões de foco,
com templates de matéria completa num toque.

A mesma matéria (nome + cor fixa) costura tarefas, notas, baralhos
e foco em todo o app.
"""

import flet as ft

from app import componentes as comp
from app import seletores, tema, util
from app.templates import MATERIAS_MODELO, aplicar_materia_modelo

_TIPOS = [("estudo", "Matéria"), ("idioma", "Idioma"), ("outro", "Outro")]


def tela_materias(page, banco, atualizar, navegar=None, estado=None,
                  estado_app=None, servico=None) -> ft.Column:
    estado = estado if estado is not None else {}
    estado.setdefault("detalhe_id", None)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        area.controls = _conteudo()
        try:
            page.update()
        except Exception:
            pass

    # ---------------------------------------------------------- editor
    def editor_materia(materia=None):
        campo_nome = comp.campo_texto(
            "Nome da matéria ou idioma",
            value=materia["nome"] if materia else "", autofocus=True)
        tipo = seletores.dropdown(
            "Tipo", _TIPOS, materia["tipo"] if materia else "estudo")
        cor = {"valor": materia["cor"] if materia
               else tema.CORES_MATERIA[0]}
        area_cores = ft.Column(spacing=6, tight=True)

        def desenhar_cores():
            area_cores.controls = [
                comp.rotulo_campo("Cor fixa em todo o app"),
                comp.seletor_cor(
                    cor["valor"],
                    lambda c: (cor.update(valor=c), desenhar_cores(),
                               page.update())),
            ]

        desenhar_cores()

        def salvar(e):
            if not (campo_nome.value and campo_nome.value.strip()):
                comp.erro_campo(campo_nome, "Escreva o nome da matéria.")
                return
            if materia:
                banco.atualizar_materia(materia["id"],
                                        nome=campo_nome.value,
                                        cor=cor["valor"], tipo=tipo.value)
                mensagem = "Matéria atualizada."
            else:
                banco.criar_materia(campo_nome.value, cor["valor"],
                                    tipo.value)
                mensagem = "Matéria adicionada."
            comp.fechar_dialogo(page)
            redesenhar()
            comp.notificar(page, mensagem)

        comp.dialogo(
            page, "Editar matéria" if materia else "Nova matéria",
            ft.Column(controls=[
                campo_nome, ft.Row(controls=[tipo]), area_cores,
            ], spacing=12, tight=True),
            [ft.TextButton("Cancelar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page)),
             comp.botao_primario("Salvar", ft.Icons.SAVE, salvar)])

    def pedir_excluir(materia):
        def excluir():
            banco.excluir_materia(materia["id"])
            estado["detalhe_id"] = None
            redesenhar()
            comp.notificar(page, "Matéria excluída (o conteúdo ficou "
                                 "sem matéria).", ft.Icons.DELETE_OUTLINE)

        comp.confirmar_exclusao(
            page, f"a matéria “{materia['nome']}” (tarefas, notas e "
                  "baralhos continuam, só perdem a matéria)", excluir)

    # ---------------------------------------------------------- lista
    def _cartao_materia(materia):
        resumo = banco.resumo_materia(materia["id"])
        detalhes = (
            f"{resumo['baralhos']} baralho(s) · "
            f"{resumo['cartoes_vencidos'] + resumo['cartoes_novos']} "
            f"cartão(ões) p/ revisar · {resumo['notas']} nota(s) · "
            f"{resumo['tarefas_pendentes']} tarefa(s) · "
            f"{resumo['minutos_foco']} min de foco")
        return comp.cartao(ft.Row(controls=[
            comp.selo(
                ft.Icons.LANGUAGE if materia["tipo"] == "idioma"
                else ft.Icons.BOOK, materia["cor"], 44),
            ft.Column(controls=[
                ft.Text(materia["nome"], size=16,
                        weight=ft.FontWeight.W_600),
                ft.Text(detalhes, size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT, max_lines=2),
            ], spacing=1, expand=True, tight=True),
            ft.Icon(ft.Icons.CHEVRON_RIGHT,
                    color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            col={"xs": 12, "md": 6}, padding=14,
            on_click=lambda e: (estado.update(detalhe_id=materia["id"]),
                                redesenhar()))

    def _vista_lista():
        materias = banco.listar_materias(incluir_arquivadas=True)
        ativas = [m for m in materias if not m["arquivada"]]
        arquivadas = [m for m in materias if m["arquivada"]]
        controles = [
            comp.cabecalho(
                ft.Icons.BOOK, "Matérias e idiomas",
                "Uma cor fixa por matéria, ligando tarefas, notas, "
                "baralhos e foco.", cor=tema.CORES_MATERIA[0]),
            ft.Row(controls=[
                comp.botao_primario("Nova matéria", ft.Icons.ADD,
                                    lambda e: editor_materia()),
            ], wrap=True, spacing=10, run_spacing=10),
            comp.cartao(ft.Column(controls=[
                comp.titulo_secao("Matéria completa num toque"),
                ft.Text("Cria a matéria já com baralho-modelo e "
                        "nota-modelo ligados.",
                        size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row(controls=[
                    comp.chip_filtro(
                        modelo[0], False,
                        lambda e, chave=chave: (
                            aplicar_materia_modelo(banco, chave),
                            redesenhar(),
                            comp.notificar(
                                page, "Matéria completa criada!")))
                    for chave, modelo in MATERIAS_MODELO.items()
                ], wrap=True, spacing=8, run_spacing=8),
            ], spacing=8, tight=True)),
        ]
        if not ativas:
            controles.append(comp.estado_vazio(
                ft.Icons.BOOK_OUTLINED, "Nenhuma matéria ainda",
                "Adicione suas matérias e idiomas para organizar "
                "tarefas, notas e baralhos por cor — ou toque num "
                "modelo acima.",
                "Nova matéria", lambda e: editor_materia()))
            return controles
        for tipo, rotulo in _TIPOS:
            grupo = [m for m in ativas if m["tipo"] == tipo]
            if not grupo:
                continue
            controles.append(comp.titulo_secao(
                "Idiomas" if tipo == "idioma" else
                "Matérias" if tipo == "estudo" else "Outros"))
            controles.append(ft.ResponsiveRow(
                controls=[_cartao_materia(m) for m in grupo],
                spacing=12, run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START))
        if arquivadas:
            controles.append(comp.titulo_secao("Arquivadas"))
            controles.append(comp.lista_itens([
                comp.item_lista(
                    m["nome"], "Arquivada",
                    leading=comp.pontinho(m["cor"], 16),
                    trailing=ft.TextButton(
                        "Desarquivar", height=48,
                        on_click=lambda e, mid=m["id"]: (
                            banco.atualizar_materia(mid, arquivada=False),
                            redesenhar())))
                for m in arquivadas]))
        return controles

    # ---------------------------------------------------------- detalhe
    def _vista_detalhe(materia):
        resumo = banco.resumo_materia(materia["id"])
        baralhos = banco.listar_baralhos(materia_id=materia["id"])
        notas = banco.buscar_notas(materia_id=materia["id"])[:6]
        tarefas = [t for t in banco.listar_tarefas(
            materia_id=materia["id"], incluir_subtarefas=False)
            if not t["feita"]][:8]
        sessoes = banco.sessoes_foco_detalhadas(6, materia_id=materia["id"])

        def ir_flashcards(revisar=False):
            if estado_app is not None:
                if revisar:
                    estado_app.flashcards["iniciar_materia"] = materia["id"]
                else:
                    estado_app.flashcards.update(
                        vista="baralhos", filtro_materia=materia["id"])
            if navegar:
                navegar("flashcards")

        def ir_notas(nova=False):
            if estado_app is not None:
                if nova:
                    estado_app.notas.update(
                        editando_id=0, materia_preset=materia["id"])
                else:
                    estado_app.notas.update(
                        editando_id=None, materia_id=materia["id"])
            if navegar:
                navegar("notas")

        def ir_foco():
            if estado_app is not None:
                estado_app.pomodoro["materia_id"] = materia["id"]
            if navegar:
                navegar("pomodoro")

        def numero(valor, rotulo):
            return ft.Column(controls=[
                ft.Text(str(valor), size=19, weight=ft.FontWeight.BOLD,
                        text_align=ft.TextAlign.CENTER),
                ft.Text(rotulo, size=11.5,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        text_align=ft.TextAlign.CENTER),
            ], spacing=0, tight=True, expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER)

        controles = [
            ft.Row(controls=[
                ft.IconButton(ft.Icons.ARROW_BACK,
                              tooltip="Matérias", width=48, height=48,
                              on_click=lambda e: (
                                  estado.update(detalhe_id=None),
                                  redesenhar())),
                comp.selo(
                    ft.Icons.LANGUAGE if materia["tipo"] == "idioma"
                    else ft.Icons.BOOK, materia["cor"], 46),
                ft.Column(controls=[
                    ft.Text(materia["nome"], size=22,
                            weight=ft.FontWeight.BOLD),
                    ft.Text("Idioma" if materia["tipo"] == "idioma"
                            else "Matéria",
                            size=13, color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=0, expand=True, tight=True),
                ft.PopupMenuButton(
                    icon=ft.Icons.MORE_VERT, tooltip="Opções da matéria",
                    items=[
                        ft.PopupMenuItem(
                            content=ft.Text("Editar matéria"),
                            icon=ft.Icons.EDIT,
                            on_click=lambda e: editor_materia(materia)),
                        ft.PopupMenuItem(
                            content=ft.Text("Arquivar matéria"),
                            icon=ft.Icons.ARCHIVE_OUTLINED,
                            on_click=lambda e: (
                                banco.atualizar_materia(
                                    materia["id"], arquivada=True),
                                estado.update(detalhe_id=None),
                                redesenhar())),
                        ft.PopupMenuItem(
                            content=ft.Text("Excluir matéria"),
                            icon=ft.Icons.DELETE_OUTLINE,
                            on_click=lambda e: pedir_excluir(materia)),
                    ]),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            comp.cartao(ft.Row(controls=[
                numero(resumo["cartoes_vencidos"] + resumo["cartoes_novos"],
                       "p/ revisar"),
                numero(resumo["notas"], "notas"),
                numero(resumo["tarefas_pendentes"], "tarefas"),
                numero(f"{resumo['minutos_foco']} min", "de foco"),
            ], spacing=6), padding=16),
            ft.Row(controls=[
                comp.botao_primario("Revisar cartões", ft.Icons.SCHOOL,
                                    lambda e: ir_flashcards(revisar=True)),
                ft.OutlinedButton("Focar nesta matéria",
                                  icon=ft.Icons.TIMER, height=50,
                                  on_click=lambda e: ir_foco()),
                ft.OutlinedButton("Nova nota", icon=ft.Icons.NOTE_ADD,
                                  height=50,
                                  on_click=lambda e: ir_notas(nova=True)),
            ], wrap=True, spacing=10, run_spacing=10),
        ]

        controles.append(ft.Row(controls=[
            ft.Text("BARALHOS", size=13, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
            ft.TextButton("Ver todos", height=48,
                          on_click=lambda e: ir_flashcards()),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        if baralhos:
            controles.append(comp.lista_itens([
                comp.item_lista(
                    b["nome"],
                    f"{int(b['novos'] or 0)} novo(s) · "
                    f"{int(b['aprendendo'] or 0)} aprendendo · "
                    f"{int(b['vencidos'] or 0)} vencido(s) · "
                    f"{int(b['total_cartoes'] or 0)} no total",
                    icone=ft.Icons.STYLE,
                    cor=b["cor"] or materia["cor"],
                    on_click=lambda e: ir_flashcards())
                for b in baralhos]))
        else:
            controles.append(comp.estado_vazio(
                ft.Icons.STYLE_OUTLINED, "Sem baralhos nesta matéria",
                "Crie um baralho em Flashcards e ligue a esta matéria.",
                "Ir para Flashcards", lambda e: ir_flashcards()))

        controles.append(ft.Row(controls=[
            ft.Text("NOTAS", size=13, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
            ft.TextButton("Ver todas", height=48,
                          on_click=lambda e: ir_notas()),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        if notas:
            controles.append(comp.lista_itens([
                comp.item_lista(
                    n["titulo"],
                    util.formatar_quando(n["atualizada_em"])
                    + (f" · #{n['tags'].replace(',', ' #')}"
                       if n["tags"] else ""),
                    icone=ft.Icons.STICKY_NOTE_2, cor=materia["cor"],
                    on_click=lambda e: ir_notas())
                for n in notas]))
        else:
            controles.append(comp.estado_vazio(
                ft.Icons.NOTE_OUTLINED, "Sem notas nesta matéria",
                "Resumos e fichas desta matéria moram aqui.",
                "Nova nota", lambda e: ir_notas(nova=True)))

        controles.append(ft.Row(controls=[
            ft.Text("TAREFAS PENDENTES", size=13,
                    weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
            ft.TextButton(
                "Ver tarefas", height=48,
                on_click=lambda e: navegar("tarefas") if navegar else None),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        if tarefas:
            itens = []
            for tarefa in tarefas:
                def alternar(e, tid=tarefa["id"], titulo=tarefa["titulo"],
                             lembrete=tarefa["lembrete"]):
                    banco.alternar_tarefa(tid, bool(e.control.value))
                    if servico:
                        if e.control.value:
                            servico.cancelar_lembrete("tarefa", tid)
                        elif lembrete:
                            servico.agendar_lembrete(
                                "tarefa", tid, f"Tarefa: {titulo}",
                                lembrete)
                    redesenhar()
                detalhes = []
                if tarefa["prazo"]:
                    detalhes.append(
                        f"Prazo {util.formatar_data(tarefa['prazo'])}")
                if tarefa["prioridade"] == "alta":
                    detalhes.append("Prioridade alta")
                itens.append(comp.item_lista(
                    tarefa["titulo"], "  •  ".join(detalhes),
                    leading=comp.caixa(
                        f"Concluir tarefa {tarefa['titulo']}", False,
                        alternar),
                    trailing=comp.pontinho(materia["cor"], 14)))
            controles.append(comp.lista_itens(itens))
        else:
            controles.append(comp.estado_vazio(
                ft.Icons.TASK_ALT, "Nenhuma tarefa pendente",
                "Tudo feito nesta matéria por enquanto."))

        controles.append(comp.titulo_secao("Foco nesta matéria"))
        if sessoes:
            controles.append(comp.lista_itens([
                comp.item_lista(
                    f"{max(1, s['duracao_segundos'] // 60)} min de foco",
                    util.formatar_quando(s["inicio"])
                    + (f" · {s['tarefa_titulo']}"
                       if s["tarefa_titulo"] else ""),
                    icone=ft.Icons.TIMER, cor=tema.VERMELHO,
                    trailing=ft.Text(""))
                for s in sessoes]))
        else:
            controles.append(comp.estado_vazio(
                ft.Icons.TIMER_OUTLINED, "Nenhuma sessão ainda",
                "Associe o Pomodoro a esta matéria e o tempo "
                "aparece aqui.",
                "Focar agora", lambda e: ir_foco()))
        return controles

    def _conteudo():
        if estado["detalhe_id"]:
            materia = banco.obter_materia(estado["detalhe_id"])
            if materia is not None:
                return _vista_detalhe(materia)
            estado["detalhe_id"] = None
        return _vista_lista()

    area.controls = _conteudo()
    return comp.tela([area], spacing=14)
