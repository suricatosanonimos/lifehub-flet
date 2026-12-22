"""Telas do LifeHub em Flet — tudo em português."""

import calendar
from datetime import date

import flet as ft

MESES = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def titulo(texto: str) -> ft.Text:
    return ft.Text(texto, size=24, weight=ft.FontWeight.BOLD)


def notificar(page, mensagem: str):
    """Aviso dentro do app (SnackBar). No APK, com o app aberto."""
    try:
        page.open(ft.SnackBar(ft.Text(mensagem), duration=8000))
    except Exception:
        pass


def vazio(texto: str) -> ft.Text:
    return ft.Text(texto, size=14, italic=True, color=ft.Colors.GREY_600)


# ---------------------------------------------------------------- Início
def tela_inicio(banco, ir_para) -> ft.Column:
    pendentes = banco.tarefas_pendentes()
    proximos = banco.proximos_eventos(3)
    hoje = date.today()

    controles = [
        ft.Text("Olá! 👋", size=28, weight=ft.FontWeight.BOLD),
        ft.Text(
            f"Hoje é {hoje.day} de {MESES[hoje.month - 1]} de {hoje.year}.",
            size=15,
        ),
        ft.Container(height=8),
        # No tablet (em pé ou deitado) os cartões ficam lado a lado;
        # no celular, um embaixo do outro.
        ft.ResponsiveRow(
            controls=[
                ft.Card(
                    col={"xs": 12, "md": 6},
                    content=ft.Container(
                        padding=16,
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.CHECK_CIRCLE, size=32),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            f"{pendentes} tarefa(s) pendente(s)",
                                            size=16,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        ft.Text(
                                            "Toque em Tarefas para organizar o dia.",
                                            size=13,
                                        ),
                                    ],
                                    spacing=2,
                                ),
                            ],
                            spacing=12,
                        ),
                    ),
                ),
                ft.Card(
                    col={"xs": 12, "md": 6},
                    content=ft.Container(
                        padding=16,
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.EVENT, size=32),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            f"{len(proximos)} compromisso(s) próximo(s)",
                                            size=16,
                                            weight=ft.FontWeight.BOLD,
                                        ),
                                        ft.Text(
                                            "Veja os detalhes no Calendário.",
                                            size=13,
                                        ),
                                    ],
                                    spacing=2,
                                ),
                            ],
                            spacing=12,
                        ),
                    ),
                ),
            ],
            spacing=12,
            run_spacing=12,
        ),
        ft.Text("Próximos compromissos", size=18, weight=ft.FontWeight.BOLD),
    ]
    if proximos:
        for evento in proximos:
            dia = date.fromisoformat(evento["dia"])
            quando = f"{dia.day:02d}/{dia.month:02d}"
            if evento["hora"]:
                quando += f" às {evento['hora']}"
            controles.append(
                ft.ListTile(
                    leading=ft.Icon(ft.Icons.EVENT),
                    title=ft.Text(evento["titulo"]),
                    subtitle=ft.Text(quando),
                )
            )
    else:
        controles.append(vazio("Nenhum compromisso marcado. Veja o Calendário."))
    controles += [
        ft.Container(height=8),
        ft.Row(
            controls=[
                ft.FilledButton("Nova tarefa", icon=ft.Icons.ADD, on_click=lambda e: ir_para(1)),
                ft.FilledButton("Revisar flashcards", icon=ft.Icons.SCHOOL, on_click=lambda e: ir_para(4)),
            ],
            wrap=True,
        ),
    ]
    return ft.Column(controls=controles, spacing=12, scroll=ft.ScrollMode.AUTO)


