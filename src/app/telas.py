"""Hubs (Estudar/Vida/Mais), configurações em sub-telas separadas,
onboarding de primeiro uso e matérias.

Navegação por callback `navegar(rota)` (pilha em app/layout.py, montada
em main.py). As telas de módulo da fase 2 moram em app/hoje.py,
app/tarefas.py, app/agenda.py, app/vida.py e app/busca.py.
"""

import flet as ft

from app import componentes as comp
from app import tema as paleta
from app import util
from app.templates import TEMPLATES, aplicar_templates

CHAVE_ONBOARDING = "onboarding_concluido"


def _hub(cabecalho_controle, itens):
    return comp.tela([cabecalho_controle, comp.lista_itens(itens)],
                     spacing=14)


# ------------------------------------------------------------------ hubs
def tela_estudar(page, banco, navegar) -> ft.Column:
    contagens = banco.contagens()
    vencidos = contagens["fila_hoje"]
    return _hub(
        comp.cabecalho(ft.Icons.SCHOOL, "Estudar",
                       "Revisão, foco, notas e matérias num lugar só.",
                       cor=paleta.CORES_MATERIA[1]),
        [
            comp.item_lista(
                "Flashcards",
                f"Fila de hoje: {vencidos} cartão(ões) · "
                f"{contagens['baralhos']} baralho(s)"
                if vencidos else
                f"Revisão em dia · {contagens['baralhos']} baralho(s)",
                icone=ft.Icons.STYLE_OUTLINED,
                cor=paleta.CORES_MATERIA[1],
                on_click=lambda e: navegar("flashcards")),
            comp.item_lista(
                "Foco (Pomodoro)",
                f"{contagens['minutos_foco_hoje']} min de foco hoje · "
                f"meta {banco.meta_foco_minutos()} min",
                icone=ft.Icons.TIMER_OUTLINED, cor=paleta.VERMELHO,
                on_click=lambda e: navegar("pomodoro")),
            comp.item_lista(
                "Notas", f"{contagens['notas']} nota(s) salva(s)",
                icone=ft.Icons.NOTE_OUTLINED,
                cor=paleta.CORES_MATERIA[5],
                on_click=lambda e: navegar("notas")),
            comp.item_lista(
                "Matérias e idiomas",
                f"{contagens['materias']} matéria(s) — cor fixa em todo o app",
                icone=ft.Icons.BOOK_OUTLINED,
                cor=paleta.CORES_MATERIA[0],
                on_click=lambda e: navegar("materias")),
        ])


def tela_vida(page, banco, navegar) -> ft.Column:
    from app import estatisticas

    contagens = banco.contagens()
    return comp.tela([
        comp.cabecalho(ft.Icons.FAVORITE, "Vida",
                       "Objetivos, hábitos, finanças e bem-estar.",
                       cor=paleta.CORES_MATERIA[3]),
        estatisticas.cartao_semana(banco, navegar),
        comp.lista_itens([
            comp.item_lista(
                "Objetivos",
                f"{contagens['objetivos_abertos']} em aberto",
                icone=ft.Icons.FLAG_OUTLINED, cor=paleta.ACENTO,
                on_click=lambda e: navegar("objetivos")),
            comp.item_lista(
                "Hábitos", f"{contagens['habitos']} hábito(s) ativo(s)",
                icone=ft.Icons.REPEAT, cor=paleta.CORES_MATERIA[2],
                on_click=lambda e: navegar("habitos")),
            comp.item_lista(
                "Finanças",
                "Saldo " + util.formatar_moeda_centavos(
                    banco.saldo_total_centavos()),
                icone=ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED,
                cor=paleta.CORES_MATERIA[7],
                on_click=lambda e: navegar("financas")),
            comp.item_lista(
                "Humor", "Como você está hoje, em 10 segundos",
                icone=ft.Icons.MOOD, cor=paleta.CORES_MATERIA[4],
                on_click=lambda e: navegar("humor")),
            comp.item_lista(
                "Aniversários",
                f"{contagens['aniversarios']} data(s) importante(s)",
                icone=ft.Icons.CAKE_OUTLINED,
                cor=paleta.CORES_MATERIA[1],
                on_click=lambda e: navegar("aniversarios")),
            comp.item_lista(
                "Vencimentos",
                f"{contagens['vencimentos']} item(ns) com prazo",
                icone=ft.Icons.HEALTH_AND_SAFETY_OUTLINED,
                cor=paleta.VERMELHO,
                on_click=lambda e: navegar("vencimentos")),
        ]),
    ], spacing=14)


