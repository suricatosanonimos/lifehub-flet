"""Full flashcards (phase 3): decks by subject/language, today's
queue, SRS review with 4 buttons showing the interval,
create/edit/delete card and deck, import by pasting
"front;back", generate via AI and template decks in the empty state.

Safe layout: no expand (not even False) inside Row(wrap=True) —
the Flet client wraps non-null expand in Expanded, invalid in Wrap,
and the giant gray ErrorWidget hid the list. Tight inner columns
inside the scrollable column; review card with flexible minimum
height (long text grows, the screen scrolls).
Session state lives outside the screen (layout.EstadoApp.flashcards),
so rotating/switching tabs does not lose the current card.
"""

import threading
import time

import flet as ft

from app import componentes as comp
from app import seletores, tema
from app.templates import BARALHOS_MODELO, aplicar_baralho_modelo

ROTULOS_QUALIDADE = ["De novo", "Difícil", "Bom", "Fácil"]
CORES_QUALIDADE = [tema.VERMELHO, tema.ACENTO, tema.VERDE_OK,
                   tema.PRIMARIA]


def _em_thread(page, trabalho, ao_terminar):
    """Run trabalho() off the UI; ao_terminar(result, error)."""
    def executar():
        try:
            resultado, erro = trabalho(), None
        except Exception as exc:  # hand back for the UI to show
            resultado, erro = None, exc
        try:
            ao_terminar(resultado, erro)
        except Exception:
            pass
        try:
            page.update()
        except Exception:
            pass

    threading.Thread(target=executar, daemon=True).start()


