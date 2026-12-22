"""Meu Dia em Flet (Python) — reforma completa (fases 1–3).

Navegação: barra inferior com 5 destinos (Hoje · Tarefas · Estudar ·
Vida · Mais) no vertical; rail lateral no horizontal/tablet largo.
Sub-telas empilham com voltar visível (pilha simples em app/layout.py).
SafeArea mantém o cabeçalho abaixo da barra de status. Dados em
SQLite local (app/db.py); notificações nativas no Android via
flet-notifications, SnackBar como reserva (app/notificacoes.py).

Rodar no navegador/Codespace:  python main.py   (porta 8550)
Build Android:                  flet build apk
"""

import threading

import flet as ft

from app import agenda, busca, componentes as comp
from app import hoje as mod_hoje
from app import materias as mod_materias
from app import layout, tarefas as mod_tarefas, telas, tema, vida, views
from app.audio import ServicoAudio
from app.db import Banco
from app.notificacoes import ServicoNotificacoes

MODOS_TEMA = {
    "sistema": ft.ThemeMode.SYSTEM,
    "claro": ft.ThemeMode.LIGHT,
    "escuro": ft.ThemeMode.DARK,
}

TITULOS = {
    "flashcards": "Flashcards", "pomodoro": "Pomodoro", "notas": "Notas",
    "materias": "Matérias e idiomas", "objetivos": "Objetivos",
    "habitos": "Hábitos", "financas": "Finanças", "humor": "Humor",
    "aniversarios": "Aniversários", "vencimentos": "Vencimentos",
    "calendario": "Calendário", "ia": "Assistente de IA",
    "configuracoes": "Configurações", "config_aparencia": "Aparência",
    "config_notificacoes": "Notificações", "config_ia": "IA e API",
    "config_dados": "Dados e backup", "config_sobre": "Sobre",
    "config_permissoes": "Permissões", "apresentacao": "Apresentação",
    "busca": "Buscar", "config_hoje": "Hoje e clima",
}


