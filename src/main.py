"""Meu Dia em Flet (Python) — tarefas, estudos e vida, no aparelho.

Abertura: splash animada "meio-dia" (sol subindo até o meio do céu)
enquanto a chave do banco é buscada no armazenamento seguro do
Android (flet-secure-storage; reserva: arquivo 0600 na pasta
privada) e o banco cifrado é aberto (app/db.py + app/cripto.py).
Com PIN ativado, a chave-mestra só abre com o PIN: a tela de
bloqueio aparece antes de qualquer dado, e "esqueci o PIN" oferece
apagar tudo e recomeçar (sem PIN não há recuperação, por desenho).

Navegação: barra inferior com 5 destinos (Hoje · Tarefas · Estudar ·
Vida · Mais) no vertical; rail lateral no horizontal/tablet largo.
Sub-telas empilham com voltar visível (pilha simples em app/layout.py).
SafeArea mantém o cabeçalho abaixo da barra de status. Notificações
nativas no Android via flet-notifications, SnackBar como reserva.

Rodar no navegador/Codespace:  python main.py   (porta 8550)
Build Android:                  flet build apk
"""

import asyncio
import json
import os
import threading
import time

import flet as ft

from app import agenda, busca, componentes as comp, cripto, i18n, seguranca
from app import hoje as mod_hoje
from app import materias as mod_materias
from app import layout, tarefas as mod_tarefas, telas, tema, vida, views
from app.audio import ServicoAudio
from app.db import Banco, caminho_banco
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
    "config_privacidade": "Privacidade e PIN",
    "config_termos": "Termos de privacidade",
    "config_idioma": "Idioma", "config_acessibilidade": "Acessibilidade",
    "busca": "Buscar", "config_hoje": "Hoje e clima",
}

# Registro da chave-mestra no armazenamento seguro (só a chave
# embrulhada/sem PIN; os dados moram no banco cifrado).
CHAVE_REGISTRO_SEGURO = "meu_dia_chave_mestra_v1"
# Tempo mínimo da splash: a animação do sol (~1,15s) roda em
# paralelo à abertura; não seguramos o app além disto.
_SPLASH_MINIMO = 0.75


