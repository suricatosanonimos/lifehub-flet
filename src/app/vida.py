"""Telas de Vida (fase 2): hábitos, objetivos/metas, finanças, humor,
aniversários e vencimentos. Tudo pt-BR, valores em R$ formatados,
confirmação antes de excluir e lembretes agendando notificação.
"""

import calendar as _calendar
from datetime import date, timedelta

import flet as ft

from app import componentes as comp
from app import seletores, tema, util

ICONES_HABITO = [
    ("WATER_DROP", "Água"), ("MENU_BOOK", "Leitura"),
    ("DIRECTIONS_RUN", "Exercício"), ("SCHOOL", "Estudo"),
    ("SELF_IMPROVEMENT", "Meditação"), ("BEDTIME", "Sono"),
    ("RESTAURANT", "Alimentação"), ("CODE", "Programação"),
]


# ------------------------------------------------------------------ hábitos
def abrir_editor_habito(page, banco, habito=None, atualizar=None,
                        servico=None):
    atualizar = atualizar or (lambda: None)
    estado = {
        "cor": habito["cor"] if habito else tema.CORES_MATERIA[2],
        "icone": habito["icone"] if habito and habito["icone"]
                 else "REPEAT",
        "frequencia": habito["frequencia"] if habito else "diaria",
        "dias_semana": {int(d) for d in (habito["dias_semana"] or "")
                        .split(",") if d} if habito else set(),
        "lembrete_hora": habito["lembrete_hora"] if habito else "",
    }
    campo_nome = comp.campo_texto("Nome do hábito",
                                  value=habito["nome"] if habito else "",
                                  autofocus=not habito)
    campo_meta = comp.campo_texto(
        "Meta (quantidade)", keyboard_type=ft.KeyboardType.NUMBER,
        value=util.formatar_numero(habito["meta_valor"]) if habito else "1",
        width=170)
    campo_unidade = comp.campo_texto(
        "Unidade", value=habito["meta_unidade"] if habito else "vez",
        expand=True)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        area.controls = [
            campo_nome,
            ft.Row(controls=[campo_meta, campo_unidade], spacing=10),
            ft.Column(controls=[
                comp.rotulo_campo("Frequência"),
                seletores.chips_escolha(
                    [("diaria", "Todo dia"), ("semanal", "Meta semanal")],
                    estado["frequencia"],
                    lambda v: (estado.update(frequencia=v), redesenhar())),
            ], spacing=6, tight=True),
            ft.Column(controls=[
                comp.rotulo_campo("Dias da semana (vazio = todos)"),
                ft.Row(controls=[
                    comp.chip_filtro(
                        rotulo, indice in estado["dias_semana"],
                        lambda e, i=indice: (
                            estado["dias_semana"].discard(i)
                            if i in estado["dias_semana"]
                            else estado["dias_semana"].add(i),
                            redesenhar()))
                    for indice, rotulo in enumerate(util.DIAS_SEMANA)
                ], wrap=True, spacing=6, run_spacing=6),
            ], spacing=6, tight=True),
            seletores.campo_visual(
                "Lembrete diário",
                estado["lembrete_hora"] or "Sem lembrete",
                ft.Icons.NOTIFICATIONS_OUTLINED,
                lambda e: seletores.abrir_roda_hora(
                    page, estado["lembrete_hora"] or None,
                    lambda h: (estado.update(lembrete_hora=h),
                               redesenhar()),
                    "Hora do lembrete", permitir_sem_hora=True,
                    ao_limpar=lambda: (estado.update(lembrete_hora=""),
                                       redesenhar()))),
            ft.Column(controls=[
                comp.rotulo_campo("Ícone"),
                ft.Row(controls=[
                    ft.IconButton(
                        getattr(ft.Icons, nome), tooltip=rotulo,
                        width=48, height=48,
                        icon_color=estado["cor"]
                        if estado["icone"] == nome
                        else ft.Colors.ON_SURFACE_VARIANT,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH
                        if estado["icone"] == nome else None,
                        on_click=lambda e, n=nome: (
                            estado.update(icone=n), redesenhar()))
                    for nome, rotulo in ICONES_HABITO
                ], wrap=True, spacing=4, run_spacing=4),
            ], spacing=6, tight=True),
            ft.Column(controls=[
                comp.rotulo_campo("Cor"),
                comp.seletor_cor(
                    estado["cor"],
                    lambda c: (estado.update(cor=c), redesenhar())),
            ], spacing=6, tight=True),
        ]

    def salvar(e):
        if not (campo_nome.value and campo_nome.value.strip()):
            comp.erro_campo(campo_nome, "Dê um nome para o hábito.")
            return
        try:
            meta = util.parse_valor(campo_meta.value)
            if meta <= 0:
                raise ValueError("A meta precisa ser maior que zero.")
        except ValueError as erro:
            comp.erro_campo(campo_meta, str(erro))
            return
        dados = dict(
            cor=estado["cor"], icone=estado["icone"], meta_valor=meta,
            meta_unidade=(campo_unidade.value or "vez").strip() or "vez",
            frequencia=estado["frequencia"],
            dias_semana=",".join(str(d) for d in
                                 sorted(estado["dias_semana"])),
            lembrete_hora=estado["lembrete_hora"])
        if habito:
            banco.atualizar_habito(habito["id"],
                                   nome=campo_nome.value.strip(), **dados)
            mensagem = "Hábito atualizado."
        else:
            banco.criar_habito(campo_nome.value, **dados)
            mensagem = "Hábito criado. Um dia de cada vez!"
        if servico:
            servico.reagendar_tudo()
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    def pedir_excluir(e):
        def excluir():
            banco.excluir_habito(habito["id"])
            if servico:
                servico.cancelar_lembrete("habito", habito["id"])
            comp.fechar_dialogo(page)
            atualizar()
            comp.notificar(page, "Hábito excluído.",
                           ft.Icons.DELETE_OUTLINE)
        comp.confirmar_exclusao(page, f"o hábito “{habito['nome']}”",
                                excluir)

    desenhar()
    acoes = []
    if habito:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page, "Editar hábito" if habito else "Novo hábito",
                 area, acoes)