def main(page: ft.Page):
    banco = Banco()
    estado = layout.EstadoApp()
    servico = ServicoNotificacoes(page, banco, comp.notificar)
    audio = ServicoAudio(page, banco)  # sino/ruído do foco (flet-audio)
    encerrado = threading.Event()  # encerra threads/conexão da sessão

    page.title = "Meu Dia"
    page.theme_mode = MODOS_TEMA[banco.obter_tema()]
    page.theme = tema.construir_tema(escuro=False)
    page.dark_theme = tema.construir_tema(escuro=True)
    page.padding = 0  # respiro interno fica no conteúdo, dentro da SafeArea

    async def liberar_orientacoes():
        try:
            await page.set_allowed_device_orientations(
                [
                    ft.DeviceOrientation.PORTRAIT_UP,
                    ft.DeviceOrientation.PORTRAIT_DOWN,
                    ft.DeviceOrientation.LANDSCAPE_LEFT,
                    ft.DeviceOrientation.LANDSCAPE_RIGHT,
                ]
            )
        except Exception:
            pass  # web/desktop: orientação é do sistema

    page.run_task(liberar_orientacoes)
    if servico.nativo:
        page.run_task(servico.inicializar)

    # Primeiro uso: onboarding acolhedor (pular a qualquer hora).
    if banco.obter_config(telas.CHAVE_ONBOARDING, "") != "1":
        estado.onboarding_passo = 0

    area = ft.Container(expand=True, alignment=ft.Alignment.TOP_CENTER,
                        padding=16)
    destinos = layout.DESTINOS

    def indice_destino(chave: str) -> int:
        destino = layout.DESTINO_DA_ROTA.get(chave, "hoje")
        return layout.CHAVES_DESTINOS.index(destino)

    def construir_rota(chave: str):
        navegar = lambda rota: abrir(rota)  # noqa: E731
        atualizar = lambda: mostrar()  # noqa: E731
        if chave == "hoje":
            return mod_hoje.tela_hoje(
                page, banco, navegar, atualizar, servico, estado,
                ainda_hoje=lambda: estado.pilha.atual.chave == "hoje"
                and not encerrado.is_set())
        if chave == "tarefas":
            return mod_tarefas.tela_tarefas(
                page, banco, atualizar, servico, estado.tarefas, navegar)
        if chave == "busca":
            return busca.tela_busca(page, banco, navegar, estado.busca,
                                    estado)
        if chave == "estudar":
            return telas.tela_estudar(page, banco, navegar)
        if chave == "vida":
            return telas.tela_vida(page, banco, navegar)
        if chave == "mais":
            return telas.tela_mais(page, banco, navegar)
        if chave == "flashcards":
            return views.tela_flashcards(
                page, banco, atualizar, estado.flashcards, navegar)
        if chave == "pomodoro":
            return views.tela_pomodoro(
                page, banco, atualizar, servico, estado.pomodoro,
                audio, navegar)
        if chave == "notas":
            return views.tela_notas(page, banco, atualizar,
                                    estado.notas, navegar)
        if chave == "materias":
            return mod_materias.tela_materias(
                page, banco, atualizar, navegar, estado.materias, estado,
                servico=servico)
        if chave == "objetivos":
            return vida.tela_objetivos(page, banco, atualizar, navegar)
        if chave == "calendario":
            return agenda.tela_agenda(
                page, banco, atualizar, servico, estado.calendario,
                navegar)
        if chave == "ia":
            return views.tela_ia(page, banco, atualizar, navegar,
                                 estado.ia)
        if chave == "configuracoes":
            return telas.tela_configuracoes(page, banco, navegar)
        if chave == "config_hoje":
            return telas.tela_config_hoje(page, banco, atualizar)
        if chave == "config_aparencia":
            return telas.tela_config_aparencia(page, banco, atualizar)
        if chave == "config_notificacoes":
            return telas.tela_config_notificacoes(
                page, banco, atualizar, servico)
        if chave == "config_ia":
            return telas.tela_config_ia(page, banco, atualizar)
        if chave == "config_dados":
            return telas.tela_config_dados(page, banco, atualizar, servico)
        if chave == "config_permissoes":
            return telas.tela_config_permissoes(page, banco, navegar,
                                                servico)
        if chave == "config_sobre":
            return telas.tela_config_sobre(page, banco)
        if chave == "habitos":
            return vida.tela_habitos(page, banco, atualizar, servico,
                                     audio=audio, estado=estado.habitos)
        if chave == "financas":
            return vida.tela_financas(page, banco, atualizar,
                                      estado.financas, navegar)
        if chave == "humor":
            return vida.tela_humor(page, banco, atualizar, estado.humor)
        if chave == "aniversarios":
            return vida.tela_aniversarios(page, banco, atualizar, servico)
        if chave == "vencimentos":
            return vida.tela_vencimentos(page, banco, atualizar, servico)
        return mod_hoje.tela_hoje(
            page, banco, navegar, atualizar, servico, estado,
            ainda_hoje=lambda: estado.pilha.atual.chave == "hoje"
            and not encerrado.is_set())

    def mostrar():
        if estado.onboarding_passo >= 0:
            area.content = telas.tela_onboarding(
                page, banco, estado, mostrar)
            page.navigation_bar.visible = False
            rail.visible = False
            divisor.visible = False
            page.update()
            return
        rota = estado.pilha.atual
        conteudo = construir_rota(rota.chave)
        if estado.pilha.pode_voltar:
            barra_voltar = ft.Row(
                controls=[
                    ft.IconButton(ft.Icons.ARROW_BACK, tooltip="Voltar",
                                  width=48, height=48,
                                  on_click=lambda e: voltar()),
                    ft.Text(rota.titulo or TITULOS.get(rota.chave, ""),
                            size=16, weight=ft.FontWeight.W_600),
                ],
                spacing=4,
            )
            area.content = ft.Column(
                controls=[barra_voltar, conteudo], spacing=8, expand=True)
        else:
            area.content = conteudo
        indice = indice_destino(rota.chave)
        page.navigation_bar.selected_index = indice
        rail.selected_index = indice
        ajustar_layout()
        page.update()

    def abrir(rota):
        # Aceita rota nomeada ou índice legado das 8 abas antigas.
        if isinstance(rota, int):
            rota = layout.ROTAS_LEGADAS.get(rota, "hoje")
        if rota == "apresentacao":
            estado.onboarding_passo = 0
            mostrar()
            return
        if rota in layout.CHAVES_DESTINOS:
            estado.pilha.ir_para_destino(rota)
        else:
            estado.pilha.abrir(rota, TITULOS.get(rota, ""))
        mostrar()

    def voltar() -> bool:
        consumiu = layout.tratar_voltar(estado)
        if consumiu:
            mostrar()
        return consumiu

    async def confirmar_voltar(e):
        # Botão voltar do Android (View.can_pop=False): consome na
        # pilha interna; na raiz, deixa o sistema sair do app.
        consumiu = voltar()
        visao = getattr(e, "control", None)
        confirmar = getattr(visao, "confirm_pop", None)
        if confirmar is not None:
            try:
                await confirmar(not consumiu)
            except Exception:
                pass

    def ao_voltar_sistema(e):
        voltar()

    page.on_view_pop = ao_voltar_sistema

    rail = ft.NavigationRail(
        destinations=[
            ft.NavigationRailDestination(
                icon=getattr(ft.Icons, inativo),
                selected_icon=getattr(ft.Icons, ativo),
                label=rotulo)
            for _, inativo, ativo, rotulo in destinos
        ],
        selected_index=0,
        label_type=ft.NavigationRailLabelType.ALL,
        scrollable=True,
        visible=False,
        on_change=lambda e: abrir(
            layout.CHAVES_DESTINOS[e.control.selected_index]),
    )
    divisor = ft.VerticalDivider(width=1, visible=False)

    def ajustar_layout():
        largura = page.width or 400
        altura = page.height or 800
        area.width = layout.largura_conteudo(largura, altura)
        if estado.onboarding_passo >= 0:
            return
        lateral = layout.usar_rail(largura, altura)
        rail.visible = lateral
        divisor.visible = lateral
        if page.navigation_bar is not None:
            page.navigation_bar.visible = not lateral

    page.on_resize = lambda e: (ajustar_layout(), page.update())

    page.navigation_bar = ft.NavigationBar(
        destinations=[
            ft.NavigationBarDestination(
                icon=getattr(ft.Icons, inativo),
                selected_icon=getattr(ft.Icons, ativo),
                label=rotulo)
            for _, inativo, ativo, rotulo in destinos
        ],
        on_change=lambda e: abrir(
            layout.CHAVES_DESTINOS[e.control.selected_index]),
    )
    page.add(
        ft.SafeArea(
            expand=True,
            avoid_intrusions_bottom=False,  # a barra inferior já se protege
            content=ft.Row(
                controls=[rail, divisor, area],
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                spacing=0,
            ),
        )
    )
    for visao in list(getattr(page, "views", []) or []):
        visao.can_pop = False
        visao.on_confirm_pop = confirmar_voltar
    mostrar()

    def encerrar_sessao(e=None):
        # Web: cada sessão tem banco/threads próprios; nada vaza para
        # a próxima sessão nem redesenha página desconectada.
        if encerrado.is_set():
            return
        encerrado.set()
        try:
            audio.parar_ruido()
        except Exception:
            pass
        try:
            banco.fechar()
        except Exception:
            pass

    page.on_disconnect = encerrar_sessao
    page.on_close = encerrar_sessao

    # Reserva dentro do app (web/desktop ou sem notificação nativa):
    # avisa lembretes vencidos enquanto o app está aberto, uma vez só.
    # No Android com a extensão, quem avisa é o sistema (agendado).
    if not servico.nativo:
        def verificar_lembretes():
            while not encerrado.is_set():
                try:
                    if banco.notificacoes_ativas():
                        vencidos = banco.lembretes_vencidos()
                        for lembrete in vencidos:
                            comp.notificar(page, lembrete["titulo"],
                                           ft.Icons.NOTIFICATIONS)
                            banco.marcar_notificado(
                                lembrete["tipo"], lembrete["id"])
                        if vencidos:
                            page.update()
                except Exception:
                    pass
                encerrado.wait(30)

        threading.Thread(target=verificar_lembretes, daemon=True).start()


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