def tela_flashcards(page, banco, atualizar, estado=None,
                    navegar=None) -> ft.Column:
    estado = estado if estado is not None else {}
    estado.setdefault("vista", None)       # review | decks | deck
    estado.setdefault("baralho_id", None)  # open detail (-1 = no deck)
    estado.setdefault("filtro_materia", None)
    estado.setdefault("fila", [])
    estado.setdefault("indice", 0)
    estado.setdefault("virado", False)
    estado.setdefault("revisados", 0)
    estado.setdefault("acertos", 0)
    estado.setdefault("inicio_sessao", None)
    estado.setdefault("concluida", False)
    estado.setdefault("busca_cartao", "")

    materias = {m["id"]: m for m in banco.listar_materias(
        incluir_arquivadas=True)}
    area = ft.Column(spacing=14, tight=True)

    # ---------------------------------------------------------- session
    def iniciar_sessao(baralho_id=None, materia_id=None, adiantado=False):
        if adiantado:
            cartoes = banco.listar_flashcards(baralho_id=baralho_id,
                                              materia_id=materia_id)
            fila = [c["id"] for c in cartoes[:50]]
        else:
            fila = [c["id"] for c in banco.fila_do_dia(
                baralho_id=baralho_id, materia_id=materia_id)]
        estado.update(fila=fila, indice=0, virado=False, revisados=0,
                      acertos=0, inicio_sessao=time.time(),
                      concluida=False, vista="revisar",
                      fila_baralho_id=baralho_id,
                      fila_materia_id=materia_id, adiantado=adiantado)

    if estado.get("iniciar_materia"):
        iniciar_sessao(materia_id=estado.pop("iniciar_materia"))
    if estado["vista"] is None:
        if banco.resumo_fila()["fila"]:
            iniciar_sessao()
        else:
            estado["vista"] = "baralhos"
    elif estado["vista"] == "revisar" and not estado["fila"] \
            and not estado["concluida"] \
            and banco.resumo_fila()["fila"]:
        iniciar_sessao(baralho_id=estado.get("fila_baralho_id"),
                       materia_id=estado.get("fila_materia_id"))

    def redesenhar():
        area.controls = _conteudo()
        try:
            page.update()
        except Exception:
            pass

    def ir(vista, baralho_id=None):
        estado["vista"] = vista
        if baralho_id is not None:
            estado["baralho_id"] = baralho_id
            estado["busca_cartao"] = ""
        redesenhar()

    # ---------------------------------------------------------- dialogs
    def editor_baralho(baralho=None):
        campo_nome = comp.campo_texto(
            "Nome do baralho", value=baralho["nome"] if baralho else "",
            autofocus=True)
        campo_descricao = comp.campo_texto(
            "Descrição (opcional)",
            value=baralho["descricao"] if baralho else "")
        seletor_materia = seletores.dropdown_materia(
            banco, baralho["materia_id"] if baralho else None,
            rotulo="Matéria / idioma")
        cor = {"valor": (baralho["cor"] if baralho and baralho["cor"]
                         else tema.CORES_MATERIA[1])}
        area_cores = ft.Column(spacing=6, tight=True)

        def desenhar_cores():
            area_cores.controls = [
                comp.rotulo_campo("Cor do baralho"),
                comp.seletor_cor(
                    cor["valor"],
                    lambda c: (cor.update(valor=c), desenhar_cores(),
                               page.update())),
            ]

        desenhar_cores()

        def salvar(e):
            if not (campo_nome.value and campo_nome.value.strip()):
                comp.erro_campo(campo_nome, "Dê um nome para o baralho.")
                return
            materia_id = seletores.valor_dropdown(seletor_materia)
            if baralho:
                banco.atualizar_baralho(
                    baralho["id"], nome=campo_nome.value,
                    descricao=campo_descricao.value or "",
                    materia_id=materia_id, cor=cor["valor"])
                mensagem = "Baralho atualizado."
            else:
                banco.criar_baralho(campo_nome.value,
                                    materia_id=materia_id,
                                    descricao=campo_descricao.value or "",
                                    cor=cor["valor"])
                mensagem = "Baralho criado. Adicione cartões!"
            comp.fechar_dialogo(page)
            redesenhar()
            comp.notificar(page, mensagem)

        comp.dialogo(
            page, "Editar baralho" if baralho else "Novo baralho",
            ft.Column(controls=[
                campo_nome, campo_descricao,
                ft.Row(controls=[seletor_materia]), area_cores,
            ], spacing=12, tight=True),
            [ft.TextButton("Cancelar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page)),
             comp.botao_primario("Salvar baralho", ft.Icons.SAVE, salvar)])

    def editor_cartao(cartao=None, baralho_id=None):
        campo_frente = comp.campo_texto(
            "Frente (pergunta)",
            value=cartao["pergunta"] if cartao else "",
            multiline=True, min_lines=2, max_lines=4, autofocus=True)
        campo_verso = comp.campo_texto(
            "Verso (resposta)",
            value=cartao["resposta"] if cartao else "",
            multiline=True, min_lines=2, max_lines=4)
        baralhos = banco.listar_baralhos()
        atual = cartao["baralho_id"] if cartao else baralho_id
        seletor_baralho = seletores.dropdown(
            "Baralho",
            [("", "Sem baralho")] + [(b["id"], b["nome"])
                                     for b in baralhos],
            atual if atual and atual > 0 else None)
        seletor_materia = seletores.dropdown_materia(
            banco, cartao["materia_id"] if cartao else None)

        def salvar(e):
            if not (campo_frente.value and campo_frente.value.strip()):
                comp.erro_campo(campo_frente, "Escreva a frente do cartão.")
                return
            if not (campo_verso.value and campo_verso.value.strip()):
                comp.erro_campo(campo_verso, "Escreva o verso do cartão.")
                return
            novo_baralho = seletores.valor_dropdown(seletor_baralho)
            materia_id = seletores.valor_dropdown(seletor_materia)
            if cartao:
                banco.atualizar_flashcard(
                    cartao["id"], pergunta=campo_frente.value,
                    resposta=campo_verso.value, baralho_id=novo_baralho,
                    materia_id=materia_id)
                mensagem = "Cartão atualizado."
            else:
                banco.criar_flashcard(
                    campo_frente.value, campo_verso.value,
                    baralho_id=novo_baralho, materia_id=materia_id)
                mensagem = "Cartão criado. Bons estudos!"
            comp.fechar_dialogo(page)
            redesenhar()
            comp.notificar(page, mensagem)

        comp.dialogo(
            page, "Editar cartão" if cartao else "Novo cartão",
            ft.Column(controls=[
                campo_frente, campo_verso,
                ft.Row(controls=[seletor_baralho]),
                ft.Row(controls=[seletor_materia]),
            ], spacing=12, tight=True),
            [ft.TextButton("Cancelar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page)),
             comp.botao_primario("Salvar cartão", ft.Icons.SAVE, salvar)])

    def dialogo_importar(baralho_id=None):
        campo = comp.campo_texto(
            "Cole os cartões, um por linha: frente;verso",
            hint_text="go → passado;went\nhave → passado;had",
            multiline=True, min_lines=6, max_lines=12, autofocus=True)
        baralhos = banco.listar_baralhos()
        seletor_baralho = seletores.dropdown(
            "Baralho de destino",
            [("", "Sem baralho")] + [(b["id"], b["nome"])
                                     for b in baralhos],
            baralho_id if baralho_id and baralho_id > 0 else None)
        resultado = ft.Text("", size=13,
                            color=ft.Colors.ON_SURFACE_VARIANT)

        def importar(e):
            if not (campo.value and campo.value.strip()):
                comp.erro_campo(campo, "Cole os cartões antes de importar.")
                return
            destino = seletores.valor_dropdown(seletor_baralho)
            resumo = banco.importar_flashcards(campo.value,
                                               baralho_id=destino)
            resultado.value = (
                f"{resumo['criados']} cartão(ões) criado(s)"
                + (f", {resumo['duplicados']} duplicado(s) pulado(s)"
                   if resumo["duplicados"] else "")
                + (f", {resumo['ignorados']} linha(s) ignorada(s) "
                   "(sem ';' ou lado vazio)"
                   if resumo["ignorados"] else "") + ".")
            campo.value = ""
            redesenhar()
            page.update()
            comp.notificar(page, resultado.value, ft.Icons.UPLOAD_FILE)

        comp.dialogo(
            page, "Importar cartões",
            ft.Column(controls=[
                ft.Text("Um cartão por linha, frente e verso separados "
                        "por ponto e vírgula — o jeito rápido de montar "
                        "um baralho de verdade.",
                        size=13, color=ft.Colors.ON_SURFACE_VARIANT),
                campo, ft.Row(controls=[seletor_baralho]), resultado,
            ], spacing=12, tight=True),
            [ft.TextButton("Fechar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page)),
             comp.botao_primario("Importar", ft.Icons.UPLOAD, importar)])

    def dialogo_gerar_ia(baralho_id=None):
        from app import ia

        campo = comp.campo_texto(
            "Texto para virar flashcards",
            hint_text="Cole aqui o conteúdo da prova…",
            multiline=True, min_lines=5, max_lines=10, autofocus=True)
        quantidade = {"valor": 5}
        linha_qtd = ft.Row(spacing=8, wrap=True, run_spacing=8)

        def desenhar_qtd():
            linha_qtd.controls = [
                comp.chip_filtro(
                    f"{n} cartões", quantidade["valor"] == n,
                    lambda e, v=n: (quantidade.update(valor=v),
                                     desenhar_qtd(), page.update()))
                for n in (5, 10, 15, 20)]

        desenhar_qtd()
        status = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)
        progresso = ft.ProgressBar(visible=False, bar_height=6,
                                   border_radius=6)
        botao_gerar = comp.botao_primario("Gerar", ft.Icons.AUTO_AWESOME,
                                          None)

        def gerar(e):
            if not (campo.value and campo.value.strip()):
                comp.erro_campo(campo, "Cole o texto antes de gerar.")
                return
            provedor, chave, modelo = ia.configuracao(banco)
            if not chave:
                status.value = (
                    f"Falta a chave do {ia.nome_provedor(provedor)}. "
                    "Cole em Mais → Configurações → IA e API e use "
                    "“Testar conexão”.")
                page.update()
                return
            progresso.visible = True
            botao_gerar.disabled = True
            status.value = "Gerando flashcards… (pode levar alguns "
            "segundos)"
            page.update()
            texto, qtd = campo.value, quantidade["valor"]

            def trabalho():
                return ia.gerar_flashcards(provedor, chave, texto, qtd,
                                           modelo=modelo)

            def terminou(cartoes, erro):
                progresso.visible = False
                botao_gerar.disabled = False
                if erro is not None:
                    status.value = f"Erro: {erro}"
                    return
                for pergunta, resposta in cartoes:
                    banco.criar_flashcard(pergunta, resposta,
                                          baralho_id=baralho_id)
                comp.fechar_dialogo(page)
                redesenhar()
                comp.notificar(
                    page, f"{len(cartoes)} cartão(ões) criado(s) pela IA!",
                    ft.Icons.SCHOOL)

            _em_thread(page, trabalho, terminou)

        botao_gerar.on_click = gerar
        comp.dialogo(
            page, "Gerar flashcards com IA",
            ft.Column(controls=[
                campo, comp.rotulo_campo("Quantidade"), linha_qtd,
                progresso, status,
            ], spacing=12, tight=True),
            [ft.TextButton("Cancelar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page)),
             botao_gerar])

    def pedir_excluir_baralho(baralho):
        def excluir(manter_cartoes):
            banco.excluir_baralho(baralho["id"],
                                  excluir_cartoes=not manter_cartoes)
            estado["vista"] = "baralhos"
            estado["baralho_id"] = None
            comp.fechar_dialogo(page)
            redesenhar()
            comp.notificar(page, "Baralho excluído.",
                           ft.Icons.DELETE_OUTLINE)

        comp.dialogo(
            page, "Excluir baralho?",
            ft.Text(f"Você vai excluir o baralho “{baralho['nome']}”. "
                    "Os cartões podem ficar sem baralho ou sair junto."),
            [ft.TextButton("Cancelar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page)),
             ft.OutlinedButton("Excluir só o baralho", height=50,
                               on_click=lambda e: excluir(True)),
             ft.FilledButton("Excluir com os cartões", height=50,
                             bgcolor=ft.Colors.ERROR,
                             color=ft.Colors.ON_ERROR,
                             on_click=lambda e: excluir(False))])

    # ---------------------------------------------------------- review
    def _vista_revisar():
        fila = estado["fila"]
        if estado["concluida"] or estado["indice"] >= len(fila):
            return _sessao_concluida()
        cartao = banco.obter_flashcard(fila[estado["indice"]])
        if cartao is None:  # deleted mid-session
            estado["indice"] += 1
            return _vista_revisar()
        virado = estado["virado"]
        materia = materias.get(cartao["materia_id"])
        cor = (materia["cor"] if materia else tema.CORES_MATERIA[1])
        total = len(fila)
        posicao = estado["indice"] + 1
        texto = cartao["resposta"] if virado else cartao["pergunta"]
        rotulo = "RESPOSTA" if virado else "PERGUNTA"
        estado_txt = {"novo": "cartão novo",
                      "aprendendo": "aprendendo",
                      "revisao": "revisão"}.get(cartao["estado"],
                                                cartao["estado"])

        def virar(e=None):
            estado["virado"] = True
            redesenhar()

        def responder(qualidade):
            banco.registrar_revisao(cartao["id"], qualidade)
            estado["revisados"] += 1
            if qualidade >= 2:
                estado["acertos"] += 1
            if qualidade == 0:
                # Again: goes to the end of this session's queue.
                estado["fila"] = fila + [cartao["id"]]
            estado["indice"] += 1
            estado["virado"] = False
            if estado["indice"] >= len(estado["fila"]):
                estado["concluida"] = True
            redesenhar()

        controles = [
            ft.Row(controls=[
                ft.Text(f"Cartão {posicao} de {total}", size=14,
                        weight=ft.FontWeight.W_600, expand=True),
                ft.Chip(label=ft.Text(estado_txt),
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH),
                ft.Chip(
                    label=ft.Text(
                        f"{cartao['acertos']} acertos · "
                        f"{cartao['erros']} erros"),
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            comp.barra_progresso(posicao / total if total else 0, cor=cor),
            ft.Container(
                min_height=280,
                border_radius=tema.RAIO,
                padding=ft.Padding.symmetric(vertical=28, horizontal=24),
                bgcolor=ft.Colors.SURFACE_CONTAINER,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                alignment=ft.Alignment.CENTER,
                ink=not virado,
                on_click=None if virado else virar,
                content=ft.Column(
                    controls=[
                        ft.Row(controls=[
                            comp.pontinho(cor, 10),
                            ft.Text(rotulo, size=13,
                                    weight=ft.FontWeight.BOLD,
                                    color=tema.cor_texto(cor, page)),
                            *([ft.Text(f"· {materia['nome']}", size=13,
                                       color=ft.Colors.ON_SURFACE_VARIANT)]
                              if materia else []),
                        ], spacing=8,
                            alignment=ft.MainAxisAlignment.CENTER),
                        ft.Text(
                            texto,
                            size=26 if len(texto) <= 90 else
                            21 if len(texto) <= 220 else 17,
                            weight=ft.FontWeight.W_600,
                            text_align=ft.TextAlign.CENTER,
                            selectable=True),
                        ft.Text(
                            "Toque no cartão para ver a resposta"
                            if not virado else
                            "Como foi lembrar? Toque numa opção abaixo.",
                            size=13, color=ft.Colors.ON_SURFACE_VARIANT,
                            text_align=ft.TextAlign.CENTER),
                    ],
                    spacing=14, tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER),
            ),
        ]
        if not virado:
            controles.append(ft.Row(controls=[
                comp.botao_primario("Virar cartão", ft.Icons.FLIP, virar),
            ], alignment=ft.MainAxisAlignment.CENTER))
        else:
            previsao = banco.previsao_intervalos(cartao)
            escuro = tema.eh_escuro(page)
            textos = [ft.Colors.ON_ERROR,
                      "#1E1E1E" if escuro else "#FFFFFF",
                      "#1E1E1E" if escuro else "#FFFFFF",
                      ft.Colors.ON_PRIMARY]
            botoes = []
            for qualidade in range(4):
                botoes.append(ft.FilledButton(
                    content=ft.Column(controls=[
                        ft.Text(ROTULOS_QUALIDADE[qualidade], size=16,
                                weight=ft.FontWeight.BOLD,
                                color=textos[qualidade],
                                text_align=ft.TextAlign.CENTER),
                        ft.Text(previsao[qualidade][1], size=12.5,
                                color=textos[qualidade],
                                text_align=ft.TextAlign.CENTER),
                    ], spacing=0, tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    height=64, col={"xs": 6, "sm": 3},
                    bgcolor=CORES_QUALIDADE[qualidade],
                    color=textos[qualidade],
                    on_click=lambda e, q=qualidade: responder(q)))
            controles.append(ft.ResponsiveRow(
                controls=botoes, spacing=10, run_spacing=10))
            controles.append(ft.Text(
                "Difícil = lembrei com esforço. Se esqueceu, é De novo "
                "(volta em ~10 min).",
                size=12.5, color=ft.Colors.ON_SURFACE_VARIANT,
                text_align=ft.TextAlign.CENTER))
        controles.append(ft.Row(controls=[
            ft.OutlinedButton(
                "Ver baralhos e cartões", icon=ft.Icons.STYLE, height=50,
                on_click=lambda e: ir("baralhos")),
            ft.OutlinedButton(
                "Novo cartão", icon=ft.Icons.ADD_CARD, height=50,
                on_click=lambda e: editor_cartao()),
            ft.TextButton("Editar cartão", icon=ft.Icons.EDIT, height=48,
                          on_click=lambda e: editor_cartao(cartao)),
            ft.TextButton(
                "Excluir", icon=ft.Icons.DELETE_OUTLINE, height=48,
                on_click=lambda e: comp.confirmar_exclusao(
                    page, "este cartão",
                    lambda: (banco.excluir_flashcard(cartao["id"]),
                             estado.update(indice=estado["indice"] + 1,
                                           virado=False),
                             redesenhar()))),
            ft.TextButton("Encerrar sessão", icon=ft.Icons.CLOSE,
                          height=48,
                          on_click=lambda e: ir("baralhos")),
        ], alignment=ft.MainAxisAlignment.CENTER, wrap=True,
            spacing=8, run_spacing=8))
        return controles

    def _sessao_concluida():
        resumo = banco.resumo_fila()
        minutos = 0
        if estado.get("inicio_sessao"):
            minutos = max(1, round(
                (time.time() - estado["inicio_sessao"]) / 60))
        revisados = estado["revisados"]
        acertos = estado["acertos"]
        percentual = round(100 * acertos / revisados) if revisados else 0
        return [
            comp.cartao(ft.Column(controls=[
                ft.Row(controls=[
                    comp.selo(ft.Icons.CELEBRATION, tema.VERDE_OK, 52)],
                    alignment=ft.MainAxisAlignment.CENTER),
                ft.Text("Fila zerada!", size=24,
                        weight=ft.FontWeight.BOLD,
                        text_align=ft.TextAlign.CENTER),
                ft.Text(
                    f"{revisados} cartão(ões) revisado(s)"
                    + (f" em {minutos} min" if minutos else "")
                    + (f" · {percentual}% Bom/Fácil" if revisados else "")
                    + f". Amanhã vencem {resumo['amanha']} cartão(ões).",
                    size=14.5, color=ft.Colors.ON_SURFACE_VARIANT,
                    text_align=ft.TextAlign.CENTER),
                ft.Row(controls=[
                    comp.botao_primario(
                        "Ver baralhos", ft.Icons.STYLE,
                        lambda e: ir("baralhos")),
                    ft.OutlinedButton(
                        "Revisar adiantado", icon=ft.Icons.FAST_FORWARD,
                        height=50,
                        on_click=lambda e: (
                            iniciar_sessao(
                                baralho_id=estado.get("fila_baralho_id"),
                                materia_id=estado.get("fila_materia_id"),
                                adiantado=True),
                            redesenhar())),
                ], alignment=ft.MainAxisAlignment.CENTER, wrap=True,
                    spacing=10, run_spacing=10),
            ], spacing=12, tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=24),
        ]

    # ---------------------------------------------------------- decks
    def _numeros_baralho(baralho):
        def numero(valor, rotulo, cor):
            return ft.Column(controls=[
                ft.Text(str(int(valor or 0)), size=17,
                        weight=ft.FontWeight.BOLD, color=cor,
                        text_align=ft.TextAlign.CENTER),
                ft.Text(rotulo, size=11,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        text_align=ft.TextAlign.CENTER),
            ], spacing=0, tight=True, expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER)

        return ft.Row(controls=[
            numero(baralho["novos"], "novos",
                   tema.cor_texto(tema.CORES_MATERIA[5], page)),
            numero(baralho["aprendendo"], "aprendendo", tema.VERMELHO),
            numero(baralho["vencidos"], "vencidos", tema.VERDE_OK),
            numero(baralho["total_cartoes"], "total", None),
        ], spacing=4)

    def _cartao_baralho(baralho):
        materia = materias.get(baralho["materia_id"])
        cor = baralho["cor"] or (materia["cor"] if materia
                                 else tema.CORES_MATERIA[1])
        fila_baralho = len(banco.fila_do_dia(baralho_id=baralho["id"]))
        total = int(baralho["total_cartoes"] or 0)
        maduros = int(baralho["maduros"] or 0)
        return comp.cartao(ft.Column(controls=[
            ft.Row(controls=[
                comp.selo(ft.Icons.STYLE, cor, 42),
                ft.Column(controls=[
                    ft.Text(baralho["nome"], size=16,
                            weight=ft.FontWeight.W_600, max_lines=2),
                    ft.Text(
                        (materia["nome"] if materia else "Sem matéria")
                        + (f" · {baralho['descricao']}"
                           if baralho["descricao"] else ""),
                        size=12.5, color=ft.Colors.ON_SURFACE_VARIANT,
                        max_lines=2),
                ], spacing=1, expand=True, tight=True),
                ft.PopupMenuButton(
                    icon=ft.Icons.MORE_VERT, tooltip="Opções do baralho",
                    items=[
                        ft.PopupMenuItem(
                            content=ft.Text("Editar baralho"),
                            icon=ft.Icons.EDIT,
                            on_click=lambda e: editor_baralho(baralho)),
                        ft.PopupMenuItem(
                            content=ft.Text("Novo cartão"),
                            icon=ft.Icons.ADD,
                            on_click=lambda e: editor_cartao(
                                baralho_id=baralho["id"])),
                        ft.PopupMenuItem(
                            content=ft.Text("Importar cartões"),
                            icon=ft.Icons.UPLOAD_FILE,
                            on_click=lambda e: dialogo_importar(
                                baralho["id"])),
                        ft.PopupMenuItem(
                            content=ft.Text("Gerar com IA"),
                            icon=ft.Icons.AUTO_AWESOME,
                            on_click=lambda e: dialogo_gerar_ia(
                                baralho["id"])),
                        ft.PopupMenuItem(
                            content=ft.Text("Excluir baralho"),
                            icon=ft.Icons.DELETE_OUTLINE,
                            on_click=lambda e: pedir_excluir_baralho(
                                baralho)),
                    ]),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            _numeros_baralho(baralho),
            comp.barra_progresso(maduros / total if total else 0, cor=cor),
            ft.Text(f"{maduros} de {total} cartão(ões) maduro(s) "
                    "(intervalo de 21+ dias)",
                    size=11.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Row(controls=[
                comp.botao_primario(
                    f"Estudar ({fila_baralho})" if fila_baralho
                    else "Estudar adiantado",
                    ft.Icons.SCHOOL,
                    lambda e: (iniciar_sessao(
                        baralho_id=baralho["id"],
                        adiantado=not fila_baralho), redesenhar())),
                ft.OutlinedButton(
                    f"Ver cartões ({total})", icon=ft.Icons.LIST_ALT,
                    height=50,
                    on_click=lambda e: ir("baralho", baralho["id"])),
            ], wrap=True, spacing=10, run_spacing=10),
        ], spacing=12, tight=True), col={"xs": 12, "md": 6})

    def _item_cartao(cartao):
        proxima = cartao["proxima_revisao"] or ""
        detalhe = (
            f"{cartao['resposta'][:90]}"
            f"  •  {cartao['estado']}"
            + (f" · próxima {proxima[8:10]}/{proxima[5:7]}"
               if len(proxima) >= 10 else "")
            + f" · {cartao['acertos']} acertos, {cartao['erros']} erros")
        return comp.item_lista(
            cartao["pergunta"], detalhe,
            leading=comp.selo(ft.Icons.STYLE, tema.CORES_MATERIA[1], 42),
            trailing=ft.Row(controls=[
                ft.IconButton(
                    ft.Icons.EDIT, tooltip="Editar cartão",
                    width=48, height=48,
                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                    on_click=lambda e, c=cartao: editor_cartao(c)),
                ft.IconButton(
                    ft.Icons.DELETE_OUTLINE, tooltip="Excluir cartão",
                    width=48, height=48,
                    icon_color=ft.Colors.ON_SURFACE_VARIANT,
                    on_click=lambda e, c=cartao:
                    comp.confirmar_exclusao(
                        page, "este cartão",
                        lambda cid=c["id"]: (
                            banco.excluir_flashcard(cid), redesenhar()))),
            ], spacing=0, tight=True),
            on_click=lambda e, c=cartao: editor_cartao(c))

    def _vista_baralhos():
        baralhos = banco.listar_baralhos(
            materia_id=estado["filtro_materia"])
        sem_baralho = [c for c in banco.listar_flashcards()
                       if c["baralho_id"] is None]
        controles = []
        if banco.listar_materias():
            controles.append(ft.Row(
                controls=[comp.chip_filtro(
                    "Todas", estado["filtro_materia"] is None,
                    lambda e: (estado.update(filtro_materia=None),
                               redesenhar()))] + [
                    comp.chip_filtro(
                        m["nome"], estado["filtro_materia"] == m["id"],
                        lambda e, mid=m["id"]: (
                            estado.update(filtro_materia=mid),
                            redesenhar()),
                        cor=m["cor"])
                    for m in banco.listar_materias()],
                wrap=True, spacing=8, run_spacing=8))
        controles.append(ft.Row(controls=[
            comp.botao_primario("Novo baralho", ft.Icons.ADD,
                                lambda e: editor_baralho()),
            ft.OutlinedButton("Novo cartão", icon=ft.Icons.ADD_CARD,
                              height=50,
                              on_click=lambda e: editor_cartao()),
            ft.OutlinedButton("Importar", icon=ft.Icons.UPLOAD_FILE,
                              height=50,
                              on_click=lambda e: dialogo_importar()),
            ft.OutlinedButton("Gerar com IA",
                              icon=ft.Icons.AUTO_AWESOME, height=50,
                              on_click=lambda e: dialogo_gerar_ia()),
        ], wrap=True, spacing=10, run_spacing=10))

        if not baralhos and not sem_baralho:
            controles.append(comp.estado_vazio(
                ft.Icons.STYLE_OUTLINED, "Nenhum baralho ainda",
                "Baralhos organizam os cartões por matéria ou idioma, "
                "com fila de revisão do dia. Comece com um modelo "
                "pronto ou crie o seu.",
                "Criar meu baralho", lambda e: editor_baralho(),
                templates=[
                    (modelo[0], lambda e, chave=chave: (
                        aplicar_baralho_modelo(banco, chave),
                        redesenhar(),
                        comp.notificar(page, "Baralho-modelo criado!")))
                    for chave, modelo in BARALHOS_MODELO.items()]))
            return controles

        if baralhos:
            controles.append(ft.ResponsiveRow(
                controls=[_cartao_baralho(b) for b in baralhos],
                spacing=12, run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START))
        elif estado["filtro_materia"]:
            controles.append(comp.estado_vazio(
                ft.Icons.STYLE_OUTLINED, "Nada nesta matéria",
                "Nenhum baralho desta matéria ainda.",
                "Novo baralho", lambda e: editor_baralho()))
        if sem_baralho:
            controles.append(comp.cartao(ft.Column(controls=[
                ft.Row(controls=[
                    comp.selo(ft.Icons.LAYERS_CLEAR,
                              tema.CORES_MATERIA[4], 42),
                    ft.Column(controls=[
                        ft.Text("Cartões sem baralho", size=16,
                                weight=ft.FontWeight.W_600),
                        ft.Text(f"{len(sem_baralho)} cartão(ões) solto(s) "
                                "— organize num baralho quando puder.",
                                size=12.5,
                                color=ft.Colors.ON_SURFACE_VARIANT),
                    ], spacing=1, expand=True, tight=True),
                ], spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row(controls=[
                    ft.OutlinedButton(
                        "Ver cartões", icon=ft.Icons.LIST_ALT, height=50,
                        on_click=lambda e: ir("baralho", -1)),
                ], wrap=True, spacing=10, run_spacing=10),
            ], spacing=12, tight=True)))
        todos = banco.listar_flashcards()
        controles.append(comp.titulo_secao(
            f"Todos os cartões ({len(todos)})"))
        if todos:
            controles.append(comp.lista_itens(
                [_item_cartao(c) for c in todos]))
        else:
            controles.append(comp.estado_vazio(
                ft.Icons.STYLE_OUTLINED, "Nenhum cartão ainda",
                "Crie o primeiro cartão com o botão Novo cartão acima.",
                "Novo cartão", lambda e: editor_cartao()))
        controles.append(comp.cartao(ft.Column(controls=[
            comp.titulo_secao("Ritmo de revisão"),
            seletores.stepper(
                "Cartões novos por dia",
                f"{banco.limite_novos_dia()} / dia",
                lambda: (banco.salvar_config(
                    "flashcards_novos_dia",
                    str(max(0, banco.limite_novos_dia() - 5))),
                    redesenhar()),
                lambda: (banco.salvar_config(
                    "flashcards_novos_dia",
                    str(min(200, banco.limite_novos_dia() + 5))),
                    redesenhar()),
                icone=ft.Icons.SPEED),
            ft.Text("Novos entram na fila até este teto; vencidos "
                    "sempre entram. Pouco e todo dia vence maratona.",
                    size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            comp.titulo_secao("Baralhos-modelo"),
            ft.Row(controls=[
                comp.chip_filtro(
                    modelo[0], False,
                    lambda e, chave=chave: (
                        aplicar_baralho_modelo(banco, chave),
                        redesenhar(),
                        comp.notificar(page, "Baralho-modelo criado!")))
                for chave, modelo in BARALHOS_MODELO.items()
            ], wrap=True, spacing=8, run_spacing=8),
        ], spacing=10, tight=True)))
        return controles

    # ---------------------------------------------------------- detail
    def _vista_baralho():
        baralho_id = estado["baralho_id"]
        if baralho_id and baralho_id > 0:
            baralho = banco.obter_baralho(baralho_id)
            if baralho is None:
                estado["vista"] = "baralhos"
                return _vista_baralhos()
            cartoes = banco.listar_flashcards(baralho_id=baralho_id)
            nome = baralho["nome"]
            materia = materias.get(baralho["materia_id"])
        else:
            baralho = None
            cartoes = [c for c in banco.listar_flashcards()
                       if c["baralho_id"] is None]
            nome = "Cartões sem baralho"
            materia = None
        campo_busca = comp.campo_texto(
            "Buscar neste baralho", value=estado["busca_cartao"],
            expand=True,
            hint_text="Digite e a lista filtra sozinha")
        campo_busca.prefix_icon = ft.Icons.SEARCH
        area_lista = ft.Column(spacing=12, tight=True)

        def desenhar_lista():
            busca = estado["busca_cartao"].strip().lower()
            visiveis = [c for c in cartoes if not busca
                        or busca in c["pergunta"].lower()
                        or busca in c["resposta"].lower()]
            if not visiveis:
                area_lista.controls = [comp.estado_vazio(
                    ft.Icons.STYLE_OUTLINED,
                    "Nenhum cartão aqui" if not busca
                    else "Nada encontrado",
                    "Adicione cartões, importe colando frente;verso ou "
                    "gere com IA a partir de um texto."
                    if not busca else "Tente outro termo de busca.",
                    "Novo cartão",
                    lambda e: editor_cartao(
                        baralho_id=baralho_id if baralho else None))]
            else:
                area_lista.controls = [comp.lista_itens(
                    [_item_cartao(c) for c in visiveis])]

        def ao_buscar(e=None):
            estado["busca_cartao"] = campo_busca.value or ""
            desenhar_lista()
            try:
                page.update()
            except Exception:
                pass

        def ao_digitar(e):
            # Filter while typing, without rebuilding the screen (focus stays).
            anterior = estado.pop("_timer_busca_cartao", None)
            if anterior is not None:
                anterior.cancel()
            timer = threading.Timer(0.3, ao_buscar)
            timer.daemon = True
            estado["_timer_busca_cartao"] = timer
            timer.start()

        campo_busca.on_change = ao_digitar
        campo_busca.on_submit = ao_buscar
        desenhar_lista()
        fila_baralho = len(banco.fila_do_dia(
            baralho_id=baralho_id if baralho else None)) if baralho else 0
        controles = [
            ft.Row(controls=[
                ft.IconButton(ft.Icons.ARROW_BACK, tooltip="Baralhos",
                              width=48, height=48,
                              on_click=lambda e: ir("baralhos")),
                ft.Column(controls=[
                    ft.Text(nome, size=20, weight=ft.FontWeight.W_600),
                    ft.Text(
                        f"{len(cartoes)} cartão(ões)"
                        + (f" · {materia['nome']}" if materia else "")
                        + (f" · {baralho['descricao']}"
                           if baralho and baralho["descricao"] else ""),
                        size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
                ], spacing=1, expand=True, tight=True),
            ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row(controls=[
                comp.botao_primario(
                    f"Estudar fila ({fila_baralho})" if fila_baralho
                    else "Estudar todos",
                    ft.Icons.SCHOOL,
                    lambda e: (iniciar_sessao(
                        baralho_id=baralho_id if baralho else None,
                        adiantado=not fila_baralho), redesenhar())),
                ft.OutlinedButton(
                    "Novo cartão", icon=ft.Icons.ADD, height=50,
                    on_click=lambda e: editor_cartao(
                        baralho_id=baralho_id if baralho else None)),
                ft.OutlinedButton(
                    "Importar", icon=ft.Icons.UPLOAD_FILE, height=50,
                    on_click=lambda e: dialogo_importar(
                        baralho_id if baralho else None)),
                ft.OutlinedButton(
                    "Gerar com IA", icon=ft.Icons.AUTO_AWESOME, height=50,
                    on_click=lambda e: dialogo_gerar_ia(
                        baralho_id if baralho else None)),
                *([ft.OutlinedButton(
                    "Editar baralho", icon=ft.Icons.EDIT, height=50,
                    on_click=lambda e: editor_baralho(baralho)),
                   ft.OutlinedButton(
                    "Excluir baralho", icon=ft.Icons.DELETE_OUTLINE,
                    height=50,
                    on_click=lambda e: pedir_excluir_baralho(baralho))]
                  if baralho else []),
            ], wrap=True, spacing=10, run_spacing=10),
            ft.Row(controls=[campo_busca]),
            area_lista,
        ]
        return controles

    # ---------------------------------------------------------- layout
    def _conteudo():
        resumo = banco.resumo_fila()
        vista = estado["vista"]
        cabecalho = comp.cabecalho(
            ft.Icons.SCHOOL, "Flashcards",
            f"Fila de hoje: {resumo['fila']} cartão(ões) "
            f"({resumo['vencidos']} vencido(s) + novos até o teto) · "
            f"{resumo['revisados_hoje']} revisado(s) hoje.",
            cor=tema.CORES_MATERIA[1])
        seletor = ft.SegmentedButton(
            segments=[
                ft.Segment(value="revisar", icon=ft.Icons.SCHOOL,
                           label=ft.Text(f"Revisar ({resumo['fila']})")),
                ft.Segment(value="baralhos", icon=ft.Icons.STYLE,
                           label=ft.Text("Baralhos")),
            ],
            selected=["baralhos" if vista in ("baralhos", "baralho")
                      else "revisar"],
            height=48,
        )

        def trocar(e):
            escolhido = list(e.control.selected or ["revisar"])[0]
            if escolhido == "revisar" and estado["vista"] != "revisar":
                if estado["concluida"] or not estado["fila"]:
                    iniciar_sessao()
                else:
                    estado["vista"] = "revisar"
            elif escolhido == "baralhos":
                estado["vista"] = "baralhos"
            redesenhar()

        seletor.on_change = trocar
        if vista == "revisar":
            corpo = _vista_revisar()
        elif vista == "baralho":
            corpo = _vista_baralho()
        else:
            corpo = _vista_baralhos()
        return [cabecalho, ft.Row(controls=[seletor]), *corpo]

    area.controls = _conteudo()
    return comp.tela([area], spacing=14)