def _tela_splash():
    """Splash "meio-dia": sol sobe em arco até o meio do céu.

    Devolve (controle, sol) — quem chama muda sol.offset e atualiza,
    disparando a animação. Leve: dois controles animados, nenhum
    arquivo, nenhuma espera extra na abertura.
    """
    sol = ft.Container(
        width=110, height=110,
        alignment=ft.Alignment.CENTER,
        offset=ft.Offset(-1.15, 0.95),  # nasce no horizonte, à esquerda
        animate_offset=ft.Animation(
            1150, ft.AnimationCurve.EASE_OUT_CUBIC),
        content=ft.Icon(ft.Icons.WB_SUNNY, size=84, color="#F2A93B"),
    )
    horizonte = ft.Container(
        width=280, height=3, border_radius=2,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH)
    cena = ft.Stack(
        width=300, height=210,
        controls=[
            ft.Container(
                alignment=ft.Alignment.BOTTOM_CENTER,
                content=ft.Column(
                    controls=[horizonte], tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER)),
            ft.Container(alignment=ft.Alignment.CENTER, content=sol),
        ],
    )
    controle = ft.Container(
        expand=True,
        bgcolor=ft.Colors.SURFACE,
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            controls=[
                cena,
                ft.Text("Meu Dia", size=34, weight=ft.FontWeight.BOLD),
                ft.Text("seu dia, organizado — meio-dia em ponto",
                        size=14, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Container(height=10),
                ft.ProgressRing(width=26, height=26, stroke_width=3),
            ],
            spacing=8, tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    return controle, sol


def main(page: ft.Page):
    i18n.instalar()  # display translation + font scale + animations
    estado = layout.EstadoApp()
    contexto = {}  # banco/servico/audio/encerrado/registro/fonte/chave

    page.title = "Meu Dia"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.theme = tema.construir_tema(escuro=False)
    page.dark_theme = tema.construir_tema(escuro=True)
    page.padding = 0  # respiro interno fica no conteúdo, na SafeArea

    splash, sol = _tela_splash()
    page.add(splash)

    def _agendar(funcao):
        """Agenda coroutine sem run_task aninhado (montar_app roda
        dentro da tarefa de abertura)."""
        try:
            asyncio.get_running_loop().create_task(funcao())
        except RuntimeError:
            page.run_task(funcao)

    def trocar_tela(controle):
        controles = getattr(page, "controls", None)
        try:
            if controles is not None:
                controles.clear()
        except Exception:
            pass
        page.add(controle)
        page.update()

    # ------------------------------------------ chave: onde ela mora
    def eh_android():
        if getattr(page, "web", False):
            return False
        plataforma = getattr(page, "platform", None)
        return str(getattr(plataforma, "value", plataforma)).lower() \
            in ("android", "android_tv")

    def pasta_dados():
        return os.path.dirname(os.path.abspath(caminho_banco()))

    def arquivo_chave():
        return cripto.ChaveArquivo(pasta_dados())

    async def armazenamento_seguro():
        """Serviço flet-secure-storage, ou None fora do Android/sem
        a extensão (aí a reserva é o arquivo 0600)."""
        if "seguro" in contexto:
            return contexto["seguro"]
        servico = None
        if eh_android():
            try:
                from flet_secure_storage import (
                    AndroidOptions, SecureStorage)

                # reset_on_error=False: erro do Keystore NUNCA apaga a
                # chave em silêncio (apagar = perder o banco inteiro).
                servico = SecureStorage(android_options=AndroidOptions(
                    reset_on_error=False))
                servicos = getattr(page, "services", None)
                if servicos is not None:
                    servicos.append(servico)
            except Exception:
                servico = None
        contexto["seguro"] = servico
        return servico

    async def gravar_registro(registro):
        if contexto.get("fonte") == "seguro":
            servico = await armazenamento_seguro()
            await servico.set(CHAVE_REGISTRO_SEGURO,
                              json.dumps(registro))
        else:
            arquivo_chave().gravar_registro(registro)

    def gravar_registro_agendado(registro):
        """Grava sem bloquear a tela; falha avisa (nunca em silêncio)."""
        if contexto.get("fonte") != "seguro":
            arquivo_chave().gravar_registro(registro)
            return

        async def _gravar():
            try:
                await gravar_registro(registro)
            except Exception:
                comp.notificar(
                    page, "Não consegui salvar a alteração de "
                          "privacidade no armazenamento seguro.",
                    ft.Icons.ERROR)

        _agendar(_gravar)

    async def carregar_registro():
        """(registro, fonte) — cria a chave na primeira abertura."""
        servico = await armazenamento_seguro()
        if servico is not None:
            try:
                bruto = await servico.get(CHAVE_REGISTRO_SEGURO)
            except Exception:
                bruto = None
                contexto["seguro"] = None
                servico = None
            if bruto:
                try:
                    registro = json.loads(bruto)
                    if isinstance(registro, dict):
                        contexto["fonte"] = "seguro"
                        return registro
                except ValueError:
                    pass
        # Reserva/migração: registro em arquivo (web/desktop ou de
        # uma abertura anterior sem armazenamento seguro).
        registro_arquivo = arquivo_chave().ler_registro()
        if registro_arquivo is not None:
            if servico is not None:
                # Promove para o armazenamento seguro e apaga o arquivo.
                contexto["fonte"] = "seguro"
                try:
                    await gravar_registro(registro_arquivo)
                    os.remove(arquivo_chave().caminho)
                except Exception:
                    contexto["fonte"] = "arquivo"
            else:
                contexto["fonte"] = "arquivo"
            return registro_arquivo
        registro = cripto.registro_sem_pin(cripto.gerar_chave())
        contexto["fonte"] = "seguro" if servico is not None else "arquivo"
        await gravar_registro(registro)
        return registro

    # ------------------------------------------------------ abertura
    async def iniciar():
        inicio = time.monotonic()
        # Dispara a animação do sol já no primeiro quadro.
        sol.offset = ft.Offset(0, -0.38)  # meio do céu: meio-dia
        try:
            sol.update()
        except Exception:
            pass
        try:
            registro = await carregar_registro()
        except Exception:
            mostrar_erro("Não consegui acessar a chave dos seus dados "
                         "neste aparelho.")
            return
        contexto["registro"] = registro
        if cripto.registro_protegido(registro):
            mostrar_bloqueio()
            return
        try:
            chave = cripto.abrir_registro(registro)
        except cripto.ErroCriptografia:
            mostrar_erro("O registro da chave está inválido. Seus "
                         "dados não foram apagados.")
            return
        await abrir_app(chave, inicio)

    async def abrir_app(chave, inicio=None):
        contexto["chave"] = chave
        try:
            banco = await asyncio.to_thread(lambda: Banco(chave=chave))
        except cripto.ErroCriptografia:
            mostrar_erro(
                "Não consegui abrir seus dados cifrados (chave "
                "diferente ou arquivo corrompido). Nada foi apagado.")
            return
        except Exception:
            mostrar_erro("Algo falhou ao abrir seus dados. Nada foi "
                         "apagado; tente de novo.")
            return
        if inicio is not None:
            restante = _SPLASH_MINIMO - (time.monotonic() - inicio)
            if restante > 0:
                await asyncio.sleep(restante)
        montar_app(banco)

    def mostrar_erro(mensagem):
        trocar_tela(ft.Container(
            expand=True, alignment=ft.Alignment.CENTER, padding=24,
            bgcolor=ft.Colors.SURFACE,
            content=ft.Column(
                controls=[
                    ft.Icon(ft.Icons.SHIELD, size=56,
                            color=ft.Colors.ERROR),
                    ft.Text("Meu Dia", size=24,
                            weight=ft.FontWeight.BOLD),
                    ft.Text(mensagem, size=15,
                            text_align=ft.TextAlign.CENTER,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                    comp.botao_primario(
                        "Tentar de novo", ft.Icons.REFRESH,
                        lambda e: _agendar(iniciar)),
                    ft.TextButton(
                        "Apagar tudo e recomeçar",
                        on_click=lambda e: confirmar_apagar()),
                ],
                spacing=12, tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )))

    # ------------------------------------------------- bloqueio por PIN
    def mostrar_bloqueio():
        registro = contexto["registro"]
        campo = comp.campo_texto(
            "Seu PIN", password=True, can_reveal_password=False,
            keyboard_type=ft.KeyboardType.NUMBER, max_length=12,
            width=260, text_align=ft.TextAlign.CENTER)
        erro = ft.Text("", size=13, color=ft.Colors.ERROR,
                       text_align=ft.TextAlign.CENTER)
        botao = comp.botao_primario("Desbloquear", ft.Icons.LOCK_OPEN,
                                    lambda e: _agendar(
                                        tentar_desbloquear))

        def falhar(mensagem):
            erro.value = mensagem
            campo.value = ""
            try:
                erro.update()
                campo.update()
            except Exception:
                pass

        async def tentar_desbloquear():
            bloqueado_ate = registro.get("bloqueado_ate") or 0
            espera = int(bloqueado_ate - time.time())
            if espera > 0:
                falhar(f"Muitas tentativas. Espere {espera}s e tente "
                       "de novo.")
                return
            pin = (campo.value or "").strip()
            try:
                chave = await asyncio.to_thread(
                    cripto.abrir_registro, registro, pin)
            except cripto.ErroCriptografia:
                tentativas = int(registro.get("tentativas") or 0) + 1
                registro["tentativas"] = tentativas
                atraso = cripto.atraso_bloqueio(tentativas)
                if atraso:
                    registro["bloqueado_ate"] = time.time() + atraso
                gravar_registro_agendado(registro)
                falhar("PIN incorreto." + (
                    f" Espere {atraso}s antes de tentar de novo."
                    if atraso else ""))
                return
            if registro.get("tentativas"):
                registro["tentativas"] = 0
                registro.pop("bloqueado_ate", None)
                gravar_registro_agendado(registro)
            await abrir_app(chave)

        trocar_tela(ft.Container(
            expand=True, alignment=ft.Alignment.CENTER, padding=24,
            bgcolor=ft.Colors.SURFACE,
            content=ft.Column(
                controls=[
                    ft.Icon(ft.Icons.WB_SUNNY, size=64, color="#F2A93B"),
                    ft.Text("Meu Dia", size=28,
                            weight=ft.FontWeight.BOLD),
                    ft.Text("Digite seu PIN para abrir seus dados.",
                            size=15,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                    campo, erro, botao,
                    ft.TextButton(
                        "Esqueci meu PIN",
                        on_click=lambda e: confirmar_apagar()),
                ],
                spacing=12, tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )))

    def confirmar_apagar():
        comp.confirmar(
            page, "Apagar tudo e recomeçar?",
            "Sem o PIN não há como recuperar os dados cifrados. "
            "Apagar remove o banco, a chave e o PIN deste aparelho, "
            "e o Meu Dia recomeça do zero (como recém-instalado). "
            "Isso não tem volta.",
            "Apagar tudo", lambda: _agendar(apagar_e_recomecar),
            destrutivo=True)

    async def apagar_e_recomecar():
        seguranca.apagar_dados_locais(caminho_banco())
        servico = await armazenamento_seguro()
        if servico is not None:
            try:
                await servico.remove(CHAVE_REGISTRO_SEGURO)
            except Exception:
                pass
        contexto.pop("registro", None)
        contexto.pop("chave", None)
        estado.onboarding_passo = -1
        estado.onboarding_templates = set()
        estado.pilha = layout.PilhaNavegacao()
        await iniciar()

    def definir_pin(pin_atual, pin_novo):
        """Callback da tela Privacidade e PIN (estado.seguranca)."""
        novo_registro = seguranca.trocar_protecao(
            contexto["registro"], contexto["chave"], pin_atual, pin_novo)
        contexto["registro"] = novo_registro
        estado.seguranca["protegido"] = cripto.registro_protegido(
            novo_registro)
        gravar_registro_agendado(novo_registro)

    # --------------------------------------------------------- o app
    def montar_app(banco):
        i18n.carregar_preferencias(banco)
        # Primeira entrada (ou termos novos): aceite antes de tudo,
        # depois do PIN e antes do onboarding. Versão/data gravadas
        # no banco cifrado; sem aceite, o app não abre.
        if banco.obter_config(telas.CHAVE_TERMOS_VERSAO, "") \
                != telas.VERSAO_TERMOS:
            def ao_aceitar():
                from datetime import datetime

                banco.salvar_config(telas.CHAVE_TERMOS_VERSAO,
                                    telas.VERSAO_TERMOS)
                banco.salvar_config(
                    telas.CHAVE_TERMOS_EM,
                    datetime.now().isoformat(timespec="seconds"))
                banco.sincronizar()
                montar_app(banco)

            trocar_tela(ft.SafeArea(
                expand=True,
                content=ft.Container(
                    padding=16, alignment=ft.Alignment.TOP_CENTER,
                    content=telas.tela_aceite_termos(page, ao_aceitar))))
            return
        contexto["banco"] = banco
        servico = ServicoNotificacoes(page, banco, comp.notificar)
        audio = ServicoAudio(page, banco)
        encerrado = threading.Event()
        contexto.update(servico=servico, audio=audio,
                        encerrado=encerrado)
        estado.seguranca = {
            "protegido": cripto.registro_protegido(
                contexto.get("registro")),
            "definir_pin": definir_pin,
        }
        page.theme_mode = MODOS_TEMA[banco.obter_tema()]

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

        _agendar(liberar_orientacoes)
        if servico.nativo:
            _agendar(servico.inicializar)
        if banco.obter_config(telas.CHAVE_ONBOARDING, "") != "1":
            estado.onboarding_passo = 0
        else:
            # Permanência: se o Android matou o processo em segundo
            # plano, reabrir volta para a tela onde a pessoa estava
            # (sem foreground service nem permissão especial). Com o
            # processo vivo, nada recarrega: o estado é o mesmo.
            ultima = banco.obter_config("ultima_rota", "")
            if ultima in layout.CHAVES_DESTINOS:
                estado.pilha.ir_para_destino(ultima)
            elif ultima in layout.DESTINO_DA_ROTA:
                estado.pilha.ir_para_destino(
                    layout.DESTINO_DA_ROTA[ultima])
                estado.pilha.abrir(ultima, TITULOS.get(ultima, ""))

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
            if chave == "config_idioma":
                return telas.tela_config_idioma(page, banco, atualizar)
            if chave == "config_acessibilidade":
                return telas.tela_config_acessibilidade(
                    page, banco, atualizar)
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
            if chave == "config_privacidade":
                return telas.tela_config_privacidade(
                    page, banco, atualizar, estado)
            if chave == "config_termos":
                return telas.tela_termos(page, banco)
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
            if banco.obter_config("ultima_rota", "") != rota.chave:
                banco.salvar_config("ultima_rota", rota.chave)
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
            # Re-assign labels so a language change applies immediately
            # (the display hook translates on assignment).
            for destino_barra, destino_rail, (_, _, _, rotulo) in zip(
                    page.navigation_bar.destinations,
                    rail.destinations, destinos):
                destino_barra.label = rotulo
                destino_rail.label = rotulo
            ajustar_layout()
            if contexto.get("escala_fonte") != i18n.escala_fonte():
                contexto["escala_fonte"] = i18n.escala_fonte()
                page.theme = tema.construir_tema(escuro=False)
                page.dark_theme = tema.construir_tema(escuro=True)
            page.update()

        def abrir(rota):
            # Accept a named route or a legacy index from the old 8 tabs.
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
            # Android back button (View.can_pop=False): consume in the
            # inner stack; at the root, let the system leave the app.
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

        layout_atual = {}

        def ao_redimensionar(e):
            # Resize fires many times during rotation/drag; only push an
            # update when rail visibility or content width really changed.
            antes = (rail.visible, divisor.visible, area.width,
                     getattr(page.navigation_bar, "visible", None))
            ajustar_layout()
            depois = (rail.visible, divisor.visible, area.width,
                      getattr(page.navigation_bar, "visible", None))
            if depois != antes or layout_atual.get("primeiro", True):
                layout_atual["primeiro"] = False
                page.update()

        page.on_resize = ao_redimensionar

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
        trocar_tela(
            ft.SafeArea(
                expand=True,
                avoid_intrusions_bottom=False,  # the bottom bar already protects itself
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
            # Web: each session has its own DB/threads; nothing leaks to
            # the next session nor redraws a disconnected page.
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

        def ao_mudar_ciclo(e):
            # Sair/voltar no Android: o app fica em segundo plano com
            # estado e tela intactos (comportamento normal, sem
            # foreground service). Ao pausar/esconder, gravamos o
            # retrato cifrado na hora — se o sistema matar o processo
            # depois, nada se perde e a reabertura restaura a rota.
            # Ao retomar, NADA recarrega: só reconcilia lembretes.
            estado_ciclo = str(getattr(
                getattr(e, "state", None), "value",
                getattr(e, "state", ""))).lower()
            if estado_ciclo in ("pause", "hide", "detach"):
                try:
                    banco.sincronizar()
                except Exception:
                    pass
            elif estado_ciclo in ("resume", "show"):
                if servico.nativo:
                    _agendar(servico.reconciliar)
                try:
                    page.update()
                except Exception:
                    pass

        try:
            page.on_app_lifecycle_state_change = ao_mudar_ciclo
        except Exception:
            pass

        # In-app fallback (web/desktop or no native notification):
        # announces due reminders while the app is open, once only.
        # On Android with the extension, the system announces (scheduled).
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
    page.run_task(iniciar)


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8550)