def tela_mais(page, banco, navegar) -> ft.Column:
    return _hub(
        comp.cabecalho(ft.Icons.MORE_HORIZ, "Mais",
                       "Calendário, IA e configurações do app."),
        [
            comp.item_lista(
                "Buscar", "Tarefas, notas, flashcards, objetivos e agenda",
                icone=ft.Icons.SEARCH,
                cor=paleta.CORES_MATERIA[5],
                on_click=lambda e: navegar("busca")),
            comp.item_lista(
                "Calendário", "Compromissos e provas do mês",
                icone=ft.Icons.CALENDAR_MONTH_OUTLINED,
                cor=paleta.CORES_MATERIA[0],
                on_click=lambda e: navegar("calendario")),
            comp.item_lista(
                "Assistente de IA", "Chat e flashcards automáticos",
                icone=ft.Icons.SMART_TOY_OUTLINED,
                cor=paleta.CORES_MATERIA[1],
                on_click=lambda e: navegar("ia")),
            comp.item_lista(
                "Configurações",
                "Aparência, notificações, IA, dados e permissões",
                icone=ft.Icons.SETTINGS_OUTLINED,
                on_click=lambda e: navegar("configuracoes")),
            comp.item_lista(
                "Ver apresentação", "Rever os primeiros passos do app",
                icone=ft.Icons.PLAY_CIRCLE_OUTLINE,
                on_click=lambda e: navegar("apresentacao")),
        ])


# ---------------------------------------------------------------- matérias
def tela_materias(page, banco, atualizar, navegar=None, estado=None,
                  estado_app=None) -> ft.Column:
    """Matérias completas da fase 3 (app/materias.py)."""
    from app import materias

    return materias.tela_materias(page, banco, atualizar, navegar,
                                  estado, estado_app)


# ------------------------------------------------------------- configurações
def tela_configuracoes(page, banco, navegar) -> ft.Column:
    return _hub(
        comp.cabecalho(ft.Icons.SETTINGS, "Configurações",
                       "Cada assunto na sua tela."),
        [
            comp.item_lista(
                "Aparência", "Tema claro, escuro ou do sistema",
                icone=ft.Icons.PALETTE_OUTLINED,
                cor=paleta.CORES_MATERIA[0],
                on_click=lambda e: navegar("config_aparencia")),
            comp.item_lista(
                "Hoje e clima", "Nome, cidade do clima e meta de foco",
                icone=ft.Icons.WB_SUNNY_OUTLINED,
                cor=paleta.CORES_MATERIA[4],
                on_click=lambda e: navegar("config_hoje")),
            comp.item_lista(
                "Notificações", "Lembretes com som, permissão do sistema",
                icone=ft.Icons.NOTIFICATIONS_OUTLINED,
                cor=paleta.CORES_MATERIA[3],
                on_click=lambda e: navegar("config_notificacoes")),
            comp.item_lista(
                "IA e API", "Provedor e chave (só neste aparelho)",
                icone=ft.Icons.KEY_OUTLINED,
                cor=paleta.CORES_MATERIA[1],
                on_click=lambda e: navegar("config_ia")),
            comp.item_lista(
                "Dados e backup", "Exportar e importar seus dados (JSON)",
                icone=ft.Icons.BACKUP_OUTLINED,
                cor=paleta.CORES_MATERIA[2],
                on_click=lambda e: navegar("config_dados")),
            comp.item_lista(
                "Permissões", "O que o app pede e por quê",
                icone=ft.Icons.LOCK_OUTLINED,
                cor=paleta.CORES_MATERIA[4],
                on_click=lambda e: navegar("config_permissoes")),
            comp.item_lista(
                "Sobre", "LifeHub, GitHub e Instagram",
                icone=ft.Icons.INFO_OUTLINED,
                on_click=lambda e: navegar("config_sobre")),
        ])