def tela_habitos(page, banco, atualizar, servico=None, audio=None,
                 estado=None) -> ft.Column:
    estado = estado if estado is not None else {}
    hoje = date.today()
    estados = banco.habitos_com_estado(hoje)
    controles = [
        comp.cabecalho(ft.Icons.REPEAT, "Hábitos",
                       "Registro diário, meta semanal e sequência.",
                       cor=tema.CORES_MATERIA[2]),
        ft.Row(controls=[
            comp.botao_primario(
                "Novo hábito", ft.Icons.ADD,
                lambda e: abrir_editor_habito(page, banco, None,
                                              atualizar, servico)),
        ]),
    ]
    if not estados:
        def modelo(nome, meta, unidade, icone, cor):
            def ao_clicar(e):
                banco.criar_habito(nome, meta_valor=meta,
                                   meta_unidade=unidade, icone=icone,
                                   cor=cor)
                atualizar()
                comp.notificar(page, f"Hábito “{nome}” criado.")
            return ao_clicar
        controles.append(comp.estado_vazio(
            ft.Icons.REPEAT, "Nenhum hábito ainda",
            "Pequenos registros diários viram sequência. Comece com um "
            "modelo ou crie o seu.",
            "Criar hábito",
            lambda e: abrir_editor_habito(page, banco, None, atualizar,
                                          servico),
            templates=[
                ("Beber água (8 copos)",
                 modelo("Beber água", 8, "copos", "WATER_DROP",
                        tema.CORES_MATERIA[5])),
                ("Revisar cartões de estudo",
                 modelo("Revisar cartões de estudo", 1, "sessão",
                        "SCHOOL", tema.CORES_MATERIA[1])),
                ("Ler 20 páginas",
                 modelo("Ler", 20, "páginas", "MENU_BOOK",
                        tema.CORES_MATERIA[4])),
            ]))
        return comp.tela(controles, spacing=14)

    for item in estados:
        habito = item["habito"]
        meta = float(habito["meta_valor"] or 1)
        semanal = habito["frequencia"] == "semanal"
        atual = item["total_semana"] if semanal else item["valor_hoje"]
        progresso = atual / meta if meta else 0
        if semanal:
            texto_meta = (f"Semana: {util.formatar_numero(atual)}"
                          f"/{util.formatar_numero(meta)} "
                          f"{habito['meta_unidade']}")
        else:
            texto_meta = (f"Hoje: {util.formatar_numero(atual)}"
                          f"/{util.formatar_numero(meta)} "
                          f"{habito['meta_unidade']} • "
                          f"{item['dias_semana']} dia(s) na semana")
        meta_batida = atual >= meta
        celebrando = estado.get("celebrar_id") == habito["id"] \
            and meta_batida
        historico = banco.historico_habito(habito["id"], 28)
        grade_historico = ft.Row(
            controls=[
                ft.Container(
                    width=14, height=14, border_radius=4,
                    bgcolor=tema.cor_texto(habito["cor"], page)
                    if dia["valor"] > 0
                    else ft.Colors.SURFACE_CONTAINER_HIGH,
                    tooltip=f"{util.formatar_data(dia['data'])}: "
                            f"{util.formatar_numero(dia['valor'])}")
                for dia in historico
            ], wrap=True, spacing=4, run_spacing=4)

        def registrar(valor, hid=habito["id"], nome=habito["nome"],
                      antes=atual, meta_habito=meta,
                      valor_hoje=item["valor_hoje"], eh_semanal=semanal):
            if valor <= 0:
                banco.apagar_registro_habito(hid, hoje)
                estado.pop("celebrar_id", None)
                atualizar()
                return
            banco.registrar_habito(hid, valor, hoje)
            depois = (antes - valor_hoje + valor) if eh_semanal else valor
            bateu_agora = antes < meta_habito <= depois
            if bateu_agora:
                estado["celebrar_id"] = hid
                if audio is not None:
                    try:
                        audio.avisar_fim()
                    except Exception:
                        pass
            atualizar()
            if bateu_agora:
                comp.notificar(
                    page, f"Meta batida: “{nome}”! Parabéns!",
                    ft.Icons.CELEBRATION)
            else:
                comp.notificar(page, f"“{nome}” registrado. Boa!")

        def pedir_excluir(e, h=habito):
            def excluir():
                banco.excluir_habito(h["id"])
                if servico:
                    servico.cancelar_lembrete("habito", h["id"])
                atualizar()
                comp.notificar(page, "Hábito excluído.",
                               ft.Icons.DELETE_OUTLINE)
            comp.confirmar_exclusao(page, f"o hábito “{h['nome']}”",
                                    excluir)

        def arquivar(e, h=habito):
            banco.atualizar_habito(h["id"], arquivado=True)
            if servico:
                servico.cancelar_lembrete("habito", h["id"])
            atualizar()
            comp.notificar(page, "Hábito arquivado.",
                           ft.Icons.ARCHIVE_OUTLINED)

        icone = getattr(ft.Icons, habito["icone"] or "REPEAT",
                        ft.Icons.REPEAT)
        corpo = [
            ft.Row(controls=[
                comp.selo(icone, habito["cor"], 42),
                ft.Column(controls=[
                    ft.Text(habito["nome"], size=16,
                            weight=ft.FontWeight.W_600),
                    ft.Text(texto_meta, size=12.5,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=1, expand=True, tight=True),
                ft.Row(controls=[
                    ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT,
                            color=tema.ACENTO, size=20),
                    ft.Text(str(item["sequencia"]), size=15,
                            weight=ft.FontWeight.BOLD),
                ], spacing=2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.PopupMenuButton(
                    icon=ft.Icons.MORE_VERT, tooltip="Opções",
                    width=48, height=48,
                    items=[
                        ft.PopupMenuItem(
                            content=ft.Text("Editar"),
                            icon=ft.Icons.EDIT_OUTLINED,
                            on_click=lambda e, h=habito:
                            abrir_editor_habito(page, banco, h, atualizar,
                                                servico)),
                        ft.PopupMenuItem(
                            content=ft.Text("Arquivar"),
                            icon=ft.Icons.ARCHIVE_OUTLINED,
                            on_click=arquivar),
                        ft.PopupMenuItem(
                            content=ft.Text("Excluir"),
                            icon=ft.Icons.DELETE_OUTLINE,
                            on_click=pedir_excluir),
                    ]),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            comp.barra_progresso(
                progresso,
                cor=tema.VERDE_OK if meta_batida else habito["cor"]),
        ]
        if celebrando or meta_batida:
            corpo.append(ft.Container(
                padding=ft.Padding.symmetric(vertical=10, horizontal=14),
                border_radius=tema.RAIO,
                bgcolor=ft.Colors.PRIMARY_CONTAINER,
                animate=ft.Animation(
                    duration=600, curve=ft.AnimationCurve.EASE_OUT),
                animate_scale=ft.Animation(
                    duration=600, curve=ft.AnimationCurve.EASE_OUT),
                scale=1.02 if celebrando else 1.0,
                content=ft.Row(controls=[
                    ft.Icon(ft.Icons.CELEBRATION,
                            color=ft.Colors.ON_PRIMARY_CONTAINER,
                            size=24),
                    ft.Text("Meta batida! Parabéns pelo dia!",
                            size=15, weight=ft.FontWeight.W_600,
                            color=ft.Colors.ON_PRIMARY_CONTAINER,
                            expand=True),
                ], spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ))
        corpo += [
            ft.Row(controls=[
                ft.OutlinedButton(
                    "Desfazer hoje", icon=ft.Icons.UNDO, height=50,
                    on_click=lambda e, r=registrar: r(0)),
                ft.OutlinedButton(
                    "+1", height=50,
                    on_click=lambda e, r=registrar,
                    v=item["valor_hoje"]: r(v + 1)),
                comp.botao_primario(
                    "Meta batida" if meta_batida else "Feito hoje",
                    ft.Icons.CELEBRATION if meta_batida else ft.Icons.CHECK,
                    lambda e, r=registrar, m=meta: r(m)),
            ], wrap=True, spacing=8, run_spacing=8),
            comp.rotulo_campo(
                "Últimos 28 dias (quadrado cheio = dia registrado)"),
            grade_historico,
        ]
        controles.append(comp.cartao(
            ft.Column(controls=corpo, spacing=10, tight=True)))
    return comp.tela(controles, spacing=14)


# ---------------------------------------------------------------- objetivos
PRAZOS_OBJETIVO = [("curto", "Curto prazo"), ("medio", "Médio prazo"),
                   ("longo", "Longo prazo")]


def _texto_valor_objetivo(objetivo) -> str:
    if objetivo["unidade"] == "R$":
        atual = util.formatar_moeda(objetivo["valor_atual"])
        if objetivo["valor_alvo"]:
            return f"{atual} de {util.formatar_moeda(objetivo['valor_alvo'])}"
        return atual
    atual = util.formatar_numero(objetivo["valor_atual"])
    if objetivo["valor_alvo"]:
        return (f"{atual} de {util.formatar_numero(objetivo['valor_alvo'])}"
                f" {objetivo['unidade']}".rstrip())
    return f"{atual} {objetivo['unidade']}".rstrip()


def abrir_editor_objetivo(page, banco, objetivo=None, atualizar=None):
    atualizar = atualizar or (lambda: None)
    estado = {
        "prazo": objetivo["prazo"] if objetivo else "curto",
        "data_alvo": objetivo["data_alvo"] if objetivo else "",
        "financeiro": bool(objetivo and objetivo["unidade"] == "R$"),
    }
    campo_titulo = comp.campo_texto(
        "Objetivo", value=objetivo["titulo"] if objetivo else "",
        autofocus=not objetivo)
    campo_titulo.prefix_icon = ft.Icons.FLAG_OUTLINED
    campo_descricao = comp.campo_texto(
        "Descrição (opcional)",
        value=objetivo["descricao"] if objetivo else "",
        multiline=True, min_lines=2, max_lines=4)
    campo_atual = comp.campo_texto(
        "Valor atual", keyboard_type=ft.KeyboardType.NUMBER,
        value=util.formatar_numero(objetivo["valor_atual"])
        if objetivo else "0", expand=True)
    campo_alvo = comp.campo_texto(
        "Valor-alvo", keyboard_type=ft.KeyboardType.NUMBER,
        value=util.formatar_numero(objetivo["valor_alvo"])
        if objetivo and objetivo["valor_alvo"] else "", expand=True)
    campo_unidade = comp.campo_texto(
        "Unidade (livros, horas, kg…)",
        value=objetivo["unidade"] if objetivo else "", expand=True)
    campo_materia = seletores.dropdown_materia(
        banco, objetivo["materia_id"] if objetivo else None)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        area.controls = [
            campo_titulo, campo_descricao,
            ft.Column(controls=[
                comp.rotulo_campo("Horizonte"),
                seletores.chips_escolha(
                    PRAZOS_OBJETIVO, estado["prazo"],
                    lambda v: (estado.update(prazo=v), redesenhar())),
            ], spacing=6, tight=True),
            ft.Switch(
                label="Meta financeira (em R$, ligada às finanças)",
                value=estado["financeiro"],
                on_change=lambda e: (
                    estado.update(financeiro=bool(e.control.value)),
                    redesenhar())),
            ft.Row(controls=[campo_atual, campo_alvo], spacing=10),
            *([] if estado["financeiro"] else
              [ft.Row(controls=[campo_unidade], spacing=10)]),
            seletores.campo_visual(
                "Data-alvo",
                util.formatar_data(estado["data_alvo"], com_ano=True)
                if estado["data_alvo"] else "Sem data",
                ft.Icons.EVENT_OUTLINED,
                lambda e: seletores.abrir_data_hora(
                    page, estado["data_alvo"] or None,
                    lambda v: (estado.update(data_alvo=v), redesenhar()),
                    "Data-alvo", com_hora=False)),
            ft.Row(controls=[campo_materia], spacing=10),
        ]

    def salvar(e):
        if not (campo_titulo.value and campo_titulo.value.strip()):
            comp.erro_campo(campo_titulo, "Escreva o objetivo.")
            return
        try:
            atual = util.parse_valor(campo_atual.value or "0")
            alvo = (util.parse_valor(campo_alvo.value)
                    if (campo_alvo.value or "").strip() else None)
        except ValueError as erro:
            comp.erro_campo(campo_alvo, str(erro))
            return
        dados = dict(
            descricao=campo_descricao.value or "", prazo=estado["prazo"],
            valor_atual=atual, valor_alvo=alvo,
            unidade="R$" if estado["financeiro"]
                    else (campo_unidade.value or "").strip(),
            data_alvo=estado["data_alvo"],
            materia_id=seletores.valor_dropdown(campo_materia))
        if objetivo:
            banco.atualizar_objetivo(objetivo["id"],
                                     titulo=campo_titulo.value.strip(),
                                     **dados)
            mensagem = "Objetivo atualizado."
        else:
            banco.criar_objetivo(campo_titulo.value, **dados)
            mensagem = "Objetivo criado. Bora!"
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    def pedir_excluir(e):
        comp.confirmar_exclusao(
            page, f"o objetivo “{objetivo['titulo']}”",
            lambda: (banco.excluir_objetivo(objetivo["id"]),
                     comp.fechar_dialogo(page), atualizar(),
                     comp.notificar(page, "Objetivo excluído.",
                                    ft.Icons.DELETE_OUTLINE)))

    desenhar()
    acoes = []
    if objetivo:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page, "Editar objetivo" if objetivo else "Novo objetivo",
                 area, acoes)


def _abrir_registrar_progresso(page, banco, objetivo, atualizar):
    campo = comp.campo_texto(
        "Novo valor atual", keyboard_type=ft.KeyboardType.NUMBER,
        value=util.formatar_numero(objetivo["valor_atual"]),
        autofocus=True)

    def salvar(e):
        try:
            valor = util.parse_valor(campo.value)
        except ValueError as erro:
            comp.erro_campo(campo, str(erro))
            return
        banco.registrar_progresso_objetivo(objetivo["id"], valor)
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, "Progresso registrado.")

    comp.dialogo(page, f"Progresso: {objetivo['titulo']}",
                 ft.Column(controls=[
                     ft.Text(f"Agora: {_texto_valor_objetivo(objetivo)}",
                             size=14,
                             color=ft.Colors.ON_SURFACE_VARIANT),
                     campo,
                 ], spacing=12, tight=True), [
                     ft.TextButton(
                         "Cancelar", height=48,
                         on_click=lambda e: comp.fechar_dialogo(page)),
                     comp.botao_primario("Registrar", ft.Icons.CHECK,
                                         salvar),
                 ])


def _abrir_revisao_objetivo(page, banco, objetivo, atualizar):
    estado = {"tipo": "semanal"}
    campo_texto = comp.campo_texto(
        "Como foi? O que ajustar?", multiline=True, min_lines=3,
        max_lines=6, autofocus=True)
    campo_valor = comp.campo_texto(
        "Valor atual (opcional)", keyboard_type=ft.KeyboardType.NUMBER,
        value=util.formatar_numero(objetivo["valor_atual"]))
    area = ft.Column(spacing=12, tight=True)

    def desenhar():
        area.controls = [
            ft.Column(controls=[
                comp.rotulo_campo("Tipo de revisão"),
                seletores.chips_escolha(
                    [("semanal", "Semanal"), ("mensal", "Mensal")],
                    estado["tipo"],
                    lambda v: (estado.update(tipo=v), desenhar(),
                               page.update())),
            ], spacing=6, tight=True),
            campo_texto, campo_valor,
        ]

    def salvar(e):
        valor = None
        if (campo_valor.value or "").strip():
            try:
                valor = util.parse_valor(campo_valor.value)
            except ValueError as erro:
                comp.erro_campo(campo_valor, str(erro))
                return
        banco.registrar_revisao_objetivo(
            objetivo["id"], estado["tipo"], campo_texto.value or "", valor)
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, "Revisão registrada.")

    desenhar()
    comp.dialogo(page, f"Revisar: {objetivo['titulo']}", area, [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar revisão", ft.Icons.RATE_REVIEW, salvar),
    ])


def tela_objetivos(page, banco, atualizar, navegar=None) -> ft.Column:
    objetivos = banco.listar_objetivos()
    materias = banco.mapa_materias()
    controles = [
        comp.cabecalho(ft.Icons.FLAG, "Objetivos",
                       "Curto, médio e longo prazo, com progresso real.",
                       cor=tema.ACENTO),
        ft.Row(controls=[
            comp.botao_primario(
                "Novo objetivo", ft.Icons.ADD,
                lambda e: abrir_editor_objetivo(page, banco, None,
                                                atualizar)),
        ]),
    ]
    if not objetivos:
        def modelo(titulo, prazo, alvo, unidade):
            def ao_clicar(e):
                banco.criar_objetivo(titulo, prazo, valor_alvo=alvo,
                                     unidade=unidade)
                atualizar()
                comp.notificar(page, f"Objetivo “{titulo}” criado.")
            return ao_clicar
        controles.append(comp.estado_vazio(
            ft.Icons.FLAG_OUTLINED, "Nenhum objetivo ainda",
            "Um objetivo com número (valor atual/alvo) mostra o caminho "
            "andando. Comece com um modelo:",
            "Criar objetivo",
            lambda e: abrir_editor_objetivo(page, banco, None, atualizar),
            templates=[
                ("Juntar R$ 1.000",
                 modelo("Juntar R$ 1.000", "medio", 1000, "R$")),
                ("Ler 12 livros",
                 modelo("Ler 12 livros no ano", "longo", 12, "livros")),
                ("Estudar 20h no mês",
                 modelo("Estudar 20h no mês", "curto", 20, "horas")),
            ]))
        return comp.tela(controles, spacing=14)

    for prazo, rotulo in PRAZOS_OBJETIVO:
        do_prazo = [o for o in objetivos if o["prazo"] == prazo]
        if not do_prazo:
            continue
        controles.append(comp.titulo_secao(rotulo))
        for objetivo in do_prazo:
            progresso = banco.progresso_objetivo(objetivo)
            marcos = banco.listar_marcos(objetivo["id"])
            revisoes = banco.listar_revisoes_objetivo(objetivo["id"], 3)
            materia = materias.get(objetivo["materia_id"])
            detalhes = [_texto_valor_objetivo(objetivo)]
            if objetivo["data_alvo"]:
                detalhes.append(
                    f"até {util.formatar_data(objetivo['data_alvo'], com_ano=True)}"
                    f" ({util.rotulo_contagem(objetivo['data_alvo'])})")
            ritmo = util.ritmo_necessario(
                objetivo["valor_atual"], objetivo["valor_alvo"],
                objetivo["data_alvo"])
            if ritmo and not objetivo["concluido"]:
                detalhes.append(ritmo)
            if materia:
                detalhes.append(materia["nome"])
            juntado = None
            if objetivo["unidade"] == "R$":
                juntado = banco.juntado_para_objetivo_centavos(
                    objetivo["id"])
                if juntado:
                    detalhes.append(
                        f"guardado nas finanças: "
                        f"{util.formatar_moeda_centavos(juntado)}")

            campo_marco = comp.campo_texto("Novo marco", expand=True)

            def adicionar_marco(e, oid=objetivo["id"], campo=campo_marco):
                if not (campo.value and campo.value.strip()):
                    comp.erro_campo(campo, "Escreva o marco.")
                    return
                banco.criar_marco(oid, campo.value)
                atualizar()
                comp.notificar(page, "Marco adicionado.")

            campo_marco.on_submit = adicionar_marco
            linhas_marcos = []
            for marco in marcos:
                def alternar_marco(e, mid=marco["id"]):
                    banco.alternar_marco(mid, bool(e.control.value))
                    atualizar()

                def excluir_marco(e, mid=marco["id"],
                                  titulo=marco["titulo"]):
                    comp.confirmar_exclusao(
                        page, f"o marco “{titulo}”",
                        lambda: (banco.excluir_marco(mid), atualizar()))
                linhas_marcos.append(ft.Row(controls=[
                    comp.caixa(f"Concluir marco {marco['titulo']}",
                               bool(marco["concluido"]), alternar_marco),
                    ft.Text(marco["titulo"], size=14, expand=True,
                            style=ft.TextStyle(
                                decoration=(
                                    ft.TextDecoration.LINE_THROUGH
                                    if marco["concluido"] else None))),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=20,
                                  width=48, height=48,
                                  tooltip="Excluir marco",
                                  icon_color=ft.Colors.ON_SURFACE_VARIANT,
                                  on_click=excluir_marco),
                ], spacing=2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER))

            def alternar_objetivo(e, oid=objetivo["id"]):
                banco.alternar_objetivo(oid, bool(e.control.value))
                atualizar()
                if e.control.value:
                    comp.notificar(page, "Objetivo concluído. Parabéns!")

            def pedir_excluir(e, o=objetivo):
                comp.confirmar_exclusao(
                    page, f"o objetivo “{o['titulo']}”",
                    lambda: (banco.excluir_objetivo(o["id"]), atualizar(),
                             comp.notificar(page, "Objetivo excluído.",
                                            ft.Icons.DELETE_OUTLINE)))

            controles.append(comp.cartao(ft.Column(controls=[
                ft.Row(controls=[
                    comp.anel_progresso(progresso, tamanho=62,
                                        cor=tema.ACENTO),
                    ft.Column(controls=[
                        ft.Text(objetivo["titulo"], size=16,
                                weight=ft.FontWeight.W_600,
                                style=ft.TextStyle(
                                    decoration=(
                                        ft.TextDecoration.LINE_THROUGH
                                        if objetivo["concluido"]
                                        else None))),
                        ft.Text("  •  ".join(detalhes), size=12.5,
                                color=ft.Colors.ON_SURFACE_VARIANT),
                    ], spacing=2, expand=True, tight=True),
                    comp.caixa(
                        f"Concluir objetivo {objetivo['titulo']}",
                        bool(objetivo["concluido"]), alternar_objetivo,
                        scale=1.2),
                    ft.PopupMenuButton(
                        icon=ft.Icons.MORE_VERT, tooltip="Opções",
                        width=48, height=48,
                        items=[
                            ft.PopupMenuItem(
                                content=ft.Text("Editar"),
                                icon=ft.Icons.EDIT_OUTLINED,
                                on_click=lambda e, o=objetivo:
                                abrir_editor_objetivo(page, banco, o,
                                                      atualizar)),
                            ft.PopupMenuItem(
                                content=ft.Text("Arquivar"),
                                icon=ft.Icons.ARCHIVE_OUTLINED,
                                on_click=lambda e, o=objetivo: (
                                    banco.atualizar_objetivo(
                                        o["id"], arquivado=True),
                                    atualizar(),
                                    comp.notificar(
                                        page, "Objetivo arquivado.",
                                        ft.Icons.ARCHIVE_OUTLINED))),
                            ft.PopupMenuItem(
                                content=ft.Text("Excluir"),
                                icon=ft.Icons.DELETE_OUTLINE,
                                on_click=pedir_excluir),
                        ]),
                ], spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                comp.barra_progresso(progresso, cor=tema.ACENTO),
                *linhas_marcos,
                ft.Row(controls=[
                    campo_marco,
                    ft.IconButton(ft.Icons.ADD_CIRCLE,
                                  tooltip="Adicionar marco",
                                  width=48, height=48,
                                  icon_color=ft.Colors.PRIMARY,
                                  on_click=adicionar_marco),
                ], spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                *([ft.Text(
                    "Última revisão: " + (
                        revisoes[0]["texto"] or
                        f"{revisoes[0]['tipo']} em "
                        f"{revisoes[0]['criado_em'][:10]}"),
                    size=12.5, italic=True,
                    color=ft.Colors.ON_SURFACE_VARIANT)]
                  if revisoes else []),
                ft.Row(controls=[
                    ft.OutlinedButton(
                        "Registrar progresso", icon=ft.Icons.TRENDING_UP,
                        height=50,
                        on_click=lambda e, o=objetivo:
                        _abrir_registrar_progresso(page, banco, o,
                                                   atualizar)),
                    ft.OutlinedButton(
                        "Revisar", icon=ft.Icons.RATE_REVIEW, height=50,
                        on_click=lambda e, o=objetivo:
                        _abrir_revisao_objetivo(page, banco, o, atualizar)),
                    *([ft.OutlinedButton(
                        "Guardar dinheiro", icon=ft.Icons.SAVINGS,
                        height=50,
                        on_click=lambda e: navegar("financas"))]
                      if objetivo["unidade"] == "R$" and navegar else []),
                ], wrap=True, spacing=8, run_spacing=8),
            ], spacing=10, tight=True)))
    return comp.tela(controles, spacing=14)


# ----------------------------------------------------------------- finanças
TIPOS_CONTA = [("corrente", "Conta corrente"), ("poupanca", "Poupança"),
               ("carteira", "Carteira/dinheiro"),
               ("investimento", "Investimento"), ("outra", "Outra")]
TIPOS_TRANSACAO = [("receita", "Receita"), ("despesa", "Despesa"),
                   ("transferencia", "Transferência")]


def abrir_editor_conta(page, banco, conta=None, atualizar=None):
    atualizar = atualizar or (lambda: None)
    estado = {"tipo": conta["tipo"] if conta else "corrente",
              "cor": conta["cor"] if conta else tema.CORES_MATERIA[2]}
    campo_nome = comp.campo_texto("Nome da conta",
                                  value=conta["nome"] if conta else "",
                                  autofocus=not conta)
    campo_saldo = comp.campo_texto(
        "Saldo inicial (R$)", keyboard_type=ft.KeyboardType.NUMBER,
        helper=ft.Text(
            "Quanto já tinha na conta antes dos lançamentos "
            "(pode ser 0 ou negativo).", size=12),
        value=util.formatar_numero(
            conta["saldo_inicial_centavos"] / 100) if conta else "0")
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        area.controls = [
            campo_nome, campo_saldo,
            ft.Column(controls=[
                comp.rotulo_campo("Tipo"),
                seletores.chips_escolha(
                    TIPOS_CONTA, estado["tipo"],
                    lambda v: (estado.update(tipo=v), redesenhar())),
            ], spacing=6, tight=True),
            ft.Column(controls=[
                comp.rotulo_campo("Cor"),
                comp.seletor_cor(
                    estado["cor"],
                    lambda c: (estado.update(cor=c), redesenhar())),
            ], spacing=6, tight=True),
        ]

    def salvar(e):
        if not (campo_nome.value and campo_nome.value.strip()):
            comp.erro_campo(campo_nome, "Dê um nome para a conta.")
            return
        try:
            saldo = util.parse_valor(campo_saldo.value or "0")
        except ValueError as erro:
            comp.erro_campo(campo_saldo, str(erro))
            return
        if conta:
            banco.atualizar_conta(
                conta["id"], nome=campo_nome.value.strip(),
                tipo=estado["tipo"], cor=estado["cor"],
                saldo_inicial_centavos=int(round(saldo * 100)))
            mensagem = "Conta atualizada."
        else:
            banco.criar_conta(campo_nome.value, estado["tipo"], saldo,
                              estado["cor"])
            mensagem = "Conta criada."
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    def pedir_excluir(e):
        comp.confirmar_exclusao(
            page, f"a conta “{conta['nome']}” (lançamentos ficam sem conta)",
            lambda: (banco.excluir_conta(conta["id"]),
                     comp.fechar_dialogo(page), atualizar(),
                     comp.notificar(page, "Conta excluída.",
                                    ft.Icons.DELETE_OUTLINE)))

    desenhar()
    acoes = []
    if conta:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page, "Editar conta" if conta else "Nova conta",
                 area, acoes)


def abrir_editor_transacao(page, banco, transacao=None, atualizar=None,
                           tipo_padrao: str = "despesa",
                           objetivo_padrao=None):
    atualizar = atualizar or (lambda: None)
    contas = banco.listar_contas()
    objetivos_financeiros = [o for o in banco.listar_objetivos()
                             if not o["concluido"]]
    estado = {
        "tipo": transacao["tipo"] if transacao else tipo_padrao,
        "data": util.parse_data(transacao["data"]) if transacao
                else date.today(),
    }
    campo_descricao = comp.campo_texto(
        "Descrição", value=transacao["descricao"] if transacao else "",
        autofocus=not transacao)
    campo_valor = comp.campo_texto(
        "Valor (R$)", keyboard_type=ft.KeyboardType.NUMBER,
        value=util.formatar_numero(transacao["valor_centavos"] / 100)
        if transacao else "")
    campo_categoria = comp.campo_texto(
        "Categoria", value=transacao["categoria"] if transacao else "")
    campo_conta = seletores.dropdown(
        "Conta", [("", "Sem conta")]
        + [(c["id"], c["nome"]) for c in contas],
        transacao["conta_id"] if transacao
        else (contas[0]["id"] if contas else None))
    campo_destino = seletores.dropdown(
        "Conta de destino", [("", "Escolher")]
        + [(c["id"], c["nome"]) for c in contas],
        transacao["conta_destino_id"] if transacao else None)
    campo_objetivo = seletores.dropdown(
        "Ligar a um objetivo (ex.: guardar para compra)",
        [("", "Nenhum")]
        + [(o["id"], o["titulo"]) for o in objetivos_financeiros],
        transacao["objetivo_id"] if transacao else objetivo_padrao)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        controles = [
            ft.Column(controls=[
                comp.rotulo_campo("Tipo"),
                seletores.chips_escolha(
                    TIPOS_TRANSACAO, estado["tipo"],
                    lambda v: (estado.update(tipo=v), redesenhar())),
            ], spacing=6, tight=True),
            campo_descricao, campo_valor,
            ft.Column(controls=[
                comp.rotulo_campo("Categorias rápidas"),
                ft.Row(controls=[
                    comp.chip_filtro(
                        categoria, campo_categoria.value == categoria,
                        lambda e, c=categoria: (
                            setattr(campo_categoria, "value", c),
                            redesenhar()))
                    for categoria in banco.categorias_financeiras()[:8]
                ], wrap=True, spacing=6, run_spacing=6),
            ], spacing=6, tight=True),
            campo_categoria,
            seletores.campo_visual(
                "Data",
                util.formatar_data(estado["data"], com_ano=True,
                                   longo=True),
                ft.Icons.CALENDAR_MONTH_OUTLINED,
                lambda e: seletores.abrir_data(
                    page, estado["data"],
                    lambda d: (estado.update(data=d or estado["data"]),
                               redesenhar()),
                    "Data do lançamento")),
            ft.Row(controls=[campo_conta], spacing=10),
        ]
        if not contas:
            controles.append(ft.Text(
                "Nenhuma conta cadastrada: o lançamento fica sem conta. "
                "Cadastre uma conta em Finanças para acompanhar o saldo.",
                size=13, color=ft.Colors.ON_SURFACE_VARIANT))
        if estado["tipo"] == "transferencia":
            if len(contas) < 2:
                controles.append(ft.Text(
                    "Transferência precisa de duas contas (origem e "
                    "destino). Cadastre outra conta antes.",
                    size=13, color=tema.VERMELHO))
            controles.append(ft.Row(controls=[campo_destino], spacing=10))
        controles.append(ft.Row(controls=[campo_objetivo], spacing=10))
        area.controls = controles

    def salvar(e):
        try:
            valor = util.parse_valor(campo_valor.value)
            if valor <= 0:
                raise ValueError("Informe um valor maior que zero.")
        except ValueError as erro:
            comp.erro_campo(campo_valor, str(erro))
            return
        conta_id = seletores.valor_dropdown(campo_conta)
        destino_id = (seletores.valor_dropdown(campo_destino)
                      if estado["tipo"] == "transferencia" else None)
        if estado["tipo"] == "transferencia" and (
                not conta_id or not destino_id or conta_id == destino_id):
            comp.notificar(page, "Transferência precisa de conta de "
                                 "origem e destino diferentes.",
                           ft.Icons.ERROR_OUTLINE)
            return
        dados = dict(
            tipo=estado["tipo"],
            descricao=(campo_descricao.value or "").strip(),
            categoria=(campo_categoria.value or "").strip() or "Outros",
            conta_id=conta_id, conta_destino_id=destino_id,
            objetivo_id=seletores.valor_dropdown(campo_objetivo))
        if transacao:
            banco.atualizar_transacao(
                transacao["id"],
                valor_centavos=int(round(valor * 100)),
                data=estado["data"], **dados)
            mensagem = "Lançamento atualizado."
        else:
            banco.criar_transacao(
                estado["tipo"], valor, data_transacao=estado["data"],
                descricao=dados["descricao"], categoria=dados["categoria"],
                conta_id=conta_id, conta_destino_id=destino_id,
                objetivo_id=dados["objetivo_id"])
            mensagem = "Lançamento salvo."
        # Objetivo financeiro ligado: valor_atual acompanha o guardado.
        if dados["objetivo_id"]:
            objetivo = banco.obter_objetivo(dados["objetivo_id"])
            if objetivo and objetivo["unidade"] == "R$":
                juntado = banco.juntado_para_objetivo_centavos(
                    dados["objetivo_id"])
                banco.registrar_progresso_objetivo(
                    dados["objetivo_id"], juntado / 100)
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, mensagem)

    def pedir_excluir(e):
        comp.confirmar_exclusao(
            page, "este lançamento",
            lambda: (banco.excluir_transacao(transacao["id"]),
                     comp.fechar_dialogo(page), atualizar(),
                     comp.notificar(page, "Lançamento excluído.",
                                    ft.Icons.DELETE_OUTLINE)))

    desenhar()
    acoes = []
    if transacao:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page,
                 "Editar lançamento" if transacao else "Novo lançamento",
                 area, acoes)


