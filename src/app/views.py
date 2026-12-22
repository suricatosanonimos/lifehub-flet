"""Compatibilidade: as telas moram nos módulos por assunto.

Fase 2: Hoje/Tarefas/Agenda/Vida (app/hoje.py, app/tarefas.py,
app/agenda.py, app/vida.py). Fase 3: Flashcards (app/flashcards.py),
Foco/Pomodoro (app/foco.py), Notas (app/notas.py), Matérias
(app/materias.py) e IA (app/assistente.py). As assinaturas antigas
continuam valendo para testes e atalhos legados.
Componentes de app/componentes.py, cores dos tokens VS Code Dark+.
Diálogos/SnackBar: page.show_dialog/pop_dialog (1.1.4).
"""

import flet as ft

from app import componentes as _comp
from app import util as _util

MESES = _util.MESES
DIAS_SEMANA = _util.DIAS_SEMANA
DIAS_SEMANA_LONGO = _util.DIAS_SEMANA_LONGO
RAIO = _comp.RAIO

# Componentes base (reexportados para as telas e testes antigos).
notificar = _comp.notificar
fechar_dialogo = _comp.fechar_dialogo
confirmar_exclusao = _comp.confirmar_exclusao
selo = _comp.selo
cabecalho = _comp.cabecalho
cartao = _comp.cartao
estado_vazio = _comp.estado_vazio
campo_texto = _comp.campo_texto
botao_principal = _comp.botao_primario
tela = _comp.tela
_erro_campo = _comp.erro_campo


def tela_inicio(page, banco, ir_para) -> ft.Column:
    from app import hoje as mod_hoje

    return mod_hoje.tela_hoje(page, banco, ir_para,
                              atualizar=lambda: ir_para("hoje"))


def tela_tarefas(page, banco, atualizar, servico=None) -> ft.Column:
    from app import tarefas as mod_tarefas

    return mod_tarefas.tela_tarefas(page, banco, atualizar, servico)


def tela_objetivos(page, banco, atualizar) -> ft.Column:
    from app import vida

    return vida.tela_objetivos(page, banco, atualizar)


def tela_notas(page, banco, atualizar, estado=None,
               navegar=None) -> ft.Column:
    from app import notas

    return notas.tela_notas(page, banco, atualizar, estado, navegar)


def tela_flashcards(page, banco, atualizar, estado_externo=None,
                    navegar=None) -> ft.Column:
    from app import flashcards

    return flashcards.tela_flashcards(page, banco, atualizar,
                                      estado_externo, navegar)


def tela_calendario(page, banco, atualizar, servico=None,
                    estado_externo=None) -> ft.Column:
    from app import agenda

    return agenda.tela_agenda(page, banco, atualizar, servico,
                              estado_externo)


def tela_pomodoro(page, banco, atualizar, servico=None,
                  estado_externo=None, audio=None,
                  navegar=None) -> ft.Column:
    from app import foco

    return foco.tela_pomodoro(page, banco, atualizar, servico,
                              estado_externo, audio, navegar)


def tela_ia(page, banco, atualizar, navegar=None,
            estado=None) -> ft.Column:
    from app import assistente

    return assistente.tela_ia(page, banco, atualizar, navegar, estado)
