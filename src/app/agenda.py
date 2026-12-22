"""Calendar/agenda (phase 2): day/week/month views, create/edit
appointments with a time wheel, recurrence, scheduled reminders,
birthdays on the grid and ICS export/import.
"""

import calendar as _calendar
from datetime import date, timedelta

import flet as ft

from app import componentes as comp
from app import ics, seletores, tema, util

RECORRENCIAS = [("nenhuma", "Não repete"), ("diaria", "Todo dia"),
                ("semanal", "Toda semana"), ("mensal", "Todo mês"),
                ("anual", "Todo ano")]
LEMBRETES = [(None, "Sem lembrete"), (0, "Na hora"), (15, "15 min antes"),
             (60, "1 h antes"), (1440, "1 dia antes")]


def abrir_editor_evento(page, banco, evento=None, atualizar=None,
                        servico=None, dia_padrao: date | None = None,
                        titulo_padrao: str = ""):
    atualizar = atualizar or (lambda: None)
    estado = {
        "titulo": evento["titulo"] if evento else titulo_padrao,
        "descricao": evento["descricao"] if evento else "",
        "local": evento["local"] if evento else "",
        "dia": util.parse_data(evento["dia"]) if evento
               else (dia_padrao or date.today()),
        "hora": evento["hora"] if evento else "",
        "fim_hora": evento["fim_hora"] if evento else "",
        "materia_id": evento["materia_id"] if evento else None,
        "recorrencia": evento["recorrencia"] if evento else "nenhuma",
        "recorrencia_ate": evento["recorrencia_ate"] if evento else "",
        "lembrete": evento["lembrete_minutos_antes"] if evento else 15,
    }
    area = ft.Column(spacing=14, tight=True)
    campos = {}

    def sincronizar():
        if "titulo" in campos:
            estado["titulo"] = campos["titulo"].value or ""
            estado["descricao"] = campos["descricao"].value or ""
            estado["local"] = campos["local"].value or ""
            estado["materia_id"] = seletores.valor_dropdown(
                campos["materia"])

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        campo_titulo = comp.campo_texto(
            "Compromisso", value=estado["titulo"], autofocus=not evento)
        campo_titulo.prefix_icon = ft.Icons.EVENT_OUTLINED
        campo_local = comp.campo_texto("Local (opcional)",
                                       value=estado["local"])
        campo_local.prefix_icon = ft.Icons.LOCATION_ON_OUTLINED
        campo_descricao = comp.campo_texto(
            "Descrição (opcional)", value=estado["descricao"],
            multiline=True, min_lines=2, max_lines=4)
        campo_materia = seletores.dropdown_materia(banco,
                                                   estado["materia_id"])
        campos.update(titulo=campo_titulo, local=campo_local,
                      descricao=campo_descricao, materia=campo_materia)

        def escolher_dia(e):
            sincronizar()
            seletores.abrir_data(
                page, estado["dia"],
                lambda d: (estado.update(dia=d or estado["dia"]),
                           redesenhar()),
                "Dia do compromisso")

        def escolher_hora(campo, titulo):
            def abrir(e):
                sincronizar()
                seletores.abrir_roda_hora(
                    page, estado[campo] or None,
                    lambda h: (estado.update(**{campo: h}), redesenhar()),
                    titulo, permitir_sem_hora=True,
                    ao_limpar=lambda: (estado.update(**{campo: ""}),
                                       redesenhar()))
            return abrir

        def escolher_ate(e):
            sincronizar()
            seletores.abrir_data_hora(
                page, estado["recorrencia_ate"] or None,
                lambda v: (estado.update(recorrencia_ate=v), redesenhar()),
                "Repetir até", com_hora=False)

        controles = [
            campo_titulo, campo_local, campo_descricao,
            seletores.campo_visual(
                "Dia",
                util.formatar_data(estado["dia"], com_ano=True, longo=True),
                ft.Icons.CALENDAR_MONTH_OUTLINED, escolher_dia),
            ft.Row(controls=[
                ft.Column(controls=[
                    seletores.campo_visual(
                        "Hora de início", estado["hora"] or "Dia todo",
                        ft.Icons.SCHEDULE,
                        escolher_hora("hora", "Hora de início")),
                ], expand=True, tight=True),
                ft.Column(controls=[
                    seletores.campo_visual(
                        "Hora de fim", estado["fim_hora"] or "Não definido",
                        ft.Icons.SCHEDULE_OUTLINED,
                        escolher_hora("fim_hora", "Hora de fim")),
                ], expand=True, tight=True),
            ], spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Column(controls=[
                comp.rotulo_campo("Repetição"),
                seletores.chips_escolha(
                    RECORRENCIAS, estado["recorrencia"],
                    lambda v: (sincronizar(),
                               estado.update(recorrencia=v), redesenhar())),
            ], spacing=6, tight=True),
        ]
        if estado["recorrencia"] != "nenhuma":
            controles.append(seletores.campo_visual(
                "Repetir até",
                util.formatar_data(estado["recorrencia_ate"], com_ano=True)
                if estado["recorrencia_ate"] else "Sem fim",
                ft.Icons.EVENT_REPEAT, escolher_ate))
        controles += [
            ft.Column(controls=[
                comp.rotulo_campo("Lembrete"),
                seletores.chips_escolha(
                    LEMBRETES, estado["lembrete"],
                    lambda v: (sincronizar(), estado.update(lembrete=v),
                               redesenhar())),
            ], spacing=6, tight=True),
            ft.Row(controls=[campo_materia], spacing=10),
        ]
        area.controls = controles

    def salvar(e):
        sincronizar()
        if not estado["titulo"].strip():
            comp.erro_campo(campos["titulo"],
                            "Escreva o compromisso antes de salvar.")
            return
        dados = dict(
            descricao=estado["descricao"], local=estado["local"],
            fim_dia=estado["dia"].isoformat() if estado["fim_hora"] else "",
            fim_hora=estado["fim_hora"], materia_id=estado["materia_id"],
            recorrencia=estado["recorrencia"],
            recorrencia_ate=estado["recorrencia_ate"],
            lembrete_minutos_antes=estado["lembrete"])
        if evento:
            banco.atualizar_evento(evento["id"], titulo=estado["titulo"],
                                   dia=estado["dia"], hora=estado["hora"],
                                   **dados)
            mensagem = "Compromisso atualizado."
        else:
            banco.criar_evento(estado["titulo"], estado["dia"],
                               estado["hora"], **dados)
            mensagem = "Compromisso marcado."
        if servico:
            servico.reagendar_tudo()
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    def pedir_excluir(e):
        def excluir():
            banco.excluir_evento(evento["id"])
            if servico:
                servico.cancelar_lembrete("evento", evento["id"])
            comp.fechar_dialogo(page)
            atualizar()
            comp.notificar(page, "Compromisso excluído.",
                           ft.Icons.DELETE_OUTLINE)
        comp.confirmar_exclusao(page, f"o compromisso “{evento['titulo']}”",
                                excluir)

    desenhar()
    acoes = []
    if evento:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page,
                 "Editar compromisso" if evento else "Novo compromisso",
                 area, acoes)


