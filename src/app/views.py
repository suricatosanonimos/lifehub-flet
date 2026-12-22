"""Telas do LifeHub em Flet — tudo em português.

Sistema visual: cartões arredondados com sombra suave, cabeçalho com
ícone em selo colorido, estados vazios com chamada para ação, feedback
(SnackBar) ao salvar/excluir e confirmação antes de excluir.

API do Flet 1.1.4: diálogos e SnackBar abrem com page.show_dialog(...)
e fecham com page.pop_dialog() — page.open/page.close não existem mais.
"""

import calendar
from datetime import date, datetime

import flet as ft

from app import tema as paleta

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
DIAS_SEMANA_LONGO = [
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
]

RAIO = 20


# ------------------------------------------------------------ componentes
def notificar(page, mensagem: str, icone=ft.Icons.CHECK_CIRCLE):
    """Feedback rápido dentro do app (SnackBar flutuante)."""
    if page is None:
        return
    try:
        page.show_dialog(
            ft.SnackBar(
                ft.Row(
                    controls=[
                        ft.Icon(icone, color=ft.Colors.WHITE),
                        ft.Text(mensagem, color=ft.Colors.WHITE, expand=True),
                    ],
                    spacing=10,
                ),
                duration=3500,
                behavior=ft.SnackBarBehavior.FLOATING,
                show_close_icon=True,
                margin=16,
                shape=ft.RoundedRectangleBorder(radius=14),
            )
        )
    except Exception:
        pass


def fechar_dialogo(page):
    try:
        page.pop_dialog()
    except Exception:
        pass


def confirmar_exclusao(page, o_que: str, ao_confirmar):
    """Diálogo de confirmação antes de excluir qualquer coisa."""
    def confirmar(e):
        fechar_dialogo(page)
        ao_confirmar()

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            icon=ft.Icon(ft.Icons.DELETE_OUTLINE, color=paleta.VERMELHO, size=32),
            title=ft.Text("Excluir?"),
            content=ft.Text(
                f"Você vai excluir {o_que}. Essa ação não tem volta."
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: fechar_dialogo(page)),
                ft.FilledButton(
                    "Excluir",
                    icon=ft.Icons.DELETE,
                    bgcolor=paleta.VERMELHO,
                    color=ft.Colors.WHITE,
                    on_click=confirmar,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
    )


def selo(icone, cor=paleta.PRIMARIA, tamanho=46) -> ft.Container:
    """Ícone dentro de um quadrado arredondado colorido."""
    return ft.Container(
        width=tamanho, height=tamanho,
        border_radius=14,
        bgcolor=cor,
        alignment=ft.Alignment.CENTER,
        content=ft.Icon(icone, color=ft.Colors.WHITE, size=tamanho * 0.55),
    )


