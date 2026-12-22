"""Busca global (fase 2): tarefas, notas, flashcards, objetivos,
eventos, hábitos, aniversários e vencimentos. Tocar leva à tela dona.
"""

import flet as ft

from app import componentes as comp
from app import tema, util

TIPOS = {
    "tarefa": ("Tarefas", "CHECK_CIRCLE_OUTLINE", tema.PRIMARIA,
               "tarefas"),
    "nota": ("Notas", "NOTE_OUTLINED", tema.CORES_MATERIA[5], "notas"),
    "flashcard": ("Flashcards", "STYLE_OUTLINED",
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
    campo = comp.campo_texto("Buscar em tudo…", value=estado["termo"],
                             autofocus=True, expand=True)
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
                "Digite pelo menos 2 letras."))
            return
        resultados = banco.buscar(termo, limite=60)
        if not resultados:
            area.controls.append(comp.estado_vazio(
                ft.Icons.SEARCH_OFF, f"Nada para “{termo}”",
                "Tente outra palavra — a busca olha tarefas, notas, "
                "flashcards, objetivos e compromissos."))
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

    def ao_digitar(e):
        desenhar()
        try:
            page.update()
        except Exception:
            pass

    campo.on_change = ao_digitar
    campo.on_submit = ao_digitar
    desenhar()
    return comp.tela([
        comp.cabecalho(ft.Icons.SEARCH, "Buscar",
                       "Tarefas, notas, flashcards, objetivos e agenda."),
        ft.Row(controls=[campo], spacing=10),
        area,
    ], spacing=14)