def tela_config_aparencia(page, banco, atualizar) -> ft.Column:
    atual = banco.obter_tema()

    def escolher(valor):
        def ao_clicar(e):
            tema = banco.salvar_tema(valor)
            page.theme_mode = {
                "sistema": ft.ThemeMode.SYSTEM,
                "claro": ft.ThemeMode.LIGHT,
                "escuro": ft.ThemeMode.DARK,
            }[tema]
            atualizar()
            comp.notificar(page, "Tema aplicado e salvo.",
                           ft.Icons.PALETTE)
        return ao_clicar

    opcoes = [
        ("sistema", "Seguir o sistema", ft.Icons.PHONE_ANDROID,
         "Claro de dia, escuro à noite — como o aparelho estiver."),
        ("claro", "Claro", ft.Icons.LIGHT_MODE,
         "Fundo branco, acento azul. Bom em ambiente claro."),
        ("escuro", "Escuro (VS Code Dark+)", ft.Icons.DARK_MODE,
         "Fundo #1E1E1E, superfície #252526, acento #007ACC."),
    ]
    itens = []
    for valor, rotulo, icone, detalhe in opcoes:
        itens.append(comp.item_lista(
            rotulo, detalhe, icone=icone,
            trailing=ft.Icon(
                ft.Icons.CHECK_CIRCLE if atual == valor
                else ft.Icons.RADIO_BUTTON_UNCHECKED,
                color=ft.Colors.PRIMARY if atual == valor
                else ft.Colors.ON_SURFACE_VARIANT),
            on_click=escolher(valor)))
    return comp.tela([
        comp.cabecalho(ft.Icons.PALETTE, "Aparência",
                       "O tema vale na hora e fica salvo."),
        comp.lista_itens(itens),
    ], spacing=14)



