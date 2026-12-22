"""Hubs (Estudar/Vida/Mais), configurações em sub-telas separadas,
onboarding de primeiro uso e matérias.

Navegação por callback `navegar(rota)` (pilha em app/layout.py, montada
em main.py). As telas de módulo da fase 2 moram em app/hoje.py,
app/tarefas.py, app/agenda.py, app/vida.py e app/busca.py.
"""

import json
import threading

import flet as ft

from app import componentes as comp
from app import ia
from app import tema as paleta
from app import util
from app.templates import TEMPLATES, aplicar_templates

CHAVE_ONBOARDING = "onboarding_concluido"

# Aceite dos termos de privacidade (primeira entrada): versão e data
# ficam no banco cifrado; se a versão mudar, pede aceite de novo.
# Não entra no backup: aparelho novo pede o aceite da pessoa.
VERSAO_TERMOS = "1"
CHAVE_TERMOS_VERSAO = "termos_aceitos_versao"
CHAVE_TERMOS_EM = "termos_aceitos_em"

TERMOS_RESUMO = [
    ("Seus dados são seus",
     "O Meu Dia não rouba, não vende e não compartilha suas "
     "informações. Não há conta, não há servidor nosso, não há "
     "anúncios nem rastreamento."),
    ("Tudo fica neste aparelho",
     "Tarefas, notas, finanças e o resto moram num banco cifrado "
     "neste aparelho. Só saem daqui se você exportar um backup ou "
     "compartilhar um arquivo por vontade própria."),
    ("IA é opcional, com a sua chave",
     "O assistente de IA só funciona se você colar a sua própria "
     "chave (Gemini/GPT/Groq/Grok). Nesse caso, o texto que você "
     "enviar no chat vai para o provedor que você escolheu — e a "
     "chave fica cifrada aqui, nunca no backup."),
    ("Clima sem localização",
     "O clima usa a cidade que você digitar (Open-Meteo), sem GPS "
     "e sem permissão de localização. Dá para desligar em "
     "Configurações → Hoje e clima."),
    ("Lembretes locais",
     "Os avisos são agendados no próprio Android. Nada é enviado "
     "para fora para te lembrar de uma tarefa."),
]

# Versão exibida no Sobre — manter igual ao `version` do pyproject.toml
# (conferido em tests/test_cripto.py).
VERSAO_APP = "0.7.0"
DESENVOLVEDOR = "Dev Orbit Tech"
URL_GITHUB = "https://github.com/suricatosanonimos/lifehub-flet"
URL_INSTAGRAM = "https://www.instagram.com/suricatos_anonimos/"
URL_LINKTREE = "https://linktr.ee/suricatosanonimos"
URL_PRIVACIDADE = "https://suricatosanonimos.github.io/meu-dia-privacidade.html"
URL_LICENCA = "https://github.com/suricatosanonimos/lifehub-flet/blob/main/LICENSE"

# Teto do arquivo de backup importado: protege de arquivo gigante/
# errado travar o aparelho ao ler e interpretar o JSON.
LIMITE_BACKUP_BYTES = 50 * 1024 * 1024


def _tamanho_legivel(nbytes: int) -> str:
    if nbytes >= 1024 * 1024:
        return f"{nbytes / (1024 * 1024):.1f} MB".replace(".", ",")
    return f"{max(1, round(nbytes / 1024))} KB"


def _contar_registros_backup(texto: str) -> int:
    """Quantos registros o backup tem (para a confirmação de substituir).

    Conta direto do JSON lido, sem depender de função do backup.py.
    Levanta ValueError com mensagem clara se não for um backup válido.
    """
    try:
        pacote = json.loads(texto)
    except (ValueError, TypeError) as erro:
        raise ValueError(
            "Arquivo de backup inválido (não é JSON).") from erro
    if not isinstance(pacote, dict) \
            or pacote.get("formato") != "lifehub-backup":
        raise ValueError("Este arquivo não é um backup do Meu Dia.")
    dados = pacote.get("dados")
    if not isinstance(dados, dict):
        raise ValueError("Backup sem dados.")
    total = 0
    for linhas in dados.values():
        if isinstance(linhas, list):
            total += len(linhas)
    return total


def _file_picker(page):
    """Um FilePicker só por página (reaproveitado a cada exportar/importar).

    Criar um novo a cada clique acumulava serviços em page.services.
    """
    seletor = getattr(page, "_lifehub_file_picker", None)
    if seletor is None:
        seletor = ft.FilePicker()
        try:
            page._lifehub_file_picker = seletor
        except Exception:
            pass
    servicos = getattr(page, "services", None)
    if servicos is not None and seletor not in servicos:
        servicos.append(seletor)
    return seletor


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
                "Idioma", "Português, English ou Español",
                icone=ft.Icons.LANGUAGE_OUTLINED,
                cor=paleta.CORES_MATERIA[5],
                on_click=lambda e: navegar("config_idioma")),
            comp.item_lista(
                "Acessibilidade",
                "Tamanho da fonte e reduzir animações",
                icone=ft.Icons.ACCESSIBILITY_NEW_OUTLINED,
                cor=paleta.CORES_MATERIA[6],
                on_click=lambda e: navegar("config_acessibilidade")),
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
                "Dados e backup", "Guardar uma cópia dos seus dados",
                icone=ft.Icons.BACKUP_OUTLINED,
                cor=paleta.CORES_MATERIA[2],
                on_click=lambda e: navegar("config_dados")),
            comp.item_lista(
                "Privacidade e PIN",
                "Banco cifrado no aparelho e bloqueio por PIN",
                icone=ft.Icons.SHIELD_OUTLINED,
                cor=paleta.CORES_MATERIA[2],
                on_click=lambda e: navegar("config_privacidade")),
            comp.item_lista(
                "Permissões", "O que o app pede e por quê",
                icone=ft.Icons.LOCK_OUTLINED,
                cor=paleta.CORES_MATERIA[4],
                on_click=lambda e: navegar("config_permissoes")),
            comp.item_lista(
                "Termos de privacidade",
                "O que o app guarda e o seu aceite",
                icone=ft.Icons.DESCRIPTION_OUTLINED,
                cor=paleta.CORES_MATERIA[2],
                on_click=lambda e: navegar("config_termos")),
            comp.item_lista(
                "Sobre", "Meu Dia, GitHub e Instagram",
                icone=ft.Icons.INFO_OUTLINED,
                on_click=lambda e: navegar("config_sobre")),
        ])