# ---------------------------------------------------------------- Tarefas
def tela_tarefas(banco, atualizar) -> ft.Column:
    from app.notificacoes import formatar_quando, parse_lembrete

    campo = ft.TextField(label="Nova tarefa", expand=True, autofocus=True)
    campo_lembrete = ft.TextField(
        label="Lembrete (opcional, ex.: 22/12 14:30)", width=230
    )
    erro = ft.Text("", size=13, color=ft.Colors.RED_600)

    def adicionar(e):
        if not (campo.value and campo.value.strip()):
            return
        try:
            lembrete = parse_lembrete(campo_lembrete.value or "")
        except ValueError as exc:
            erro.value = str(exc)
            campo.update()
            return
        banco.criar_tarefa(campo.value, lembrete)
        atualizar()

    campo.on_submit = adicionar
    controles = [
        titulo("Tarefas"),
        ft.Row(controls=[campo, ft.FilledButton("Adicionar", icon=ft.Icons.ADD, on_click=adicionar)]),
        ft.Row(controls=[campo_lembrete]),
        erro,
    ]
    tarefas = banco.listar_tarefas()
    if not tarefas:
        controles.append(vazio("Nenhuma tarefa ainda. Adicione a primeira acima."))
    for tarefa in tarefas:
        feita = bool(tarefa["feita"])

        def alternar(e, tid=tarefa["id"]):
            banco.alternar_tarefa(tid, e.control.value)
            atualizar()

        def excluir(e, tid=tarefa["id"]):
            banco.excluir_tarefa(tid)
            atualizar()

        controles.append(
            ft.Row(
                controls=[
                    ft.Checkbox(value=feita, on_change=alternar),
                    ft.Text(
                        tarefa["titulo"]
                        + (
                            f"  🔔 {formatar_quando(tarefa['lembrete'])}"
                            if tarefa["lembrete"]
                            else ""
                        ),
                        size=16,
                        expand=True,
                        style=ft.TextStyle(
                            decoration=ft.TextDecoration.LINE_THROUGH if feita else None,
                            color=ft.Colors.GREY_500 if feita else None,
                        ),
                    ),
                    ft.IconButton(ft.Icons.DELETE, tooltip="Excluir", on_click=excluir),
                ]
            )
        )
    return ft.Column(controls=controles, spacing=8, scroll=ft.ScrollMode.AUTO)