def cabecalho(icone, titulo_texto: str, subtitulo: str = "",
              cor=paleta.PRIMARIA) -> ft.Row:
    textos = [
        ft.Text(titulo_texto, size=26, weight=ft.FontWeight.BOLD),
    ]
    if subtitulo:
        textos.append(
            ft.Text(subtitulo, size=14, color=ft.Colors.ON_SURFACE_VARIANT)
        )
    return ft.Row(
        controls=[selo(icone, cor), ft.Column(controls=textos, spacing=1,
                                               expand=True)],
        spacing=14,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def cartao(conteudo, col=None, padding=18, on_click=None) -> ft.Card:
    return ft.Card(
        col=col,
        elevation=1,
        shape=ft.RoundedRectangleBorder(radius=RAIO),
        content=ft.Container(
            padding=padding, content=conteudo, on_click=on_click,
            ink=bool(on_click), border_radius=RAIO,
        ),
    )


def estado_vazio(icone, titulo_texto: str, texto: str,
                 rotulo_botao: str = "", ao_clicar=None) -> ft.Container:
    controles = [
        ft.Container(
            width=76, height=76, border_radius=38,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(icone, size=38,
                            color=ft.Colors.ON_SURFACE_VARIANT),
        ),
        ft.Text(titulo_texto, size=18, weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER),
        ft.Text(texto, size=14, color=ft.Colors.ON_SURFACE_VARIANT,
                text_align=ft.TextAlign.CENTER),
    ]
    if rotulo_botao and ao_clicar:
        controles.append(
            ft.FilledButton(rotulo_botao, icon=ft.Icons.ADD,
                            on_click=ao_clicar, height=48)
        )
    return ft.Container(
        padding=ft.Padding.symmetric(vertical=28, horizontal=20),
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            controls=controles, spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def campo_texto(rotulo: str, **kwargs) -> ft.TextField:
    kwargs.setdefault("border_radius", 14)
    kwargs.setdefault("filled", True)
    return ft.TextField(label=rotulo, **kwargs)


def botao_principal(rotulo: str, icone, on_click) -> ft.FilledButton:
    return ft.FilledButton(rotulo, icon=icone, on_click=on_click, height=50)


def tela(controls, spacing=16) -> ft.Column:
    return ft.Column(controls=controls, spacing=spacing,
                     scroll=ft.ScrollMode.AUTO)


def _erro_campo(campo: ft.TextField, mensagem: str):
    campo.error = mensagem
    campo.focus()
    campo.update()


# ---------------------------------------------------------------- Início
def tela_inicio(page, banco, ir_para) -> ft.Column:
    pendentes = banco.tarefas_pendentes()
    proximos = banco.proximos_eventos(3)
    hoje = date.today()
    hora = datetime.now().hour
    saudacao = (
        "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
    )
    data_texto = (
        f"{DIAS_SEMANA_LONGO[hoje.weekday()].capitalize()}, "
        f"{hoje.day} de {MESES[hoje.month - 1]} de {hoje.year}"
    )
    objetivos = banco.listar_objetivos()
    objetivos_abertos = sum(1 for o in objetivos if not o["concluido"])
    cartoes = len(banco.listar_flashcards())

    def resumo(icone, numero, rotulo, detalhe, cor, destino, col):
        return cartao(
            ft.Row(
                controls=[
                    selo(icone, cor),
                    ft.Column(
                        controls=[
                            ft.Text(str(numero), size=28,
                                    weight=ft.FontWeight.BOLD),
                            ft.Text(rotulo, size=14,
                                    weight=ft.FontWeight.W_600),
                            ft.Text(detalhe, size=12,
                                    color=ft.Colors.ON_SURFACE_VARIANT),
                        ],
                        spacing=0, expand=True,
                    ),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            col=col, on_click=lambda e: ir_para(destino),
        )

    controles = [
        ft.Container(
            border_radius=24,
            padding=22,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=[paleta.PRIMARIA, paleta.PRIMARIA_ESCURA],
            ),
            content=ft.Column(
                controls=[
                    ft.Text(f"{saudacao}! 👋", size=30,
                            weight=ft.FontWeight.BOLD,
                            color=ft.Colors.WHITE),
                    ft.Text(data_texto, size=15, color="#CCFBF1"),
                    ft.Container(height=6),
                    ft.Text(
                        "Você tem "
                        + (f"{pendentes} tarefa(s) para hoje."
                           if pendentes else
                           "nenhuma tarefa pendente. Dia livre! 🎉"),
                        size=15, color=ft.Colors.WHITE,
                    ),
                ],
                spacing=4,
            ),
        ),
        ft.Text("Seu dia em resumo", size=19, weight=ft.FontWeight.BOLD),
        ft.ResponsiveRow(
            controls=[
                resumo(ft.Icons.CHECK_CIRCLE, pendentes,
                       "Tarefas pendentes", "Toque para organizar",
                       paleta.PRIMARIA, 1, {"xs": 12, "sm": 6, "lg": 3}),
                resumo(ft.Icons.EVENT, len(proximos),
                       "Compromissos próximos", "Veja o calendário",
                       "#2563EB", 5, {"xs": 12, "sm": 6, "lg": 3}),
                resumo(ft.Icons.SCHOOL, cartoes, "Flashcards",
                       "Revisão de prova", "#7C3AED", 4,
                       {"xs": 12, "sm": 6, "lg": 3}),
                resumo(ft.Icons.FLAG, objetivos_abertos, "Objetivos",
                       "Curto, médio e longo prazo", paleta.ACENTO, 2,
                       {"xs": 12, "sm": 6, "lg": 3}),
            ],
            spacing=12, run_spacing=12,
        ),
        ft.Text("Próximos compromissos", size=19, weight=ft.FontWeight.BOLD),
    ]
    if proximos:
        itens = []
        for evento in proximos:
            dia = date.fromisoformat(evento["dia"])
            quando = f"{dia.day:02d}/{dia.month:02d}"
            if dia == hoje:
                quando = "Hoje"
            if evento["hora"]:
                quando += f" às {evento['hora']}"
            itens.append(
                ft.ListTile(
                    leading=selo(ft.Icons.EVENT, "#2563EB", 42),
                    title=ft.Text(evento["titulo"], weight=ft.FontWeight.W_600),
                    subtitle=ft.Text(quando),
                    on_click=lambda e: ir_para(5),
                )
            )
        controles.append(cartao(ft.Column(controls=itens, spacing=2),
                                padding=8))
    else:
        controles.append(
            estado_vazio(
                ft.Icons.EVENT_AVAILABLE, "Agenda livre",
                "Nenhum compromisso próximo. Que tal marcar algo no calendário?",
                "Abrir calendário", lambda e: ir_para(5),
            )
        )
    controles += [
        ft.Text("Atalhos rápidos", size=19, weight=ft.FontWeight.BOLD),
        ft.Row(
            controls=[
                botao_principal("Nova tarefa", ft.Icons.ADD_TASK,
                                lambda e: ir_para(1)),
                ft.OutlinedButton("Focar 25 min", icon=ft.Icons.TIMER,
                                  height=50, on_click=lambda e: ir_para(6)),
                ft.OutlinedButton("Revisar flashcards", icon=ft.Icons.SCHOOL,
                                  height=50, on_click=lambda e: ir_para(4)),
                ft.OutlinedButton("Perguntar à IA", icon=ft.Icons.SMART_TOY,
                                  height=50, on_click=lambda e: ir_para(7)),
            ],
            wrap=True, spacing=10, run_spacing=10,
        ),
    ]
    return tela(controles)


# ---------------------------------------------------------------- Tarefas
def tela_tarefas(page, banco, atualizar) -> ft.Column:
    from app.notificacoes import formatar_quando, parse_lembrete

    campo = campo_texto("O que você precisa fazer?", expand=True,
                        autofocus=True)
    campo_lembrete = campo_texto(
        "Lembrete (opcional)", hint_text="ex.: 22/12 14:30", width=220)
    campo.prefix_icon = ft.Icons.ADD_TASK
    campo_lembrete.prefix_icon = ft.Icons.NOTIFICATIONS_OUTLINED

    def adicionar(e):
        if not (campo.value and campo.value.strip()):
            _erro_campo(campo, "Escreva a tarefa antes de adicionar.")
            return
        try:
            lembrete = parse_lembrete(campo_lembrete.value or "")
        except ValueError as exc:
            _erro_campo(campo_lembrete, str(exc))
            return
        banco.criar_tarefa(campo.value, lembrete)
        atualizar()
        notificar(page, "Tarefa adicionada. ✅")

    campo.on_submit = adicionar
    tarefas = banco.listar_tarefas()
    pendentes = [t for t in tarefas if not t["feita"]]
    feitas = [t for t in tarefas if t["feita"]]

    def linha(tarefa):
        feita = bool(tarefa["feita"])
        detalhes = []
        if tarefa["lembrete"]:
            detalhes.append(f"🔔 {formatar_quando(tarefa['lembrete'])}")
        if tarefa["tempo_focado_segundos"]:
            detalhes.append(
                f"🍅 {tarefa['tempo_focado_segundos'] // 60} min de foco")

        def alternar(e, tid=tarefa["id"], titulo=tarefa["titulo"]):
            banco.alternar_tarefa(tid, e.control.value)
            atualizar()
            if e.control.value:
                notificar(page, f"“{titulo}” concluída. Parabéns! 🎉")

        def pedir_excluir(e, tid=tarefa["id"], titulo=tarefa["titulo"]):
            def excluir():
                banco.excluir_tarefa(tid)
                atualizar()
                notificar(page, "Tarefa excluída.", ft.Icons.DELETE_OUTLINE)
            confirmar_exclusao(page, f"a tarefa “{titulo}”", excluir)

        return cartao(
            ft.Row(
                controls=[
                    ft.Checkbox(value=feita, on_change=alternar, scale=1.25),
                    ft.Column(
                        controls=[
                            ft.Text(
                                tarefa["titulo"], size=16,
                                weight=ft.FontWeight.W_500,
                                style=ft.TextStyle(
                                    decoration=(
                                        ft.TextDecoration.LINE_THROUGH
                                        if feita else None),
                                    color=(ft.Colors.ON_SURFACE_VARIANT
                                           if feita else None),
                                ),
                            ),
                            *([ft.Text("  •  ".join(detalhes), size=12,
                                       color=ft.Colors.ON_SURFACE_VARIANT)]
                              if detalhes else []),
                        ],
                        spacing=2, expand=True,
                    ),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                  tooltip="Excluir tarefa",
                                  icon_color=ft.Colors.ON_SURFACE_VARIANT,
                                  on_click=pedir_excluir),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=10,
        )

    controles = [
        cabecalho(ft.Icons.CHECK_CIRCLE, "Tarefas",
                  f"{len(pendentes)} pendente(s) • {len(feitas)} concluída(s)"),
        cartao(
            ft.Column(
                controls=[
                    ft.Row(controls=[campo]),
                    ft.Row(
                        controls=[
                            campo_lembrete,
                            botao_principal("Adicionar", ft.Icons.ADD,
                                            adicionar),
                        ],
                        wrap=True, spacing=10, run_spacing=10,
                    ),
                ],
                spacing=12,
            )
        ),
    ]
    if pendentes:
        controles.append(ft.Text("Para fazer", size=17,
                                 weight=ft.FontWeight.BOLD))
        controles += [linha(t) for t in pendentes]
    if feitas:
        controles.append(ft.Text("Concluídas", size=17,
                                 weight=ft.FontWeight.BOLD))
        controles += [linha(t) for t in feitas]
    if not tarefas:
        controles.append(
            estado_vazio(
                ft.Icons.TASK_ALT, "Nenhuma tarefa ainda",
                "Escreva sua primeira tarefa no campo acima e toque em "
                "Adicionar. Você pode pôr um lembrete com data e hora.",
            )
        )
    return tela(controles, spacing=12)


# ---------------------------------------------------------------- Objetivos
def tela_objetivos(page, banco, atualizar) -> ft.Column:
    campo = campo_texto("Novo objetivo", expand=True)
    campo.prefix_icon = ft.Icons.FLAG_OUTLINED
    prazo = ft.Dropdown(
        label="Prazo", value="curto", width=210, border_radius=14,
        filled=True,
        options=[
            ft.DropdownOption(key="curto", text="Curto prazo"),
            ft.DropdownOption(key="medio", text="Médio prazo"),
            ft.DropdownOption(key="longo", text="Longo prazo"),
        ],
    )

    def adicionar(e):
        if not (campo.value and campo.value.strip()):
            _erro_campo(campo, "Escreva o objetivo antes de adicionar.")
            return
        banco.criar_objetivo(campo.value, prazo.value)
        atualizar()
        notificar(page, "Objetivo adicionado. 🎯")

    campo.on_submit = adicionar
    rotulos = {
        "curto": ("Curto prazo", "dias e semanas", ft.Icons.BOLT,
                  paleta.PRIMARIA),
        "medio": ("Médio prazo", "meses", ft.Icons.TRENDING_UP, "#2563EB"),
        "longo": ("Longo prazo", "anos", ft.Icons.ROCKET_LAUNCH,
                  paleta.ACENTO),
    }
    secoes = []
    for chave, (rotulo, detalhe, icone, cor) in rotulos.items():
        objetivos = banco.listar_objetivos(chave)
        itens = [
            ft.Row(
                controls=[
                    selo(icone, cor, 42),
                    ft.Column(
                        controls=[
                            ft.Text(rotulo, size=17,
                                    weight=ft.FontWeight.BOLD),
                            ft.Text(detalhe, size=12,
                                    color=ft.Colors.ON_SURFACE_VARIANT),
                        ],
                        spacing=0,
                    ),
                ],
                spacing=12,
            )
        ]
        if not objetivos:
            itens.append(
                ft.Text("Nenhum objetivo aqui ainda.", size=13,
                        italic=True, color=ft.Colors.ON_SURFACE_VARIANT)
            )
        for objetivo in objetivos:
            concluido = bool(objetivo["concluido"])

            def alternar(e, oid=objetivo["id"]):
                banco.alternar_objetivo(oid, e.control.value)
                atualizar()
                if e.control.value:
                    notificar(page, "Objetivo concluído. 🏆")

            def pedir_excluir(e, oid=objetivo["id"],
                              titulo=objetivo["titulo"]):
                def excluir():
                    banco.excluir_objetivo(oid)
                    atualizar()
                    notificar(page, "Objetivo excluído.",
                              ft.Icons.DELETE_OUTLINE)
                confirmar_exclusao(page, f"o objetivo “{titulo}”", excluir)

            itens.append(
                ft.Row(
                    controls=[
                        ft.Checkbox(value=concluido, on_change=alternar,
                                    scale=1.2),
                        ft.Text(
                            objetivo["titulo"], size=15, expand=True,
                            style=ft.TextStyle(
                                decoration=(
                                    ft.TextDecoration.LINE_THROUGH
                                    if concluido else None),
                                color=(ft.Colors.ON_SURFACE_VARIANT
                                       if concluido else None),
                            ),
                        ),
                        ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                      tooltip="Excluir objetivo",
                                      icon_color=ft.Colors.ON_SURFACE_VARIANT,
                                      on_click=pedir_excluir),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
        secoes.append(cartao(ft.Column(controls=itens, spacing=10),
                             col={"xs": 12, "md": 6, "lg": 4}))

    return tela([
        cabecalho(ft.Icons.FLAG, "Objetivos",
                  "Sua rotina e seus planos: curto, médio e longo prazo.",
                  cor=paleta.ACENTO),
        cartao(
            ft.Row(
                controls=[
                    campo, prazo,
                    botao_principal("Adicionar", ft.Icons.ADD, adicionar),
                ],
                wrap=True, spacing=10, run_spacing=10,
            )
        ),
        ft.ResponsiveRow(controls=secoes, spacing=12, run_spacing=12,
                         vertical_alignment=ft.CrossAxisAlignment.START),
    ], spacing=14)


# ---------------------------------------------------------------- Notas
def tela_notas(page, banco, atualizar) -> ft.Column:
    def abrir_editor(nota=None):
        campo_titulo = campo_texto(
            "Título", value=nota["titulo"] if nota else "", autofocus=True)
        campo_conteudo = campo_texto(
            "Conteúdo", value=nota["conteudo"] if nota else "",
            multiline=True, min_lines=6, max_lines=12)

        def salvar(e):
            if not (campo_titulo.value and campo_titulo.value.strip()):
                _erro_campo(campo_titulo, "Dê um título para a nota.")
                return
            if nota:
                banco.atualizar_nota(nota["id"], campo_titulo.value,
                                     campo_conteudo.value)
                mensagem = "Nota atualizada. ✅"
            else:
                banco.criar_nota(campo_titulo.value, campo_conteudo.value)
                mensagem = "Nota criada. 📝"
            fechar_dialogo(page)
            atualizar()
            notificar(page, mensagem)

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Row(
                    controls=[
                        selo(ft.Icons.EDIT_NOTE, "#7C3AED", 40),
                        ft.Text("Editar nota" if nota else "Nova nota",
                                size=20, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=12,
                ),
                content=ft.Container(
                    width=520,
                    content=ft.Column(
                        controls=[campo_titulo, campo_conteudo],
                        tight=True, spacing=14),
                ),
                actions=[
                    ft.TextButton("Cancelar",
                                  on_click=lambda e: fechar_dialogo(page)),
                    botao_principal("Salvar nota", ft.Icons.SAVE, salvar),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    notas = banco.listar_notas()
    controles = [
        cabecalho(ft.Icons.NOTE, "Notas",
                  f"{len(notas)} nota(s) salva(s) neste aparelho.",
                  cor="#7C3AED"),
        ft.Row(controls=[
            botao_principal("Nova nota", ft.Icons.ADD,
                            lambda e: abrir_editor())
        ]),
    ]
    if not notas:
        controles.append(
            estado_vazio(
                ft.Icons.NOTE_ADD, "Nenhuma nota ainda",
                "Guarde ideias, resumos e lembretes importantes. "
                "Toque em Nova nota para começar.",
                "Criar primeira nota", lambda e: abrir_editor(),
            )
        )
        return tela(controles, spacing=14)

    cartoes = []
    for nota in notas:
        def pedir_excluir(e, nid=nota["id"], titulo=nota["titulo"]):
            def excluir():
                banco.excluir_nota(nid)
                atualizar()
                notificar(page, "Nota excluída.", ft.Icons.DELETE_OUTLINE)
            confirmar_exclusao(page, f"a nota “{titulo}”", excluir)

        previa = (nota["conteudo"] or "").strip().replace("\n", " ")
        cartoes.append(
            cartao(
                ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                selo(ft.Icons.STICKY_NOTE_2, "#7C3AED", 40),
                                ft.Text(nota["titulo"], size=16,
                                        weight=ft.FontWeight.BOLD,
                                        expand=True, max_lines=2),
                                ft.IconButton(
                                    ft.Icons.DELETE_OUTLINE,
                                    tooltip="Excluir nota",
                                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                                    on_click=pedir_excluir,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Text(previa[:140] or "Sem conteúdo.",
                                size=13, max_lines=3,
                                color=ft.Colors.ON_SURFACE_VARIANT),
                        ft.Row(
                            controls=[
                                ft.TextButton(
                                    "Abrir / editar", icon=ft.Icons.EDIT,
                                    on_click=lambda e, n=nota: abrir_editor(n),
                                )
                            ],
                            alignment=ft.MainAxisAlignment.END,
                        ),
                    ],
                    spacing=10,
                ),
                col={"xs": 12, "md": 6, "lg": 4},
                on_click=lambda e, n=nota: abrir_editor(n),
            )
        )
    controles.append(
        ft.ResponsiveRow(controls=cartoes, spacing=12, run_spacing=12,
                         vertical_alignment=ft.CrossAxisAlignment.START)
    )
    return tela(controles, spacing=14)


# ---------------------------------------------------------------- Flashcards
def tela_flashcards(page, banco, atualizar) -> ft.Column:
    cartoes = banco.listar_flashcards()
    estado = {"indice": 0, "virado": False}

    def abrir_novo(e=None):
        campo_pergunta = campo_texto(
            "Pergunta", multiline=True, min_lines=2, max_lines=4,
            autofocus=True)
        campo_resposta = campo_texto(
            "Resposta", multiline=True, min_lines=2, max_lines=4)

        def salvar(ev):
            if not (campo_pergunta.value and campo_pergunta.value.strip()):
                _erro_campo(campo_pergunta, "Escreva a pergunta do cartão.")
                return
            if not (campo_resposta.value and campo_resposta.value.strip()):
                _erro_campo(campo_resposta, "Escreva a resposta do cartão.")
                return
            banco.criar_flashcard(campo_pergunta.value, campo_resposta.value)
            fechar_dialogo(page)
            atualizar()
            notificar(page, "Cartão criado. Bons estudos! 🎓")

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Row(
                    controls=[
                        selo(ft.Icons.SCHOOL, "#7C3AED", 40),
                        ft.Text("Novo cartão", size=20,
                                weight=ft.FontWeight.BOLD),
                    ],
                    spacing=12,
                ),
                content=ft.Container(
                    width=520,
                    content=ft.Column(
                        controls=[campo_pergunta, campo_resposta],
                        tight=True, spacing=14),
                ),
                actions=[
                    ft.TextButton("Cancelar",
                                  on_click=lambda ev: fechar_dialogo(page)),
                    botao_principal("Salvar cartão", ft.Icons.SAVE, salvar),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    controles = [
        cabecalho(ft.Icons.SCHOOL, "Flashcards",
                  "Revisão de prova: vire o cartão e diga se acertou.",
                  cor="#7C3AED"),
        ft.Row(controls=[
            botao_principal("Novo cartão", ft.Icons.ADD, abrir_novo)
        ]),
    ]
    if not cartoes:
        controles.append(
            estado_vazio(
                ft.Icons.SCHOOL, "Nenhum cartão ainda",
                "Crie cartões de pergunta e resposta para revisar antes "
                "da prova — ou peça para a IA gerar a partir de um texto.",
                "Criar primeiro cartão", abrir_novo,
            )
        )
        return tela(controles, spacing=14)

    area = ft.Column(spacing=14)

    def desenhar():
        area.controls.clear()
        total = len(cartoes)
        indice = estado["indice"] % total
        cartao_atual = cartoes[indice]
        virado = estado["virado"]
        texto = cartao_atual["resposta"] if virado else cartao_atual["pergunta"]
        rotulo = "RESPOSTA" if virado else "PERGUNTA"
        cor = paleta.VERDE_OK if virado else "#7C3AED"

        def responder(acertou):
            banco.registrar_resposta(cartao_atual["id"], acertou)
            estado["indice"] += 1
            estado["virado"] = False
            atualizar()
            notificar(
                page,
                "Acertou! 🎉" if acertou else "Sem problema, revise de novo. 💪",
                ft.Icons.CHECK_CIRCLE if acertou else ft.Icons.REFRESH,
            )

        def pedir_excluir(e):
            def excluir():
                banco.excluir_flashcard(cartao_atual["id"])
                atualizar()
                notificar(page, "Cartão excluído.", ft.Icons.DELETE_OUTLINE)
            confirmar_exclusao(page, "este cartão", excluir)

        area.controls += [
            ft.Row(
                controls=[
                    ft.Text(f"Cartão {indice + 1} de {total}", size=14,
                            weight=ft.FontWeight.W_600),
                    ft.Container(expand=True),
                    ft.Chip(
                        label=ft.Text(f"✓ {cartao_atual['acertos']} acertos"),
                        bgcolor=ft.Colors.GREEN_50),
                    ft.Chip(
                        label=ft.Text(f"✗ {cartao_atual['erros']} erros"),
                        bgcolor=ft.Colors.RED_50),
                ],
                wrap=True, spacing=8, run_spacing=8,
            ),
            ft.ProgressBar(value=(indice + 1) / total, bar_height=8,
                           border_radius=8, color=cor),
            ft.Container(
                border_radius=24,
                padding=ft.Padding.symmetric(vertical=36, horizontal=24),
                gradient=ft.LinearGradient(
                    begin=ft.Alignment.TOP_LEFT,
                    end=ft.Alignment.BOTTOM_RIGHT,
                    colors=[cor, paleta.PRIMARIA_ESCURA if virado else "#5B21B6"],
                ),
                content=ft.Column(
                    controls=[
                        ft.Text(rotulo, size=13, weight=ft.FontWeight.BOLD,
                                color="#EDE9FE"),
                        ft.Text(texto, size=24, weight=ft.FontWeight.W_600,
                                color=ft.Colors.WHITE,
                                text_align=ft.TextAlign.CENTER),
                        ft.Text(
                            "Toque em Virar cartão para ver a resposta"
                            if not virado else "Você acertou?",
                            size=13, color="#EDE9FE",
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    spacing=12,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                on_click=(None if virado else
                          lambda e: (estado.update(virado=True),
                                     desenhar(), page.update())),
                ink=not virado,
            ),
        ]
        if not virado:
            area.controls.append(
                ft.Row(
                    controls=[
                        botao_principal(
                            "Virar cartão", ft.Icons.FLIP,
                            lambda e: (estado.update(virado=True),
                                       desenhar(), page.update())),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                )
            )
        else:
            area.controls.append(
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Errei", icon=ft.Icons.CLOSE, height=54,
                            bgcolor=paleta.VERMELHO, color=ft.Colors.WHITE,
                            on_click=lambda e: responder(False)),
                        ft.FilledButton(
                            "Acertei", icon=ft.Icons.CHECK, height=54,
                            bgcolor=paleta.VERDE_OK, color=ft.Colors.WHITE,
                            on_click=lambda e: responder(True)),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER, spacing=14,
                )
            )
        area.controls.append(
            ft.Row(
                controls=[
                    ft.TextButton("Excluir este cartão",
                                  icon=ft.Icons.DELETE_OUTLINE,
                                  on_click=pedir_excluir)
                ],
                alignment=ft.MainAxisAlignment.CENTER,
            )
        )

    desenhar()
    controles.append(area)
    return tela(controles, spacing=14)


# ---------------------------------------------------------------- Calendário
def tela_calendario(page, banco, atualizar) -> ft.Column:
    hoje = date.today()
    estado = {"ano": hoje.year, "mes": hoje.month, "dia": hoje}
    area = ft.Column(spacing=12)

    def desenhar():
        area.controls.clear()
        ano, mes, selecionado = estado["ano"], estado["mes"], estado["dia"]
        marcados = banco.dias_com_evento(ano, mes)

        def mudar_mes(delta):
            m, a = mes + delta, ano
            if m < 1:
                m, a = 12, a - 1
            elif m > 12:
                m, a = 1, a + 1
            estado.update(ano=a, mes=m)
            desenhar()
            page.update()

        grade = [
            ft.Row(
                controls=[
                    ft.IconButton(ft.Icons.CHEVRON_LEFT,
                                  tooltip="Mês anterior",
                                  on_click=lambda e: mudar_mes(-1)),
                    ft.Text(
                        f"{MESES[mes - 1].capitalize()} de {ano}",
                        size=20, weight=ft.FontWeight.BOLD, expand=True,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.IconButton(ft.Icons.CHEVRON_RIGHT,
                                  tooltip="Próximo mês",
                                  on_click=lambda e: mudar_mes(1)),
                ]
            ),
            ft.Row(
                controls=[
                    ft.Text(d.upper(), expand=True,
                            text_align=ft.TextAlign.CENTER, size=12,
                            weight=ft.FontWeight.BOLD,
                            color=ft.Colors.ON_SURFACE_VARIANT)
                    for d in DIAS_SEMANA
                ]
            ),
        ]
        for semana in calendar.monthcalendar(ano, mes):
            celulas = []
            for dia_num in semana:
                if dia_num == 0:
                    celulas.append(ft.Container(expand=True, height=52))
                    continue
                data_celula = date(ano, mes, dia_num)
                eh_selecionado = data_celula == selecionado
                eh_hoje = data_celula == hoje
                celulas.append(
                    ft.Container(
                        expand=True, height=52, border_radius=14,
                        bgcolor=(paleta.PRIMARIA if eh_selecionado
                                 else ft.Colors.SURFACE_CONTAINER_HIGH
                                 if eh_hoje else None),
                        border=(ft.Border.all(2, paleta.ACENTO)
                                if eh_hoje and not eh_selecionado else None),
                        alignment=ft.Alignment.CENTER,
                        ink=True,
                        on_click=lambda e, d=data_celula: (
                            estado.update(dia=d), desenhar(), page.update()),
                        content=ft.Column(
                            controls=[
                                ft.Text(
                                    str(dia_num), size=16,
                                    weight=(ft.FontWeight.BOLD
                                            if eh_selecionado or eh_hoje
                                            else ft.FontWeight.W_500),
                                    color=(ft.Colors.WHITE
                                           if eh_selecionado else None),
                                ),
                                ft.Container(
                                    width=7, height=7, border_radius=4,
                                    bgcolor=(
                                        ft.Colors.WHITE if eh_selecionado
                                        else paleta.ACENTO
                                        if dia_num in marcados
                                        else ft.Colors.TRANSPARENT),
                                ),
                            ],
                            spacing=1,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ),
                    )
                )
            grade.append(ft.Row(controls=celulas, spacing=6))

        campo_titulo = campo_texto("Novo compromisso", expand=True)
        campo_titulo.prefix_icon = ft.Icons.EVENT_OUTLINED
        campo_hora = campo_texto("Hora", hint_text="14:30", width=120)
        campo_hora.prefix_icon = ft.Icons.SCHEDULE

        def adicionar(e):
            if not (campo_titulo.value and campo_titulo.value.strip()):
                _erro_campo(campo_titulo,
                            "Escreva o compromisso antes de adicionar.")
                return
            banco.criar_evento(campo_titulo.value, selecionado,
                               campo_hora.value or "")
            desenhar()
            page.update()
            notificar(page, "Compromisso marcado. 📅")

        campo_titulo.on_submit = adicionar
        titulo_dia = (
            "Hoje" if selecionado == hoje else
            f"{DIAS_SEMANA_LONGO[selecionado.weekday()].capitalize()}, "
            f"{selecionado.day} de {MESES[selecionado.month - 1]}"
        )
        compromissos = [
            ft.Text(titulo_dia, size=18, weight=ft.FontWeight.BOLD),
        ]
        eventos = banco.listar_eventos_do_dia(selecionado)
        if not eventos:
            compromissos.append(
                estado_vazio(
                    ft.Icons.EVENT_AVAILABLE, "Nada marcado",
                    "Este dia está livre. Adicione um compromisso abaixo.",
                )
            )
        for evento in eventos:
            def pedir_excluir(e, eid=evento["id"], titulo=evento["titulo"]):
                def excluir():
                    banco.excluir_evento(eid)
                    desenhar()
                    page.update()
                    notificar(page, "Compromisso excluído.",
                              ft.Icons.DELETE_OUTLINE)
                confirmar_exclusao(page, f"o compromisso “{titulo}”", excluir)

            compromissos.append(
                cartao(
                    ft.Row(
                        controls=[
                            selo(ft.Icons.EVENT, "#2563EB", 42),
                            ft.Column(
                                controls=[
                                    ft.Text(evento["titulo"], size=15,
                                            weight=ft.FontWeight.W_600),
                                    ft.Text(
                                        f"🕐 {evento['hora']}"
                                        if evento["hora"] else "Dia todo",
                                        size=12,
                                        color=ft.Colors.ON_SURFACE_VARIANT),
                                ],
                                spacing=1, expand=True,
                            ),
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                tooltip="Excluir compromisso",
                                icon_color=ft.Colors.ON_SURFACE_VARIANT,
                                on_click=pedir_excluir),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=12,
                )
            )
        compromissos.append(
            cartao(
                ft.Column(
                    controls=[
                        ft.Row(controls=[campo_titulo]),
                        ft.Row(
                            controls=[
                                campo_hora,
                                botao_principal("Adicionar", ft.Icons.ADD,
                                                adicionar),
                            ],
                            wrap=True, spacing=10, run_spacing=10,
                        ),
                    ],
                    spacing=12,
                )
            )
        )

        area.controls.append(
            ft.ResponsiveRow(
                controls=[
                    cartao(ft.Column(controls=grade, spacing=8),
                           col={"xs": 12, "lg": 7}),
                    ft.Column(col={"xs": 12, "lg": 5},
                              controls=compromissos, spacing=12),
                ],
                spacing=16, run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        )

    desenhar()
    return tela([
        cabecalho(ft.Icons.CALENDAR_MONTH, "Calendário",
                  "Toque em um dia para ver e marcar compromissos.",
                  cor="#2563EB"),
        area,
    ], spacing=14)


# ---------------------------------------------------------------- Pomodoro
def tela_pomodoro(page, banco, atualizar) -> ft.Column:
    import threading
    import time

    tarefas = [t for t in banco.listar_tarefas() if not t["feita"]]
    DURACAO = {"foco": 25 * 60, "pausa": 5 * 60}
    estado = {
        "fase": "foco", "restante": DURACAO["foco"], "rodando": False,
        "tarefa_id": tarefas[0]["id"] if tarefas else None,
        "foco_na_sessao": 0,
    }

    anel = ft.ProgressRing(
        value=1, width=230, height=230, stroke_width=14,
        color=paleta.PRIMARIA, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH)
    relogio = ft.Text("25:00", size=58, weight=ft.FontWeight.BOLD,
                      text_align=ft.TextAlign.CENTER)
    rotulo_fase = ft.Text("Hora de focar 🎯", size=19,
                          weight=ft.FontWeight.W_600,
                          text_align=ft.TextAlign.CENTER)
    info = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT,
                   text_align=ft.TextAlign.CENTER)

    def salvar_foco():
        if estado["tarefa_id"] and estado["foco_na_sessao"] > 0:
            banco.registrar_foco(estado["tarefa_id"],
                                 estado["foco_na_sessao"])
            estado["foco_na_sessao"] = 0

    def desenhar():
        restante = estado["restante"]
        relogio.value = f"{restante // 60:02d}:{restante % 60:02d}"
        anel.value = restante / DURACAO[estado["fase"]]
        anel.color = (paleta.PRIMARIA if estado["fase"] == "foco"
                      else paleta.ACENTO)
        rotulo_fase.value = ("Hora de focar 🎯" if estado["fase"] == "foco"
                             else "Pausa ☕ respire um pouco")
        if estado["tarefa_id"]:
            tarefa = next(
                (t for t in banco.listar_tarefas()
                 if t["id"] == estado["tarefa_id"]), None)
            if tarefa:
                total = tarefa["tempo_focado_segundos"] + estado["foco_na_sessao"]
                info.value = (f"🍅 {tarefa['titulo']} • "
                              f"{total // 60} min de foco nela")
                return
        info.value = "Escolha uma tarefa para associar o foco."

    def ciclo():
        while estado["rodando"] and estado["restante"] > 0:
            time.sleep(1)
            if not estado["rodando"]:
                break
            estado["restante"] -= 1
            if estado["fase"] == "foco":
                estado["foco_na_sessao"] += 1
                if estado["foco_na_sessao"] >= 30:
                    salvar_foco()
            desenhar()
            try:
                page.update()
            except Exception:
                estado["rodando"] = False
                break
        if estado["rodando"] and estado["restante"] == 0:
            salvar_foco()
            if banco.notificacoes_ativas():
                notificar(
                    page,
                    "⏰ Foco concluído! Hora da pausa ☕"
                    if estado["fase"] == "foco"
                    else "⏰ Pausa concluída! De volta ao foco 🎯",
                    ft.Icons.TIMER,
                )
            estado["fase"] = "pausa" if estado["fase"] == "foco" else "foco"
            estado["restante"] = DURACAO[estado["fase"]]
            estado["rodando"] = False
            botao.content = ft.Text("Iniciar pausa"
                                    if estado["fase"] == "pausa"
                                    else "Iniciar foco")
            desenhar()
            try:
                page.update()
            except Exception:
                pass

    botao = ft.FilledButton(
        "Iniciar foco", icon=ft.Icons.PLAY_ARROW, height=56)

    def iniciar_pausar(e):
        if estado["rodando"]:
            estado["rodando"] = False
            salvar_foco()
            botao.content = ft.Text("Continuar")
            botao.icon = ft.Icons.PLAY_ARROW
        else:
            estado["rodando"] = True
            botao.content = ft.Text("Pausar")
            botao.icon = ft.Icons.PAUSE
            threading.Thread(target=ciclo, daemon=True).start()
        desenhar()
        page.update()

    def zerar(e):
        estado["rodando"] = False
        salvar_foco()
        estado["fase"] = "foco"
        estado["restante"] = DURACAO["foco"]
        botao.content = ft.Text("Iniciar foco")
        botao.icon = ft.Icons.PLAY_ARROW
        desenhar()
        page.update()

    botao.on_click = iniciar_pausar
    controles = [
        cabecalho(ft.Icons.TIMER, "Pomodoro",
                  "25 min de foco + 5 min de pausa, ligado a uma tarefa.",
                  cor=paleta.VERMELHO),
    ]
    if tarefas:
        seletor = ft.Dropdown(
            label="Tarefa associada", value=str(estado["tarefa_id"]),
            border_radius=14, filled=True, expand=True,
            options=[ft.DropdownOption(key=str(t["id"]), text=t["titulo"])
                     for t in tarefas],
        )

        def trocar(e):
            salvar_foco()
            estado["tarefa_id"] = int(seletor.value)
            desenhar()
            page.update()

        seletor.on_select = trocar
        controles.append(cartao(ft.Row(controls=[seletor])))
    else:
        controles.append(
            estado_vazio(
                ft.Icons.ADD_TASK, "Nenhuma tarefa pendente",
                "Crie uma tarefa na aba Tarefas para associar o foco "
                "do Pomodoro a ela.",
            )
        )
    controles.append(
        cartao(
            ft.Column(
                controls=[
                    rotulo_fase,
                    ft.Stack(
                        controls=[
                            anel,
                            ft.Container(
                                width=230, height=230,
                                alignment=ft.Alignment.CENTER,
                                content=relogio,
                            ),
                        ],
                        alignment=ft.Alignment.CENTER,
                    ),
                    info,
                    ft.Row(
                        controls=[
                            botao,
                            ft.OutlinedButton("Zerar",
                                              icon=ft.Icons.RESTART_ALT,
                                              height=56, on_click=zerar),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER, spacing=12,
                    ),
                ],
                spacing=16,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=24,
        )
    )
    desenhar()
    return tela(controles, spacing=14)


# ---------------------------------------------------------------- IA
def tela_ia(page, banco, atualizar) -> ft.Column:
    from app import ia
    from app.tema import OPCOES as OPCOES_TEMA

    status = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)

    # ---- configurações
    seletor_tema = ft.Dropdown(
        label="Tema do aplicativo", value=banco.obter_tema(),
        border_radius=14, filled=True, expand=True,
        options=[ft.DropdownOption(key=chave, text=rotulo)
                 for chave, rotulo in OPCOES_TEMA],
    )

    def trocar_tema(e):
        tema = banco.salvar_tema(e.control.value)
        page.theme_mode = {
            "sistema": ft.ThemeMode.SYSTEM,
            "claro": ft.ThemeMode.LIGHT,
            "escuro": ft.ThemeMode.DARK,
        }[tema]
        page.update()
        notificar(page, "Tema aplicado e salvo. 🎨", ft.Icons.PALETTE)

    seletor_tema.on_select = trocar_tema

    def trocar_notificacoes(e):
        banco.salvar_notificacoes_ativas(bool(e.control.value))
        notificar(
            page,
            "Notificações ligadas. 🔔" if e.control.value
            else "Notificações desligadas.",
            ft.Icons.NOTIFICATIONS,
        )

    interruptor = ft.Switch(
        label="Notificações (tarefas, compromissos e Pomodoro)",
        value=banco.notificacoes_ativas(),
        on_change=trocar_notificacoes,
    )

    provedor = ft.Dropdown(
        label="Provedor de IA",
        value=banco.obter_config("ia_provedor", "gemini"),
        border_radius=14, filled=True, expand=True,
        options=[
            ft.DropdownOption(key="gemini", text="Gemini (Google)"),
            ft.DropdownOption(key="gpt", text="GPT (OpenAI)"),
        ],
    )
    chave = campo_texto(
        "API key (fica só neste aparelho)",
        value=banco.obter_config("ia_chave", ""),
        password=True, can_reveal_password=True, expand=True)
    chave.prefix_icon = ft.Icons.KEY

    def salvar_config(e):
        banco.salvar_config("ia_provedor", provedor.value)
        banco.salvar_config("ia_chave", chave.value.strip())
        notificar(page, "Configuração salva neste aparelho. ✅")

    def secao(icone, titulo_texto, cor, conteudo):
        return cartao(
            ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            selo(icone, cor, 42),
                            ft.Text(titulo_texto, size=17,
                                    weight=ft.FontWeight.BOLD),
                        ],
                        spacing=12,
                    ),
                    *conteudo,
                ],
                spacing=14,
            )
        )

    configuracoes = ft.Column(
        col={"xs": 12, "lg": 5}, spacing=14,
        controls=[
            secao(ft.Icons.SETTINGS, "Configurações", paleta.PRIMARIA, [
                ft.Row(controls=[seletor_tema]),
                interruptor,
            ]),
            secao(ft.Icons.SMART_TOY, "Inteligência artificial", "#7C3AED", [
                ft.Row(controls=[provedor]),
                ft.Row(controls=[chave]),
                botao_principal("Salvar configuração", ft.Icons.SAVE,
                                salvar_config),
                ft.Text(
                    "🔒 A chave fica guardada só no banco local deste "
                    "aparelho — nunca vai para o código nem para o "
                    "repositório.",
                    size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ]),
            secao(ft.Icons.INFO, "Sobre", paleta.ACENTO, [
                ft.Text("LifeHub — feito por Suricatos Anônimos.",
                        size=14, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "GitHub", icon=ft.Icons.CODE, height=48,
                            url="https://github.com/suricatosanonimos"),
                        ft.OutlinedButton(
                            "Instagram", icon=ft.Icons.CAMERA_ALT, height=48,
                            url="https://www.instagram.com/suricatos_anonimos/"),
                    ],
                    wrap=True, spacing=10, run_spacing=10,
                ),
            ]),
        ],
    )

    # ---- gerar flashcards + chat
    texto_base = campo_texto(
        "Texto para virar flashcards",
        hint_text="Cole aqui o conteúdo da prova…",
        multiline=True, min_lines=4, max_lines=8)
    pergunta_chat = campo_texto("Pergunte algo para a IA", expand=True)
    pergunta_chat.prefix_icon = ft.Icons.CHAT_BUBBLE_OUTLINE
    resposta = ft.Text("", size=15, selectable=True)
    balao_resposta = ft.Container(
        visible=False, border_radius=16, padding=16,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
        content=ft.Row(
            controls=[
                selo(ft.Icons.SMART_TOY, "#7C3AED", 38),
                ft.Column(controls=[resposta], expand=True),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
    )
    carregando = ft.ProgressBar(visible=False, bar_height=6,
                                border_radius=6)

    def _ocupado(valor: bool, mensagem: str = ""):
        carregando.visible = valor
        status.value = mensagem
        page.update()

    def gerar(e):
        if not (texto_base.value and texto_base.value.strip()):
            _erro_campo(texto_base, "Cole o texto antes de gerar.")
            return
        _ocupado(True, "Gerando flashcards…")
        try:
            cartoes = ia.gerar_flashcards(
                provedor.value, chave.value.strip(), texto_base.value)
            for pergunta, resp in cartoes:
                banco.criar_flashcard(pergunta, resp)
            _ocupado(False)
            notificar(page, f"{len(cartoes)} cartão(ões) criado(s)! "
                            "Veja na aba Flashcards. 🎉", ft.Icons.SCHOOL)
        except ia.ErroIA as erro:
            _ocupado(False)
            notificar(page, f"Erro: {erro}", ft.Icons.ERROR_OUTLINE)

    def conversar(e):
        if not (pergunta_chat.value and pergunta_chat.value.strip()):
            _erro_campo(pergunta_chat, "Escreva sua pergunta.")
            return
        _ocupado(True, "Pensando…")
        try:
            from app.tools import registro

            resposta.value = ia.conversar_com_ferramentas(
                provedor.value, chave.value.strip(),
                pergunta_chat.value, registro(banco))
            balao_resposta.visible = True
            pergunta_chat.value = ""
            _ocupado(False)
        except ia.ErroIA as erro:
            _ocupado(False)
            notificar(page, f"Erro: {erro}", ft.Icons.ERROR_OUTLINE)

    pergunta_chat.on_submit = conversar

    assistente = ft.Column(
        col={"xs": 12, "lg": 7}, spacing=14,
        controls=[
            secao(ft.Icons.AUTO_AWESOME, "Gerar flashcards com IA",
                  "#7C3AED", [
                      texto_base,
                      botao_principal("Gerar flashcards",
                                      ft.Icons.AUTO_AWESOME, gerar),
                  ]),
            secao(ft.Icons.CHAT, "Chat com a IA", paleta.PRIMARIA, [
                ft.Text(
                    "Tire dúvidas ou peça: “crie uma tarefa para amanhã”, "
                    "“anote isto”, “quais são meus objetivos?” — a IA usa "
                    "suas tarefas, notas, flashcards e calendário.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Row(
                    controls=[
                        pergunta_chat,
                        botao_principal("Enviar", ft.Icons.SEND, conversar),
                    ],
                    spacing=10,
                ),
                carregando,
                balao_resposta,
                status,
            ]),
        ],
    )

    return tela([
        cabecalho(ft.Icons.SMART_TOY, "Assistente de IA",
                  "Chat, flashcards automáticos e configurações do app.",
                  cor="#7C3AED"),
        ft.ResponsiveRow(
            controls=[configuracoes, assistente],
            spacing=16, run_spacing=14,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
    ], spacing=14)