def tela_config_hoje(page, banco, atualizar) -> ft.Column:
    """Nome na saudação, cidade do clima (Open-Meteo) e meta de foco."""
    import threading

    from app import clima

    campo_nome = comp.campo_texto(
        "Seu nome (para a saudação)",
        value=banco.obter_config("nome_usuario", ""), expand=True)
    campo_cidade = comp.campo_texto(
        "Cidade do clima (ex.: Ipiaú, BA)",
        value=banco.obter_config(clima.CHAVE_CIDADE, ""), expand=True)
    campo_cidade.prefix_icon = ft.Icons.LOCATION_ON_OUTLINED
    estado = {"clima": banco.obter_config(clima.CHAVE_ATIVO, "1") != "0",
              "meta": banco.meta_foco_minutos()}
    status = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)
    cache = clima.ler_cache(banco)
    if cache:
        status.value = (f"Último clima salvo: {cache.get('cidade')} "
                        f"{round(cache['temperatura'])}°C "
                        f"({cache.get('descricao', '')})."
                        if cache.get("temperatura") is not None else "")

    def salvar(e):
        cidade_antiga = banco.obter_config(clima.CHAVE_CIDADE, "")
        banco.salvar_config("nome_usuario",
                            (campo_nome.value or "").strip())
        banco.salvar_config(clima.CHAVE_CIDADE,
                            (campo_cidade.value or "").strip())
        banco.salvar_config(clima.CHAVE_ATIVO,
                            "1" if estado["clima"] else "0")
        banco.salvar_config("meta_foco_minutos", str(estado["meta"]))
        if (campo_cidade.value or "").strip() != cidade_antiga:
            banco.salvar_config(clima.CHAVE_CACHE, "")
        atualizar()
        comp.notificar(page, "Preferências do Hoje salvas.")

    def testar_clima(e):
        banco.salvar_config(clima.CHAVE_CIDADE,
                            (campo_cidade.value or "").strip())
        status.value = "Buscando previsão…"
        page.update()

        def buscar():
            resultado = clima.atualizar(banco)
            if resultado and resultado.get("temperatura") is not None:
                status.value = (
                    f"{resultado['cidade']}: "
                    f"{round(resultado['temperatura'])}°C, "
                    f"{resultado['descricao'].lower()}.")
            else:
                status.value = ("Não consegui buscar agora (sem rede ou "
                                "cidade não encontrada). O Hoje mostra "
                                "o último clima salvo, se houver.")
            try:
                page.update()
            except Exception:
                pass

        threading.Thread(target=buscar, daemon=True).start()

    area = ft.Column(spacing=14, tight=True)

    def desenhar():
        from app import seletores

        area.controls = [
            ft.Row(controls=[campo_nome], spacing=10),
            ft.Switch(label="Mostrar clima no Hoje",
                      value=estado["clima"],
                      on_change=lambda e: estado.update(
                          clima=bool(e.control.value))),
            ft.Row(controls=[campo_cidade], spacing=10),
            ft.Text("Clima via Open-Meteo (grátis, sem chave). Nenhuma "
                    "permissão de localização é pedida: vale a cidade "
                    "que você escrever. Offline, o Hoje mostra o "
                    "último clima salvo.",
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.OutlinedButton("Testar clima agora", icon=ft.Icons.SYNC,
                              height=50, on_click=testar_clima),
            status,
            ft.Column(controls=[
                comp.rotulo_campo("Meta diária de foco"),
                seletores.chips_escolha(
                    [(25, "25 min"), (50, "50 min"), (90, "90 min"),
                     (120, "2 h"), (180, "3 h")],
                    estado["meta"],
                    lambda v: (estado.update(meta=v), desenhar(),
                               page.update())),
            ], spacing=6, tight=True),
            comp.botao_primario("Salvar", ft.Icons.SAVE, salvar),
        ]

    desenhar()
    return comp.tela([
        comp.cabecalho(ft.Icons.WB_SUNNY, "Hoje e clima",
                       "Saudação, previsão do tempo e meta de foco.",
                       cor=paleta.CORES_MATERIA[4]),
        comp.cartao(area),
    ], spacing=14)


def tela_config_notificacoes(page, banco, atualizar, servico=None):
    from app.notificacoes import CHAVE_SOM, CHAVE_VIBRACAO

    status = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)

    def atualizar_status():
        if servico is None or not servico.nativo:
            status.value = ("Neste aparelho/navegador os avisos aparecem "
                            "dentro do app (sem som com ele fechado). "
                            "No Android instalado, chegam como "
                            "notificação do sistema, com som.")
            return

        async def consultar():
            concedida = await servico.permissao_concedida()
            exato = await servico.pode_horario_exato()
            status.value = (
                "Permissão de notificação: "
                + ("concedida." if concedida else "não concedida.")
                + " Horário exato: "
                + ("liberado." if exato
                   else "não liberado (o aviso pode atrasar minutos)."))
            try:
                page.update()
            except Exception:
                pass

        if getattr(page, "run_task", None):
            page.run_task(consultar)

    def trocar_ativas(e):
        banco.salvar_notificacoes_ativas(bool(e.control.value))
        if servico:
            if e.control.value:
                async def ligar():
                    await servico.pedir_permissao()
                    await servico.reconciliar()
                    atualizar_status()

                if getattr(page, "run_task", None):
                    page.run_task(ligar)
            else:
                servico._rodar(servico.cancelar_todas())
        comp.notificar(
            page,
            "Notificações ligadas." if e.control.value
            else "Notificações desligadas.",
            ft.Icons.NOTIFICATIONS)
        atualizar_status()

    def trocar(chave, rotulo):
        def ao_mudar(e):
            banco.salvar_config(chave, "1" if e.control.value else "0")
            if servico:
                servico.reagendar_tudo()
            comp.notificar(page, f"{rotulo}: "
                           + ("ligado." if e.control.value
                              else "desligado."))
        return ao_mudar

    def pedir_permissao(e):
        if not servico or not servico.nativo:
            comp.notificar(page, "Permissão só é pedida no Android "
                                 "instalado.", ft.Icons.INFO_OUTLINE)
            return

        async def pedir():
            concedida = await servico.pedir_permissao()
            if concedida:
                await servico.reconciliar()
            atualizar_status()
            comp.notificar(
                page,
                "Permissão concedida." if concedida else
                "Permissão não concedida — libere nas configurações "
                "do Android se mudar de ideia.",
                ft.Icons.NOTIFICATIONS)

        page.run_task(pedir)

    def pedir_exato(e):
        if not servico or not servico.nativo:
            comp.notificar(page, "Horário exato só vale no Android "
                                 "instalado.", ft.Icons.INFO_OUTLINE)
            return

        async def pedir():
            liberado = await servico.pedir_horario_exato()
            if liberado:
                await servico.reconciliar()
            atualizar_status()

        page.run_task(pedir)

    def testar(e):
        if servico:
            servico._rodar(servico.mostrar_agora(
                "LifeHub", "Teste de notificação — som e vibração ok?"))
        else:
            comp.notificar(page, "Teste de notificação.")

    atualizar_status()
    return comp.tela([
        comp.cabecalho(ft.Icons.NOTIFICATIONS, "Notificações",
                       "Lembretes de tarefas, compromissos e fim do foco.",
                       cor=paleta.CORES_MATERIA[3]),
        comp.cartao(ft.Column(controls=[
            ft.Switch(label="Notificações",
                      value=banco.notificacoes_ativas(),
                      on_change=trocar_ativas),
            ft.Switch(label="Som",
                      value=banco.obter_config(CHAVE_SOM, "1") != "0",
                      on_change=trocar(CHAVE_SOM, "Som")),
            ft.Switch(label="Vibração",
                      value=banco.obter_config(CHAVE_VIBRACAO, "1") != "0",
                      on_change=trocar(CHAVE_VIBRACAO, "Vibração")),
            status,
        ], spacing=8, tight=True)),
        comp.lista_itens([
            comp.item_lista(
                "Permitir notificações",
                "Pede a permissão do Android (necessária no Android 13+)",
                icone=ft.Icons.NOTIFICATIONS_ACTIVE_OUTLINED,
                on_click=pedir_permissao),
            comp.item_lista(
                "Horário exato dos lembretes",
                "Sem isso, o Android pode atrasar o aviso alguns minutos",
                icone=ft.Icons.ALARM_OUTLINED, on_click=pedir_exato),
            comp.item_lista(
                "Testar notificação", "Envia um aviso agora",
                icone=ft.Icons.SEND_OUTLINED, on_click=testar),
        ]),
    ], spacing=14)