def _abrir_orcamento(page, banco, atualizar, categoria_padrao: str = ""):
    campo_categoria = comp.campo_texto("Categoria",
                                       value=categoria_padrao,
                                       autofocus=True)
    campo_limite = comp.campo_texto(
        "Limite mensal (R$)", keyboard_type=ft.KeyboardType.NUMBER)

    def salvar(e):
        if not (campo_categoria.value and campo_categoria.value.strip()):
            comp.erro_campo(campo_categoria, "Informe a categoria.")
            return
        try:
            limite = util.parse_valor(campo_limite.value)
            if limite < 0:
                raise ValueError("O limite não pode ser negativo.")
        except ValueError as erro:
            comp.erro_campo(campo_limite, str(erro))
            return
        banco.definir_orcamento(campo_categoria.value, limite)
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, "Orçamento salvo.")

    comp.dialogo(page, "Orçamento mensal por categoria",
                 ft.Column(controls=[campo_categoria, campo_limite],
                           spacing=12, tight=True), [
                     ft.TextButton(
                         "Cancelar", height=48,
                         on_click=lambda e: comp.fechar_dialogo(page)),
                     comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
                 ])


def tela_financas(page, banco, atualizar, estado=None,
                  navegar=None) -> ft.Column:
    estado = estado if estado is not None else {}
    hoje = date.today()
    estado.setdefault("mes", hoje.strftime("%Y-%m"))
    mes = estado["mes"]
    ano_mes, mes_num = (int(p) for p in mes.split("-"))
    resumo = banco.resumo_financeiro_mes(mes)
    contas = banco.listar_contas()
    transacoes = banco.listar_transacoes(mes)
    gastos = {g["categoria"]: g["total_centavos"]
              for g in banco.gastos_por_categoria(mes)}
    orcamentos = banco.listar_orcamentos()
    nome_contas = {c["id"]: c["nome"] for c in contas}
    objetivos_compra = [o for o in banco.listar_objetivos()
                        if o["unidade"] == "R$" and o["valor_alvo"]
                        and not o["concluido"]]

    def mudar_mes(delta):
        ano, m = ano_mes, mes_num + delta
        if m < 1:
            ano, m = ano - 1, 12
        elif m > 12:
            ano, m = ano + 1, 1
        estado["mes"] = f"{ano:04d}-{m:02d}"
        atualizar()

    def cartao_resumo(rotulo, centavos, icone, cor):
        return comp.cartao(ft.Row(controls=[
            comp.selo(icone, cor, 42),
            ft.Column(controls=[
                ft.Text(util.formatar_moeda_centavos(centavos), size=17,
                        weight=ft.FontWeight.BOLD),
                ft.Text(rotulo, size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=0, expand=True, tight=True),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            col={"xs": 12, "sm": 6, "lg": 3}, padding=14)

    def abrir_transferencia():
        if len(contas) < 2:
            comp.dialogo(
                page, "Transferência precisa de duas contas",
                ft.Text("Cadastre pelo menos duas contas (ex.: conta "
                        "corrente e poupança) para transferir entre "
                        "elas."),
                [ft.TextButton(
                    "Cancelar", height=48,
                    on_click=lambda e: comp.fechar_dialogo(page)),
                 comp.botao_primario(
                     "Nova conta", ft.Icons.ADD,
                     lambda e: (comp.fechar_dialogo(page),
                                abrir_editor_conta(page, banco, None,
                                                   atualizar)))])
            return
        abrir_editor_transacao(page, banco, None, atualizar,
                               "transferencia")

    controles = [
        comp.cabecalho(ft.Icons.ACCOUNT_BALANCE_WALLET, "Finanças",
                       "Contas, entradas, saídas e orçamento do mês.",
                       cor=tema.CORES_MATERIA[7]),
        ft.Row(controls=[
            ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Mês anterior",
                          width=48, height=48,
                          on_click=lambda e: mudar_mes(-1)),
            ft.Text(f"{util.MESES[mes_num - 1].capitalize()} de {ano_mes}",
                    size=18, weight=ft.FontWeight.W_600, expand=True,
                    text_align=ft.TextAlign.CENTER),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Próximo mês",
                          width=48, height=48,
                          on_click=lambda e: mudar_mes(1)),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.ResponsiveRow(controls=[
            cartao_resumo("Saldo total (contas)",
                          banco.saldo_total_centavos(),
                          ft.Icons.ACCOUNT_BALANCE, tema.CORES_MATERIA[0]),
            cartao_resumo("Receitas do mês", resumo["receitas_centavos"],
                          ft.Icons.TRENDING_UP, tema.VERDE_OK),
            cartao_resumo("Despesas do mês", resumo["despesas_centavos"],
                          ft.Icons.TRENDING_DOWN, tema.VERMELHO),
            cartao_resumo("Saldo do mês", resumo["saldo_mes_centavos"],
                          ft.Icons.SAVINGS, tema.ACENTO),
        ], spacing=12, run_spacing=12),
        ft.Row(controls=[
            comp.botao_primario(
                "Nova conta", ft.Icons.ACCOUNT_BALANCE_WALLET,
                lambda e: abrir_editor_conta(page, banco, None,
                                             atualizar)),
            ft.OutlinedButton(
                "Receita", icon=ft.Icons.ARROW_UPWARD, height=50,
                on_click=lambda e: abrir_editor_transacao(
                    page, banco, None, atualizar, "receita")),
            ft.OutlinedButton(
                "Despesa", icon=ft.Icons.ARROW_DOWNWARD, height=50,
                on_click=lambda e: abrir_editor_transacao(
                    page, banco, None, atualizar, "despesa")),
            ft.OutlinedButton(
                "Transferência", icon=ft.Icons.SWAP_HORIZ, height=50,
                on_click=lambda e: abrir_transferencia()),
        ], wrap=True, spacing=10, run_spacing=10),
    ]

    # Contas
    controles.append(comp.titulo_secao("Contas"))
    if not contas:
        controles.append(comp.estado_vazio(
            ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED,
            "Nenhuma conta ainda",
            "Cadastre sua conta/carteira para acompanhar o saldo.",
            "Criar conta",
            lambda e: abrir_editor_conta(page, banco, None, atualizar),
            templates=[
                ("Carteira", lambda e: (
                    banco.criar_conta("Carteira", "carteira"), atualizar())),
                ("Poupança", lambda e: (
                    banco.criar_conta("Poupança", "poupanca"), atualizar())),
            ]))
    else:
        itens = []
        for conta in contas:
            saldo = banco.saldo_conta_centavos(conta["id"])
            itens.append(comp.item_lista(
                conta["nome"],
                f"{dict(TIPOS_CONTA).get(conta['tipo'], conta['tipo'])} • "
                f"saldo inicial "
                f"{util.formatar_moeda_centavos(conta['saldo_inicial_centavos'])}",
                icone=ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED,
                cor=conta["cor"],
                trailing=ft.Row(controls=[
                    ft.Text(util.formatar_moeda_centavos(saldo),
                            size=15, weight=ft.FontWeight.W_600,
                            color=tema.VERMELHO if saldo < 0 else None),
                    ft.IconButton(
                        ft.Icons.EDIT, tooltip="Editar conta",
                        width=48, height=48,
                        icon_color=ft.Colors.ON_SURFACE_VARIANT,
                        on_click=lambda e, c=conta: abrir_editor_conta(
                            page, banco, c, atualizar)),
                ], spacing=0, tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
                on_click=lambda e, c=conta: abrir_editor_conta(
                    page, banco, c, atualizar)))
        controles.append(comp.lista_itens(itens))

    # Quanto juntou / falta para objetivo de compra
    if objetivos_compra:
        controles.append(comp.titulo_secao("Guardando para objetivos"))
        for objetivo in objetivos_compra:
            juntado = banco.juntado_para_objetivo_centavos(objetivo["id"])
            alvo_centavos = int(round(objetivo["valor_alvo"] * 100))
            falta = max(0, alvo_centavos - juntado)
            controles.append(comp.cartao(ft.Column(controls=[
                ft.Row(controls=[
                    comp.selo(ft.Icons.SAVINGS, tema.ACENTO, 42),
                    ft.Column(controls=[
                        ft.Text(objetivo["titulo"], size=15.5,
                                weight=ft.FontWeight.W_600),
                        ft.Text(
                            f"Juntou {util.formatar_moeda_centavos(juntado)}"
                            f" de {util.formatar_moeda_centavos(alvo_centavos)}"
                            f" • faltam {util.formatar_moeda_centavos(falta)}",
                            size=12.5,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                    ], spacing=1, expand=True, tight=True),
                    ft.TextButton(
                        "Guardar", icon=ft.Icons.ADD, height=48,
                        on_click=lambda e, oid=objetivo["id"]:
                        abrir_editor_transacao(page, banco, None, atualizar,
                                               "receita", oid)),
                ], spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                comp.barra_progresso(
                    juntado / alvo_centavos if alvo_centavos else 0,
                    cor=tema.ACENTO),
            ], spacing=10, tight=True)))

    # Orçamento mensal
    controles.append(ft.Row(controls=[
        ft.Text("ORÇAMENTO DO MÊS", size=13, weight=ft.FontWeight.BOLD,
                color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
        ft.TextButton("Definir orçamento", icon=ft.Icons.ADD, height=48,
                      on_click=lambda e: _abrir_orcamento(
                          page, banco, atualizar)),
    ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
    if not orcamentos and not gastos:
        controles.append(ft.Text(
            "Sem gastos nem orçamento neste mês ainda.", size=13.5,
            italic=True, color=ft.Colors.ON_SURFACE_VARIANT))
    linhas_orcamento = []
    categorias_orcadas = set()
    for orcamento in orcamentos:
        categoria = orcamento["categoria"]
        categorias_orcadas.add(categoria)
        gasto = gastos.get(categoria, 0)
        limite = orcamento["limite_centavos"]
        estourou = limite > 0 and gasto > limite
        linhas_orcamento.append(ft.Column(controls=[
            ft.Row(controls=[
                ft.Text(categoria, size=14.5, weight=ft.FontWeight.W_600,
                        expand=True),
                ft.Text(f"{util.formatar_moeda_centavos(gasto)} de "
                        f"{util.formatar_moeda_centavos(limite)}",
                        size=13,
                        color=tema.VERMELHO if estourou
                        else ft.Colors.ON_SURFACE_VARIANT),
                ft.IconButton(
                    ft.Icons.DELETE_OUTLINE, icon_size=20,
                    width=48, height=48,
                    tooltip="Excluir orçamento",
                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                    on_click=lambda e, oid=orcamento["id"],
                    cat=categoria: comp.confirmar_exclusao(
                        page, f"o orçamento de “{cat}”",
                        lambda: (banco.excluir_orcamento(oid),
                                 atualizar()))),
            ], spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
            comp.barra_progresso(gasto / limite if limite else 0,
                                 cor=tema.VERMELHO if estourou
                                 else tema.CORES_MATERIA[7]),
        ], spacing=4, tight=True))
    for categoria, gasto in gastos.items():
        if categoria in categorias_orcadas:
            continue
        linhas_orcamento.append(ft.Row(controls=[
            ft.Text(categoria, size=14.5, expand=True),
            ft.Text(util.formatar_moeda_centavos(gasto), size=13,
                    color=ft.Colors.ON_SURFACE_VARIANT),
            ft.TextButton("Orçar", height=48,
                          on_click=lambda e, c=categoria:
                          _abrir_orcamento(page, banco, atualizar, c)),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER))
    if linhas_orcamento:
        controles.append(comp.cartao(
            ft.Column(controls=linhas_orcamento, spacing=12, tight=True)))

    # Lançamentos do mês
    controles.append(comp.titulo_secao(
        f"Lançamentos ({len(transacoes)})"))
    if not transacoes:
        controles.append(comp.estado_vazio(
            ft.Icons.RECEIPT_LONG, "Nada lançado neste mês",
            "Registre receitas e despesas para enxergar para onde o "
            "dinheiro vai."))
    icones_tipo = {"receita": (ft.Icons.ARROW_UPWARD, tema.VERDE_OK, "+"),
                   "despesa": (ft.Icons.ARROW_DOWNWARD, tema.VERMELHO, "−"),
                   "transferencia": (ft.Icons.SWAP_HORIZ,
                                     tema.cor_texto(
                                         tema.CORES_MATERIA[0], page),
                                     "")}
    estado.setdefault("limite_lancamentos", 50)
    for transacao in transacoes[:estado["limite_lancamentos"]]:
        icone, cor, sinal = icones_tipo[transacao["tipo"]]
        detalhes = [transacao["categoria"],
                    util.formatar_data(transacao["data"])]
        if transacao["conta_id"] in nome_contas:
            detalhes.append(nome_contas[transacao["conta_id"]])
        if transacao["tipo"] == "transferencia" and \
                transacao["conta_destino_id"] in nome_contas:
            detalhes.append(f"→ {nome_contas[transacao['conta_destino_id']]}")
        def pedir_excluir_lancamento(e, t=transacao):
            comp.confirmar_exclusao(
                page, "este lançamento",
                lambda: (banco.excluir_transacao(t["id"]), atualizar(),
                         comp.notificar(page, "Lançamento excluído.",
                                        ft.Icons.DELETE_OUTLINE)))

        controles.append(comp.cartao(ft.Row(controls=[
            comp.selo(icone, cor, 42),
            ft.Column(controls=[
                ft.Text(transacao["descricao"] or transacao["categoria"],
                        size=15, weight=ft.FontWeight.W_600),
                ft.Text("  •  ".join(detalhes), size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=1, expand=True, tight=True),
            ft.Text(f"{sinal} {util.formatar_moeda_centavos(transacao['valor_centavos'])}",
                    size=15, weight=ft.FontWeight.W_600, color=cor),
            ft.IconButton(
                ft.Icons.EDIT, tooltip="Editar lançamento",
                width=48, height=48,
                icon_color=ft.Colors.ON_SURFACE_VARIANT,
                on_click=lambda e, t=transacao: abrir_editor_transacao(
                    page, banco, t, atualizar)),
            ft.IconButton(
                ft.Icons.DELETE_OUTLINE, tooltip="Excluir lançamento",
                width=48, height=48,
                icon_color=ft.Colors.ON_SURFACE_VARIANT,
                on_click=pedir_excluir_lancamento),
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=12,
            on_click=lambda e, t=transacao: abrir_editor_transacao(
                page, banco, t, atualizar)))
    if len(transacoes) > estado["limite_lancamentos"]:
        restantes = len(transacoes) - estado["limite_lancamentos"]
        controles.append(ft.TextButton(
            f"Mostrar mais lançamentos ({restantes} restante(s))",
            icon=ft.Icons.EXPAND_MORE, height=48,
            on_click=lambda e: (
                estado.update(
                    limite_lancamentos=estado["limite_lancamentos"] + 50),
                atualizar())))
    return comp.tela(controles, spacing=14)


# -------------------------------------------------------------------- humor
HUMOR = [
    (1, "Muito mal", "SENTIMENT_VERY_DISSATISFIED", "#F48771"),
    (2, "Mal", "SENTIMENT_DISSATISFIED", "#CE9178"),
    (3, "Neutro", "SENTIMENT_NEUTRAL", "#DCDCAA"),
    (4, "Bem", "SENTIMENT_SATISFIED", "#B5CEA8"),
    (5, "Ótimo", "SENTIMENT_VERY_SATISFIED", "#4EC9B0"),
]


def _abrir_registro_humor(page, banco, dia: date, atualizar):
    existente = banco.humor_do_dia(dia)
    estado = {"nota": existente["nota"] if existente else 3,
              "energia": existente["energia"] if existente else None}
    campo_texto = comp.campo_texto(
        "Nota do dia (opcional)",
        value=existente["texto"] if existente else "",
        multiline=True, min_lines=2, max_lines=4)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        area.controls = [
            ft.Row(controls=[
                ft.Column(controls=[
                    ft.IconButton(
                        getattr(ft.Icons, icone), tooltip=rotulo,
                        width=48, height=48,
                        icon_size=34, icon_color=cor,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH
                        if estado["nota"] == nota else None,
                        on_click=lambda e, n=nota: (
                            estado.update(nota=n), redesenhar())),
                    ft.Text(rotulo, size=11,
                            text_align=ft.TextAlign.CENTER,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=2, tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER)
                for nota, rotulo, icone, cor in HUMOR
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            campo_texto,
            ft.Column(controls=[
                comp.rotulo_campo("Energia (opcional)"),
                seletores.chips_escolha(
                    [(None, "—")] + [(i, str(i)) for i in range(1, 6)],
                    estado["energia"],
                    lambda v: (estado.update(energia=v), redesenhar())),
            ], spacing=6, tight=True),
        ]

    def salvar(e):
        banco.registrar_humor(estado["nota"], campo_texto.value or "",
                              dia, estado["energia"])
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, "Humor registrado.")

    def excluir(e):
        comp.confirmar_exclusao(
            page, f"o registro de {util.formatar_data(dia)}",
            lambda: (banco.excluir_humor(dia), comp.fechar_dialogo(page),
                     atualizar()))

    desenhar()
    acoes = []
    if existente:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   on_click=excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(
        page,
        f"Como você está? ({util.formatar_data(dia, com_ano=True)})",
        area, acoes)


def tela_humor(page, banco, atualizar, estado=None) -> ft.Column:
    estado = estado if estado is not None else {}
    hoje = date.today()
    estado.setdefault("ano", hoje.year)
    estado.setdefault("mes", hoje.month)
    ano, mes = estado["ano"], estado["mes"]
    registros = banco.humor_do_mes(ano, mes)
    cores = {nota: cor for nota, _, _, cor in HUMOR}
    rotulos = {nota: rotulo for nota, rotulo, _, _ in HUMOR}

    def mudar_mes(delta):
        a, m = ano, mes + delta
        if m < 1:
            a, m = a - 1, 12
        elif m > 12:
            a, m = a + 1, 1
        estado.update(ano=a, mes=m)
        atualizar()

    grade = [ft.Row(controls=[
        ft.Text(d.upper(), expand=True, text_align=ft.TextAlign.CENTER,
                size=12, weight=ft.FontWeight.BOLD,
                color=ft.Colors.ON_SURFACE_VARIANT)
        for d in util.DIAS_SEMANA])]
    for semana in _calendar.monthcalendar(ano, mes):
        celulas = []
        for dia_num in semana:
            if dia_num == 0:
                celulas.append(ft.Container(expand=True, height=54))
                continue
            data_celula = date(ano, mes, dia_num)
            registro = registros.get(dia_num)
            celulas.append(ft.Container(
                expand=True, height=54, border_radius=tema.RAIO,
                bgcolor=cores[registro["nota"]] if registro else None,
                border=(ft.Border.all(2, tema.PRIMARIA)
                        if data_celula == hoje else None),
                alignment=ft.Alignment.CENTER, ink=True,
                tooltip=(f"{dia_num}: {rotulos[registro['nota']]}"
                         if registro else f"{dia_num}: registrar"),
                on_click=lambda e, d=data_celula: _abrir_registro_humor(
                    page, banco, d, atualizar),
                content=ft.Text(
                    str(dia_num), size=16,
                    weight=ft.FontWeight.BOLD if data_celula == hoje
                    else ft.FontWeight.W_500,
                    color="#1E1E1E" if registro else None),
            ))
        grade.append(ft.Row(controls=celulas, spacing=6))

    media = (sum(r["nota"] for r in registros.values()) / len(registros)
             if registros else None)
    controles = [
        comp.cabecalho(ft.Icons.MOOD, "Humor",
                       "Nota do dia em 10 segundos, calendário com cores.",
                       cor=tema.CORES_MATERIA[4]),
        ft.Row(controls=[
            comp.botao_primario(
                "Registrar hoje", ft.Icons.EMOJI_EMOTIONS,
                lambda e: _abrir_registro_humor(page, banco, hoje,
                                                atualizar)),
        ]),
        ft.Row(controls=[
            ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Mês anterior",
                          width=48, height=48,
                          on_click=lambda e: mudar_mes(-1)),
            ft.Text(f"{util.MESES[mes - 1].capitalize()} de {ano}",
                    size=18, weight=ft.FontWeight.W_600, expand=True,
                    text_align=ft.TextAlign.CENTER),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Próximo mês",
                          width=48, height=48,
                          on_click=lambda e: mudar_mes(1)),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
        comp.cartao(ft.Column(controls=grade, spacing=8, tight=True)),
        ft.Row(controls=[
            ft.Row(controls=[comp.pontinho(cor, 12),
                              ft.Text(rotulo, size=12)], spacing=5)
            for _, rotulo, _, cor in HUMOR
        ], wrap=True, spacing=14, run_spacing=6),
    ]
    if media is not None:
        controles.append(comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.SHOW_CHART, tema.CORES_MATERIA[4], 42),
            ft.Text(f"Média do mês: {media:.1f} de 5 "
                    f"({len(registros)} dia(s) registrado(s))",
                    size=15, weight=ft.FontWeight.W_600, expand=True),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)))
    else:
        controles.append(comp.estado_vazio(
            ft.Icons.MOOD, "Nenhum registro neste mês",
            "Toque num dia do calendário ou em “Registrar hoje”."))
    recentes = [r for r in banco.listar_humor(14) if r["texto"]]
    if recentes:
        controles.append(comp.titulo_secao("Notas recentes"))
        for registro in reversed(recentes[-5:]):
            controles.append(comp.cartao(ft.Row(controls=[
                comp.pontinho(cores[registro["nota"]], 14),
                ft.Column(controls=[
                    ft.Text(
                        f"{util.formatar_data(registro['data'])} • "
                        f"{rotulos[registro['nota']]}",
                        size=13, weight=ft.FontWeight.W_600),
                    ft.Text(registro["texto"], size=14),
                ], spacing=1, expand=True, tight=True),
            ], spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=12))
    return comp.tela(controles, spacing=14)


# -------------------------------------------------------------- aniversários
def abrir_editor_aniversario(page, banco, aniversario=None, atualizar=None,
                             servico=None):
    atualizar = atualizar or (lambda: None)
    hoje = date.today()
    estado = {
        "dia": aniversario["dia"] if aniversario else hoje.day,
        "mes": aniversario["mes"] if aniversario else hoje.month,
        "ano": aniversario["ano"] if aniversario else None,
        "lembrete": aniversario["lembrete_dias_antes"]
                    if aniversario else 1,
    }
    campo_nome = comp.campo_texto(
        "Nome da pessoa", value=aniversario["nome"] if aniversario else "",
        autofocus=not aniversario)
    campo_relacao = comp.campo_texto(
        "Relação (mãe, amigo, colega…)",
        value=aniversario["relacao"] if aniversario else "")
    campo_notas = comp.campo_texto(
        "Notas (presente, ideia…)",
        value=aniversario["notas"] if aniversario else "",
        multiline=True, min_lines=2, max_lines=4)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        texto_data = f"{estado['dia']:02d} de {util.MESES[estado['mes'] - 1]}"
        if estado["ano"]:
            texto_data += f" de {estado['ano']}"
        area.controls = [
            campo_nome, campo_relacao,
            seletores.campo_visual(
                "Data de nascimento", texto_data, ft.Icons.CAKE_OUTLINED,
                lambda e: seletores.abrir_dia_mes_ano(
                    page, estado["dia"], estado["mes"], estado["ano"],
                    lambda d, m, a: (estado.update(dia=d, mes=m, ano=a),
                                     redesenhar()))),
            ft.Column(controls=[
                comp.rotulo_campo("Avisar"),
                seletores.chips_escolha(
                    [(0, "No dia"), (1, "1 dia antes"),
                     (3, "3 dias antes"), (7, "1 semana antes")],
                    estado["lembrete"],
                    lambda v: (estado.update(lembrete=v), redesenhar())),
            ], spacing=6, tight=True),
            campo_notas,
        ]

    def salvar(e):
        if not (campo_nome.value and campo_nome.value.strip()):
            comp.erro_campo(campo_nome, "Informe o nome da pessoa.")
            return
        try:
            if aniversario:
                banco.atualizar_aniversario(
                    aniversario["id"], nome=campo_nome.value.strip(),
                    dia=estado["dia"], mes=estado["mes"], ano=estado["ano"],
                    relacao=campo_relacao.value or "",
                    lembrete_dias_antes=estado["lembrete"],
                    notas=campo_notas.value or "")
            else:
                banco.criar_aniversario(
                    campo_nome.value, estado["dia"], estado["mes"],
                    estado["ano"], campo_relacao.value or "",
                    estado["lembrete"], campo_notas.value or "")
        except ValueError:
            comp.notificar(page, "Data inválida para esse mês.",
                           ft.Icons.ERROR_OUTLINE)
            return
        if servico:
            servico.reagendar_tudo()
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, "Aniversário salvo.")

    def pedir_excluir(e):
        def excluir():
            banco.excluir_aniversario(aniversario["id"])
            if servico:
                servico.cancelar_lembrete("aniversario",
                                          aniversario["id"])
            comp.fechar_dialogo(page)
            atualizar()
            comp.notificar(page, "Aniversário excluído.",
                           ft.Icons.DELETE_OUTLINE)
        comp.confirmar_exclusao(
            page, f"o aniversário de “{aniversario['nome']}”", excluir)

    desenhar()
    acoes = []
    if aniversario:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page,
                 "Editar aniversário" if aniversario else "Novo aniversário",
                 area, acoes)


def tela_aniversarios(page, banco, atualizar, servico=None) -> ft.Column:
    proximos = banco.proximos_aniversarios(limite=100)
    controles = [
        comp.cabecalho(ft.Icons.CAKE, "Aniversários",
                       "Contagem regressiva e lembrete antecipado.",
                       cor=tema.CORES_MATERIA[1]),
        ft.Row(controls=[
            comp.botao_primario(
                "Novo aniversário", ft.Icons.ADD,
                lambda e: abrir_editor_aniversario(page, banco, None,
                                                   atualizar, servico)),
        ]),
    ]
    if not proximos:
        controles.append(comp.estado_vazio(
            ft.Icons.CAKE_OUTLINED, "Nenhum aniversário ainda",
            "Cadastre as datas importantes e nunca seja pego de surpresa.",
            "Cadastrar aniversário",
            lambda e: abrir_editor_aniversario(page, banco, None,
                                               atualizar, servico)))
        return comp.tela(controles, spacing=14)
    for item in proximos:
        aniversario, quando, faltam = (item["aniversario"], item["data"],
                                       item["faltam_dias"])
        if faltam == 0:
            contagem, cor = "É hoje!", tema.VERDE_OK
        elif faltam == 1:
            contagem, cor = "Amanhã", tema.ACENTO
        else:
            contagem, cor = (f"em {faltam} dias",
                         tema.cor_texto(tema.CORES_MATERIA[1], page))
        detalhes = [util.formatar_data(quando, com_ano=True, longo=True)]
        if aniversario["ano"]:
            detalhes.append(f"faz {quando.year - aniversario['ano']} anos")
        if aniversario["relacao"]:
            detalhes.append(aniversario["relacao"])
        if aniversario["notas"]:
            detalhes.append(aniversario["notas"])
        controles.append(comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.CAKE, cor, 46),
            ft.Column(controls=[
                ft.Text(aniversario["nome"], size=16,
                        weight=ft.FontWeight.W_600),
                ft.Text("  •  ".join(detalhes), size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=1, expand=True, tight=True),
            ft.Text(contagem, size=15, weight=ft.FontWeight.BOLD, color=cor),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=14,
            on_click=lambda e, a=aniversario: abrir_editor_aniversario(
                page, banco, a, atualizar, servico)))
    return comp.tela(controles, spacing=14)


# -------------------------------------------------------------- vencimentos
TIPOS_VENCIMENTO = [
    ("medicamento", "Medicamento", "MEDICATION"),
    ("documento", "Documento", "BADGE_OUTLINED"),
    ("item", "Item/garantia", "INVENTORY_2_OUTLINED"),
    ("outro", "Outro", "HEALTH_AND_SAFETY_OUTLINED"),
]
RECORRENCIAS_VENCIMENTO = [("nenhuma", "Não repete"),
                           ("semanal", "Semanal"), ("mensal", "Mensal"),
                           ("anual", "Anual")]


def abrir_editor_vencimento(page, banco, vencimento=None, atualizar=None,
                            servico=None):
    atualizar = atualizar or (lambda: None)
    estado = {
        "tipo": vencimento["tipo"] if vencimento else "item",
        "vence_em": util.parse_data(vencimento["vence_em"])
                    if vencimento else date.today() + timedelta(days=30),
        "lembrete": vencimento["lembrete_dias_antes"] if vencimento else 7,
        "recorrencia": vencimento["recorrencia"] if vencimento
                       else "nenhuma",
    }
    campo_titulo = comp.campo_texto(
        "O que vence?", value=vencimento["titulo"] if vencimento else "",
        autofocus=not vencimento)
    campo_descricao = comp.campo_texto(
        "Descrição (opcional)",
        value=vencimento["descricao"] if vencimento else "",
        multiline=True, min_lines=2, max_lines=4)
    area = ft.Column(spacing=14, tight=True)

    def redesenhar():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def desenhar():
        area.controls = [
            campo_titulo,
            ft.Column(controls=[
                comp.rotulo_campo("Tipo"),
                seletores.chips_escolha(
                    [(valor, rotulo) for valor, rotulo, _ in
                     TIPOS_VENCIMENTO],
                    estado["tipo"],
                    lambda v: (estado.update(tipo=v), redesenhar())),
            ], spacing=6, tight=True),
            campo_descricao,
            seletores.campo_visual(
                "Vence em",
                util.formatar_data(estado["vence_em"], com_ano=True,
                                   longo=True),
                ft.Icons.EVENT_OUTLINED,
                lambda e: seletores.abrir_data(
                    page, estado["vence_em"],
                    lambda d: (estado.update(
                        vence_em=d or estado["vence_em"]), redesenhar()),
                    "Data de vencimento")),
            ft.Column(controls=[
                comp.rotulo_campo("Avisar"),
                seletores.chips_escolha(
                    [(0, "No dia"), (1, "1 dia antes"),
                     (7, "7 dias antes"), (30, "30 dias antes")],
                    estado["lembrete"],
                    lambda v: (estado.update(lembrete=v), redesenhar())),
            ], spacing=6, tight=True),
            ft.Column(controls=[
                comp.rotulo_campo("Renovação"),
                seletores.chips_escolha(
                    RECORRENCIAS_VENCIMENTO, estado["recorrencia"],
                    lambda v: (estado.update(recorrencia=v), redesenhar())),
            ], spacing=6, tight=True),
        ]

    def salvar(e):
        if not (campo_titulo.value and campo_titulo.value.strip()):
            comp.erro_campo(campo_titulo, "Informe o que vence.")
            return
        dados = dict(tipo=estado["tipo"],
                     descricao=campo_descricao.value or "",
                     vence_em=estado["vence_em"],
                     lembrete_dias_antes=estado["lembrete"],
                     recorrencia=estado["recorrencia"])
        if vencimento:
            banco.atualizar_vencimento(vencimento["id"],
                                       titulo=campo_titulo.value.strip(),
                                       **dados)
        else:
            banco.criar_vencimento(campo_titulo.value, estado["vence_em"],
                                   tipo=estado["tipo"],
                                   descricao=dados["descricao"],
                                   lembrete_dias_antes=estado["lembrete"],
                                   recorrencia=estado["recorrencia"])
        if servico:
            servico.reagendar_tudo()
        comp.fechar_dialogo(page)
        atualizar()
        comp.notificar(page, "Vencimento salvo.")

    def pedir_excluir(e):
        def excluir():
            banco.excluir_vencimento(vencimento["id"])
            if servico:
                servico.cancelar_lembrete("vencimento", vencimento["id"])
            comp.fechar_dialogo(page)
            atualizar()
            comp.notificar(page, "Vencimento excluído.",
                           ft.Icons.DELETE_OUTLINE)
        comp.confirmar_exclusao(
            page, f"o vencimento “{vencimento['titulo']}”", excluir)

    desenhar()
    acoes = []
    if vencimento:
        acoes.append(ft.TextButton("Excluir", icon=ft.Icons.DELETE_OUTLINE,
                                   height=48, on_click=pedir_excluir))
    acoes += [
        ft.TextButton("Cancelar", height=48,
                      on_click=lambda e: comp.fechar_dialogo(page)),
        comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
    ]
    comp.dialogo(page,
                 "Editar vencimento" if vencimento else "Novo vencimento",
                 area, acoes)


def tela_vencimentos(page, banco, atualizar, servico=None) -> ft.Column:
    hoje = date.today()
    vencimentos = banco.listar_vencimentos()
    icones = {valor: icone for valor, _, icone in TIPOS_VENCIMENTO}
    rotulos = {valor: rotulo for valor, rotulo, _ in TIPOS_VENCIMENTO}
    controles = [
        comp.cabecalho(ft.Icons.HEALTH_AND_SAFETY, "Vencimentos",
                       "Medicamentos, documentos e itens com prazo.",
                       cor=tema.VERMELHO),
        ft.Row(controls=[
            comp.botao_primario(
                "Novo vencimento", ft.Icons.ADD,
                lambda e: abrir_editor_vencimento(page, banco, None,
                                                  atualizar, servico)),
        ]),
    ]
    if not vencimentos:
        controles.append(comp.estado_vazio(
            ft.Icons.HEALTH_AND_SAFETY_OUTLINED, "Nada vencendo",
            "Cadastre remédio, documento ou garantia e receba aviso "
            "antes do prazo.",
            "Cadastrar vencimento",
            lambda e: abrir_editor_vencimento(page, banco, None,
                                              atualizar, servico)))
        return comp.tela(controles, spacing=14)

    grupos = {"Vencidos": [], "Próximos 30 dias": [], "Mais tarde": []}
    for vencimento in vencimentos:
        vence = util.parse_data(vencimento["vence_em"])
        if vence is None:
            continue
        if vence < hoje:
            grupos["Vencidos"].append(vencimento)
        elif vence <= hoje + timedelta(days=30):
            grupos["Próximos 30 dias"].append(vencimento)
        else:
            grupos["Mais tarde"].append(vencimento)
    for titulo_grupo, itens in grupos.items():
        if not itens:
            continue
        controles.append(comp.titulo_secao(titulo_grupo))
        for vencimento in itens:
            vence = util.parse_data(vencimento["vence_em"])
            faltam = (vence - hoje).days
            cor = (tema.VERMELHO if faltam < 0
                   else tema.ACENTO if faltam <= 7
                   else tema.cor_texto(tema.CORES_MATERIA[2], page))
            detalhes = [rotulos.get(vencimento["tipo"], "Item"),
                        util.formatar_data(vence, com_ano=True)]
            if vencimento["descricao"]:
                detalhes.append(vencimento["descricao"])
            if vencimento["recorrencia"] != "nenhuma":
                detalhes.append(
                    f"renova {dict(RECORRENCIAS_VENCIMENTO).get(vencimento['recorrencia'], '')}")

            def renovar(e, vid=vencimento["id"]):
                novo = banco.renovar_vencimento(vid)
                if servico:
                    servico.reagendar_tudo()
                atualizar()
                comp.notificar(
                    page, f"Renovado para {util.formatar_data(novo, com_ano=True)}.")

            def arquivar(e, vid=vencimento["id"]):
                banco.atualizar_vencimento(vid, arquivado=True)
                if servico:
                    servico.cancelar_lembrete("vencimento", vid)
                atualizar()
                comp.notificar(page, "Vencimento arquivado.",
                               ft.Icons.ARCHIVE_OUTLINED)

            def pedir_excluir(e, v=vencimento):
                def excluir():
                    banco.excluir_vencimento(v["id"])
                    if servico:
                        servico.cancelar_lembrete("vencimento", v["id"])
                    atualizar()
                    comp.notificar(page, "Vencimento excluído.",
                                   ft.Icons.DELETE_OUTLINE)
                comp.confirmar_exclusao(
                    page, f"o vencimento “{v['titulo']}”", excluir)

            controles.append(comp.cartao(ft.Column(controls=[
                ft.Row(controls=[
                    comp.selo(
                        getattr(ft.Icons, icones.get(vencimento["tipo"],
                                                     "INVENTORY_2_OUTLINED")),
                        cor, 46),
                    ft.Column(controls=[
                        ft.Text(vencimento["titulo"], size=16,
                                weight=ft.FontWeight.W_600),
                        ft.Text("  •  ".join(detalhes), size=12.5,
                                color=ft.Colors.ON_SURFACE_VARIANT),
                    ], spacing=1, expand=True, tight=True),
                    ft.Text(util.rotulo_contagem(vence, hoje), size=14,
                            weight=ft.FontWeight.BOLD, color=cor),
                    ft.PopupMenuButton(
                        icon=ft.Icons.MORE_VERT, tooltip="Opções",
                        width=48, height=48,
                        items=[
                            ft.PopupMenuItem(
                                content=ft.Text("Editar"),
                                icon=ft.Icons.EDIT_OUTLINED,
                                on_click=lambda e, v=vencimento:
                                abrir_editor_vencimento(
                                    page, banco, v, atualizar, servico)),
                            ft.PopupMenuItem(
                                content=ft.Text("Arquivar"),
                                icon=ft.Icons.ARCHIVE_OUTLINED,
                                on_click=arquivar),
                            ft.PopupMenuItem(
                                content=ft.Text("Excluir"),
                                icon=ft.Icons.DELETE_OUTLINE,
                                on_click=pedir_excluir),
                        ]),
                ], spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row(controls=[
                    ft.OutlinedButton("Renovar", icon=ft.Icons.AUTORENEW,
                                      height=50, on_click=renovar),
                ], wrap=True, spacing=8, run_spacing=8),
            ], spacing=10, tight=True)))
    return comp.tela(controles, spacing=14)