def tela_config_idioma(page, banco, atualizar) -> ft.Column:
    """Interface language: pt-BR (default), English or Español.

    Applies immediately (screen rebuilds in the new language) and is
    saved in the encrypted DB. User data is never translated.
    """
    from app import i18n

    atual = i18n.atual()

    def escolher(codigo):
        def ao_clicar(e):
            banco.salvar_config(i18n.CHAVE_IDIOMA, i18n.definir(codigo))
            atualizar()
            comp.notificar(page, "Idioma aplicado e salvo.",
                           ft.Icons.LANGUAGE)
        return ao_clicar

    itens = []
    for codigo, rotulo in i18n.IDIOMAS:
        itens.append(comp.item_lista(
            rotulo, "",
            trailing=ft.Icon(
                ft.Icons.CHECK_CIRCLE if atual == codigo
                else ft.Icons.RADIO_BUTTON_UNCHECKED,
                color=ft.Colors.PRIMARY if atual == codigo
                else ft.Colors.ON_SURFACE_VARIANT),
            on_click=escolher(codigo)))
    return comp.tela([
        comp.cabecalho(
            ft.Icons.LANGUAGE, "Idioma",
            "O idioma vale na hora e fica salvo neste aparelho."),
        comp.lista_itens(itens),
    ], spacing=14)