def tela_config_ia(page, banco, atualizar) -> ft.Column:
    provedor = ft.Dropdown(
        label="Provedor de IA",
        value=banco.obter_config("ia_provedor", "gemini"),
        border_radius=comp.RAIO, filled=True, expand=True,
        options=[
            ft.DropdownOption(key="gemini", text="Gemini (Google)"),
            ft.DropdownOption(key="gpt", text="GPT (OpenAI)"),
        ],
    )
    chave = comp.campo_texto(
        "API key (fica só neste aparelho)",
        value=banco.obter_config("ia_chave", ""),
        password=True, can_reveal_password=True, expand=True)
    chave.prefix_icon = ft.Icons.KEY

    def salvar(e):
        banco.salvar_config("ia_provedor", provedor.value)
        banco.salvar_config("ia_chave", (chave.value or "").strip())
        comp.notificar(page, "Configuração salva neste aparelho.")

    return comp.tela([
        comp.cabecalho(ft.Icons.KEY, "IA e API",
                       "Sua chave, suas regras.", cor=paleta.CORES_MATERIA[1]),
        comp.cartao(ft.Column(controls=[
            ft.Row(controls=[provedor]),
            ft.Row(controls=[chave]),
            comp.botao_primario("Salvar configuração", ft.Icons.SAVE,
                                salvar),
            ft.Text(
                "A chave fica guardada só no banco local deste aparelho: "
                "nunca vai para o código, para o repositório nem para o "
                "arquivo de backup.",
                size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=14, tight=True)),
    ], spacing=14)


def tela_config_dados(page, banco, atualizar, servico=None) -> ft.Column:
    from app import backup

    campo_importar = comp.campo_texto(
        "Cole aqui o conteúdo do backup (JSON)",
        multiline=True, min_lines=4, max_lines=8)
    modo = {"valor": "mesclar"}
    seletor_modo = ft.SegmentedButton(
        segments=[
            ft.Segment(value="mesclar", label=ft.Text("Mesclar")),
            ft.Segment(value="substituir", label=ft.Text("Substituir")),
        ],
        selected=["mesclar"],
    )

    def trocar_modo(e):
        selecionados = list(e.control.selected or ["mesclar"])
        modo["valor"] = selecionados[0]

    seletor_modo.on_change = trocar_modo

    def exportar(e):
        texto = backup.exportar_json(banco)

        async def salvar_arquivo():
            try:
                seletor = ft.FilePicker()
                page.services.append(seletor)
                caminho = await seletor.save_file(
                    dialog_title="Salvar backup do LifeHub",
                    file_name="lifehub-backup.json",
                    allowed_extensions=["json"],
                    src_bytes=texto.encode("utf-8"))
                if caminho:
                    comp.notificar(page, "Backup salvo.")
                    return
            except Exception:
                pass
            # Reserva: mostra o JSON para copiar/compartilhar manualmente.
            mostrar_json(texto)

        def mostrar_json(texto_json):
            campo = comp.campo_texto(
                "Backup (JSON) — copie e guarde num lugar seguro",
                value=texto_json, multiline=True, min_lines=8,
                max_lines=14, read_only=True)
            page.show_dialog(ft.AlertDialog(
                modal=True, title=ft.Text("Exportar backup"),
                content=ft.Container(width=560, content=campo),
                actions=[ft.TextButton(
                    "Fechar", on_click=lambda ev: comp.fechar_dialogo(page))],
                actions_alignment=ft.MainAxisAlignment.END))

        if getattr(page, "run_task", None):
            page.run_task(salvar_arquivo)
        else:
            mostrar_json(texto)

    def importar_texto(texto):
        try:
            contagem = backup.importar(banco, texto, modo["valor"])
        except ValueError as erro:
            comp.erro_campo(campo_importar, str(erro))
            comp.notificar(page, str(erro), ft.Icons.ERROR_OUTLINE)
            return
        total = sum(contagem.values())
        if servico:
            servico.reagendar_tudo()
        atualizar()
        comp.notificar(page, f"Backup importado ({modo['valor']}): "
                             f"{total} registro(s).")

    def importar(e):
        texto = (campo_importar.value or "").strip()
        if not texto:
            comp.erro_campo(campo_importar,
                            "Cole o backup ou escolha o arquivo.")
            return
        if modo["valor"] == "substituir":
            comp.confirmar(
                page, "Substituir todos os dados?",
                "Os dados atuais deste aparelho serão apagados e "
                "trocados pelos do backup. A API key da IA é mantida.",
                "Substituir", lambda: importar_texto(texto),
                destrutivo=True)
        else:
            importar_texto(texto)

    def escolher_arquivo(e):
        async def escolher():
            try:
                seletor = ft.FilePicker()
                page.services.append(seletor)
                arquivos = await seletor.pick_files(
                    dialog_title="Escolher backup do LifeHub",
                    allowed_extensions=["json"], with_data=True)
            except Exception:
                arquivos = []
            if arquivos and arquivos[0].bytes:
                campo_importar.value = arquivos[0].bytes.decode(
                    "utf-8", errors="replace")
                campo_importar.error = None
                try:
                    page.update()
                except Exception:
                    pass
                comp.notificar(page, "Arquivo carregado. Confira o modo "
                                     "e toque em Importar.")

        if getattr(page, "run_task", None):
            page.run_task(escolher)

    return comp.tela([
        comp.cabecalho(ft.Icons.BACKUP, "Dados e backup",
                       "Seus dados são seus: exporte quando quiser.",
                       cor=paleta.CORES_MATERIA[2]),
        comp.cartao(ft.Column(controls=[
            ft.Text("Exportar", size=16, weight=ft.FontWeight.W_600),
            ft.Text("Gera um arquivo JSON com tarefas, notas, cartões, "
                    "objetivos e demais dados. A API key da IA nunca "
                    "entra no backup.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            comp.botao_primario("Exportar backup", ft.Icons.DOWNLOAD,
                                exportar),
        ], spacing=10, tight=True)),
        comp.cartao(ft.Column(controls=[
            ft.Text("Importar", size=16, weight=ft.FontWeight.W_600),
            ft.Text("Mesclar mantém o que existe e adiciona o backup. "
                    "Substituir apaga o atual e restaura o backup.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            seletor_modo,
            campo_importar,
            ft.Row(controls=[
                ft.OutlinedButton("Escolher arquivo",
                                  icon=ft.Icons.UPLOAD_FILE, height=50,
                                  on_click=escolher_arquivo),
                comp.botao_primario("Importar", ft.Icons.UPLOAD, importar),
            ], wrap=True, spacing=10, run_spacing=10),
        ], spacing=12, tight=True)),
    ], spacing=14)


def tela_config_permissoes(page, banco, navegar=None, servico=None):
    itens = [
        ("Notificações (POST_NOTIFICATIONS)",
         "Para lembretes chegarem com som mesmo com o app fechado. "
         "Você pode negar: o app continua funcionando e avisa só "
         "dentro dele.", ft.Icons.NOTIFICATIONS_OUTLINED),
        ("Alarmes exatos (SCHEDULE_EXACT_ALARM)",
         "Para o lembrete tocar no horário cravado (fim do Pomodoro, "
         "hora da prova). Sem liberar, o Android pode atrasar alguns "
         "minutos.", ft.Icons.ALARM_OUTLINED),
        ("Iniciar após reiniciar (RECEIVE_BOOT_COMPLETED)",
         "Para os lembretes agendados sobreviverem a reiniciar o "
         "aparelho.", ft.Icons.RESTART_ALT),
        ("Vibração (VIBRATE)",
         "Para o aparelho vibrar junto com o aviso, se você deixar "
         "ligado em Notificações.", ft.Icons.VIBRATION),
        ("Internet",
         "Só para falar com a IA que você configurar (Gemini/GPT) com "
         "a sua chave. Seus dados de estudo ficam no aparelho.",
         ft.Icons.WIFI_OUTLINED),
    ]
    controles = [
        comp.cabecalho(ft.Icons.LOCK, "Permissões",
                       "O que o LifeHub pede, e por quê — sem letra miúda.",
                       cor=paleta.CORES_MATERIA[4]),
        comp.lista_itens([
            comp.item_lista(titulo, detalhe, icone=icone, trailing=ft.Text(""))
            for titulo, detalhe, icone in itens
        ]),
        comp.cartao(ft.Column(controls=[
            ft.Text("Economia de bateria", size=15,
                    weight=ft.FontWeight.W_600),
            ft.Text("Alguns aparelhos (ex.: Huawei) atrasam avisos de "
                    "apps em segundo plano. Se um lembrete atrasar, "
                    "libere o LifeHub da otimização de bateria nas "
                    "configurações do Android.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=6, tight=True)),
    ]
    if navegar:
        controles.append(comp.botao_primario(
            "Ajustar notificações", ft.Icons.NOTIFICATIONS,
            lambda e: navegar("config_notificacoes")))
    return comp.tela(controles, spacing=14)


def tela_config_sobre(page, banco, atualizar=None) -> ft.Column:
    return comp.tela([
        comp.cabecalho(ft.Icons.INFO, "Sobre",
                       "LifeHub — sua vida de estudos organizada."),
        comp.cartao(ft.Column(controls=[
            ft.Text("LifeHub 0.5.0", size=20, weight=ft.FontWeight.BOLD),
            ft.Text("Tarefas, estudos, foco, objetivos e finanças num "
                    "app só, com dados salvos neste aparelho. Feito por "
                    "Suricatos Anônimos.",
                    size=14, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Row(controls=[
                ft.OutlinedButton(
                    "GitHub", icon=ft.Icons.CODE, height=50,
                    url="https://github.com/suricatosanonimos"),
                ft.OutlinedButton(
                    "Instagram", icon=ft.Icons.CAMERA_ALT, height=50,
                    url="https://www.instagram.com/suricatos_anonimos/"),
            ], wrap=True, spacing=10, run_spacing=10),
        ], spacing=12, tight=True)),
    ], spacing=14)


# --------------------------------------------------------------- onboarding
_PASSOS = [
    (ft.Icons.TODAY, "Bem-vindo ao LifeHub",
     "Hoje mostra o que importa agora: tarefas, revisões vencidas e "
     "seu foco do dia. Sem cadastro, sem nuvem — tudo neste aparelho."),
    (ft.Icons.SCHOOL, "Estude com revisão espaçada",
     "Em Estudar ficam flashcards, Pomodoro, notas e matérias com cor "
     "fixa. Em Vida: objetivos, hábitos, finanças e humor."),
    (ft.Icons.NOTIFICATIONS, "Lembretes que chegam",
     "Tarefas e compromissos podem avisar com som, mesmo com o app "
     "fechado. Você controla tudo em Mais → Configurações."),
]


def tela_onboarding(page, banco, estado, ao_concluir) -> ft.Column:
    """3 passos acolhedores, pular a qualquer hora, templates opcionais.

    estado: EstadoApp (passo e templates escolhidos fora da tela).
    ao_concluir(): chamado ao terminar/pular (main volta para Hoje).
    """
    passo = max(0, min(2, estado.onboarding_passo))
    icone, titulo, texto = _PASSOS[passo]

    def concluir(e=None):
        aplicar_templates(banco, estado.onboarding_templates)
        banco.salvar_config(CHAVE_ONBOARDING, "1")
        estado.onboarding_passo = -1
        ao_concluir()

    def avancar(e=None):
        if passo >= 2:
            concluir()
        else:
            estado.onboarding_passo = passo + 1
            ao_concluir()  # main redesenha a tela atual

    controles = [
        ft.Container(height=24),
        ft.Row(controls=[
            comp.selo(icone, paleta.PRIMARIA, 64),
        ], alignment=ft.MainAxisAlignment.CENTER),
        ft.Text(titulo, size=26, weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER),
        ft.Text(texto, size=15, color=ft.Colors.ON_SURFACE_VARIANT,
                text_align=ft.TextAlign.CENTER),
        ft.Row(controls=[
            ft.Container(
                width=28 if i == passo else 10, height=10,
                border_radius=5,
                bgcolor=ft.Colors.PRIMARY if i == passo
                else ft.Colors.SURFACE_CONTAINER_HIGH)
            for i in range(3)
        ], alignment=ft.MainAxisAlignment.CENTER, spacing=8),
    ]
    if passo == 2:
        controles.append(comp.titulo_secao("Começar com (opcional)"))
        itens = []
        for chave, rotulo, detalhe in TEMPLATES:
            escolhido = chave in estado.onboarding_templates

            def alternar(e, c=chave):
                if c in estado.onboarding_templates:
                    estado.onboarding_templates.discard(c)
                else:
                    estado.onboarding_templates.add(c)
                ao_concluir()

            itens.append(comp.item_lista(
                rotulo, detalhe,
                leading=ft.Checkbox(value=escolhido, on_change=alternar),
                trailing=ft.Text(""), on_click=alternar))
        controles.append(comp.lista_itens(itens))
    controles += [
        ft.Row(controls=[
            ft.TextButton("Pular", on_click=concluir, height=50),
            comp.botao_primario(
                "Começar" if passo == 2 else "Continuar",
                ft.Icons.ARROW_FORWARD, avancar),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
    ]
    return comp.tela(controles, spacing=16)