# ---------------------------------------------------------------- Objetivos
def tela_objetivos(banco, atualizar) -> ft.Column:
    campo = ft.TextField(label="Novo objetivo", expand=True)
    prazo = ft.Dropdown(
        label="Prazo",
        value="curto",
        options=[
            ft.DropdownOption(key="curto", text="Curto prazo"),
            ft.DropdownOption(key="medio", text="Médio prazo"),
            ft.DropdownOption(key="longo", text="Longo prazo"),
        ],
        width=200,
    )

    def adicionar(e):
        if campo.value and campo.value.strip():
            banco.criar_objetivo(campo.value, prazo.value)
            atualizar()

    campo.on_submit = adicionar
    controles = [
        titulo("Objetivos 🎯"),
        ft.Text(
            "Organize sua rotina e seus planos: curto, médio e longo prazo.",
            size=14, color=ft.Colors.GREY_700,
        ),
        ft.Row(controls=[campo, prazo]),
        ft.FilledButton("Adicionar objetivo", icon=ft.Icons.ADD,
                        on_click=adicionar),
    ]
    rotulos = {
        "curto": "Curto prazo (dias/semanas)",
        "medio": "Médio prazo (meses)",
        "longo": "Longo prazo (anos)",
    }
    secoes = []
    for chave, rotulo in rotulos.items():
        objetivos = banco.listar_objetivos(chave)
        secao = [ft.Text(rotulo, size=18, weight=ft.FontWeight.BOLD)]
        if not objetivos:
            secao.append(vazio("Nenhum objetivo aqui ainda."))
        for objetivo in objetivos:
            concluido = bool(objetivo["concluido"])

            def alternar(e, oid=objetivo["id"]):
                banco.alternar_objetivo(oid, e.control.value)
                atualizar()

            def excluir(e, oid=objetivo["id"]):
                banco.excluir_objetivo(oid)
                atualizar()

            secao.append(
                ft.Row(
                    controls=[
                        ft.Checkbox(value=concluido, on_change=alternar),
                        ft.Text(
                            objetivo["titulo"],
                            size=16,
                            expand=True,
                            style=ft.TextStyle(
                                decoration=(
                                    ft.TextDecoration.LINE_THROUGH
                                    if concluido
                                    else None
                                ),
                                color=ft.Colors.GREY_500 if concluido else None,
                            ),
                        ),
                        ft.IconButton(
                            ft.Icons.DELETE, tooltip="Excluir",
                            on_click=excluir,
                        ),
                    ]
                )
            )
        secoes.append(
            ft.Column(
                col={"xs": 12, "md": 6, "lg": 4},
                controls=secao,
                spacing=8,
            )
        )
    # Curto/médio/longo lado a lado no tablet deitado; empilhados no celular.
    controles.append(
        ft.ResponsiveRow(
            controls=secoes,
            spacing=16,
            run_spacing=16,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
    )
    return ft.Column(controls=controles, spacing=10, scroll=ft.ScrollMode.AUTO)


# ---------------------------------------------------------------- Notas
def tela_notas(page, banco, atualizar) -> ft.Column:
    controles = [titulo("Notas")]

    def abrir_editor(nota=None):
        campo_titulo = ft.TextField(
            label="Título", value=nota["titulo"] if nota else ""
        )
        campo_conteudo = ft.TextField(
            label="Conteúdo",
            value=nota["conteudo"] if nota else "",
            multiline=True,
            min_lines=6,
            max_lines=12,
        )

        def salvar(e):
            if nota:
                banco.atualizar_nota(nota["id"], campo_titulo.value, campo_conteudo.value)
            else:
                banco.criar_nota(campo_titulo.value, campo_conteudo.value)
            page.close(dialogo)
            atualizar()

        dialogo = ft.AlertDialog(
            title=ft.Text("Editar nota" if nota else "Nova nota"),
            content=ft.Column(controls=[campo_titulo, campo_conteudo], tight=True, spacing=12),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: page.close(dialogo)),
                ft.FilledButton("Salvar", on_click=salvar),
            ],
        )
        page.open(dialogo)

    controles.append(
        ft.FilledButton("Nova nota", icon=ft.Icons.ADD, on_click=lambda e: abrir_editor())
    )
    notas = banco.listar_notas()
    if not notas:
        controles.append(vazio("Nenhuma nota ainda. Crie a primeira."))
    cartoes = []
    for nota in notas:
        def excluir(e, nid=nota["id"]):
            banco.excluir_nota(nid)
            atualizar()

        cartoes.append(
            ft.Card(
                col={"xs": 12, "md": 6},
                content=ft.Container(
                    padding=12,
                    content=ft.Row(
                        controls=[
                            ft.Column(
                                controls=[
                                    ft.Text(nota["titulo"], size=16, weight=ft.FontWeight.BOLD),
                                    ft.Text(
                                        (nota["conteudo"] or "")[:80],
                                        size=13,
                                        color=ft.Colors.GREY_700,
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.IconButton(
                                ft.Icons.EDIT,
                                tooltip="Abrir / editar",
                                on_click=lambda e, n=nota: abrir_editor(n),
                            ),
                            ft.IconButton(ft.Icons.DELETE, tooltip="Excluir", on_click=excluir),
                        ]
                    ),
                )
            )
        )
    if cartoes:
        # 2 colunas no tablet (vertical e horizontal), 1 no celular.
        controles.append(
            ft.ResponsiveRow(controls=cartoes, spacing=10, run_spacing=10)
        )
    return ft.Column(controls=controles, spacing=10, scroll=ft.ScrollMode.AUTO)


# ---------------------------------------------------------------- Flashcards
def tela_flashcards(page, banco, atualizar) -> ft.Column:
    cartoes = banco.listar_flashcards()
    estado = {"indice": 0, "virado": False}
    controles = [titulo("Flashcards — revisão de prova")]

    def abrir_novo(e):
        campo_pergunta = ft.TextField(label="Pergunta", multiline=True, min_lines=2, max_lines=4)
        campo_resposta = ft.TextField(label="Resposta", multiline=True, min_lines=2, max_lines=4)

        def salvar(ev):
            if campo_pergunta.value.strip() and campo_resposta.value.strip():
                banco.criar_flashcard(campo_pergunta.value, campo_resposta.value)
            page.close(dialogo)
            atualizar()

        dialogo = ft.AlertDialog(
            title=ft.Text("Novo cartão"),
            content=ft.Column(controls=[campo_pergunta, campo_resposta], tight=True, spacing=12),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda ev: page.close(dialogo)),
                ft.FilledButton("Salvar cartão", on_click=salvar),
            ],
        )
        page.open(dialogo)

    controles.append(
        ft.FilledButton("Novo cartão", icon=ft.Icons.ADD, on_click=abrir_novo)
    )
    if not cartoes:
        controles.append(vazio("Nenhum cartão ainda. Crie o primeiro para revisar."))
        return ft.Column(controls=controles, spacing=12, scroll=ft.ScrollMode.AUTO)

    area = ft.Column(spacing=12)

    def desenhar():
        area.controls.clear()
        cartao = cartoes[estado["indice"] % len(cartoes)]
        texto = cartao["resposta"] if estado["virado"] else cartao["pergunta"]
        rotulo = "Resposta" if estado["virado"] else "Pergunta"
        area.controls += [
            ft.Text(
                f"Cartão {estado['indice'] % len(cartoes) + 1} de {len(cartoes)}"
                f"  •  acertos: {cartao['acertos']}  •  erros: {cartao['erros']}",
                size=13,
                color=ft.Colors.GREY_700,
            ),
            ft.Card(
                content=ft.Container(
                    padding=24,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        controls=[
                            ft.Text(rotulo, size=13, color=ft.Colors.GREY_600),
                            ft.Text(texto, size=20, text_align=ft.TextAlign.CENTER),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                    ),
                )
            ),
        ]
        if not estado["virado"]:
            area.controls.append(
                ft.FilledButton(
                    "Virar cartão",
                    icon=ft.Icons.FLIP,
                    on_click=lambda e: (estado.update(virado=True), desenhar(), page.update()),
                )
            )
        else:
            def responder(acertou):
                banco.registrar_resposta(cartao["id"], acertou)
                estado["indice"] += 1
                estado["virado"] = False
                atualizar()  # recarrega contadores e próximo cartão

            area.controls.append(
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Errei",
                            icon=ft.Icons.CLOSE,
                            bgcolor=ft.Colors.RED_400,
                            on_click=lambda e: responder(False),
                        ),
                        ft.FilledButton(
                            "Acertei",
                            icon=ft.Icons.CHECK,
                            bgcolor=ft.Colors.GREEN_600,
                            on_click=lambda e: responder(True),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                )
            )
        area.controls.append(
            ft.TextButton(
                "Excluir este cartão",
                icon=ft.Icons.DELETE,
                on_click=lambda e: (banco.excluir_flashcard(cartao["id"]), atualizar()),
            )
        )

    desenhar()
    controles.append(area)
    return ft.Column(controls=controles, spacing=12, scroll=ft.ScrollMode.AUTO)


