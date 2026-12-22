"""Assistente de IA (fase 3): chat com histórico que NÃO congela a
UI (thread), gerar flashcards para um baralho e gerar nota-resumo.

Provedor/chave ficam em Mais → Configurações → IA e API; a chave só
neste aparelho, nunca em backup/log/erro. Toda chamada de rede roda
fora da thread da interface, com progresso e botão desabilitado.
"""


import threading

import flet as ft

from app import componentes as comp
from app import ia, seletores, tema

# Teto da operação inteira (o chat pode fazer até 4 chamadas de rede,
# cada uma com o timeout de app/ia.py). Passou disso, a tela é
# liberada mesmo se a rede nunca responder.
TEMPO_LIMITE_IA = 210


def _executar_ia(page, estado, trabalho, ao_terminar, redesenhar=None,
                 timeout=TEMPO_LIMITE_IA):
    """Roda trabalho() fora da UI e SEMPRE libera a tela no fim.

    Erro de rede/formato, exceção ao salvar o resultado ou timeout:
    em todos os casos estado["ocupado"] volta a False e a tela
    redesenha — nada de ficar "ocupada" para sempre. Resultado que
    chega depois do timeout é ignorado (não sobrescreve a tela).
    """
    estado["ocupado"] = True
    geracao = estado.get("_geracao_ia", 0) + 1
    estado["_geracao_ia"] = geracao
    concluido = threading.Event()

    def finalizar(resultado, erro):
        if concluido.is_set() or estado.get("_geracao_ia") != geracao:
            return  # resultado tardio de uma operação já encerrada
        concluido.set()
        try:
            ao_terminar(resultado, erro)
        except Exception as exc:  # ex.: falha ao salvar o resultado
            comp.notificar(page, f"Não consegui concluir: {exc}",
                           ft.Icons.ERROR_OUTLINE)
        finally:
            estado["ocupado"] = False
            if redesenhar is not None:
                try:
                    redesenhar()
                except Exception:
                    pass

    def executar():
        try:
            resultado, erro = trabalho(), None
        except Exception as exc:  # rede, formato, timeout da API...
            resultado, erro = None, exc
        finalizar(resultado, erro)

    def vigiar():
        if not concluido.wait(timeout):
            finalizar(None, ia.ErroIA(
                "A IA demorou demais para responder, então liberei a "
                "tela. Confira a conexão e tente de novo."))

    threading.Thread(target=executar, daemon=True).start()
    threading.Thread(target=vigiar, daemon=True).start()


