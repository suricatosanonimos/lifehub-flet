"""Global search (phase 2): tasks, notes, study cards, goals,
events, habits, birthdays and due dates. Tapping goes to the owning screen.
"""

import threading

import flet as ft

from app import componentes as comp
from app import tema, util

TIPOS = {
    "tarefa": ("Tarefas", "CHECK_CIRCLE_OUTLINE", tema.PRIMARIA,
               "tarefas"),
    "nota": ("Notas", "NOTE_OUTLINED", tema.CORES_MATERIA[5], "notas"),
    "flashcard": ("Cartões de estudo", "STYLE_OUTLINED",
                  tema.CORES_MATERIA[1], "flashcards"),
    "evento": ("Compromissos", "EVENT_OUTLINED",
               tema.CORES_MATERIA[0], "calendario"),
    "objetivo": ("Objetivos", "FLAG_OUTLINED", tema.ACENTO, "objetivos"),
    "habito": ("Hábitos", "REPEAT", tema.CORES_MATERIA[2], "habitos"),
    "aniversario": ("Aniversários", "CAKE_OUTLINED",
                    tema.CORES_MATERIA[1], "aniversarios"),
    "vencimento": ("Vencimentos", "HEALTH_AND_SAFETY_OUTLINED",
                   tema.VERMELHO, "vencimentos"),
}


def tela_busca(page, banco, navegar, estado=None,
               estado_app=None) -> ft.Column:
    estado = estado if estado is not None else {}
    estado.setdefault("termo", "")
    campo = comp.campo_texto(
        "Buscar em tudo…", value=estado["termo"], autofocus=True,
        expand=True,
        hint_text="Digite pelo menos 2 letras — a busca é automática")
    campo.prefix_icon = ft.Icons.SEARCH
    area = ft.Column(spacing=12, tight=True)

    def abrir_resultado(resultado):
        tipo = resultado["tipo"]
        rota = TIPOS[tipo][3]
        if estado_app is not None:
            if tipo == "tarefa":
                estado_app.tarefas["filtro"] = "todas"
            elif tipo == "evento":
                evento = banco.obter_evento(resultado["id"])
                if evento:
                    estado_app.calendario.update(
                        dia=util.parse_data(evento["dia"]), visao="dia")
        navegar(rota)

    def desenhar():
        termo = (campo.value or "").strip()
        estado["termo"] = termo
        area.controls.clear()
        if len(termo) < 2:
            contagens = banco.contagens()
            area.controls.append(comp.estado_vazio(
                ft.Icons.SEARCH, "Busque em tudo",
                f"{contagens['tarefas_pendentes']} tarefa(s), "
                f"{contagens['notas']} nota(s), "
                f"{contagens['objetivos_abertos']} objetivo(s) e mais. "
                "Digite pelo menos 2 letras; os resultados aparecem "
                "enquanto você digita."))
            return
        resultados = banco.buscar(termo, limite=30)
        if not resultados:
            area.controls.append(comp.estado_vazio(
                ft.Icons.SEARCH_OFF, f"Nada para “{termo}”",
                "Tente outra palavra — a busca olha tarefas, notas, "
                "cartões de estudo, objetivos e compromissos."))
            return
        for tipo, (rotulo, icone, cor, _rota) in TIPOS.items():
            do_tipo = [r for r in resultados if r["tipo"] == tipo]
            if not do_tipo:
                continue
            area.controls.append(
                comp.titulo_secao(f"{rotulo} ({len(do_tipo)})"))
            area.controls.append(comp.lista_itens([
                comp.item_lista(
                    resultado["titulo"], resultado["subtitulo"],
                    icone=getattr(ft.Icons, icone), cor=cor,
                    on_click=lambda e, r=resultado: abrir_resultado(r))
                for resultado in do_tipo
            ]))

    def redesenhar_agora():
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    def ao_digitar(e):
        # Wait for the person to stop typing (do not search on every key).
        anterior = estado.pop("_timer_busca", None)
        if anterior is not None:
            anterior.cancel()
        timer = threading.Timer(0.35, redesenhar_agora)
        timer.daemon = True
        estado["_timer_busca"] = timer
        timer.start()

    campo.on_change = ao_digitar
    campo.on_submit = lambda e: redesenhar_agora()
    desenhar()
    return comp.tela([
        comp.cabecalho(ft.Icons.SEARCH, "Buscar",
                       "Tarefas, notas, cartões de estudo, objetivos e agenda."),
        ft.Row(controls=[campo], spacing=10),
        area,
    ], spacing=14)
