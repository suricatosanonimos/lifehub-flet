"""Notas / biblioteca (fase 3): editor título+corpo com autosave,
busca, fixar, tags, matéria, templates, Markdown leve
(editar/visualizar com ft.Markdown) e arquivar.

O editor é uma vista interna da tela (estado fora da árvore), não um
diálogo apertado: título grande, barra de formatação que insere a
sintaxe Markdown e salvamento automático ao digitar (debounce).
"""

import re
import threading
from datetime import datetime

import flet as ft

from app import componentes as comp
from app import seletores, tema, util
from app.templates import NOTAS_MODELO, aplicar_nota_modelo

_FERRAMENTAS_MD = [
    ("Negrito", ft.Icons.FORMAT_BOLD, "**texto**"),
    ("Título", ft.Icons.TITLE, "\n## Título\n"),
    ("Lista", ft.Icons.FORMAT_LIST_BULLETED, "\n- item\n"),
    ("Tarefa", ft.Icons.CHECK_BOX, "\n- [ ] tarefa\n"),
    ("Citação", ft.Icons.FORMAT_QUOTE, "\n> citação\n"),
    ("Código", ft.Icons.CODE, "\n```\ncódigo\n```\n"),
]


def _previa(conteudo: str, limite: int = 160) -> str:
    texto = re.sub(r"[#>*`\-]", " ", conteudo or "")
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto[:limite] or "Sem conteúdo."


def _palavras(texto: str) -> int:
    return len([p for p in re.split(r"\s+", (texto or "").strip()) if p])