def tela_ia(page, banco, atualizar, navegar=None, estado=None) -> ft.Column:
    estado = estado if estado is not None else {}
    estado.setdefault("historico", [])  # [(autor, texto)]
    estado.setdefault("ocupado", False)
    area = ft.Column(spacing=14, tight=True)

    def configuracao():
        provedor = banco.obter_config("ia_provedor", "gemini")
        # Modelo editável nas configurações (vazio = padrão do app);
        # app/ia.py valida o nome e devolve erro claro se estiver ruim.
        return (provedor,
                banco.obter_config("ia_chave", "").strip(),
                banco.obter_config(f"ia_modelo_{provedor}", ""))

    def redesenhar():
        area.controls = _conteudo()
        try:
            page.update()
        except Exception:
            pass

    def sem_chave():
        if configuracao()[1]:
            return False
        comp.notificar(
            page,
            "Configure sua API key em Mais → Configurações → IA e API.",
            ft.Icons.KEY)
        return True

    # ---------------------------------------------------------- ações
    def conversar(campo):
        if estado["ocupado"]:
            return
        mensagem = (campo.value or "").strip()
        if not mensagem:
            comp.erro_campo(campo, "Escreva sua pergunta.")
            return
        if sem_chave():
            return
        provedor, chave, modelo = configuracao()
        historico = list(estado["historico"])
        estado["historico"].append(("Você", mensagem))
        campo.value = ""

        def trabalho():
            from app.tools import registro

            return ia.conversar_com_ferramentas(
                provedor, chave, mensagem, registro(banco),
                historico_chat=historico, modelo=modelo)

        def terminou(resposta, erro):
            if erro is not None:
                estado["historico"].append(
                    ("IA", f"Não consegui responder: {erro}"))
            else:
                estado["historico"].append(("IA", resposta))
            redesenhar()

        _executar_ia(page, estado, trabalho, terminou, redesenhar)
        redesenhar()

    def gerar_flashcards(campo_texto, seletor_baralho, quantidade):
        if estado["ocupado"]:
            return
        if not (campo_texto.value and campo_texto.value.strip()):
            comp.erro_campo(campo_texto, "Cole o texto antes de gerar.")
            return
        if sem_chave():
            return
        provedor, chave, modelo = configuracao()
        texto = campo_texto.value
        baralho_id = seletores.valor_dropdown(seletor_baralho)

        def trabalho():
            return ia.gerar_flashcards(provedor, chave, texto, quantidade,
                                       modelo=modelo)

        def terminou(cartoes, erro):
            if erro is not None:
                redesenhar()
                comp.notificar(page, f"Erro: {erro}",
                               ft.Icons.ERROR_OUTLINE)
                return
            for pergunta, resposta in cartoes:
                banco.criar_flashcard(pergunta, resposta,
                                      baralho_id=baralho_id)
            redesenhar()
            comp.notificar(
                page, f"{len(cartoes)} cartão(ões) criado(s)! "
                      "Veja em Estudar → Flashcards.", ft.Icons.SCHOOL)

        _executar_ia(page, estado, trabalho, terminou, redesenhar)
        redesenhar()

    def gerar_resumo(campo_texto, seletor_materia):
        if estado["ocupado"]:
            return
        if not (campo_texto.value and campo_texto.value.strip()):
            comp.erro_campo(campo_texto,
                            "Cole o texto ou escreva o tema.")
            return
        if sem_chave():
            return
        provedor, chave, modelo = configuracao()
        texto = campo_texto.value
        materia_id = seletores.valor_dropdown(seletor_materia)

        def trabalho():
            return ia.gerar_resumo(provedor, chave, texto, modelo=modelo)

        def terminou(resultado, erro):
            if erro is not None:
                redesenhar()
                comp.notificar(page, f"Erro: {erro}",
                               ft.Icons.ERROR_OUTLINE)
                return
            titulo, corpo = resultado
            banco.criar_nota(titulo, corpo, tags="resumo,ia",
                             materia_id=materia_id, template="ia_resumo")
            redesenhar()
            comp.notificar(
                page, f"Nota “{titulo}” criada! Veja em Estudar → Notas.",
                ft.Icons.NOTE_ADD)

        _executar_ia(page, estado, trabalho, terminou, redesenhar)
        redesenhar()

    # ---------------------------------------------------------- montagem
    def _secao(icone, titulo, cor, conteudo):
        return comp.cartao(ft.Column(controls=[
            ft.Row(controls=[
                comp.selo(icone, cor, 42),
                ft.Text(titulo, size=17, weight=ft.FontWeight.W_600),
            ], spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
            *conteudo,
        ], spacing=14, tight=True))

    def _conteudo():
        ocupado = estado["ocupado"]
        progresso = ft.ProgressBar(visible=ocupado, bar_height=6,
                                   border_radius=6)
        controles = [
            comp.cabecalho(
                ft.Icons.SMART_TOY, "Assistente de IA",
                "Chat, flashcards e resumos usando a sua chave de IA "
                "(API key) — sem travar a tela.",
                cor=tema.CORES_MATERIA[1]),
        ]
        if not configuracao()[1]:
            controles.append(comp.cartao(ft.Column(controls=[
                ft.Text("Falta configurar a IA", size=16,
                        weight=ft.FontWeight.W_600),
                ft.Text("A “API key” é a sua chave pessoal de acesso à "
                        "IA (como uma senha do serviço, criada no site "
                        "do Google ou da OpenAI). Informe o provedor e "
                        "cole a chave: ela fica só neste aparelho, "
                        "nunca no backup, e o uso é cobrado na sua "
                        "conta do provedor.",
                        size=13.5, color=ft.Colors.ON_SURFACE_VARIANT),
                comp.botao_primario(
                    "Configurar IA", ft.Icons.KEY,
                    lambda e: navegar("config_ia") if navegar else None),
            ], spacing=10, tight=True)))

        # Chat
        pergunta = comp.campo_texto("Pergunte algo para a IA",
                                    expand=True)
        pergunta.prefix_icon = ft.Icons.CHAT_BUBBLE_OUTLINE
        pergunta.on_submit = lambda e: conversar(pergunta)
        baloes = []
        for autor, texto in estado["historico"][-20:]:
            meu = autor == "Você"
            baloes.append(ft.Row(controls=[
                ft.Container(
                    padding=12, border_radius=tema.RAIO,
                    bgcolor=tema.PRIMARIA if meu
                    else ft.Colors.SURFACE_CONTAINER_HIGH,
                    content=ft.Column(controls=[
                        ft.Text(autor, size=11.5,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.WHITE if meu
                                else ft.Colors.ON_SURFACE_VARIANT),
                        ft.Markdown(
                            texto, selectable=True,
                            extension_set=ft.MarkdownExtensionSet.GITHUB_WEB)
                        if not meu else ft.Text(
                            texto, size=14.5, color=ft.Colors.WHITE,
                            selectable=True),
                    ], spacing=4, tight=True),
                    expand=True),
            ], alignment=ft.MainAxisAlignment.END if meu
                else ft.MainAxisAlignment.START))
        if not baloes:
            baloes.append(ft.Text(
                "Tire dúvidas ou peça: “crie uma tarefa de matemática "
                "para amanhã”, “anote isto”, “crie um baralho de "
                "inglês”, “como foi minha semana?” — a IA usa suas "
                "tarefas, notas, baralhos, hábitos e calendário.",
                size=13, color=ft.Colors.ON_SURFACE_VARIANT))
        botao_enviar = comp.botao_primario(
            "Enviar", ft.Icons.SEND, lambda e: conversar(pergunta))
        botao_enviar.disabled = ocupado
        controles.append(_secao(ft.Icons.CHAT, "Chat com a IA",
                                tema.PRIMARIA, [
            *baloes,
            progresso if ocupado else ft.Container(height=0),
            ft.Row(controls=[pergunta, botao_enviar], spacing=10),
            ft.Row(controls=[
                ft.TextButton(
                    "Limpar conversa", icon=ft.Icons.CLEANING_SERVICES,
                    disabled=ocupado or not estado["historico"],
                    on_click=lambda e: comp.confirmar(
                        page, "Limpar a conversa?",
                        "As mensagens desta conversa somem da tela. "
                        "Tarefas, notas e cartões já criados pela IA "
                        "continuam salvos.",
                        "Limpar",
                        lambda: (estado.update(historico=[]),
                                 redesenhar()))),
            ], alignment=ft.MainAxisAlignment.END),
        ]))

        # Gerar flashcards
        texto_cartoes = comp.campo_texto(
            "Texto para virar flashcards",
            hint_text="Cole aqui o conteúdo da prova…",
            multiline=True, min_lines=4, max_lines=8)
        seletor_baralho = seletores.dropdown(
            "Baralho de destino",
            [("", "Sem baralho")] + [(b["id"], b["nome"])
                                     for b in banco.listar_baralhos()],
            None)
        quantidade = {"valor": estado.get("qtd_cartoes", 5)}
        linha_qtd = ft.Row(spacing=8, wrap=True, run_spacing=8)

        def desenhar_qtd():
            linha_qtd.controls = [
                comp.chip_filtro(
                    f"{n} cartões", quantidade["valor"] == n,
                    lambda e, v=n: (quantidade.update(valor=v),
                                     estado.update(qtd_cartoes=v),
                                     desenhar_qtd(), page.update()))
                for n in (5, 10, 15, 20)]

        desenhar_qtd()
        botao_gerar = comp.botao_primario(
            "Gerar flashcards", ft.Icons.AUTO_AWESOME,
            lambda e: gerar_flashcards(texto_cartoes, seletor_baralho,
                                       quantidade["valor"]))
        botao_gerar.disabled = ocupado
        controles.append(_secao(
            ft.Icons.AUTO_AWESOME, "Gerar flashcards com IA",
            tema.CORES_MATERIA[1], [
                texto_cartoes,
                ft.Row(controls=[seletor_baralho]),
                comp.rotulo_campo("Quantidade"), linha_qtd,
                botao_gerar,
            ]))

        # Gerar nota-resumo
        texto_resumo = comp.campo_texto(
            "Texto ou tema para resumir",
            hint_text="Cole o capítulo ou escreva: fotossíntese…",
            multiline=True, min_lines=4, max_lines=8)
        seletor_materia = seletores.dropdown_materia(banco, None)
        botao_resumo = comp.botao_primario(
            "Gerar nota-resumo", ft.Icons.SUMMARIZE,
            lambda e: gerar_resumo(texto_resumo, seletor_materia))
        botao_resumo.disabled = ocupado
        controles.append(_secao(
            ft.Icons.SUMMARIZE, "Gerar nota-resumo com IA",
            tema.CORES_MATERIA[5], [
                texto_resumo,
                ft.Row(controls=[seletor_materia]),
                botao_resumo,
                ft.Text("A nota nasce em Estudar → Notas, com tags "
                        "resumo/ia, pronta para editar.",
                        size=12.5, color=ft.Colors.ON_SURFACE_VARIANT),
            ]))
        return controles

    area.controls = _conteudo()
    return comp.tela([area], spacing=14)
