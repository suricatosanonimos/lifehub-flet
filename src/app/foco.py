"""Configurable Pomodoro / Focus (phase 3).

Presets (15/3, 25/5, 50/10, 90/20) + free duration via hours/minutes
wheel, configurable short/long break and cycles, task and subject
association, daily goal, session history, focused-days heatmap,
bell + vibration on finish (app/audio.py) and local looping
white/pink/brown noise during focus.

Deadline-based timer (clock), state outside the screen: switching
tabs or rotating neither kills nor duplicates it. With the app
closed, the native notification scheduled at start announces the
end (system sound); with the app open, the generated bell plays and
the pending notification is cancelled so it does not duplicate.
"""

import threading
import time
from datetime import datetime

import flet as ft

from app import componentes as comp
from app import seletores, tema, util
from app.audio import ServicoAudio

PRESETS = [
    ("Revisão", 15, 3),
    ("Clássico", 25, 5),
    ("Estudo", 50, 10),
    ("Profundo", 90, 20),
]

ROTULOS_RUIDO = [("nenhum", "Sem ruído"), ("branco", "Branco"),
                 ("rosa", "Rosa"), ("marrom", "Marrom")]


def duracao_fase(config: dict, fase: str) -> int:
    """Phase seconds (foco | pausa | pausa_longa)."""
    chave = {"foco": "foco_minutos", "pausa": "pausa_minutos",
             "pausa_longa": "pausa_longa_minutos"}[fase]
    return int(config[chave]) * 60


def proxima_fase(fase: str, ciclo: int, config: dict) -> tuple:
    """(next phase, cycle) — long break every N focuses."""
    if fase == "foco":
        if ciclo >= int(config["ciclos_ate_pausa_longa"]):
            return "pausa_longa", ciclo
        return "pausa", ciclo
    if fase == "pausa_longa":
        return "foco", 1
    return "foco", ciclo + 1


def salvar_sessao_foco(banco, estado: dict, concluida: bool = False) -> bool:
    """Record the session's accumulated focus; never raises.
    
    The associated task (or subject) may have been deleted in another
    tab during focus: without validating, the INSERT broke on the
    foreign key and the phase end died before bell/notification.
    Here the dead association is dropped and the session saved without it.
    Returns True if it recorded (or if there was nothing to record).
    """
    segundos = int(estado.get("foco_na_sessao") or 0)
    if segundos <= 0:
        return True
    tarefa_id = estado.get("tarefa_id")
    materia_id = estado.get("materia_id")
    # Validate the association if the DB exposes the query; without it, the
    # record attempt + fallback below resolves it the same way.
    for campo, metodo in (("tarefa_id", "obter_tarefa"),
                          ("materia_id", "obter_materia")):
        valor = estado.get(campo)
        consultar = getattr(banco, metodo, None)
        if valor and consultar is not None:
            try:
                if consultar(valor) is None:
                    estado[campo] = None
            except Exception:
                estado[campo] = None
    tarefa_id = estado.get("tarefa_id")
    materia_id = estado.get("materia_id")
    for tentativa in ((tarefa_id, materia_id), (None, None)):
        try:
            banco.registrar_sessao_foco(
                segundos, tarefa_id=tentativa[0],
                materia_id=tentativa[1],
                inicio=estado.get("inicio_sessao") or None,
                tipo="foco", concluida=concluida)
        except Exception:
            continue  # e.g. deleted between checking and recording
        estado["foco_na_sessao"] = 0
        estado["inicio_sessao"] = ""
        return True
    return False


def formatar_relogio(segundos: int) -> str:
    segundos = max(0, int(segundos))
    horas, resto = divmod(segundos, 3600)
    minutos, seg = divmod(resto, 60)
    if horas:
        return f"{horas}:{minutos:02d}:{seg:02d}"
    return f"{minutos:02d}:{seg:02d}"


