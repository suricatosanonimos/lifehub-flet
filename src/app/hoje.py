"""Tela Hoje (fase 2): saudação/data, faixa da semana, tarefas de
hoje/atrasadas, compromissos, hábitos com check, meta de foco,
revisão de cartões vencidos, sequência, clima (Open-Meteo com cache)
e atalhos. Responde "o que faço agora?" numa tela só.
"""

import threading
from datetime import date, timedelta

import flet as ft

from app import clima, componentes as comp, estatisticas
from app import tarefas as mod_tarefas
from app import tema, util
from app.agenda import abrir_editor_evento


def _cartao_clima(page, banco, navegar, atualizar, estado,
                  ainda_hoje=None):
    if banco.obter_config(clima.CHAVE_ATIVO, "1") == "0":
        return None
    cidade = banco.obter_config(clima.CHAVE_CIDADE, "").strip()
    cache = clima.ler_cache(banco)
    if not cidade and not cache:
        return comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.WB_SUNNY, tema.CORES_MATERIA[4], 42),
            ft.Column(controls=[
                ft.Text("Clima no Hoje", size=15,
                        weight=ft.FontWeight.W_600),
                ft.Text("Informe sua cidade para ver a previsão aqui "
                        "(sem localização, sem permissão).",
                        size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=1, expand=True, tight=True),
            ft.Icon(ft.Icons.CHEVRON_RIGHT,
                    color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=14, on_click=lambda e: navegar("config_hoje"))
    # Atualiza em segundo plano uma vez por abertura do app; a tela
    # mostra o cache enquanto isso (offline continua mostrando cache).
    if cidade and not estado.get("clima_tentou"):
        estado["clima_tentou"] = True

        def buscar():
            try:
                novo = clima.atualizar(banco)
                # Só redesenha se a pessoa ainda estiver no Hoje e a
                # sessão viva — nunca redesenha a tela errada.
                if novo and atualizar and \
                        (ainda_hoje is None or ainda_hoje()):
                    atualizar()
            except Exception:
                pass
        threading.Thread(target=buscar, daemon=True).start()
    if not cache:
        return comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.CLOUD_SYNC, tema.CORES_MATERIA[5], 42),
            ft.Text(f"Buscando o clima de {cidade}…", size=14,
                    expand=True),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=14)
    icone = getattr(ft.Icons, cache.get("icone", "CLOUD"), ft.Icons.CLOUD)
    temperatura = cache.get("temperatura")
    detalhes = [cache.get("descricao", "")]
    if cache.get("minima") is not None and cache.get("maxima") is not None:
        detalhes.append(
            f"{round(cache['minima'])}° – {round(cache['maxima'])}°")
    if cache.get("chuva_prob") is not None:
        detalhes.append(f"chuva {round(cache['chuva_prob'])}%")
    atualizado = (cache.get("atualizado_em") or "")[11:16]
    if atualizado:
        detalhes.append(f"atualizado às {atualizado}")
    return comp.cartao(ft.Row(controls=[
        comp.selo(icone, tema.CORES_MATERIA[5], 46),
        ft.Column(controls=[
            ft.Text(
                f"{round(temperatura)}°C em {cache['cidade']}"
                if temperatura is not None else cache["cidade"],
                size=17, weight=ft.FontWeight.W_600),
            ft.Text("  •  ".join(d for d in detalhes if d), size=12.5,
                    color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=1, expand=True, tight=True),
        ft.IconButton(ft.Icons.SETTINGS_OUTLINED,
                      tooltip="Cidade do clima", width=48, height=48,
                      icon_color=ft.Colors.ON_SURFACE_VARIANT,
                      on_click=lambda e: navegar("config_hoje")),
    ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=14)


def tela_hoje(page, banco, navegar, atualizar=None, servico=None,
              estado_app=None, ainda_hoje=None) -> ft.Column:
    atualizar = atualizar or (lambda: navegar("hoje"))
    estado = {}
    if estado_app is not None:
        estado = getattr(estado_app, "hoje", None)
        if estado is None:
            estado_app.hoje = estado = {}
    hoje = date.today()
    nome = banco.obter_config("nome_usuario", "").strip()
    saudacao = util.saudacao() + (f", {nome}" if nome else "") + "!"
    pendentes = [t for t in banco.listar_tarefas(incluir_subtarefas=False)
                 if not t["feita"]]
    grupos = mod_tarefas.classificar_tarefas(pendentes, hoje)
    contagens = banco.contagens()
    cartoes_revisar = contagens["fila_hoje"]
    meta_foco = banco.meta_foco_minutos()
    foco_hoje = contagens["minutos_foco_hoje"]
    habitos = banco.habitos_com_estado(hoje)
    compromissos = banco.ocorrencias_entre(hoje, hoje)
    proximos = banco.proximos_eventos(3, hoje + timedelta(days=1))
    aniversarios = [a for a in banco.proximos_aniversarios(5, hoje)
                    if a["faltam_dias"] <= 7]
    vencimentos = [v for v in banco.listar_vencimentos()
                   if util.parse_data(v["vence_em"])
                   and util.parse_data(v["vence_em"])
                   <= hoje + timedelta(days=7)]

    controles = [
        ft.Row(controls=[
            ft.Column(controls=[
                ft.Text(saudacao, size=28, weight=ft.FontWeight.BOLD),
                ft.Text(util.formatar_data(hoje, com_ano=True, longo=True),
                        size=14, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=2, expand=True, tight=True),
            ft.IconButton(ft.Icons.SEARCH, tooltip="Buscar em tudo",
                          icon_size=26, width=48, height=48,
                          on_click=lambda e: navegar("busca")),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
    ]
    cartao_clima = _cartao_clima(page, banco, navegar, atualizar,
                                 estado, ainda_hoje)
    if cartao_clima:
        controles.append(cartao_clima)

    # Faixa da semana
    semana = util.semana_de(hoje)
    dias_evento = {o["data"] for o in
                   banco.ocorrencias_entre(semana[0], semana[-1])}
    dias_aniversario = {a["data"] for a in
                        banco.aniversarios_entre(semana[0], semana[-1])}
    celulas = []
    for dia_semana in semana:
        eh_hoje = dia_semana == hoje
        pontinhos = []
        if dia_semana in dias_evento:
            pontinhos.append(comp.pontinho(tema.CORES_MATERIA[0], 7))
        if dia_semana in dias_aniversario:
            pontinhos.append(comp.pontinho(tema.CORES_MATERIA[1], 7))

        def abrir_dia(e, d=dia_semana):
            if estado_app is not None:
                estado_app.calendario.update(dia=d, visao="dia")
            navegar("calendario")
        celulas.append(ft.Container(
            expand=True, height=64, border_radius=tema.RAIO,
            bgcolor=tema.PRIMARIA if eh_hoje else None,
            border=None if eh_hoje else ft.Border.all(
                1, ft.Colors.OUTLINE_VARIANT),
            alignment=ft.Alignment.CENTER, ink=True, on_click=abrir_dia,
            content=ft.Column(controls=[
                ft.Text(util.DIAS_SEMANA[dia_semana.weekday()].upper(),
                        size=11, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.WHITE if eh_hoje
                        else ft.Colors.ON_SURFACE_VARIANT),
                ft.Text(str(dia_semana.day), size=18,
                        weight=ft.FontWeight.BOLD,
                        color=ft.Colors.WHITE if eh_hoje else None),
                ft.Row(controls=pontinhos or [ft.Container(height=7)],
                       spacing=3, alignment=ft.MainAxisAlignment.CENTER),
            ], spacing=2, tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER),
        ))
    controles.append(ft.Row(controls=celulas, spacing=6))

    # Sequência + meta de foco + revisão
    controles.append(ft.ResponsiveRow(controls=[
        comp.cartao(ft.Row(controls=[
            ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT, color=tema.ACENTO,
                    size=34),
            ft.Column(controls=[
                ft.Text(f"{contagens['sequencia_estudo']} dia(s)",
                        size=17, weight=ft.FontWeight.BOLD),
                ft.Text("sequência de estudo", size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=0, expand=True, tight=True),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            col={"xs": 12, "sm": 4}, padding=14),
        comp.cartao(ft.Column(controls=[
            ft.Row(controls=[
                comp.selo(ft.Icons.TIMER, tema.VERMELHO, 38),
                ft.Column(controls=[
                    ft.Text(f"{foco_hoje}/{meta_foco} min", size=16,
                            weight=ft.FontWeight.BOLD),
                    ft.Text("meta de foco de hoje", size=12.5,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=0, expand=True, tight=True),
            ], spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
            comp.barra_progresso(foco_hoje / meta_foco if meta_foco else 0,
                                 cor=tema.VERMELHO),
        ], spacing=10, tight=True),
            col={"xs": 12, "sm": 4}, padding=14,
            on_click=lambda e: navegar("pomodoro")),
        comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.STYLE, tema.CORES_MATERIA[1], 38),
            ft.Column(controls=[
                ft.Text(f"{cartoes_revisar} cartão(ões)", size=16,
                        weight=ft.FontWeight.BOLD),
                ft.Text("para revisar hoje" if cartoes_revisar
                        else "revisão em dia", size=12.5,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=0, expand=True, tight=True),
            ft.Icon(ft.Icons.CHEVRON_RIGHT,
                    color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            col={"xs": 12, "sm": 4}, padding=14,
            on_click=lambda e: navegar("flashcards")),
    ], spacing=12, run_spacing=12))

    # Estatísticas da semana (fase 3)
    controles.append(estatisticas.cartao_semana(banco, navegar, page))

    # Tarefas de hoje / atrasadas
    def linha_tarefa(tarefa, atrasada=False):
        def alternar(e, tid=tarefa["id"], titulo=tarefa["titulo"],
                     lembrete=tarefa["lembrete"]):
            banco.alternar_tarefa(tid, bool(e.control.value))
            if e.control.value and servico:
                servico.cancelar_lembrete("tarefa", tid)
            atualizar()
            if e.control.value:
                def desfazer(ev):
                    banco.alternar_tarefa(tid, False)
                    if servico and lembrete:
                        servico.agendar_lembrete(
                            "tarefa", tid, f"Tarefa: {titulo}", lembrete)
                    atualizar()
                comp.notificar_acao(page, f"“{titulo}” concluída.",
                                    "Desfazer", desfazer)
        detalhes = []
        if tarefa["prazo"]:
            detalhes.append(f"Prazo {util.formatar_data(tarefa['prazo'])}")
        if tarefa["prioridade"] == "alta":
            detalhes.append("Prioridade alta")
        return comp.cartao(ft.Row(controls=[
            comp.caixa(f"Concluir tarefa {tarefa['titulo']}", False,
                       alternar, scale=1.2),
            ft.Column(controls=[
                ft.Text(tarefa["titulo"], size=15.5,
                        weight=ft.FontWeight.W_500),
                *([ft.Text("  •  ".join(detalhes), size=12,
                           color=tema.VERMELHO if atrasada
                           else ft.Colors.ON_SURFACE_VARIANT)]
                  if detalhes else []),
            ], spacing=1, expand=True, tight=True),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=10, on_click=lambda e: navegar("tarefas"))

    tarefas_hoje = grupos["atrasadas"] + grupos["hoje"]
    controles.append(ft.Row(controls=[
        ft.Text("TAREFAS DE HOJE", size=13, weight=ft.FontWeight.BOLD,
                color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
        ft.TextButton("Ver todas", height=48,
                          on_click=lambda e: navegar("tarefas")),
    ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
    if tarefas_hoje:
        ids_atrasadas = {t["id"] for t in grupos["atrasadas"]}
        controles.extend(linha_tarefa(t, t["id"] in ids_atrasadas)
                         for t in tarefas_hoje[:8])
        if len(tarefas_hoje) > 8:
            controles.append(ft.Text(
                f"+ {len(tarefas_hoje) - 8} tarefa(s) — toque em Ver todas.",
                size=13, color=ft.Colors.ON_SURFACE_VARIANT))
    else:
        controles.append(comp.estado_vazio(
            ft.Icons.TASK_ALT, "Tudo em dia",
            "Nenhuma tarefa vencendo hoje. Que tal revisar cartões "
            "adiantado ou focar um pouco?",
            "Revisar cartões", lambda e: navegar("flashcards")))

    # Hábitos do dia
    if habitos:
        controles.append(ft.Row(controls=[
            ft.Text("HÁBITOS DE HOJE", size=13, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
            ft.TextButton("Ver hábitos", height=48,
                          on_click=lambda e: navegar("habitos")),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        itens = []
        for item in habitos[:6]:
            habito = item["habito"]

            def alternar(e, hid=habito["id"], meta=habito["meta_valor"],
                         nome=habito["nome"]):
                if e.control.value:
                    banco.registrar_habito(hid, float(meta or 1), hoje)
                    comp.notificar(page, f"“{nome}” feito hoje!")
                else:
                    banco.apagar_registro_habito(hid, hoje)
                atualizar()
            itens.append(comp.item_lista(
                habito["nome"],
                f"{util.formatar_numero(item['valor_hoje'])}/"
                f"{util.formatar_numero(habito['meta_valor'])} "
                f"{habito['meta_unidade']} • sequência "
                f"{item['sequencia']}",
                leading=comp.caixa(
                    f"Marcar hábito {habito['nome']} como feito hoje",
                    item["feito_hoje"], alternar),
                trailing=comp.pontinho(habito["cor"], 14)))
        controles.append(comp.lista_itens(itens))

    # Compromissos
    controles.append(ft.Row(controls=[
        ft.Text("COMPROMISSOS", size=13, weight=ft.FontWeight.BOLD,
                color=ft.Colors.ON_SURFACE_VARIANT, expand=True),
        ft.TextButton("Calendário", height=48,
                      on_click=lambda e: navegar("calendario")),
    ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
    if compromissos:
        for ocorrencia in compromissos:
            evento = ocorrencia["evento"]
            controles.append(comp.cartao(ft.Row(controls=[
                comp.selo(ft.Icons.EVENT, tema.CORES_MATERIA[0], 42),
                ft.Column(controls=[
                    ft.Text(evento["titulo"], size=15.5,
                            weight=ft.FontWeight.W_600),
                    ft.Text(f"Hoje às {evento['hora']}" if evento["hora"]
                            else "Hoje, dia todo",
                            size=12.5,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=1, expand=True, tight=True),
            ], spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=12, on_click=lambda e: navegar("calendario")))
    elif proximos:
        evento = proximos[0]
        controles.append(comp.cartao(ft.Row(controls=[
            comp.selo(ft.Icons.EVENT_AVAILABLE, tema.CORES_MATERIA[0], 42),
            ft.Column(controls=[
                ft.Text("Nada hoje. Próximo: " + evento["titulo"],
                        size=15, weight=ft.FontWeight.W_600),
                ft.Text(util.formatar_quando(
                    evento["dia"] + ("T" + evento["hora"]
                                     if evento["hora"] else ""), hoje),
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=1, expand=True, tight=True),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=12, on_click=lambda e: navegar("calendario")))
    else:
        controles.append(comp.estado_vazio(
            ft.Icons.EVENT_AVAILABLE, "Agenda livre",
            "Nenhum compromisso próximo.",
            "Marcar compromisso",
            lambda e: abrir_editor_evento(page, banco, None, atualizar,
                                          servico, dia_padrao=hoje)))

    # Avisos próximos (aniversários/vencimentos)
    avisos = []
    for item in aniversarios:
        avisos.append((
            ft.Icons.CAKE, tema.CORES_MATERIA[1],
            f"Aniversário: {item['aniversario']['nome']}",
            util.rotulo_contagem(item["data"], hoje), "aniversarios"))
    for vencimento in vencimentos[:4]:
        avisos.append((
            ft.Icons.HEALTH_AND_SAFETY_OUTLINED, tema.VERMELHO,
            f"Vence: {vencimento['titulo']}",
            util.rotulo_contagem(vencimento["vence_em"], hoje),
            "vencimentos"))
    if avisos:
        controles.append(comp.titulo_secao("Fique de olho"))
        controles.append(comp.lista_itens([
            comp.item_lista(titulo, detalhe, icone=icone, cor=cor,
                            on_click=lambda e, r=rota: navegar(r))
            for icone, cor, titulo, detalhe, rota in avisos
        ]))

    # Atalhos
    controles.append(comp.titulo_secao("Atalhos"))
    controles.append(ft.Row(controls=[
        comp.botao_primario(
            "Nova tarefa", ft.Icons.ADD_TASK,
            lambda e: mod_tarefas.abrir_editor_tarefa(
                page, banco, None, atualizar, servico,
                quando_padrao=hoje.isoformat())),
        ft.OutlinedButton(
            "Compromisso", icon=ft.Icons.EVENT, height=50,
            on_click=lambda e: abrir_editor_evento(
                page, banco, None, atualizar, servico, dia_padrao=hoje)),
        ft.OutlinedButton("Focar", icon=ft.Icons.TIMER, height=50,
                          on_click=lambda e: navegar("pomodoro")),
        ft.OutlinedButton("Revisar", icon=ft.Icons.SCHOOL, height=50,
                          on_click=lambda e: navegar("flashcards")),
        ft.OutlinedButton("Nova nota", icon=ft.Icons.NOTE_ADD, height=50,
                          on_click=lambda e: navegar("notas")),
        ft.OutlinedButton("Buscar", icon=ft.Icons.SEARCH, height=50,
                          on_click=lambda e: navegar("busca")),
    ], wrap=True, spacing=10, run_spacing=10))
    return comp.tela(controles, spacing=14)