def tela_notas(page, banco, atualizar, estado=None,
               navegar=None) -> ft.Column:
    estado = estado if estado is not None else {}
    estado.setdefault("busca", "")
    estado.setdefault("materia_id", None)
    estado.setdefault("tag", "")
    estado.setdefault("arquivadas", False)
    estado.setdefault("editando_id", None)  # None=lista, 0=nova, id=nota
    estado.setdefault("modo", "editar")
    area = ft.Column(spacing=14, tight=True)
    timer = {"autosave": None}

    def redesenhar():
        area.controls = _conteudo()
        try:
            page.update()
        except Exception:
            pass

    def abrir(nota_id, template=None, materia_id=None):
        if nota_id == 0:
            if template:
                nota_id = aplicar_nota_modelo(banco, template,
                                              materia_id=materia_id)
            else:
                nota_id = banco.criar_nota("", "", materia_id=materia_id)
            estado["nova_id"] = nota_id
        estado.update(editando_id=nota_id, modo="editar")
        redesenhar()

    if estado.get("abrir_nova"):
        estado.pop("abrir_nova")
        # abertura adiada para depois da montagem inicial
        estado["editando_id"] = 0
    if estado["editando_id"] == 0:
        nota_id = banco.criar_nota(
            "", "", materia_id=estado.get("materia_preset"))
        estado.update(editando_id=nota_id, nova_id=nota_id)

    # ---------------------------------------------------------- lista
    def _vista_lista():
        notas = banco.buscar_notas(
            estado["busca"], materia_id=estado["materia_id"],
            tag=estado["tag"], incluir_arquivadas=estado["arquivadas"])
        materias = {m["id"]: m for m in banco.listar_materias(
            incluir_arquivadas=True)}
        campo_busca = comp.campo_texto(
            "Buscar nas notas", value=estado["busca"], expand=True)
        campo_busca.prefix_icon = ft.Icons.SEARCH

        def ao_buscar(e):
            estado["busca"] = campo_busca.value or ""
            redesenhar()

        campo_busca.on_submit = ao_buscar
        controles = [
            comp.cabecalho(
                ft.Icons.NOTE, "Notas",
                "Biblioteca pessoal: resumos, ideias e fichas, "
                "com Markdown e salvamento automático.",
                cor=tema.CORES_MATERIA[5]),
            ft.Row(controls=[
                comp.botao_primario("Nova nota", ft.Icons.NOTE_ADD,
                                    lambda e: abrir(0)),
                ft.OutlinedButton(
                    "Arquivadas" if not estado["arquivadas"]
                    else "Ver ativas",
                    icon=ft.Icons.ARCHIVE_OUTLINED
                    if not estado["arquivadas"] else ft.Icons.UNARCHIVE,
                    height=50,
                    on_click=lambda e: (
                        estado.update(arquivadas=not estado["arquivadas"]),
                        redesenhar())),
            ], wrap=True, spacing=10, run_spacing=10),
            ft.Row(controls=[campo_busca,
                              comp.botao_primario("Buscar",
                                                  ft.Icons.SEARCH,
                                                  ao_buscar)]),
        ]
        if banco.listar_materias():
            controles.append(ft.Row(
                controls=[comp.chip_filtro(
                    "Todas as matérias", estado["materia_id"] is None,
                    lambda e: (estado.update(materia_id=None),
                               redesenhar()))] + [
                    comp.chip_filtro(
                        m["nome"], estado["materia_id"] == m["id"],
                        lambda e, mid=m["id"]: (
                            estado.update(materia_id=mid), redesenhar()),
                        cor=m["cor"])
                    for m in banco.listar_materias()],
                wrap=True, spacing=8, run_spacing=8))
        tags = banco.listar_tags_notas()
        if tags:
            controles.append(ft.Row(
                controls=[comp.chip_filtro(
                    "Todas as tags", not estado["tag"],
                    lambda e: (estado.update(tag=""), redesenhar()))] + [
                    comp.chip_filtro(
                        f"#{tag}", estado["tag"] == tag,
                        lambda e, t=tag: (estado.update(tag=t),
                                           redesenhar()))
                    for tag in tags[:14]],
                wrap=True, spacing=8, run_spacing=8))
        controles.append(ft.Column(controls=[
            comp.titulo_secao("Começar de um modelo"),
            ft.Row(controls=[
                comp.chip_filtro(
                    modelo[0], False,
                    lambda e, chave=chave: abrir(
                        0, template=chave,
                        materia_id=estado["materia_id"]))
                for chave, modelo in NOTAS_MODELO.items()
            ], wrap=True, spacing=8, run_spacing=8),
        ], spacing=6, tight=True))

        if not notas:
            controles.append(comp.estado_vazio(
                ft.Icons.NOTE_ADD,
                "Nenhuma nota aqui" if not estado["busca"]
                else "Nada encontrado",
                "Guarde resumos de aula, erros da prova e ideias. "
                "Comece em branco ou de um modelo acima."
                if not estado["busca"] else
                "Tente outro termo, matéria ou tag.",
                "Criar nota", lambda e: abrir(0)))
            return controles

        cartoes = []
        for nota in notas:
            materia = materias.get(nota["materia_id"])
            cor = materia["cor"] if materia else tema.CORES_MATERIA[5]

            def alternar_fixada(e, n=nota):
                banco.atualizar_nota_campos(n["id"],
                                            fixada=not n["fixada"])
                redesenhar()

            def arquivar(e, n=nota):
                banco.atualizar_nota_campos(
                    n["id"], arquivada=not n["arquivada"])
                redesenhar()
                comp.notificar(
                    page,
                    "Nota arquivada." if not n["arquivada"]
                    else "Nota desarquivada.", ft.Icons.ARCHIVE_OUTLINED)

            metadados = []
            if materia:
                metadados.append(materia["nome"])
            if nota["tags"]:
                metadados.append("#" + nota["tags"].replace(",", " #"))
            metadados.append(util.formatar_quando(nota["atualizada_em"]))
            metadados.append(f"{_palavras(nota['conteudo'])} palavra(s)")
            cartoes.append(comp.cartao(ft.Column(controls=[
                ft.Row(controls=[
                    comp.selo(
                        ft.Icons.PUSH_PIN if nota["fixada"]
                        else ft.Icons.STICKY_NOTE_2, cor, 40),
                    ft.Text(nota["titulo"], size=16,
                            weight=ft.FontWeight.W_600, expand=True,
                            max_lines=2),
                    ft.IconButton(
                        ft.Icons.PUSH_PIN if nota["fixada"]
                        else ft.Icons.PUSH_PIN_OUTLINED,
                        tooltip="Desafixar" if nota["fixada"] else "Fixar",
                        icon_color=tema.PRIMARIA if nota["fixada"]
                        else ft.Colors.ON_SURFACE_VARIANT,
                        on_click=alternar_fixada),
                    ft.PopupMenuButton(
                        icon=ft.Icons.MORE_VERT, tooltip="Opções da nota",
                        items=[
                            ft.PopupMenuItem(
                                content=ft.Text("Abrir / editar"),
                                icon=ft.Icons.EDIT,
                                on_click=lambda e, nid=nota["id"]:
                                abrir(nid)),
                            ft.PopupMenuItem(
                                content=ft.Text(
                                    "Desarquivar" if nota["arquivada"]
                                    else "Arquivar"),
                                icon=ft.Icons.ARCHIVE_OUTLINED,
                                on_click=arquivar),
                            ft.PopupMenuItem(
                                content=ft.Text("Excluir nota"),
                                icon=ft.Icons.DELETE_OUTLINE,
                                on_click=lambda e, n=nota:
                                comp.confirmar_exclusao(
                                    page, f"a nota “{n['titulo']}”",
                                    lambda nid=n["id"]: (
                                        banco.excluir_nota(nid),
                                        redesenhar()))),
                        ]),
                ], spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text(_previa(nota["conteudo"]), size=13.5, max_lines=3,
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row(controls=[
                    comp.pontinho(cor, 9),
                    ft.Text("  •  ".join(metadados), size=12,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                            expand=True, max_lines=2),
                ], spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ], spacing=10, tight=True),
                col={"xs": 12, "md": 6, "lg": 4},
                on_click=lambda e, nid=nota["id"]: abrir(nid)))
        controles.append(ft.ResponsiveRow(
            controls=cartoes, spacing=12, run_spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START))
        return controles

    # ---------------------------------------------------------- editor
    def _vista_editor(nota):
        nota_id = nota["id"]
        campo_titulo = comp.campo_texto(
            "Título", value="" if nota["titulo"] == "Sem título"
            else nota["titulo"], expand=True)
        campo_corpo = comp.campo_texto(
            "Escreva aqui (Markdown leve: ## título, **negrito**, "
            "- lista, - [ ] tarefa)",
            value=nota["conteudo"], multiline=True, min_lines=14,
            max_lines=30)
        campo_tags = comp.campo_texto(
            "Tags separadas por vírgula", value=nota["tags"], expand=True)
        campo_tags.prefix_icon = ft.Icons.TAG
        seletor_materia = seletores.dropdown_materia(
            banco, nota["materia_id"])
        status = ft.Text(
            f"Salvo · atualizada {util.formatar_quando(nota['atualizada_em'])}",
            size=12.5, color=ft.Colors.ON_SURFACE_VARIANT)
        contador = ft.Text("", size=12.5,
                           color=ft.Colors.ON_SURFACE_VARIANT)

        def atualizar_contador():
            contador.value = (
                f"{_palavras(campo_corpo.value)} palavra(s) · "
                f"{len(campo_corpo.value or '')} caractere(s)")

        atualizar_contador()

        def salvar(agora=False):
            def gravar():
                banco.atualizar_nota_campos(
                    nota_id, titulo=campo_titulo.value or "",
                    conteudo=campo_corpo.value or "",
                    tags=(campo_tags.value or "").strip(),
                    materia_id=seletores.valor_dropdown(seletor_materia))
                status.value = ("Salvo automaticamente às "
                                f"{datetime.now():%H:%M:%S}")
                try:
                    page.update()
                except Exception:
                    pass

            if timer["autosave"] is not None:
                timer["autosave"].cancel()
            if agora:
                gravar()
            else:
                status.value = "Editando… (salva sozinho)"
                timer["autosave"] = threading.Timer(1.2, gravar)
                timer["autosave"].daemon = True
                timer["autosave"].start()

        def ao_editar(e):
            atualizar_contador()
            salvar()

        # campo_texto já limpa erro ao digitar; encadeia o autosave.
        for campo in (campo_titulo, campo_corpo, campo_tags):
            anterior = campo.on_change

            def encadeado(e, anterior=anterior):
                if anterior:
                    anterior(e)
                ao_editar(e)

            campo.on_change = encadeado
        seletor_materia.on_select = lambda e: salvar(agora=True)

        def voltar(e=None):
            salvar(agora=True)
            atual = banco.obter_nota(nota_id)
            if estado.get("nova_id") == nota_id and atual \
                    and atual["titulo"] == "Sem título" \
                    and not (atual["conteudo"] or "").strip():
                banco.excluir_nota(nota_id)  # nota vazia não polui
            estado.update(editando_id=None, nova_id=None)
            redesenhar()

        def inserir(snippet):
            def ao_clicar(e):
                texto = campo_corpo.value or ""
                campo_corpo.value = texto + (
                    "" if texto.endswith("\n") or not texto else "\n") \
                    + snippet
                atualizar_contador()
                salvar()
                page.update()
            return ao_clicar

        seletor_modo = ft.SegmentedButton(
            segments=[
                ft.Segment(value="editar", icon=ft.Icons.EDIT,
                           label=ft.Text("Editar")),
                ft.Segment(value="visualizar", icon=ft.Icons.VISIBILITY,
                           label=ft.Text("Visualizar")),
            ],
            selected=[estado["modo"]],
        )

        def trocar_modo(e):
            salvar(agora=True)
            estado["modo"] = list(e.control.selected or ["editar"])[0]
            redesenhar()

        seletor_modo.on_change = trocar_modo

        controles = [
            ft.Row(controls=[
                ft.IconButton(ft.Icons.ARROW_BACK, tooltip="Voltar às notas",
                              on_click=voltar),
                ft.Text("Nota", size=20, weight=ft.FontWeight.W_600,
                        expand=True),
                ft.IconButton(
                    ft.Icons.PUSH_PIN if nota["fixada"]
                    else ft.Icons.PUSH_PIN_OUTLINED,
                    tooltip="Desafixar" if nota["fixada"] else "Fixar no topo",
                    icon_color=tema.PRIMARIA if nota["fixada"]
                    else ft.Colors.ON_SURFACE_VARIANT,
                    on_click=lambda e: (
                        banco.atualizar_nota_campos(
                            nota_id, fixada=not nota["fixada"]),
                        redesenhar())),
                ft.IconButton(
                    ft.Icons.ARCHIVE_OUTLINED
                    if not nota["arquivada"] else ft.Icons.UNARCHIVE,
                    tooltip="Arquivar" if not nota["arquivada"]
                    else "Desarquivar",
                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                    on_click=lambda e: (
                        salvar(agora=True),
                        banco.atualizar_nota_campos(
                            nota_id, arquivada=not nota["arquivada"]),
                        estado.update(editando_id=None),
                        redesenhar(),
                        comp.notificar(page, "Nota arquivada."
                                       if not nota["arquivada"]
                                       else "Nota desarquivada."))),
                ft.IconButton(
                    ft.Icons.DELETE_OUTLINE, tooltip="Excluir nota",
                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                    on_click=lambda e: comp.confirmar_exclusao(
                        page, f"a nota “{nota['titulo']}”",
                        lambda: (banco.excluir_nota(nota_id),
                                 estado.update(editando_id=None),
                                 redesenhar()))),
            ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row(controls=[campo_titulo]),
            ft.Row(controls=[seletor_materia]),
            ft.Row(controls=[campo_tags]),
            ft.Row(controls=[seletor_modo, status],
                   wrap=True, spacing=12, run_spacing=6,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ]
        if estado["modo"] == "editar":
            controles.append(ft.Row(
                controls=[
                    ft.OutlinedButton(rotulo, icon=icone, height=42,
                                      on_click=inserir(snippet))
                    for rotulo, icone, snippet in _FERRAMENTAS_MD
                ], wrap=True, spacing=8, run_spacing=8))
            controles.append(campo_corpo)
        else:
            corpo = campo_corpo.value or ""
            controles.append(comp.cartao(
                ft.Markdown(
                    corpo if corpo.strip() else
                    "_Nota vazia — volte para Editar e escreva algo._",
                    selectable=True,
                    extension_set=ft.MarkdownExtensionSet.GITHUB_WEB),
                padding=18))
        controles.append(ft.Row(controls=[
            contador,
            ft.Text(f"Criada {util.formatar_quando(nota['criada_em'])}"
                    if nota["criada_em"] else "",
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN))
        return controles

    def _conteudo():
        if estado["editando_id"]:
            nota = banco.obter_nota(estado["editando_id"])
            if nota is not None:
                return _vista_editor(nota)
            estado["editando_id"] = None
        return _vista_lista()

    area.controls = _conteudo()
    return comp.tela([area], spacing=14)