def tela_pomodoro(page, banco, atualizar, servico=None, estado=None,
                  audio=None, navegar=None) -> ft.Column:
    estado = estado if estado is not None else {}
    config = banco.config_foco()
    estado.setdefault("fase", "foco")
    estado.setdefault("ciclo", 1)
    estado.setdefault("rodando", False)
    estado.setdefault("deadline", None)
    estado.setdefault("restante", duracao_fase(config, estado["fase"]))
    estado.setdefault("tarefa_id", None)
    estado.setdefault("materia_id", None)
    estado.setdefault("foco_na_sessao", 0)
    estado.setdefault("inicio_sessao", "")
    estado.setdefault("thread_ativa", False)
    estado.setdefault("focos_hoje_sessao", 0)
    if audio is None:
        audio = estado.get("_audio")
        if audio is None:
            audio = ServicoAudio(page, banco)
            estado["_audio"] = audio

    area = ft.Column(spacing=14, tight=True)

    def restante_agora() -> int:
        if estado["rodando"] and estado["deadline"]:
            return max(0, int(round(estado["deadline"] - time.time())))
        return int(estado["restante"])

    def salvar_foco(concluida=False):
        # Never raises: a task deleted during focus must not
        # kill pause/skip/phase-end (bell and notification).
        salvar_sessao_foco(banco, estado, concluida=concluida)

    def agendar_aviso():
        if servico:
            servico.agendar_fim_pomodoro(restante_agora(), estado["fase"])

    def cancelar_aviso():
        if servico:
            servico.cancelar_fim_pomodoro()

    def aplicar_ruido():
        cfg = banco.config_foco()
        if estado["rodando"] and estado["fase"] == "foco" \
                and cfg["ruido"] != "nenhum":
            audio.iniciar_ruido(cfg["ruido"], cfg["ruido_volume"])
        else:
            audio.parar_ruido()

    def redesenhar():
        area.controls = _conteudo()
        try:
            page.update()
        except Exception:
            pass

    # Live clock/ring references from the LAST screen build:
    # the tick updates only those two controls, without rebuilding the
    # whole screen or querying the DB twice a second.
    def atualizar_relogio():
        """Light tick: only clock + ring, and only if the screen is on the page.
        
        On another tab the controls are off-page: update nothing (and do
        not query the DB). The timer follows the deadline and the phase
        end still announces the same way.
        """
        relogio = estado.get("_relogio")
        anel = estado.get("_anel")
        if relogio is None or anel is None:
            return
        try:
            relogio.page  # RuntimeError if off-page (another tab)
        except Exception:
            return
        restante = restante_agora()
        texto = formatar_relogio(restante)
        if relogio.value == texto:
            return  # same second: nothing changed on screen
        total = estado.get("_total_fase") or 0
        relogio.value = texto
        anel.value = (restante / total) if total else 0
        try:
            page.update(relogio, anel)
        except Exception:
            pass

    estado["_tick"] = atualizar_relogio

    # ---------------------------------------------------------- timer
    def ciclo_timer():
        estado["thread_ativa"] = True
        ultimo = restante_agora()
        try:
            while estado["rodando"]:
                time.sleep(0.5)
                restante = restante_agora()
                if estado["fase"] == "foco" and restante < ultimo:
                    estado["foco_na_sessao"] += ultimo - restante
                ultimo = restante
                tick = estado.get("_tick") or atualizar_relogio
                tick()
                if restante <= 0:
                    break
        finally:
            estado["thread_ativa"] = False
        if estado["rodando"] and restante_agora() <= 0:
            terminar_fase()

    def terminar_fase():
        # No step may kill the following ones: saving the session (e.g.
        # task deleted midway), bell, notification and phase switch
        # always happen, each one guarded.
        fase_que_terminou = estado["fase"]
        estado["rodando"] = False
        estado["deadline"] = None
        for passo in (cancelar_aviso, audio.parar_ruido):
            try:
                passo()  # cancel: app open, bell from here without duplicating
            except Exception:
                pass
        if fase_que_terminou == "foco":
            salvar_foco(concluida=True)
            estado["focos_hoje_sessao"] += 1
        cfg = banco.config_foco()
        try:
            audio.avisar_fim(som=cfg["som"], vibracao=cfg["vibracao"])
        except Exception:
            pass
        mensagens = {
            "foco": "Foco concluído! Hora da pausa.",
            "pausa": "Pausa concluída! De volta ao foco.",
            "pausa_longa": "Pausa longa concluída! Novo ciclo.",
        }
        comp.notificar(page, mensagens[fase_que_terminou], ft.Icons.TIMER)
        nova_fase, novo_ciclo = proxima_fase(
            fase_que_terminou, estado["ciclo"], cfg)
        estado["fase"], estado["ciclo"] = nova_fase, novo_ciclo
        estado["restante"] = duracao_fase(cfg, nova_fase)
        auto = cfg["auto_pausa"] if nova_fase != "foco" else cfg["auto_foco"]
        redesenhar()
        if auto:
            iniciar()

    def iniciar():
        cfg = banco.config_foco()
        if estado["restante"] <= 0:
            estado["restante"] = duracao_fase(cfg, estado["fase"])
        estado["rodando"] = True
        estado["deadline"] = time.time() + estado["restante"]
        if estado["fase"] == "foco" and not estado["inicio_sessao"]:
            estado["inicio_sessao"] = datetime.now().isoformat(
                timespec="seconds")
        agendar_aviso()
        aplicar_ruido()
        if not estado["thread_ativa"]:
            threading.Thread(target=ciclo_timer, daemon=True).start()
        redesenhar()

    def pausar():
        estado["restante"] = restante_agora()
        estado["rodando"] = False
        estado["deadline"] = None
        salvar_foco()
        cancelar_aviso()
        audio.parar_ruido()
        redesenhar()

    def zerar():
        estado["rodando"] = False
        estado["deadline"] = None
        salvar_foco()
        cancelar_aviso()
        audio.parar_ruido()
        cfg = banco.config_foco()
        estado.update(fase="foco", ciclo=1,
                      restante=duracao_fase(cfg, "foco"))
        redesenhar()

    def pular():
        estado["rodando"] = False
        estado["deadline"] = None
        if estado["fase"] == "foco":
            salvar_foco()
        cancelar_aviso()
        audio.parar_ruido()
        cfg = banco.config_foco()
        nova_fase, novo_ciclo = proxima_fase(
            estado["fase"], estado["ciclo"], cfg)
        estado["fase"], estado["ciclo"] = nova_fase, novo_ciclo
        estado["restante"] = duracao_fase(cfg, nova_fase)
        redesenhar()

    def mais_cinco():
        estado["restante"] = restante_agora() + 5 * 60
        if estado["rodando"]:
            estado["deadline"] = time.time() + estado["restante"]
            agendar_aviso()
        redesenhar()

    def mudar_config(**valores):
        banco.salvar_config_foco(**valores)
        if not estado["rodando"]:
            cfg = banco.config_foco()
            estado["restante"] = duracao_fase(cfg, estado["fase"])
        aplicar_ruido()
        redesenhar()

    # ---------------------------------------------------------- pieces
    def _heatmap():
        dias = banco.minutos_foco_por_dia(84)
        maximo = max([d["minutos"] for d in dias] + [1])
        # 12 columns (weeks) x 7 rows (Mon..Sun), week-aligned.
        primeira = dias[0]["data"]
        deslocamento = primeira.weekday()
        celulas = [None] * deslocamento + dias
        while len(celulas) % 7:
            celulas.append(None)
        semanas = [celulas[i:i + 7] for i in range(0, len(celulas), 7)]
        colunas = []
        for semana in semanas:
            colunas.append(ft.Column(controls=[
                ft.Container(
                    width=16, height=16, border_radius=4,
                    bgcolor=(
                        ft.Colors.TRANSPARENT if dia is None else
                        ft.Colors.SURFACE_CONTAINER_HIGH
                        if dia["minutos"] == 0 else tema.PRIMARIA),
                    opacity=(1.0 if dia is None or dia["minutos"] == 0
                             else 0.35 + 0.65 * dia["minutos"] / maximo),
                    tooltip=(f"{util.formatar_data(dia['data'])}: "
                             f"{dia['minutos']} min" if dia else None))
                for dia in semana
            ], spacing=4, tight=True))
        return ft.Column(controls=[
            ft.Row(controls=colunas, spacing=4, scroll=ft.ScrollMode.AUTO),
            ft.Text("Últimas 12 semanas — cada quadradinho é um dia; "
                    "mais azul, mais foco.",
                    size=11.5, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=8, tight=True)

    def _conteudo():
        cfg = banco.config_foco()
        restante = restante_agora()
        estado["restante"] = restante
        total_fase = duracao_fase(cfg, estado["fase"])
        tarefas = [t for t in banco.listar_tarefas(
            incluir_subtarefas=False) if not t["feita"]]
        foco_hoje = banco.minutos_foco_no_dia()
        meta = cfg["meta_minutos"]
        rotulos_fase = {"foco": "Hora de focar",
                        "pausa": "Pausa — respire um pouco",
                        "pausa_longa": "Pausa longa — descanse de verdade"}
        cor_fase = tema.PRIMARIA if estado["fase"] == "foco" else tema.ACENTO

        anel = ft.ProgressRing(
            value=(restante / total_fase) if total_fase else 0,
            width=230, height=230, stroke_width=14, color=cor_fase,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH)
        relogio = ft.Text(formatar_relogio(restante), size=54,
                          weight=ft.FontWeight.BOLD,
                          text_align=ft.TextAlign.CENTER)
        # The timer tick updates only these two (see atualizar_relogio).
        estado["_relogio"] = relogio
        estado["_anel"] = anel
        estado["_total_fase"] = total_fase
        pontos_ciclo = ft.Row(controls=[
            ft.Container(
                width=12, height=12, border_radius=6,
                bgcolor=tema.PRIMARIA if i < estado["ciclo"]
                else ft.Colors.SURFACE_CONTAINER_HIGH)
            for i in range(int(cfg["ciclos_ate_pausa_longa"]))
        ], spacing=6, alignment=ft.MainAxisAlignment.CENTER)

        if estado["rodando"]:
            rotulo_botao, icone_botao, acao = "Pausar", ft.Icons.PAUSE, pausar
        elif restante < total_fase:
            rotulo_botao, icone_botao, acao = (
                "Continuar", ft.Icons.PLAY_ARROW, iniciar)
        else:
            rotulo_botao = {"foco": "Iniciar foco",
                            "pausa": "Iniciar pausa",
                            "pausa_longa": "Iniciar pausa longa"}[
                                estado["fase"]]
            icone_botao, acao = ft.Icons.PLAY_ARROW, iniciar

        seletor_tarefa = seletores.dropdown(
            "Tarefa associada (opcional)",
            [("", "Sem tarefa")] + [(t["id"], t["titulo"])
                                    for t in tarefas],
            estado["tarefa_id"])
        try:
            seletor_materia = seletores.dropdown_materia(
                banco, estado["materia_id"], rotulo="Matéria (opcional)")
        except Exception:
            # Deleted/archived associated subject does not break the screen.
            estado["materia_id"] = None
            seletor_materia = seletores.dropdown_materia(
                banco, None, rotulo="Matéria (opcional)")

        def trocar_tarefa(e):
            salvar_foco()
            estado["tarefa_id"] = seletores.valor_dropdown(seletor_tarefa)
            tarefa = next(
                (t for t in tarefas if t["id"] == estado["tarefa_id"]),
                None)
            if tarefa and tarefa["materia_id"] \
                    and not estado["materia_id"]:
                estado["materia_id"] = tarefa["materia_id"]
            redesenhar()

        def trocar_materia(e):
            salvar_foco()
            estado["materia_id"] = seletores.valor_dropdown(seletor_materia)
            redesenhar()

        seletor_tarefa.on_select = trocar_tarefa
        seletor_materia.on_select = trocar_materia

        tarefa_atual = next(
            (t for t in tarefas if t["id"] == estado["tarefa_id"]), None)
        info_tarefa = ""
        if tarefa_atual:
            total_tarefa = (tarefa_atual["tempo_focado_segundos"]
                            + estado["foco_na_sessao"]) // 60
            estimados = tarefa_atual["pomodoros_estimados"]
            info_tarefa = (f"{tarefa_atual['titulo']} · "
                           f"{total_tarefa} min de foco nela"
                           + (f" · estimativa {estimados} pomodoro(s)"
                              if estimados else ""))

        controles = [
            comp.cabecalho(
                ft.Icons.TIMER, "Foco (Pomodoro)",
                f"{cfg['foco_minutos']} min de foco · "
                f"{cfg['pausa_minutos']} de pausa · pausa longa de "
                f"{cfg['pausa_longa_minutos']} a cada "
                f"{cfg['ciclos_ate_pausa_longa']} ciclos.",
                cor=tema.VERMELHO),
            comp.cartao(ft.Column(controls=[
                ft.Text(rotulos_fase[estado["fase"]], size=19,
                        weight=ft.FontWeight.W_600,
                        text_align=ft.TextAlign.CENTER),
                ft.Text(f"Ciclo {estado['ciclo']} de "
                        f"{cfg['ciclos_ate_pausa_longa']}",
                        size=13, color=ft.Colors.ON_SURFACE_VARIANT,
                        text_align=ft.TextAlign.CENTER),
                pontos_ciclo,
                ft.Stack(controls=[
                    anel,
                    ft.Container(width=230, height=230,
                                 alignment=ft.Alignment.CENTER,
                                 content=relogio),
                ], alignment=ft.Alignment.CENTER),
                *([ft.Text(info_tarefa, size=13,
                           color=ft.Colors.ON_SURFACE_VARIANT,
                           text_align=ft.TextAlign.CENTER)]
                  if info_tarefa else []),
                ft.Row(controls=[
                    ft.FilledButton(rotulo_botao, icon=icone_botao,
                                    height=56,
                                    on_click=lambda e: acao()),
                    ft.OutlinedButton("+5 min", height=56,
                                      on_click=lambda e: mais_cinco()),
                    ft.OutlinedButton("Pular", icon=ft.Icons.SKIP_NEXT,
                                      height=56,
                                      on_click=lambda e: pular()),
                    ft.OutlinedButton("Zerar",
                                      icon=ft.Icons.RESTART_ALT, height=56,
                                      on_click=lambda e: zerar()),
                ], alignment=ft.MainAxisAlignment.CENTER, wrap=True,
                    spacing=10, run_spacing=10),
                ft.Column(controls=[
                    ft.Row(controls=[
                        ft.Text(f"Meta de hoje: {foco_hoje}/{meta} min",
                                size=13.5, weight=ft.FontWeight.W_600,
                                expand=True),
                        ft.Text("meta batida!" if foco_hoje >= meta else
                                f"faltam {meta - foco_hoje} min",
                                size=12.5,
                                color=tema.VERDE_OK if foco_hoje >= meta
                                else ft.Colors.ON_SURFACE_VARIANT),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    comp.barra_progresso(foco_hoje / meta if meta else 0,
                                         cor=tema.VERMELHO),
                ], spacing=6, tight=True),
            ], spacing=14, tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=24),
            comp.cartao(ft.Column(controls=[
                ft.Row(controls=[seletor_tarefa]),
                ft.Row(controls=[seletor_materia]),
                *([] if tarefas else [ft.Text(
                    "Nenhuma tarefa pendente — dá para focar sem "
                    "associar, ou crie uma em Tarefas.",
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT)]),
            ], spacing=12, tight=True)),
        ]

        # Presets + free duration
        controles.append(comp.cartao(ft.Column(controls=[
            comp.titulo_secao("Presets"),
            ft.Row(controls=[
                comp.chip_filtro(
                    f"{nome} {foco}/{pausa}",
                    cfg["foco_minutos"] == foco
                    and cfg["pausa_minutos"] == pausa,
                    lambda e, f=foco, p=pausa: mudar_config(
                        foco_minutos=f, pausa_minutos=p))
                for nome, foco, pausa in PRESETS
            ], wrap=True, spacing=8, run_spacing=8),
            ft.Row(controls=[
                ft.OutlinedButton(
                    "Duração livre (roda)", icon=ft.Icons.SCHEDULE,
                    height=50,
                    on_click=lambda e: seletores.abrir_roda_duracao(
                        page, cfg["foco_minutos"],
                        lambda minutos: mudar_config(
                            foco_minutos=minutos),
                        titulo="Duração do foco")),
                ft.Text(f"Foco atual: {cfg['foco_minutos']} min",
                        size=13.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ], wrap=True, spacing=10, run_spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
            seletores.stepper(
                "Foco", f"{cfg['foco_minutos']} min",
                lambda: mudar_config(
                    foco_minutos=cfg["foco_minutos"] - 5),
                lambda: mudar_config(
                    foco_minutos=cfg["foco_minutos"] + 5),
                icone=ft.Icons.TIMER_OUTLINED),
            seletores.stepper(
                "Pausa curta", f"{cfg['pausa_minutos']} min",
                lambda: mudar_config(
                    pausa_minutos=cfg["pausa_minutos"] - 1),
                lambda: mudar_config(
                    pausa_minutos=cfg["pausa_minutos"] + 1),
                icone=ft.Icons.COFFEE),
            seletores.stepper(
                "Pausa longa", f"{cfg['pausa_longa_minutos']} min",
                lambda: mudar_config(
                    pausa_longa_minutos=cfg["pausa_longa_minutos"] - 5),
                lambda: mudar_config(
                    pausa_longa_minutos=cfg["pausa_longa_minutos"] + 5),
                icone=ft.Icons.BEDTIME_OUTLINED),
            seletores.stepper(
                "Ciclos até a pausa longa",
                f"{cfg['ciclos_ate_pausa_longa']} ciclos",
                lambda: mudar_config(
                    ciclos_ate_pausa_longa=
                    cfg["ciclos_ate_pausa_longa"] - 1),
                lambda: mudar_config(
                    ciclos_ate_pausa_longa=
                    cfg["ciclos_ate_pausa_longa"] + 1),
                icone=ft.Icons.REPEAT),
            seletores.stepper(
                "Meta diária de foco", f"{meta} min",
                lambda: mudar_config(meta_minutos=meta - 10),
                lambda: mudar_config(meta_minutos=meta + 10),
                icone=ft.Icons.FLAG_OUTLINED),
        ], spacing=10, tight=True)))

        # Sound, noise and automations
        controles.append(comp.cartao(ft.Column(controls=[
            comp.titulo_secao("Som e ruído de fundo"),
            ft.Switch(label="Sino ao terminar (app aberto)",
                      value=cfg["som"],
                      on_change=lambda e: mudar_config(
                          som=bool(e.control.value))),
            ft.Switch(label="Vibrar ao terminar",
                      value=cfg["vibracao"],
                      on_change=lambda e: mudar_config(
                          vibracao=bool(e.control.value))),
            ft.Text("Com o app fechado, o aviso de fim chega como "
                    "notificação do sistema, com som.",
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            comp.rotulo_campo("Ruído durante o foco (loop local)"),
            seletores.chips_escolha(
                ROTULOS_RUIDO, cfg["ruido"],
                lambda valor: mudar_config(ruido=valor)),
            ft.Row(controls=[
                ft.Icon(ft.Icons.VOLUME_DOWN,
                        color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Slider(
                    value=cfg["ruido_volume"], min=0, max=1, divisions=10,
                    label="{value}", expand=True,
                    on_change=lambda e: (
                        audio.ajustar_volume_ruido(e.control.value),
                        banco.salvar_config_foco(
                            ruido_volume=float(e.control.value)))),
                ft.Icon(ft.Icons.VOLUME_UP,
                        color=ft.Colors.ON_SURFACE_VARIANT),
            ], spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row(controls=[
                ft.OutlinedButton(
                    "Testar sino", icon=ft.Icons.NOTIFICATIONS_ACTIVE,
                    height=48,
                    on_click=lambda e: audio.avisar_fim(
                        som=True, vibracao=cfg["vibracao"])),
                ft.OutlinedButton(
                    "Testar ruído" if audio.ruido_atual == "nenhum"
                    else "Parar ruído",
                    icon=ft.Icons.GRAPHIC_EQ, height=48,
                    on_click=lambda e: (
                        audio.parar_ruido() if audio.ruido_atual != "nenhum"
                        else audio.iniciar_ruido(
                            cfg["ruido"] if cfg["ruido"] != "nenhum"
                            else "rosa", cfg["ruido_volume"]),
                        redesenhar())),
            ], wrap=True, spacing=10, run_spacing=10),
            ft.Divider(height=1),
            ft.Switch(label="Iniciar pausa automaticamente",
                      value=cfg["auto_pausa"],
                      on_change=lambda e: mudar_config(
                          auto_pausa=bool(e.control.value))),
            ft.Switch(label="Iniciar foco automaticamente após a pausa",
                      value=cfg["auto_foco"],
                      on_change=lambda e: mudar_config(
                          auto_foco=bool(e.control.value))),
        ], spacing=8, tight=True)))

        # History + heatmap
        sessoes = banco.sessoes_foco_detalhadas(12)
        controles.append(comp.cartao(ft.Column(controls=[
            comp.titulo_secao("Dias focados"),
            _heatmap(),
        ], spacing=10, tight=True)))
        controles.append(comp.titulo_secao("Histórico de sessões"))
        if sessoes:
            controles.append(comp.lista_itens([
                comp.item_lista(
                    f"{max(1, s['duracao_segundos'] // 60)} min de foco"
                    + (" · concluída" if s["concluida"] else ""),
                    util.formatar_quando(s["inicio"])
                    + (f" · {s['tarefa_titulo']}"
                       if s["tarefa_titulo"] else "")
                    + (f" · {s['materia_nome']}"
                       if s["materia_nome"] else ""),
                    icone=ft.Icons.TIMER,
                    cor=s["materia_cor"] or tema.VERMELHO,
                    trailing=ft.Text(""))
                for s in sessoes]))
        else:
            controles.append(comp.estado_vazio(
                ft.Icons.TIMER_OUTLINED, "Nenhuma sessão ainda",
                "Inicie um foco acima: o tempo entra no histórico, "
                "na meta do dia e no heatmap."))
        return controles

    area.controls = _conteudo()
    return comp.tela([area], spacing=14)