# ---------------------------------------------------------------- Calendário
def tela_calendario(page, banco, atualizar) -> ft.Column:
    hoje = date.today()
    estado = {"ano": hoje.year, "mes": hoje.month, "dia": hoje}
    area = ft.Column(spacing=10)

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

        grade = []
        grade.append(
            ft.Row(
                controls=[
                    ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=lambda e: mudar_mes(-1)),
                    ft.Text(
                        f"{MESES[mes - 1].capitalize()} de {ano}",
                        size=20,
                        weight=ft.FontWeight.BOLD,
                        expand=True,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.IconButton(ft.Icons.CHEVRON_RIGHT, on_click=lambda e: mudar_mes(1)),
                ]
            )
        )
        grade.append(
            ft.Row(
                controls=[
                    ft.Text(d, expand=True, text_align=ft.TextAlign.CENTER, size=12,
                            weight=ft.FontWeight.BOLD)
                    for d in DIAS_SEMANA
                ]
            )
        )
        for semana in calendar.monthcalendar(ano, mes):
            celulas = []
            for dia_num in semana:
                if dia_num == 0:
                    celulas.append(ft.Container(expand=True))
                    continue
                data_celula = date(ano, mes, dia_num)
                rotulo = str(dia_num) + (" •" if dia_num in marcados else "")
                botao = ft.TextButton(
                    rotulo,
                    expand=True,
                    style=ft.ButtonStyle(
                        bgcolor=ft.Colors.BLUE_100
                        if data_celula == selecionado
                        else (ft.Colors.AMBER_100 if data_celula == hoje else None)
                    ),
                    on_click=lambda e, d=data_celula: (
                        estado.update(dia=d), desenhar(), page.update()
                    ),
                )
                celulas.append(botao)
            grade.append(ft.Row(controls=celulas))

        compromissos = []
        compromissos.append(
            ft.Text(
                f"Compromissos de {selecionado.day:02d}/{selecionado.month:02d}/{selecionado.year}",
                size=17,
                weight=ft.FontWeight.BOLD,
            )
        )
        eventos = banco.listar_eventos_do_dia(selecionado)
        if not eventos:
            compromissos.append(vazio("Nada marcado neste dia."))
        for evento in eventos:
            compromissos.append(
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.EVENT),
                        ft.Text(
                            (f"{evento['hora']} — " if evento["hora"] else "")
                            + evento["titulo"],
                            expand=True,
                            size=15,
                        ),
                        ft.IconButton(
                            ft.Icons.DELETE,
                            tooltip="Excluir",
                            on_click=lambda e, eid=evento["id"]: (
                                banco.excluir_evento(eid), desenhar(), page.update()
                            ),
                        ),
                    ]
                )
            )

        campo_titulo = ft.TextField(label="Novo compromisso", expand=True)
        campo_hora = ft.TextField(label="Hora (ex.: 14:30)", width=130)

        def adicionar(e):
            if campo_titulo.value and campo_titulo.value.strip():
                banco.criar_evento(campo_titulo.value, selecionado, campo_hora.value or "")
                desenhar()
                page.update()

        compromissos.append(
            ft.Row(
                controls=[
                    campo_titulo,
                    campo_hora,
                    ft.FilledButton("Adicionar", icon=ft.Icons.ADD, on_click=adicionar),
                ]
            )
        )

        # Tablet deitado: calendário à esquerda, compromissos à direita.
        # Celular/tablet em pé: um embaixo do outro.
        area.controls.append(
            ft.ResponsiveRow(
                controls=[
                    ft.Column(col={"xs": 12, "lg": 7}, controls=grade, spacing=6),
                    ft.Column(
                        col={"xs": 12, "lg": 5}, controls=compromissos, spacing=10
                    ),
                ],
                spacing=20,
                run_spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        )

    desenhar()
    return ft.Column(
        controls=[titulo("Calendário"), area], spacing=10, scroll=ft.ScrollMode.AUTO
    )


# ---------------------------------------------------------------- Pomodoro
def tela_pomodoro(page, banco, atualizar) -> ft.Column:
    import threading
    import time

    tarefas = [t for t in banco.listar_tarefas() if not t["feita"]]
    estado = {
        "fase": "foco",          # foco | pausa
        "restante": 25 * 60,
        "rodando": False,
        "tarefa_id": tarefas[0]["id"] if tarefas else None,
        "foco_na_sessao": 0,     # segundos de foco ainda não salvos
    }
    DURACAO = {"foco": 25 * 60, "pausa": 5 * 60}

    relogio = ft.Text("25:00", size=56, weight=ft.FontWeight.BOLD,
                      text_align=ft.TextAlign.CENTER)
    rotulo_fase = ft.Text("Hora de focar 🎯", size=18,
                          text_align=ft.TextAlign.CENTER)
    info = ft.Text("", size=13, color=ft.Colors.GREY_700,
                   text_align=ft.TextAlign.CENTER)

    def formatar(segundos: int) -> str:
        return f"{segundos // 60:02d}:{segundos % 60:02d}"

    def salvar_foco():
        if estado["tarefa_id"] and estado["foco_na_sessao"] > 0:
            banco.registrar_foco(estado["tarefa_id"], estado["foco_na_sessao"])
            estado["foco_na_sessao"] = 0

    def desenhar_info():
        if estado["tarefa_id"]:
            tarefa = next(
                (t for t in banco.listar_tarefas() if t["id"] == estado["tarefa_id"]),
                None,
            )
            if tarefa:
                total = tarefa["tempo_focado_segundos"] + estado["foco_na_sessao"]
                info.value = (
                    f"Tarefa: {tarefa['titulo']} • tempo focado nela: "
                    f"{total // 60} min"
                )
                return
        info.value = "Escolha uma tarefa para associar o foco."

    def desenhar():
        relogio.value = formatar(estado["restante"])
        rotulo_fase.value = (
            "Hora de focar 🎯" if estado["fase"] == "foco" else "Pausa ☕"
        )
        desenhar_info()

    def ciclo():
        while estado["rodando"] and estado["restante"] > 0:
            time.sleep(1)
            if not estado["rodando"]:
                break
            estado["restante"] -= 1
            if estado["fase"] == "foco":
                estado["foco_na_sessao"] += 1
                if estado["foco_na_sessao"] >= 30:  # salva de 30 em 30s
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
                )
            estado["fase"] = "pausa" if estado["fase"] == "foco" else "foco"
            estado["restante"] = DURACAO[estado["fase"]]
            estado["rodando"] = False
            desenhar()
            try:
                page.update()
            except Exception:
                pass

    def iniciar_pausar(e):
        if estado["rodando"]:
            estado["rodando"] = False
            salvar_foco()
            botao.value = "Continuar"
        else:
            estado["rodando"] = True
            botao.value = "Pausar"
            threading.Thread(target=ciclo, daemon=True).start()
        desenhar()
        page.update()

    def zerar(e):
        estado["rodando"] = False
        salvar_foco()
        estado["fase"] = "foco"
        estado["restante"] = DURACAO["foco"]
        botao.value = "Iniciar foco"
        desenhar()
        page.update()

    botao = ft.FilledButton("Iniciar foco", icon=ft.Icons.PLAY_ARROW,
                            on_click=iniciar_pausar)

    controles = [titulo("Pomodoro")]
    if tarefas:
        seletor = ft.Dropdown(
            label="Tarefa associada",
            value=str(estado["tarefa_id"]),
            options=[
                ft.DropdownOption(key=str(t["id"]), text=t["titulo"])
                for t in tarefas
            ],
            expand=True,
        )

        def trocar(e):
            salvar_foco()
            estado["tarefa_id"] = int(seletor.value)
            desenhar()
            page.update()

        seletor.on_select = trocar
        controles.append(seletor)
    else:
        controles.append(
            vazio("Nenhuma tarefa pendente. Crie uma na aba Tarefas "
                  "para associar o foco.")
        )
    controles += [
        rotulo_fase,
        relogio,
        info,
        ft.Row(
            controls=[
                botao,
                ft.OutlinedButton("Zerar", icon=ft.Icons.RESTART_ALT,
                                  on_click=zerar),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        ft.Text("Ciclo: 25 min de foco + 5 min de pausa. O tempo focado "
                "é salvo na tarefa escolhida.",
                size=13, color=ft.Colors.GREY_600,
                text_align=ft.TextAlign.CENTER),
    ]
    desenhar()
    return ft.Column(controls=controles, spacing=14,
                     horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                     scroll=ft.ScrollMode.AUTO)


# ---------------------------------------------------------------- IA
def tela_ia(page, banco, atualizar) -> ft.Column:
    from app import ia

    provedor = ft.Dropdown(
        label="Provedor de IA",
        value=banco.obter_config("ia_provedor", "gemini"),
        options=[
            ft.DropdownOption(key="gemini", text="Gemini (Google)"),
            ft.DropdownOption(key="gpt", text="GPT (OpenAI)"),
        ],
        expand=True,
    )
    chave = ft.TextField(
        label="API key (fica só neste aparelho)",
        value=banco.obter_config("ia_chave", ""),
        password=True,
        can_reveal_password=True,
        expand=True,
    )
    status = ft.Text("", size=13, color=ft.Colors.GREY_700)

    from app.tema import OPCOES as OPCOES_TEMA

    def trocar_tema(e):
        tema = banco.salvar_tema(e.control.value)
        page.theme_mode = {
            "sistema": ft.ThemeMode.SYSTEM,
            "claro": ft.ThemeMode.LIGHT,
            "escuro": ft.ThemeMode.DARK,
        }[tema]
        status.value = "Tema aplicado e salvo neste aparelho. ✅"
        page.update()

    def trocar_notificacoes(e):
        banco.salvar_notificacoes_ativas(bool(e.control.value))
        status.value = (
            "Notificações ligadas. 🔔"
            if e.control.value
            else "Notificações desligadas."
        )
        page.update()

    interruptor_notificacoes = ft.Switch(
        label="Notificações (lembretes de tarefas, compromissos e Pomodoro)",
        value=banco.notificacoes_ativas(),
        on_change=trocar_notificacoes,
    )

    seletor_tema = ft.Dropdown(
        label="Tema do aplicativo",
        value=banco.obter_tema(),
        options=[
            ft.DropdownOption(key=chave, text=rotulo)
            for chave, rotulo in OPCOES_TEMA
        ],
        on_select=trocar_tema,
        expand=True,
    )

    def salvar_config(e):
        banco.salvar_config("ia_provedor", provedor.value)
        banco.salvar_config("ia_chave", chave.value.strip())
        status.value = "Configuração salva neste aparelho. ✅"
        page.update()

    texto_base = ft.TextField(
        label="Texto para virar flashcards (cole o conteúdo da prova)",
        multiline=True, min_lines=4, max_lines=8,
    )
    pergunta_chat = ft.TextField(label="Pergunte algo para a IA", expand=True)
    resposta = ft.Text("", size=15, selectable=True)

    def gerar(e):
        status.value = "Gerando flashcards…"
        page.update()
        try:
            cartoes = ia.gerar_flashcards(
                provedor.value, chave.value.strip(), texto_base.value
            )
            for pergunta, resp in cartoes:
                banco.criar_flashcard(pergunta, resp)
            status.value = (
                f"{len(cartoes)} cartão(ões) criado(s)! "
                "Veja na aba Flashcards. 🎉"
            )
        except ia.ErroIA as erro:
            status.value = f"Erro: {erro}"
        page.update()

    def conversar(e):
        if not pergunta_chat.value.strip():
            return
        status.value = "Pensando…"
        page.update()
        try:
            from app.tools import registro

            resposta.value = ia.conversar_com_ferramentas(
                provedor.value,
                chave.value.strip(),
                pergunta_chat.value,
                registro(banco),
            )
            status.value = ""
        except ia.ErroIA as erro:
            status.value = f"Erro: {erro}"
        page.update()

    pergunta_chat.on_submit = conversar
    # Tablet deitado: configurações à esquerda, IA à direita.
    # Celular/tablet em pé: tudo empilhado.
    return ft.Column(
        controls=[
            titulo("Assistente de IA"),
            ft.ResponsiveRow(
                controls=[
                    ft.Column(
                        col={"xs": 12, "lg": 5},
                        spacing=12,
                        controls=[
                            ft.Text("Configurações", size=18,
                                    weight=ft.FontWeight.BOLD),
                            ft.Row(controls=[seletor_tema]),
                            interruptor_notificacoes,
                            ft.Row(controls=[provedor]),
                            ft.Row(controls=[chave]),
                            ft.FilledButton(
                                "Salvar configuração", icon=ft.Icons.SAVE,
                                on_click=salvar_config,
                            ),
                            ft.Text(
                                "A chave fica guardada só no banco local "
                                "deste aparelho — nunca vai para o código "
                                "nem para o repositório.",
                                size=12, color=ft.Colors.GREY_600,
                            ),
                            ft.Divider(),
                            ft.Text("Sobre", size=18,
                                    weight=ft.FontWeight.BOLD),
                            ft.Text(
                                "LifeHub — feito por Suricatos Anônimos.",
                                size=13, color=ft.Colors.GREY_700,
                            ),
                            ft.Row(
                                controls=[
                                    ft.IconButton(
                                        ft.Icons.CODE,
                                        tooltip="GitHub: @suricatosanonimos",
                                        url="https://github.com/suricatosanonimos",
                                    ),
                                    ft.TextButton(
                                        "GitHub",
                                        url="https://github.com/suricatosanonimos",
                                    ),
                                    ft.IconButton(
                                        ft.Icons.CAMERA_ALT,
                                        tooltip="Instagram: @suricatos_anonimos",
                                        url="https://www.instagram.com/suricatos_anonimos/",
                                    ),
                                    ft.TextButton(
                                        "Instagram",
                                        url="https://www.instagram.com/suricatos_anonimos/",
                                    ),
                                ],
                                wrap=True,
                            ),
                        ],
                    ),
                    ft.Column(
                        col={"xs": 12, "lg": 7},
                        spacing=12,
                        controls=[
                            ft.Text("Gerar flashcards com IA", size=18,
                                    weight=ft.FontWeight.BOLD),
                            texto_base,
                            ft.FilledButton(
                                "Gerar flashcards",
                                icon=ft.Icons.AUTO_AWESOME, on_click=gerar,
                            ),
                            ft.Divider(),
                            ft.Text(
                                "Chat com a IA (ela pode usar suas tarefas, "
                                "notas, flashcards e calendário)",
                                size=18, weight=ft.FontWeight.BOLD,
                            ),
                            ft.Row(controls=[
                                pergunta_chat,
                                ft.FilledButton(
                                    "Enviar", icon=ft.Icons.SEND,
                                    on_click=conversar,
                                ),
                            ]),
                            resposta,
                            status,
                        ],
                    ),
                ],
                spacing=20,
                run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
    )