def tela_config_acessibilidade(page, banco, atualizar) -> ft.Column:
    """Font size and reduce animations (screen-reader friendly app)."""
    from app import i18n

    def escolher_fonte(chave):
        def ao_clicar(e):
            i18n.definir_fonte(chave)
            banco.salvar_config(i18n.CHAVE_FONTE, chave)
            atualizar()
            comp.notificar(page, "Acessibilidade aplicada e salva.",
                           ft.Icons.ACCESSIBILITY_NEW)
        return ao_clicar

    def alternar_animacoes(e):
        valor = bool(e.control.value)
        i18n.definir_reduzir_animacoes(valor)
        banco.salvar_config(i18n.CHAVE_REDUZIR_ANIMACOES,
                            "1" if valor else "0")
        atualizar()
        comp.notificar(page, "Acessibilidade aplicada e salva.",
                       ft.Icons.ACCESSIBILITY_NEW)

    opcoes_fonte = [("padrao", "Padrão"), ("grande", "Grande"),
                    ("extra", "Extra grande")]
    itens = []
    for chave, rotulo in opcoes_fonte:
        itens.append(comp.item_lista(
            rotulo, "",
            trailing=ft.Icon(
                ft.Icons.CHECK_CIRCLE if i18n.chave_fonte() == chave
                else ft.Icons.RADIO_BUTTON_UNCHECKED,
                color=ft.Colors.PRIMARY if i18n.chave_fonte() == chave
                else ft.Colors.ON_SURFACE_VARIANT),
            on_click=escolher_fonte(chave)))
    return comp.tela([
        comp.cabecalho(
            ft.Icons.ACCESSIBILITY_NEW, "Acessibilidade",
            "A fonte maior ajuda a ler sem forçar a vista."),
        comp.titulo_secao("Tamanho da fonte"),
        comp.lista_itens(itens),
        comp.cartao(ft.Column(controls=[
            ft.Switch(
                label="Reduzir animações",
                value=i18n.reduzir_animacoes(),
                height=48,
                on_change=alternar_animacoes),
            ft.Text("Menos movimento nas transições e na abertura.",
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=6, tight=True)),
    ], spacing=14)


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
         "Fundo arejado, acento azul. Bom em ambiente claro."),
        ("escuro", "Escuro", ft.Icons.DARK_MODE,
         "Azul-ardósia profundo, suave para a noite."),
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
                        if isinstance(cache.get("temperatura"),
                                      (int, float)) else "")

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
                "Meu Dia", "Teste de notificação — som e vibração ok?"))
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
    """IA e API: provedor, chave e modelo — cada provedor com os seus.

    Trocar de provedor troca chave e modelo da tela (sem perder o que
    foi digitado e ainda não salvo), porque a chave de um provedor
    nunca serve no outro. "Testar conexão" salva o que está na tela
    e faz uma chamada mínima de verdade, mostrando o resultado aqui
    mesmo, em pt-BR — é assim que a pessoa descobre na hora se o
    problema é chave, modelo, cota ou rede.
    """
    avisos_migracao = ia.migrar_configuracao(banco)
    provedor_inicial = ia.normalizar_provedor(
        banco.obter_config("ia_provedor", "gemini"))
    # Rascunho por provedor: o que foi digitado e não salvo não some
    # (nem vaza para outro provedor) ao trocar o seletor.
    rascunhos = {}
    estado = {"provedor": provedor_inicial, "testando": False}

    provedor = ft.Dropdown(
        label="Provedor de IA",
        value=provedor_inicial,
        border_radius=comp.RAIO, filled=True, expand=True,
        options=[
            ft.DropdownOption(key=chave_prov, text=info["nome"])
            for chave_prov, info in ia.PROVEDORES.items()
        ],
    )
    chave = comp.campo_texto(
        "Sua chave de IA (API key)",
        value=ia.chave_configurada(banco, provedor_inicial),
        hint_text="Cole aqui a chave criada no site do provedor",
        password=True, can_reveal_password=True, expand=True)
    chave.prefix_icon = ft.Icons.KEY
    campo_modelo = comp.campo_texto(
        "Modelo (deixe vazio para usar o padrão)",
        value=banco.obter_config(f"ia_modelo_{provedor_inicial}", ""),
        hint_text=f"Padrão atual: {ia.MODELOS[provedor_inicial]}",
        expand=True)
    campo_modelo.prefix_icon = ft.Icons.SMART_TOY_OUTLINED
    texto_padrao = ft.Text("", size=12.5,
                           color=ft.Colors.ON_SURFACE_VARIANT)
    texto_status = ft.Text(
        "\n".join(avisos_migracao), size=13,
        color=ft.Colors.ON_SURFACE_VARIANT,
        visible=bool(avisos_migracao))
    progresso = ft.ProgressBar(visible=False, bar_height=6,
                               border_radius=6)
    botao_testar = comp.botao_primario(
        "Testar conexão", ft.Icons.WIFI_TETHERING, None)
    botao_salvar = comp.botao_primario(
        "Salvar configuração", ft.Icons.SAVE, None)

    def atualizar_tela():
        try:
            page.update()
        except Exception:
            pass

    def mostrar_status(mensagem):
        texto_status.value = mensagem
        texto_status.visible = bool(mensagem)
        atualizar_tela()

    def mostrar_padrao():
        atual = estado["provedor"]
        info = ia.PROVEDORES[atual]
        chave.label = f"Chave do {info['nome']} (API key)"
        chave.hint_text = (
            f"Cole a chave de {info['onde_criar']} "
            f"(começa com {info['formato']})")
        campo_modelo.hint_text = f"Padrão atual: {info['modelo']}"
        texto_padrao.value = (
            f"Modelo padrão do app para o {info['nome']}: "
            f"{info['modelo']}. Se o provedor aposentar o modelo e a "
            "IA parar com erro de modelo não encontrado, escreva aqui "
            "o nome novo indicado pelo provedor — não precisa "
            "atualizar o app. Cada provedor guarda a própria chave e "
            "o próprio modelo neste aparelho.")

    def trocar_provedor(e):
        anterior = estado["provedor"]
        rascunhos[anterior] = (chave.value or "", campo_modelo.value or "")
        atual = ia.normalizar_provedor(provedor.value)
        estado["provedor"] = atual
        if atual in rascunhos:
            chave.value, campo_modelo.value = rascunhos[atual]
        else:
            chave.value = ia.chave_configurada(banco, atual)
            campo_modelo.value = banco.obter_config(
                f"ia_modelo_{atual}", "")
        chave.error = None
        campo_modelo.error = None
        mostrar_padrao()
        mostrar_status("")
        atualizar_tela()

    provedor.on_select = trocar_provedor
    mostrar_padrao()

    def usar_padrao(e):
        campo_modelo.value = ""
        campo_modelo.error = None
        atualizar_tela()

    def salvar_interno():
        """Salva o que está na tela. Devolve (provedor, chave, modelo,
        avisos) ou None se o modelo digitado for inválido."""
        atual = ia.normalizar_provedor(provedor.value)
        estado["provedor"] = atual
        digitado = (campo_modelo.value or "").strip()
        try:
            modelo = ia.normalizar_modelo(atual, digitado)
        except ia.ErroIA as erro:
            comp.erro_campo(campo_modelo, str(erro))
            comp.notificar(page, str(erro), ft.Icons.ERROR_OUTLINE)
            mostrar_status(str(erro))
            return None
        avisos = []
        if digitado and ia.modelo_aposentado(atual, digitado):
            avisos.append(
                f"O modelo “{digitado}” foi aposentado pelo provedor; "
                f"salvei usando o padrão {modelo}.")
            campo_modelo.value = ""
        limpa = ia.salvar_chave(banco, atual, chave.value or "")
        chave.value = limpa  # mostra a chave já sem espaço/quebra
        banco.salvar_config("ia_provedor", atual)
        # Igual ao padrão (ou vazio) grava vazio: assim, quando o app
        # atualizar o padrão, a pessoa acompanha sem mexer aqui.
        banco.salvar_config(
            f"ia_modelo_{atual}",
            "" if not digitado or modelo == ia.MODELOS.get(atual)
            else modelo)
        rascunhos[atual] = (limpa, campo_modelo.value or "")
        aviso = ia.aviso_formato_chave(atual, limpa)
        if aviso and limpa:
            avisos.append(aviso)
        return atual, limpa, modelo, avisos

    def salvar(e):
        resultado = salvar_interno()
        if resultado is None:
            return
        _, limpa, _, avisos = resultado
        if not limpa:
            mostrar_status(
                "Provedor e modelo salvos, mas falta colar a chave "
                "para a IA funcionar.")
            comp.notificar(page, "Falta colar a chave de IA.",
                           ft.Icons.KEY)
            return
        mostrar_status("\n".join(avisos))
        comp.notificar(
            page,
            "Configuração salva neste aparelho."
            + (" Atenção ao aviso na tela." if avisos else ""),
            ft.Icons.WARNING_AMBER_OUTLINED if avisos
            else ft.Icons.CHECK_CIRCLE)

    def testar(e):
        if estado["testando"]:
            return
        resultado = salvar_interno()
        if resultado is None:
            return
        atual, limpa, modelo, avisos = resultado
        if not limpa:
            aviso = ia.aviso_formato_chave(atual, limpa)
            comp.erro_campo(chave, aviso)
            mostrar_status(aviso)
            comp.notificar(page, aviso, ft.Icons.KEY)
            return
        estado["testando"] = True
        botao_testar.disabled = True
        botao_salvar.disabled = True
        progresso.visible = True
        mostrar_status(
            f"Testando conexão com o {ia.nome_provedor(atual)} "
            f"(modelo {modelo})…")

        def trabalho():
            try:
                mensagem = ia.testar_conexao(atual, limpa, modelo)
                erro = None
            except Exception as exc:  # ErroIA já vem em pt-BR
                mensagem, erro = None, exc
            estado["testando"] = False
            botao_testar.disabled = False
            botao_salvar.disabled = False
            progresso.visible = False
            if erro is None:
                mostrar_status(
                    "✅ " + mensagem
                    + ("\n" + "\n".join(avisos) if avisos else ""))
                comp.notificar(page, "Conexão com a IA funcionando!")
            else:
                mostrar_status(
                    f"❌ Não conectou: {erro}"
                    + ("\n" + "\n".join(avisos) if avisos else ""))
                comp.notificar(page, "A IA não conectou. Veja o "
                               "motivo na tela.",
                               ft.Icons.ERROR_OUTLINE)
            atualizar_tela()

        threading.Thread(target=trabalho, daemon=True).start()

    botao_salvar.on_click = salvar
    botao_testar.on_click = testar

    return comp.tela([
        comp.cabecalho(ft.Icons.KEY, "IA e API",
                       "Sua chave, suas regras.", cor=paleta.CORES_MATERIA[1]),
        comp.cartao(ft.Column(controls=[
            ft.Text(
                "“API key” é a sua chave pessoal de acesso à IA — como "
                "uma senha do serviço, criada na sua conta do provedor "
                "escolhido (Google AI Studio, OpenAI, Groq ou xAI). É "
                "com ela que o app fala com a IA, e o uso é cobrado "
                "na sua conta do provedor.",
                size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Row(controls=[provedor]),
            ft.Row(controls=[chave]),
            ft.Row(controls=[campo_modelo]),
            ft.Row(controls=[
                ft.TextButton("Usar o modelo padrão",
                              icon=ft.Icons.RESTART_ALT,
                              on_click=usar_padrao),
            ], alignment=ft.MainAxisAlignment.END),
            texto_padrao,
            progresso,
            texto_status,
            botao_testar,
            ft.Text(
                "“Testar conexão” salva o que está nesta tela e faz "
                "uma chamada curtinha de verdade para o provedor, "
                "mostrando aqui se funcionou ou qual é o problema "
                "(chave, modelo, cota ou rede).",
                size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            botao_salvar,
            ft.Text(
                "A chave fica guardada só no banco local deste aparelho: "
                "nunca vai para o código, para o repositório nem para o "
                "arquivo de backup. Não compartilhe a chave com ninguém.",
                size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=14, tight=True)),
    ], spacing=14)


def _share(page):
    """One Share service per page (Android share sheet)."""
    servico = getattr(page, "_meudia_share", None)
    if servico is None:
        servico = ft.Share()
        try:
            page._meudia_share = servico
        except Exception:
            pass
    servicos = getattr(page, "services", None)
    if servicos is not None and servico not in servicos:
        servicos.append(servico)
    return servico


def tela_config_dados(page, banco, atualizar, servico=None) -> ft.Column:
    """Backup for normal people: one tap out, preview before in.

    Export builds a dated .meudia file and opens the Android share
    sheet (Drive, WhatsApp, files...), falling back to "save file".
    Import picks a file, shows what is inside (counts + date) and
    only then asks merge vs replace — nothing is deleted without an
    explicit confirmation. Legacy JSON backups still import.
    """
    from app import backup

    estado = {"ocupado": False}
    status = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)
    botoes = {}

    def definir_ocupado(ocupado, mensagem=""):
        estado["ocupado"] = ocupado
        status.value = mensagem
        for botao in botoes.values():
            botao.disabled = ocupado
        try:
            page.update()
        except Exception:
            pass

    def _ultimo_backup_texto():
        ultimo = backup._data_config(banco, backup.CHAVE_ULTIMO_BACKUP)
        if ultimo is None:
            return "Você ainda não fez backup neste aparelho."
        return f"Último backup: {ultimo:%d/%m/%Y}."

    texto_ultimo = ft.Text(_ultimo_backup_texto(), size=13,
                           color=ft.Colors.ON_SURFACE_VARIANT)

    # ---------------------------------------------------------- export
    def exportar(senha=None):
        if estado["ocupado"]:
            return
        definir_ocupado(True, "Gerando o backup…")

        async def compartilhar(dados, nome):
            try:
                resultado = await _share(page).share_files(
                    [ft.ShareFile(data=dados, name=nome,
                                  mime_type="application/octet-stream")],
                    title="Backup do Meu Dia")
                if resultado is not None:
                    backup.registrar_backup_feito(banco)
                    texto_ultimo.value = _ultimo_backup_texto()
                    comp.notificar(page, "Backup pronto para guardar.")
                    return
            except Exception:
                pass
            # Fallback: classic save-file dialog.
            try:
                caminho = await _file_picker(page).save_file(
                    dialog_title="Salvar backup do Meu Dia",
                    file_name=nome, allowed_extensions=["meudia"],
                    src_bytes=dados)
                if caminho:
                    backup.registrar_backup_feito(banco)
                    texto_ultimo.value = _ultimo_backup_texto()
                    comp.notificar(page, "Backup salvo.")
                    return
            except Exception:
                pass
            comp.notificar(
                page, "Não consegui abrir o compartilhamento agora. "
                      "Tente de novo.", ft.Icons.ERROR_OUTLINE)

        def gerar():
            try:
                dados = backup.exportar_arquivo(banco, senha or None)
            except Exception:
                definir_ocupado(False)
                comp.notificar(
                    page, "Não consegui gerar o backup agora. "
                          "Tente de novo.", ft.Icons.ERROR_OUTLINE)
                return
            try:
                if getattr(page, "run_task", None):
                    page.run_task(compartilhar, dados,
                                  backup.nome_arquivo_backup())
                else:
                    comp.notificar(page, "Backup gerado.")
            finally:
                definir_ocupado(False)

        threading.Thread(target=gerar, daemon=True).start()

    def exportar_com_senha(e):
        campo = comp.campo_texto(
            "Senha do backup", password=True, can_reveal_password=True,
            hint_text="Guarde bem: sem ela o backup não abre")

        def confirmar(ev):
            senha = (campo.value or "").strip()
            if len(senha) < 4:
                comp.erro_campo(campo, "Use pelo menos 4 caracteres.")
                return
            comp.fechar_dialogo(page)
            exportar(senha)

        comp.dialogo(page, "Backup protegido por senha",
                     ft.Column(controls=[
                         ft.Text("Só quem tiver a senha consegue abrir "
                                 "este backup. Anote num lugar seguro.",
                                 size=13.5),
                         campo,
                     ], spacing=12, tight=True),
                     [ft.TextButton(
                         "Cancelar",
                         on_click=lambda ev: comp.fechar_dialogo(page)),
                      ft.FilledButton("Gerar backup", on_click=confirmar)])

    # ---------------------------------------------------------- import
    def executar_importacao(pacote, modo):
        definir_ocupado(True, "Importando o backup…")

        def importar_thread():
            try:
                contagem = backup.importar(banco, pacote, modo)
            except ValueError as erro:
                definir_ocupado(False)
                comp.notificar(page, str(erro), ft.Icons.ERROR_OUTLINE)
                return
            except Exception:
                definir_ocupado(False)
                comp.notificar(
                    page, "Não consegui importar: o arquivo pode estar "
                          "corrompido. Nada foi alterado.",
                    ft.Icons.ERROR_OUTLINE)
                return
            total = sum(contagem.values())
            if servico:
                try:
                    servico.reagendar_tudo()
                except Exception:
                    pass
            definir_ocupado(False)
            try:
                atualizar()
            except Exception:
                pass
            comp.notificar(
                page, f"Backup importado: {total} registro(s) "
                      f"({'mesclado' if modo == 'mesclar' else 'restaurado'}).")

        threading.Thread(target=importar_thread, daemon=True).start()

    def mostrar_previa(previa, nome_arquivo):
        linhas = []
        if previa["exportado_em"]:
            try:
                from datetime import datetime as _dt
                quando = _dt.fromisoformat(previa["exportado_em"])
                linhas.append(ft.Text(
                    f"Feito em {quando:%d/%m/%Y às %H:%M}",
                    size=13.5, weight=ft.FontWeight.W_600))
            except ValueError:
                pass
        if previa["itens"]:
            linhas.append(ft.Text(
                " · ".join(f"{n} {rotulo}" for rotulo, n in previa["itens"]),
                size=13.5))
        else:
            linhas.append(ft.Text("Este backup está vazio.", size=13.5))
        linhas.append(ft.Text(
            "Mesclar mantém o que você tem e adiciona o backup. "
            "Substituir apaga os dados atuais e restaura o backup "
            "(a chave da IA é mantida).",
            size=13, color=ft.Colors.ON_SURFACE_VARIANT))

        def escolher(modo):
            comp.fechar_dialogo(page)
            if modo == "substituir":
                comp.confirmar(
                    page, "Substituir todos os dados?",
                    f"O backup tem {previa['total']} registro(s). Os "
                    "dados atuais deste aparelho serão apagados e "
                    "trocados pelos do backup.",
                    "Substituir",
                    lambda: executar_importacao(previa["pacote"], modo),
                    destrutivo=True)
            else:
                executar_importacao(previa["pacote"], modo)

        comp.dialogo(
            page, "O que tem neste backup",
            ft.Column(controls=linhas, spacing=10, tight=True),
            [ft.TextButton("Cancelar",
                           on_click=lambda ev: comp.fechar_dialogo(page)),
             ft.OutlinedButton("Substituir tudo",
                               on_click=lambda ev: escolher("substituir")),
             ft.FilledButton("Mesclar",
                             on_click=lambda ev: escolher("mesclar"))])

    def preparar_importacao(dados, nome_arquivo, senha=None):
        definir_ocupado(True, "Conferindo o backup…")

        def conferir():
            try:
                previa = backup.previa(banco, dados, senha)
            except backup.SenhaNecessaria:
                definir_ocupado(False)
                pedir_senha(dados, nome_arquivo)
                return
            except ValueError as erro:
                definir_ocupado(False)
                comp.notificar(page, str(erro), ft.Icons.ERROR_OUTLINE)
                return
            definir_ocupado(False)
            mostrar_previa(previa, nome_arquivo)

        threading.Thread(target=conferir, daemon=True).start()

    def pedir_senha(dados, nome_arquivo):
        campo = comp.campo_texto("Senha do backup", password=True,
                                 can_reveal_password=True)

        def confirmar(ev):
            senha = (campo.value or "").strip()
            if not senha:
                comp.erro_campo(campo, "Digite a senha do backup.")
                return
            comp.fechar_dialogo(page)
            preparar_importacao(dados, nome_arquivo, senha)

        comp.dialogo(page, "Backup protegido",
                     ft.Column(controls=[
                         ft.Text("Este backup foi protegido com senha. "
                                 "Digite para abrir.", size=13.5),
                         campo,
                     ], spacing=12, tight=True),
                     [ft.TextButton(
                         "Cancelar",
                         on_click=lambda ev: comp.fechar_dialogo(page)),
                      ft.FilledButton("Abrir backup", on_click=confirmar)])

    def escolher_arquivo(e):
        if estado["ocupado"]:
            return

        async def escolher():
            try:
                arquivos = await _file_picker(page).pick_files(
                    dialog_title="Escolher backup do Meu Dia",
                    allowed_extensions=["meudia", "json"], with_data=True)
            except Exception:
                arquivos = []
            if not arquivos:
                return
            arquivo = arquivos[0]
            dados = arquivo.bytes or b""
            if len(dados) > LIMITE_BACKUP_BYTES:
                comp.notificar(
                    page,
                    f"Arquivo grande demais "
                    f"({_tamanho_legivel(len(dados))}; limite de "
                    f"{_tamanho_legivel(LIMITE_BACKUP_BYTES)}). "
                    "Confira se é o backup certo.",
                    ft.Icons.ERROR_OUTLINE)
                return
            preparar_importacao(dados, arquivo.name or "backup")

        if getattr(page, "run_task", None):
            page.run_task(escolher)

    botoes["exportar"] = comp.botao_primario(
        "Fazer backup", ft.Icons.SHARE, lambda e: exportar())
    botoes["exportar_senha"] = ft.OutlinedButton(
        "Backup com senha", icon=ft.Icons.LOCK_OUTLINED, height=50,
        on_click=exportar_com_senha)
    botoes["importar"] = comp.botao_primario(
        "Importar backup", ft.Icons.UPLOAD_FILE, escolher_arquivo)

    controles = [
        comp.cabecalho(ft.Icons.BACKUP, "Dados e backup",
                       "Seus dados são seus: guarde uma cópia onde quiser.",
                       cor=paleta.CORES_MATERIA[2]),
    ]
    # Soft reminder banner (dismissible, never nagging).
    try:
        lembrar = backup.deve_lembrar_backup(banco)
    except Exception:
        lembrar = False
    if lembrar:
        def dispensar(e):
            backup.dispensar_lembrete(banco)
            comp.notificar(page, "Beleza, lembro de novo daqui a um mês.")
            try:
                atualizar()
            except Exception:
                pass

        controles.append(comp.cartao(ft.Column(controls=[
            ft.Text("Que tal fazer um backup?", size=15,
                    weight=ft.FontWeight.W_600),
            ft.Text("Faz um tempo que você não guarda uma cópia. "
                    "Um toque e você salva no Drive, no WhatsApp ou "
                    "nos arquivos do aparelho.", size=13,
                    color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Row(controls=[
                ft.FilledButton("Fazer backup agora",
                                on_click=lambda e: exportar()),
                ft.TextButton("Agora não", on_click=dispensar),
            ], wrap=True, spacing=10, run_spacing=10),
        ], spacing=10, tight=True)))
    controles += [
        comp.cartao(ft.Column(controls=[
            ft.Text("Fazer backup", size=16, weight=ft.FontWeight.W_600),
            ft.Text("Gera um arquivo do Meu Dia com tarefas, notas, "
                    "cartões, objetivos e demais dados, e abre o "
                    "compartilhar para você guardar onde quiser. "
                    "A chave da IA nunca entra no backup.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            texto_ultimo,
            botoes["exportar"],
            botoes["exportar_senha"],
        ], spacing=10, tight=True)),
        comp.cartao(ft.Column(controls=[
            ft.Text("Importar backup", size=16,
                    weight=ft.FontWeight.W_600),
            ft.Text("Escolha o arquivo de backup. Antes de importar, "
                    "o app mostra o que tem dentro e pergunta se você "
                    "quer mesclar ou substituir. Nada é apagado sem "
                    "você confirmar.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            botoes["importar"],
            status,
        ], spacing=12, tight=True)),
    ]
    return comp.tela(controles, spacing=14)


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
         "Só para o clima do dia e para falar com a IA que você "
         "configurar (Gemini, GPT, Groq ou Grok) com a sua chave. "
         "Seus dados ficam no aparelho, cifrados — nada é enviado "
         "para servidor nosso (não temos servidor).",
         ft.Icons.WIFI_OUTLINED),
    ]
    controles = [
        comp.cabecalho(ft.Icons.LOCK, "Permissões",
                       "O que o Meu Dia pede, e por quê — sem letra miúda.",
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
                    "libere o Meu Dia da otimização de bateria nas "
                    "configurações do Android.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=6, tight=True)),
    ]
    if navegar:
        controles.append(comp.botao_primario(
            "Ajustar notificações", ft.Icons.NOTIFICATIONS,
            lambda e: navegar("config_notificacoes")))
    return comp.tela(controles, spacing=14)


def _abrir_url(page, url):
    """Abre URL externa via serviço UrlLauncher do Flet 1.1.4
    (page.launch_url não existe nesta versão; botão com url= é o
    outro caminho, usado nos botões do Sobre)."""
    def ao_clicar(e):
        try:
            servico = getattr(page, "_meu_dia_url_launcher", None)
            if servico is None:
                servico = ft.UrlLauncher()
                page._meu_dia_url_launcher = servico
                servicos = getattr(page, "services", None)
                if servicos is not None:
                    servicos.append(servico)
            page.run_task(servico.launch_url, url)
        except Exception:
            pass

    return ao_clicar


def tela_config_sobre(page, banco, atualizar=None) -> ft.Column:
    """Sobre completo: versão, desenvolvedor, contatos, privacidade
    e licença (MIT) — tudo clicável, sem letra miúda."""
    def botao(rotulo, icone, url):
        return ft.OutlinedButton(rotulo, icon=icone, height=50, url=url)

    return comp.tela([
        comp.cabecalho(ft.Icons.WB_SUNNY, "Sobre",
                       "Meu Dia — seu dia organizado, no seu aparelho.",
                       cor=paleta.CORES_MATERIA[4]),
        comp.cartao(ft.Column(controls=[
            ft.Text(f"Meu Dia {VERSAO_APP}", size=20,
                    weight=ft.FontWeight.BOLD),
            ft.Text("Tarefas, estudos, foco, objetivos e finanças num "
                    "app só, sem conta e sem nuvem: seus dados ficam "
                    "cifrados neste aparelho.",
                    size=14, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text(f"Desenvolvido por {DESENVOLVEDOR} · "
                    "Suricatos Anônimos",
                    size=14, weight=ft.FontWeight.W_600),
        ], spacing=10, tight=True)),
        comp.titulo_secao("Contatos e projeto"),
        comp.lista_itens([
            comp.item_lista(
                "GitHub · código aberto",
                "github.com/suricatosanonimos/lifehub-flet",
                icone=ft.Icons.CODE, cor=paleta.CORES_MATERIA[0],
                on_click=_abrir_url(page, URL_GITHUB)),
            comp.item_lista(
                "Instagram · @suricatos_anonimos",
                "Novidades do Meu Dia e do Suricatos",
                icone=ft.Icons.CAMERA_ALT, cor=paleta.CORES_MATERIA[1],
                on_click=_abrir_url(page, URL_INSTAGRAM)),
            comp.item_lista(
                "Linktree · todos os links",
                "linktr.ee/suricatosanonimos",
                icone=ft.Icons.LINK, cor=paleta.CORES_MATERIA[2],
                on_click=_abrir_url(page, URL_LINKTREE)),
        ]),
        comp.titulo_secao("Privacidade e licença"),
        comp.lista_itens([
            comp.item_lista(
                "Política de privacidade",
                "O que o app guarda (só no aparelho) e o que ele "
                "nunca coleta",
                icone=ft.Icons.SHIELD_OUTLINED,
                cor=paleta.CORES_MATERIA[2],
                on_click=_abrir_url(page, URL_PRIVACIDADE)),
            comp.item_lista(
                "Licença MIT",
                f"© 2026 {DESENVOLVEDOR}. Código aberto: use, copie "
                "e modifique mantendo o aviso de copyright.",
                icone=ft.Icons.DESCRIPTION_OUTLINED,
                cor=paleta.CORES_MATERIA[5],
                on_click=_abrir_url(page, URL_LICENCA)),
        ]),
        ft.Row(controls=[
            botao("GitHub · suricatosanonimos", ft.Icons.CODE, URL_GITHUB),
            botao("Instagram · @suricatos_anonimos", ft.Icons.CAMERA_ALT,
                  URL_INSTAGRAM),
            botao("Linktree", ft.Icons.LINK, URL_LINKTREE),
        ], wrap=True, spacing=10, run_spacing=10),
    ], spacing=14)


def tela_config_privacidade(page, banco, atualizar=None,
                            estado=None) -> ft.Column:
    """Privacidade: banco cifrado + bloqueio por PIN (ativar/trocar/
    desativar). A lógica de chave vive em main.py/seguranca.py e chega
    por estado.seguranca: {protegido, definir_pin(atual, novo|None)}.
    Sem isso (testes/web antiga), a tela explica e não quebra."""
    from app import seguranca

    info = getattr(estado, "seguranca", None) or {}
    protegido = bool(info.get("protegido"))
    definir_pin = info.get("definir_pin")

    campo_atual = comp.campo_texto(
        "PIN atual", password=True, can_reveal_password=False,
        keyboard_type=ft.KeyboardType.NUMBER, max_length=12, expand=True)
    campo_novo = comp.campo_texto(
        "Novo PIN (4 a 12 números)", password=True,
        can_reveal_password=False, keyboard_type=ft.KeyboardType.NUMBER,
        max_length=12, expand=True)
    campo_confirma = comp.campo_texto(
        "Repita o novo PIN", password=True, can_reveal_password=False,
        keyboard_type=ft.KeyboardType.NUMBER, max_length=12, expand=True)
    erro = ft.Text("", size=13, color=ft.Colors.ERROR)

    def falhar(mensagem):
        erro.value = mensagem
        try:
            erro.update()
        except Exception:
            pass

    def aplicar(pin_novo, rotulo_sucesso):
        if definir_pin is None:
            falhar("Bloqueio por PIN indisponível nesta abertura do app.")
            return
        try:
            definir_pin((campo_atual.value or "").strip()
                        if protegido else None, pin_novo)
        except Exception as exc:
            falhar(str(exc) or "Não foi possível aplicar. Confira o PIN.")
            return
        comp.notificar(page, rotulo_sucesso, ft.Icons.SHIELD)
        if atualizar:
            atualizar()

    def ativar_ou_trocar(e):
        novo = (campo_novo.value or "").strip()
        if novo != (campo_confirma.value or "").strip():
            falhar("O novo PIN e a repetição não conferem.")
            return
        aplicar(novo, "PIN ativado. Na próxima abertura, o app pede "
                      "o PIN." if not protegido else "PIN trocado.")

    def desativar(e):
        aplicar(None, "Bloqueio por PIN desativado.")

    controles = [
        comp.cabecalho(ft.Icons.SHIELD, "Privacidade e PIN",
                       "Seus dados, só neste aparelho — e cifrados.",
                       cor=paleta.CORES_MATERIA[2]),
        comp.cartao(ft.Column(controls=[
            ft.Text("Banco cifrado no aparelho", size=15,
                    weight=ft.FontWeight.W_600),
            ft.Text("Tarefas, notas, finanças e a chave da IA ficam num "
                    "arquivo cifrado (AES-256-GCM) com uma chave que "
                    "nasce e mora neste aparelho (armazenamento seguro "
                    "do Android). Copiar o arquivo para outro lugar "
                    "não revela nada. O backup que você exporta é um "
                    "arquivo seu, sem a chave da IA — guarde-o bem.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=6, tight=True)),
        comp.cartao(ft.Column(controls=[
            ft.Text("Bloqueio por PIN: "
                    + ("ativado" if protegido else "desativado"),
                    size=15, weight=ft.FontWeight.W_600),
            ft.Text("Com o PIN ativado, abrir o app exige o PIN e a "
                    "chave do banco fica protegida por ele — nem com "
                    "os arquivos do aparelho dá para ler os dados sem "
                    "o PIN.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text(seguranca.AVISO_PIN, size=13,
                    color=ft.Colors.ERROR),
        ], spacing=6, tight=True)),
    ]
    campos = []
    if protegido:
        campos.append(campo_atual)
    campos += [campo_novo, campo_confirma, erro,
               comp.botao_primario(
                   "Trocar PIN" if protegido else "Ativar PIN",
                   ft.Icons.LOCK, ativar_ou_trocar)]
    if protegido:
        campos.append(ft.OutlinedButton(
            "Desativar PIN", icon=ft.Icons.LOCK_OPEN, height=50,
            on_click=desativar))
    controles.append(comp.cartao(ft.Column(
        controls=campos, spacing=12, tight=True)))
    return comp.tela(controles, spacing=14)


def _itens_termos():
    return comp.lista_itens([
        comp.item_lista(titulo, detalhe, icone=ft.Icons.SHIELD_OUTLINED,
                        cor=paleta.CORES_MATERIA[2], trailing=ft.Text(""))
        for titulo, detalhe in TERMOS_RESUMO
    ])


def tela_aceite_termos(page, ao_aceitar) -> ft.Column:
    """Primeira entrada: aceite dos termos de privacidade.

    ao_aceitar(): chamado só com a caixinha marcada + botão — main
    grava versão/data e segue para o app (onboarding depois).
    """
    estado = {"marcado": False}
    erro = ft.Text("", size=13, color=ft.Colors.ERROR)

    def alternar(e):
        estado["marcado"] = bool(e.control.value)
        erro.value = ""
        try:
            erro.update()
        except Exception:
            pass

    def aceitar(e):
        if not estado["marcado"]:
            erro.value = "Marque a caixinha para continuar."
            try:
                erro.update()
            except Exception:
                pass
            return
        ao_aceitar()

    return comp.tela([
        ft.Container(height=8),
        ft.Row(controls=[comp.selo(ft.Icons.SHIELD, paleta.PRIMARIA, 64)],
               alignment=ft.MainAxisAlignment.CENTER),
        ft.Text("Privacidade, sem letra miúda", size=25,
                weight=ft.FontWeight.BOLD,
                text_align=ft.TextAlign.CENTER),
        ft.Text("Antes de começar, o combinado em linguagem simples:",
                size=15, color=ft.Colors.ON_SURFACE_VARIANT,
                text_align=ft.TextAlign.CENTER),
        _itens_termos(),
        ft.Row(controls=[
            ft.Checkbox(value=False, on_change=alternar),
            ft.Text("Li e aceito os termos de privacidade.",
                    size=14, expand=True),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        erro,
        comp.botao_primario("Aceitar e continuar",
                            ft.Icons.ARROW_FORWARD, aceitar),
        ft.Row(controls=[
            ft.OutlinedButton("Ler a política completa",
                              icon=ft.Icons.DESCRIPTION_OUTLINED,
                              height=50, url=URL_PRIVACIDADE),
        ], alignment=ft.MainAxisAlignment.CENTER, wrap=True),
    ], spacing=14)


def tela_termos(page, banco) -> ft.Column:
    """Termos acessíveis depois (Configurações), com o aceite gravado."""
    versao = banco.obter_config(CHAVE_TERMOS_VERSAO, "")
    em = banco.obter_config(CHAVE_TERMOS_EM, "")
    aceite = (f"Você aceitou a versão {versao} em {em[:10]}."
              if versao and em else
              "Aceite ainda não registrado neste aparelho.")
    return comp.tela([
        comp.cabecalho(ft.Icons.SHIELD, "Termos de privacidade",
                       "O mesmo texto da primeira entrada.",
                       cor=paleta.CORES_MATERIA[2]),
        comp.cartao(ft.Column(controls=[
            ft.Text(aceite, size=14, weight=ft.FontWeight.W_600),
            ft.Text(f"Versão atual dos termos: {VERSAO_TERMOS}. "
                    "Se ela mudar, o app pede um novo aceite.",
                    size=13, color=ft.Colors.ON_SURFACE_VARIANT),
        ], spacing=6, tight=True)),
        _itens_termos(),
        ft.Row(controls=[
            ft.OutlinedButton("Política de privacidade completa",
                              icon=ft.Icons.DESCRIPTION_OUTLINED,
                              height=50, url=URL_PRIVACIDADE),
        ], wrap=True, spacing=10),
    ], spacing=14)


# --------------------------------------------------------------- onboarding
# Tour da primeira abertura: boas-vindas, onde fica cada aba e o que
# ela faz, lembretes/privacidade e templates opcionais. Pular a
# qualquer hora; rever depois em Mais -> Ver apresentação.
_ABAS_TOUR = [
    (ft.Icons.TODAY, "Hoje",
     "A primeira aba: o que importa agora — tarefas do dia, revisões "
     "vencidas, clima e seu foco."),
    (ft.Icons.CHECK_CIRCLE, "Tarefas",
     "Segunda aba: listas, subtarefas, prioridades, prazos e "
     "lembretes com som."),
    (ft.Icons.SCHOOL, "Estudar",
     "Terceira aba: flashcards com revisão espaçada, Pomodoro, notas "
     "e matérias/idiomas com cor fixa."),
    (ft.Icons.FAVORITE, "Vida",
     "Quarta aba: objetivos, hábitos, finanças, humor, aniversários "
     "e vencimentos."),
    (ft.Icons.MORE_HORIZ, "Mais",
     "Última aba: calendário, assistente de IA, busca e todas as "
     "configurações (tema, PIN, backup)."),
]

_PASSOS = [
    (ft.Icons.WB_SUNNY, "Bem-vindo ao Meu Dia",
     "Seu dia inteiro num app só — sem cadastro, sem nuvem e sem "
     "assinatura. Tudo fica cifrado neste aparelho."),
    (ft.Icons.EXPLORE, "Um passeio rápido pelas abas",
     "São cinco abas embaixo (ou na lateral, no tablet deitado). "
     "É aqui que cada coisa mora:"),
    (ft.Icons.NOTIFICATIONS, "Lembretes e privacidade",
     "Tarefas e compromissos avisam com som, mesmo com o app "
     "fechado. E em Mais → Configurações → Privacidade e PIN você "
     "pode trancar o app com um PIN."),
    (ft.Icons.ROCKET_LAUNCH, "Pronto para começar",
     "Se quiser, já começamos com alguns modelos prontos. Dá para "
     "apagar tudo depois, sem compromisso."),
]

TOTAL_PASSOS_ONBOARDING = len(_PASSOS)


def _barra_abas_tour() -> ft.Container:
    """Miniatura da barra inferior, para a pessoa reconhecer as abas."""
    return ft.Container(
        padding=ft.Padding.symmetric(vertical=10, horizontal=8),
        border_radius=paleta.RAIO,
        bgcolor=ft.Colors.SURFACE_CONTAINER,
        content=ft.Row(
            controls=[
                ft.Column(controls=[
                    ft.Icon(icone, size=24,
                            color=ft.Colors.PRIMARY if i == 0
                            else ft.Colors.ON_SURFACE_VARIANT),
                    ft.Text(rotulo, size=11,
                            color=ft.Colors.PRIMARY if i == 0
                            else ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    tight=True, expand=True)
                for i, (icone, rotulo, _detalhe) in enumerate(_ABAS_TOUR)
            ],
            spacing=0,
        ),
    )


def tela_onboarding(page, banco, estado, ao_concluir) -> ft.Column:
    """Tour acolhedor em 4 passos, pular a qualquer hora.

    estado: EstadoApp (passo e templates escolhidos fora da tela).
    ao_concluir(): chamado ao terminar/pular/avançar (main redesenha).
    """
    ultimo = TOTAL_PASSOS_ONBOARDING - 1
    passo = max(0, min(ultimo, estado.onboarding_passo))
    icone, titulo, texto = _PASSOS[passo]

    def concluir(e=None):
        aplicar_templates(banco, estado.onboarding_templates)
        banco.salvar_config(CHAVE_ONBOARDING, "1")
        estado.onboarding_passo = -1
        ao_concluir()

    def avancar(e=None):
        if passo >= ultimo:
            concluir()
        else:
            estado.onboarding_passo = passo + 1
            ao_concluir()  # main redesenha a tela atual

    controles = [
        ft.Container(height=16),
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
            for i in range(TOTAL_PASSOS_ONBOARDING)
        ], alignment=ft.MainAxisAlignment.CENTER, spacing=8),
    ]
    if passo == 1:
        controles.append(_barra_abas_tour())
        controles.append(comp.lista_itens([
            comp.item_lista(rotulo, detalhe, icone=icone_aba,
                            trailing=ft.Text(""))
            for icone_aba, rotulo, detalhe in _ABAS_TOUR
        ]))
    if passo == ultimo:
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
        controles.append(ft.Row(controls=[
            ft.OutlinedButton(
                "Siga @suricatos_anonimos no Instagram",
                icon=ft.Icons.CAMERA_ALT, height=50,
                url=URL_INSTAGRAM),
        ], alignment=ft.MainAxisAlignment.CENTER, wrap=True))
    controles += [
        ft.Row(controls=[
            ft.TextButton("Pular", on_click=concluir, height=50),
            comp.botao_primario(
                "Começar" if passo == ultimo else "Continuar",
                ft.Icons.ARROW_FORWARD, avancar),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
    ]
    return comp.tela(controles, spacing=16)