def _abrir_ics(page, banco, atualizar, servico):
    campo_importar = comp.campo_texto(
        "Cole aqui o conteúdo do arquivo .ics",
        multiline=True, min_lines=4, max_lines=8)
    area = ft.Column(spacing=14, tight=True)

    def exportar(e):
        texto = ics.exportar(banco)

        async def salvar_arquivo():
            try:
                seletor = ft.FilePicker()
                page.services.append(seletor)
                caminho = await seletor.save_file(
                    dialog_title="Salvar calendário (.ics)",
                    file_name="lifehub-calendario.ics",
                    allowed_extensions=["ics"],
                    src_bytes=texto.encode("utf-8"))
                if caminho:
                    comp.notificar(page, "Calendário exportado (.ics).")
                    return
            except Exception:
                pass
            campo = comp.campo_texto(
                "Calendário (ICS) — copie e salve como .ics",
                value=texto, multiline=True, min_lines=8, max_lines=14,
                read_only=True)
            comp.dialogo(page, "Exportar calendário", campo, [
                ft.TextButton("Fechar",
                              on_click=lambda ev: comp.fechar_dialogo(page))])

        if getattr(page, "run_task", None):
            page.run_task(salvar_arquivo)

    def importar(e):
        texto = (campo_importar.value or "").strip()
        if not texto:
            comp.erro_campo(campo_importar,
                            "Cole o conteúdo do .ics para importar.")
            return
        resultado = ics.importar(banco, texto)
        if servico:
            servico.reagendar_tudo()
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(
            page, f"ICS importado: {resultado['criados']} novo(s), "
                  f"{resultado['pulados']} já existia(m).")

    area.controls = [
        ft.Text("Exporte para abrir no Google Agenda/Outlook, ou importe "
                "um .ics de outro calendário (sem duplicar).",
                size=13.5, color=ft.Colors.ON_SURFACE_VARIANT),
        comp.botao_primario("Exportar calendário (.ics)", ft.Icons.DOWNLOAD,
                            exportar),
        campo_importar,
        ft.OutlinedButton("Importar colado acima", icon=ft.Icons.UPLOAD,
                          height=50, on_click=importar),
    ]
    comp.dialogo(page, "Calendário em arquivo (ICS)", area, [
        ft.TextButton("Fechar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
    ])


# -------------------------------------------------------------------- screen
def tela_agenda(page, banco, atualizar, servico=None, estado=None,
                navegar=None) -> ft.Column:
    estado = estado if estado is not None else {}
    hoje = date.today()
    estado.setdefault("visao", "mes")
    estado.setdefault("dia", hoje)
    if not isinstance(estado["dia"], date):
        estado["dia"] = util.parse_data(estado["dia"]) or hoje
    dia = estado["dia"]
    visao = estado["visao"]
    materias = banco.mapa_materias()

    def ir_para_dia(novo_dia, nova_visao=None):
        estado["dia"] = novo_dia
        if nova_visao:
            estado["visao"] = nova_visao
        atualizar()

    def deslocar(delta):
        if visao == "dia":
            ir_para_dia(dia + timedelta(days=delta))
        elif visao == "semana":
            ir_para_dia(dia + timedelta(days=7 * delta))
        else:
            ano, mes = dia.year, dia.month + delta
            if mes < 1:
                ano, mes = ano - 1, 12
            elif mes > 12:
                ano, mes = ano + 1, 1
            ultimo = _calendar.monthrange(ano, mes)[1]
            ir_para_dia(date(ano, mes, min(dia.day, ultimo)))

    def item_evento(evento, mostrar_dia=None):
        detalhes = []
        if mostrar_dia:
            detalhes.append(util.formatar_data(mostrar_dia))
        detalhes.append(f"Às {evento['hora']}"
                        + (f"–{evento['fim_hora']}" if evento["fim_hora"]
                           else "") if evento["hora"] else "Dia todo")
        if evento["local"]:
            detalhes.append(evento["local"])
        if evento["recorrencia"] != "nenhuma":
            detalhes.append(dict(RECORRENCIAS)[evento["recorrencia"]])
        materia = materias.get(evento["materia_id"])
        if materia:
            detalhes.append(materia["nome"])

        def pedir_excluir(e, eid=evento["id"], titulo=evento["titulo"]):
            def excluir():
                banco.excluir_evento(eid)
                if servico:
                    servico.cancelar_lembrete("evento", eid)
                atualizar()
                comp.notificar(page, "Compromisso excluído.",
                               ft.Icons.DELETE_OUTLINE)
            comp.confirmar_exclusao(page, f"o compromisso “{titulo}”",
                                    excluir)

        return comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.EVENT,
                      materia["cor"] if materia
                      else tema.CORES_MATERIA[0], 42),
            ft.Column(controls=[
                ft.Text(evento["titulo"], size=15.5,
                        weight=ft.FontWeight.W_600),
                ft.Text("  •  ".join(detalhes), size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=1, expand=True, tight=True),
            ft.PopupMenuButton(
                icon=ft.Icons.MORE_VERT, tooltip="Opções",
                items=[
                    ft.PopupMenuItem(
                        content=ft.Text("Editar"),
                        icon=ft.Icons.EDIT_OUTLINED,
                        on_click=lambda e, ev=evento: abrir_editor_evento(
                            page, banco, ev, atualizar, servico)),
                    ft.PopupMenuItem(
                        content=ft.Text("Excluir"),
                        icon=ft.Icons.DELETE_OUTLINE,
                        on_click=pedir_excluir),
                ]),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=12,
            on_click=lambda e, ev=evento: abrir_editor_evento(
                page, banco, ev, atualizar, servico))

    def item_aniversario(aniversario, quando):
        idade = ""
        if aniversario["ano"]:
            idade = f" • faz {quando.year - aniversario['ano']} anos"
        return comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.CAKE, tema.CORES_MATERIA[1], 42),
            ft.Column(controls=[
                ft.Text(f"Aniversário: {aniversario['nome']}", size=15.5,
                        weight=ft.FontWeight.W_600),
                ft.Text(f"{util.formatar_data(quando)}{idade}",
                        size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=1, expand=True, tight=True),
            ft.Icon(ft.Icons.CHEVRON_RIGHT,
                    color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=12,
            on_click=lambda e: navegar("aniversarios") if navegar else None)

    def lista_do_dia(dia_alvo, titulo=None):
        controles = []
        if titulo:
            controles.append(comp.titulo_secao(titulo))
        ocorrencias = banco.ocorrencias_entre(dia_alvo, dia_alvo)
        aniversarios = banco.aniversarios_entre(dia_alvo, dia_alvo)
        for item in aniversarios:
            controles.append(item_aniversario(item["aniversario"],
                                              item["data"]))
        for ocorrencia in ocorrencias:
            controles.append(item_evento(ocorrencia["evento"]))
        if not ocorrencias and not aniversarios:
            controles.append(comp.estado_vazio(
                ft.Icons.EVENT_AVAILABLE, "Dia livre",
                "Nenhum compromisso neste dia.",
                "Marcar compromisso",
                lambda e: abrir_editor_evento(
                    page, banco, None, atualizar, servico,
                    dia_padrao=dia_alvo),
                templates=[
                    ("Prova", lambda e: abrir_editor_evento(
                        page, banco, None, atualizar, servico,
                        dia_padrao=dia_alvo, titulo_padrao="Prova de ")),
                    ("Aula", lambda e: abrir_editor_evento(
                        page, banco, None, atualizar, servico,
                        dia_padrao=dia_alvo, titulo_padrao="Aula de ")),
                ]))
        return controles

    # ------------------------------------------------------------- header
    if visao == "dia":
        titulo_periodo = util.formatar_data(dia, com_ano=True, longo=True)
    elif visao == "semana":
        semana = util.semana_de(dia)
        titulo_periodo = (f"{util.formatar_data_curta(semana[0])} – "
                          f"{util.formatar_data_curta(semana[-1])} "
                          f"de {semana[-1].year}")
    else:
        titulo_periodo = f"{util.meses()[dia.month - 1].capitalize()} de {dia.year}"

    controles = [
        comp.cabecalho(
            ft.Icons.CALENDAR_MONTH, "Calendário",
            "Compromissos, provas e aniversários.",
            cor=tema.CORES_MATERIA[0],
            acoes=[ft.IconButton(
                ft.Icons.SWAP_VERT, tooltip="Exportar/importar ICS",
                width=48, height=48,
                on_click=lambda e: _abrir_ics(page, banco, atualizar,
                                              servico))]),
        ft.Row(controls=[
            ft.SegmentedButton(
                segments=[
                    ft.Segment(value="dia", label=ft.Text("Dia"),
                               icon=ft.Icon(ft.Icons.VIEW_DAY)),
                    ft.Segment(value="semana", label=ft.Text("Semana"),
                               icon=ft.Icon(ft.Icons.CALENDAR_VIEW_WEEK)),
                    ft.Segment(value="mes", label=ft.Text("Mês"),
                               icon=ft.Icon(ft.Icons.CALENDAR_VIEW_MONTH)),
                ],
                selected=[visao], height=48,
                on_change=lambda e: (
                    estado.update(visao=list(e.control.selected)[0]),
                    atualizar()),
            ),
            ft.OutlinedButton("Hoje", height=48,
                              on_click=lambda e: ir_para_dia(hoje)),
            comp.botao_primario(
                "Novo", ft.Icons.ADD,
                lambda e: abrir_editor_evento(
                    page, banco, None, atualizar, servico, dia_padrao=dia)),
        ], wrap=True, spacing=10, run_spacing=10),
        ft.Row(controls=[
            ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Anterior",
                          width=48, height=48,
                          on_click=lambda e: deslocar(-1)),
            ft.Text(titulo_periodo, size=18, weight=ft.FontWeight.W_600,
                    expand=True, text_align=ft.TextAlign.CENTER),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Próximo",
                          width=48, height=48,
                          on_click=lambda e: deslocar(1)),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
    ]

    if visao == "dia":
        controles += lista_do_dia(dia)
    elif visao == "semana":
        semana = util.semana_de(dia)
        ocorrencias = banco.ocorrencias_entre(semana[0], semana[-1])
        aniversarios = banco.aniversarios_entre(semana[0], semana[-1])
        for dia_semana in semana:
            do_dia = [o for o in ocorrencias if o["data"] == dia_semana]
            aniv_dia = [a for a in aniversarios if a["data"] == dia_semana]
            rotulo = (f"{util.dias_semana_longo()[dia_semana.weekday()]} "
                      f"{dia_semana.day:02d}/{dia_semana.month:02d}"
                      + (" • hoje" if dia_semana == hoje else ""))
            controles.append(ft.Row(controls=[
                ft.Text(rotulo.capitalize(), size=15,
                        weight=ft.FontWeight.W_600, expand=True,
                        color=ft.Colors.PRIMARY
                        if dia_semana == hoje else None),
                ft.TextButton(
                    "Abrir dia", height=48,
                    on_click=lambda e, d=dia_semana: ir_para_dia(d, "dia")),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
            if not do_dia and not aniv_dia:
                controles.append(ft.Text(
                    "Livre", size=13, italic=True,
                    color=ft.Colors.ON_SURFACE_VARIANT))
            for item in aniv_dia:
                controles.append(item_aniversario(item["aniversario"],
                                                  item["data"]))
            for ocorrencia in do_dia:
                controles.append(item_evento(ocorrencia["evento"]))
    else:  # month
        ano, mes = dia.year, dia.month
        marcados = banco.dias_com_evento(ano, mes)
        primeiro = date(ano, mes, 1)
        ultimo = date(ano, mes, _calendar.monthrange(ano, mes)[1])
        dias_aniversario = {
            item["data"].day
            for item in banco.aniversarios_entre(primeiro, ultimo)}
        grade = [ft.Row(controls=[
            ft.Text(d.upper(), expand=True, text_align=ft.TextAlign.CENTER,
                    size=12, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE_VARIANT)
            for d in util.dias_semana()])]
        for semana in _calendar.monthcalendar(ano, mes):
            celulas = []
            for dia_num in semana:
                if dia_num == 0:
                    celulas.append(ft.Container(expand=True, height=54))
                    continue
                data_celula = date(ano, mes, dia_num)
                selecionado = data_celula == dia
                eh_hoje = data_celula == hoje
                pontinhos = []
                if dia_num in marcados:
                    pontinhos.append(comp.pontinho(tema.CORES_MATERIA[0], 7))
                if dia_num in dias_aniversario:
                    pontinhos.append(comp.pontinho(tema.CORES_MATERIA[1], 7))
                celulas.append(ft.Container(
                    expand=True, height=54, border_radius=tema.RAIO,
                    bgcolor=(tema.PRIMARIA if selecionado
                             else ft.Colors.SURFACE_CONTAINER_HIGH
                             if eh_hoje else None),
                    border=(ft.Border.all(2, tema.ACENTO)
                            if eh_hoje and not selecionado else None),
                    alignment=ft.Alignment.CENTER, ink=True,
                    on_click=lambda e, d=data_celula: ir_para_dia(d),
                    content=ft.Column(controls=[
                        ft.Text(str(dia_num), size=16,
                                weight=ft.FontWeight.BOLD
                                if selecionado or eh_hoje
                                else ft.FontWeight.W_500,
                                color=ft.Colors.WHITE
                                if selecionado else None),
                        ft.Row(controls=pontinhos or [ft.Container(height=7)],
                               spacing=3,
                               alignment=ft.MainAxisAlignment.CENTER),
                    ], spacing=2, tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        alignment=ft.MainAxisAlignment.CENTER),
                ))
            grade.append(ft.Row(controls=celulas, spacing=6))
        controles.append(comp.cartao(
            ft.Column(controls=grade, spacing=8, tight=True)))
        controles += lista_do_dia(
            dia, "Hoje" if dia == hoje else
            util.formatar_data(dia, longo=True))
    return comp.tela(controles, spacing=12)
