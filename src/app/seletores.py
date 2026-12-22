"""Visual date/time pickers — never type a date/time by hand.

iPhone-style wheel: two CupertinoPickers (hour/minute) in a bottom
sheet, with shortcut chips (Hoje 19h · Amanhã 9h · Sábado 10h).
Date via the Material DatePicker in calendar-only mode (no typable
field). Signatures checked in the .venv's Flet 1.1.4:
CupertinoPicker(controls, item_extent, selected_index, on_change),
DatePicker(value, entry_mode=CALENDAR_ONLY, locale, on_change)
opened with page.show_dialog, BottomSheet(content,
show_drag_handle, scrollable).
"""

from datetime import date, datetime, time, timedelta

import flet as ft

from app import componentes as comp
from app import util

LOCALE_PT = ft.Locale("pt", "BR")


def _item_roda(texto: str) -> ft.Container:
    return ft.Container(
        alignment=ft.Alignment.CENTER,
        content=ft.Text(texto, size=20, weight=ft.FontWeight.W_500),
    )


def _roda(valores: list[str], indice: int, ao_mudar) -> ft.CupertinoPicker:
    roda = ft.CupertinoPicker(
        controls=[_item_roda(v) for v in valores],
        item_extent=40,
        selected_index=max(0, min(indice, len(valores) - 1)),
        use_magnifier=True,
        magnification=1.08,
        looping=True,
        expand=True,
    )

    def mudou(e):
        ao_mudar(e.control.selected_index)

    roda.on_change = mudou
    return roda


def _folha(page, conteudo):
    page.show_dialog(ft.BottomSheet(
        content=ft.Container(
            padding=ft.Padding.only(left=20, right=20, top=8, bottom=20),
            content=conteudo,
        ),
        show_drag_handle=True,
        scrollable=True,
        use_safe_area=True,
    ))


def abrir_roda_hora(page, hora_atual: str | None, ao_confirmar,
                    titulo: str = "Escolher hora",
                    permitir_sem_hora: bool = False, ao_limpar=None):
    """ao_confirmar('HH:MM'); ao_limpar() if tapping 'Sem hora'."""
    agora = datetime.now()
    if hora_atual:
        try:
            hora0, minuto0 = (int(p) for p in hora_atual.split(":")[:2])
        except ValueError:
            hora0, minuto0 = agora.hour, 0
    else:
        hora0, minuto0 = agora.hour, 0
    hora0 = max(0, min(23, hora0))
    minuto0 = max(0, min(59, minuto0))
    estado = {"hora": hora0, "minuto": minuto0}
    roda_hora = _roda([f"{h:02d}" for h in range(24)], hora0,
                      lambda i: estado.update(hora=i))
    roda_minuto = _roda([f"{m:02d}" for m in range(60)], minuto0,
                        lambda i: estado.update(minuto=i))

    def confirmar(e):
        hora = roda_hora.selected_index
        minuto = roda_minuto.selected_index
        comp.fechar_dialogo(page)
        ao_confirmar(f"{hora:02d}:{minuto:02d}")

    acoes = [ft.TextButton("Cancelar", height=48,
                           on_click=lambda e: comp.fechar_dialogo(page))]
    if permitir_sem_hora:
        def limpar(e):
            comp.fechar_dialogo(page)
            if ao_limpar:
                ao_limpar()
        acoes.append(ft.TextButton("Sem hora", height=48, on_click=limpar))
    acoes.append(comp.botao_primario("Confirmar", ft.Icons.CHECK, confirmar))
    _folha(page, ft.Column(controls=[
        ft.Text(titulo, size=18, weight=ft.FontWeight.W_600),
        ft.Container(
            height=200,
            content=ft.Row(controls=[
                roda_hora,
                ft.Text(":", size=24, weight=ft.FontWeight.BOLD),
                roda_minuto,
            ], spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ),
        ft.Row(controls=acoes, alignment=ft.MainAxisAlignment.END,
               spacing=8, wrap=True, run_spacing=8),
    ], spacing=12, tight=True))


def abrir_data(page, valor: date | None, ao_confirmar,
               titulo: str = "Escolher data"):
    """Calendar-only DatePicker (typing the date is impossible)."""
    # A stored date outside 2000-2100 (e.g. imported via ICS) put the
    # picker value out of range; clamp instead of breaking the dialog.
    escolhido = min(max(valor or date.today(), date(2000, 1, 1)),
                    date(2100, 12, 31))
    seletor = ft.DatePicker(
        value=datetime.combine(escolhido, time.min),
        first_date=datetime(2000, 1, 1),
        last_date=datetime(2100, 12, 31),
        entry_mode=ft.DatePickerEntryMode.CALENDAR_ONLY,
        locale=LOCALE_PT,
        help_text=titulo,
        cancel_text="Cancelar",
        confirm_text="Confirmar",
    )

    def mudou(e):
        escolhido = e.control.value
        if escolhido is not None:
            ao_confirmar(util.parse_data(escolhido))

    seletor.on_change = mudou
    page.show_dialog(seletor)


def _atalhos_data_hora() -> list[tuple[str, datetime]]:
    hoje = date.today()
    sabado = hoje + timedelta(days=(5 - hoje.weekday()) % 7 or 7)
    return [
        ("Hoje 19h", datetime.combine(hoje, time(19, 0))),
        ("Amanhã 9h", datetime.combine(hoje + timedelta(days=1),
                                       time(9, 0))),
        ("Sábado 10h", datetime.combine(sabado, time(10, 0))),
    ]


def abrir_data_hora(page, valor_iso: str | None, ao_confirmar,
                    titulo: str = "Quando?", com_hora: bool = True,
                    permitir_limpar: bool = True):
    """Shortcut chips + calendar + time wheel, in a single sheet.
    
    ao_confirmar receives ISO 'YYYY-MM-DDTHH:MM' (com_hora) or
    'YYYY-MM-DD'; clearing returns ''.
    """
    momento = util.parse_data_hora(valor_iso)
    estado = {
        "dia": momento.date() if momento else date.today(),
        "hora": momento.hour if momento else 19,
        "minuto": momento.minute if momento else 0,
        "sem_hora": not com_hora,
    }
    area = ft.Column(spacing=12, tight=True)

    def desenhar():
        roda_hora = _roda([f"{h:02d}" for h in range(24)], estado["hora"],
                          lambda i: estado.update(hora=i, sem_hora=False))
        roda_minuto = _roda(
            [f"{m:02d}" for m in range(60)], estado["minuto"],
            lambda i: estado.update(minuto=i, sem_hora=False))
        estado["_rodas"] = (roda_hora, roda_minuto)

        def atalho(momento_atalho):
            def ao_clicar(e):
                estado.update(dia=momento_atalho.date(),
                              hora=momento_atalho.hour,
                              minuto=momento_atalho.minute, sem_hora=False)
                desenhar()
                page.update()
            return ao_clicar

        def escolher_dia(e):
            def escolhido(dia):
                if dia:
                    estado["dia"] = dia
                    desenhar()
                    page.update()
            abrir_data(page, estado["dia"], escolhido, "Escolher o dia")

        def confirmar(e):
            if com_hora and not estado["sem_hora"]:
                hora = roda_hora.selected_index
                minuto = roda_minuto.selected_index
                resultado = datetime.combine(
                    estado["dia"], time(hora, minuto)
                ).isoformat(timespec="minutes")
            else:
                resultado = estado["dia"].isoformat()
            comp.fechar_dialogo(page)
            ao_confirmar(resultado)

        def limpar(e):
            comp.fechar_dialogo(page)
            ao_confirmar("")

        controles = [
            ft.Text(titulo, size=18, weight=ft.FontWeight.W_600),
        ]
        if com_hora:
            controles.append(ft.Row(
                controls=[
                    comp.chip_filtro(rotulo, False, atalho(momento_atalho))
                    for rotulo, momento_atalho in _atalhos_data_hora()
                ] + [comp.chip_filtro(
                    "Sem hora", estado["sem_hora"],
                    lambda e: (estado.update(sem_hora=True), desenhar(),
                               page.update()))],
                wrap=True, spacing=8, run_spacing=8))
        controles.append(ft.Row(controls=[
            ft.OutlinedButton(
                util.formatar_data(estado["dia"], com_ano=True, longo=True),
                icon=ft.Icons.CALENDAR_MONTH, height=50,
                on_click=escolher_dia),
        ], wrap=True, spacing=8, run_spacing=8))
        if com_hora:
            controles.append(ft.Container(
                height=180,
                content=ft.Row(controls=[
                    roda_hora,
                    ft.Text(":", size=24, weight=ft.FontWeight.BOLD),
                    roda_minuto,
                ], spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ))
        acoes = [ft.TextButton(
            "Cancelar", height=48,
            on_click=lambda e: comp.fechar_dialogo(page))]
        if permitir_limpar:
            acoes.append(ft.TextButton("Limpar", height=48, on_click=limpar))
        acoes.append(comp.botao_primario("Confirmar", ft.Icons.CHECK,
                                         confirmar))
        controles.append(ft.Row(
            controls=acoes, alignment=ft.MainAxisAlignment.END,
            spacing=8, wrap=True, run_spacing=8))
        area.controls = controles

    desenhar()
    _folha(page, area)


def abrir_dia_mes_ano(page, dia: int, mes: int, ano: int | None,
                      ao_confirmar, titulo: str = "Data de aniversário"):
    """Day/month/year wheels (year optional: first item is 'sem ano')."""
    anos = [None] + list(range(date.today().year, 1929, -1))
    estado = {"dia": dia, "mes": mes,
              "ano_indice": anos.index(ano) if ano in anos else 0}
    roda_dia = _roda([str(d) for d in range(1, 32)], dia - 1,
                     lambda i: estado.update(dia=i + 1))
    roda_mes = _roda([m.capitalize() for m in util.meses()], mes - 1,
                     lambda i: estado.update(mes=i + 1))
    roda_ano = _roda(["Sem ano"] + [str(a) for a in anos[1:]],
                     estado["ano_indice"],
                     lambda i: estado.update(ano_indice=i))

    def confirmar(e):
        comp.fechar_dialogo(page)
        ao_confirmar(roda_dia.selected_index + 1,
                     roda_mes.selected_index + 1,
                     anos[roda_ano.selected_index])

    _folha(page, ft.Column(controls=[
        ft.Text(titulo, size=18, weight=ft.FontWeight.W_600),
        ft.Container(
            height=200,
            content=ft.Row(controls=[roda_dia, roda_mes, roda_ano],
                           spacing=4,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ),
        ft.Row(controls=[
            ft.TextButton("Cancelar", height=48,
                          on_click=lambda e: comp.fechar_dialogo(page)),
            comp.botao_primario("Confirmar", ft.Icons.CHECK, confirmar),
        ], alignment=ft.MainAxisAlignment.END, spacing=8),
    ], spacing=12, tight=True))


# ------------------------------------------------------------- form pieces
def campo_visual(rotulo: str, valor_texto: str, icone, on_click,
                 ao_limpar=None) -> ft.Column:
    """Field that looks like a field but opens a visual picker on tap."""
    controles = [
        ft.Icon(icone, color=ft.Colors.ON_SURFACE_VARIANT, size=20),
        ft.Text(valor_texto, size=15, expand=True,
                color=None if valor_texto != "Não definido"
                else ft.Colors.ON_SURFACE_VARIANT),
    ]
    if ao_limpar:
        controles.append(ft.IconButton(
            ft.Icons.CLOSE, tooltip="Limpar", icon_size=20,
            width=48, height=48,
            on_click=lambda e: ao_limpar()))
    controles.append(ft.Icon(ft.Icons.CHEVRON_RIGHT,
                             color=ft.Colors.ON_SURFACE_VARIANT))
    return ft.Column(controls=[
        comp.rotulo_campo(rotulo),
        ft.Container(
            min_height=56,
            padding=ft.Padding.symmetric(vertical=12, horizontal=14),
            border_radius=comp.RAIO,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            ink=True, on_click=on_click,
            content=ft.Row(
                controls=controles, spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ),
    ], spacing=6, tight=True)


def chips_escolha(opcoes, atual, ao_escolher) -> ft.Row:
    """opcoes: [(value, label)] — one selected at a time."""
    return ft.Row(
        controls=[
            comp.chip_filtro(
                rotulo, valor == atual,
                lambda e, v=valor: ao_escolher(v))
            for valor, rotulo in opcoes
        ],
        wrap=True, spacing=8, run_spacing=8)


def dropdown(rotulo: str, opcoes, valor=None, expand: bool = True):
    """opcoes: [(key, text)]; value None becomes '' (empty option).
    
    A current value outside the options (archived/deleted item) enters
    as an extra labeled option — a Dropdown with a valueless option
    breaks the screen.
    """
    opcoes = list(opcoes)
    if valor not in (None, "") and \
            str(valor) not in {str(chave) for chave, _ in opcoes}:
        opcoes.append((valor, f"Atual ({valor}) — arquivado/indisponível"))
    kwargs = {"expand": expand} if expand else {}
    return ft.Dropdown(
        label=rotulo,
        value="" if valor is None else str(valor),
        border_radius=comp.RAIO, filled=True,
        options=[ft.DropdownOption(key=str(chave), text=texto)
                 for chave, texto in opcoes],
        **kwargs,
    )


def dropdown_materia(banco, valor=None, rotulo: str = "Matéria"):
    ativas = banco.listar_materias()
    opcoes = [("", "Sem matéria")] + [(m["id"], m["nome"]) for m in ativas]
    if valor and valor not in {m["id"] for m in ativas}:
        materia = banco.obter_materia(valor)
        if materia is not None:
            opcoes.append(
                (materia["id"], f"{materia['nome']} (arquivada)"))
    return dropdown(rotulo, opcoes, valor)


def valor_dropdown(campo) -> int | None:
    valor = campo.value
    return int(valor) if valor not in (None, "") else None


def abrir_roda_duracao(page, minutos_atual: int, ao_confirmar,
                       titulo: str = "Duração do foco",
                       max_horas: int = 8):
    """iPhone-style hours/minutes wheel for free duration (Pomodoro).
    
    ao_confirmar(minutos:int) — minimum 1 minute.
    """
    minutos_atual = max(1, int(minutos_atual or 25))
    estado = {"horas": min(max_horas, minutos_atual // 60),
              "minutos": minutos_atual % 60}
    roda_horas = _roda([f"{h} h" for h in range(max_horas + 1)],
                       estado["horas"],
                       lambda i: estado.update(horas=i))
    roda_minutos = _roda([f"{m:02d} min" for m in range(60)],
                         estado["minutos"],
                         lambda i: estado.update(minutos=i))

    def confirmar(e):
        total = roda_horas.selected_index * 60 \
            + roda_minutos.selected_index
        comp.fechar_dialogo(page)
        ao_confirmar(max(1, total))

    _folha(page, ft.Column(controls=[
        ft.Text(titulo, size=18, weight=ft.FontWeight.W_600),
        ft.Container(
            height=200,
            content=ft.Row(controls=[roda_horas, roda_minutos],
                           spacing=4,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ),
        ft.Row(controls=[
            ft.TextButton("Cancelar", height=48,
                          on_click=lambda e: comp.fechar_dialogo(page)),
            comp.botao_primario("Confirmar", ft.Icons.CHECK, confirmar),
        ], alignment=ft.MainAxisAlignment.END, spacing=8),
    ], spacing=12, tight=True))


def stepper(rotulo: str, valor_texto: str, ao_diminuir, ao_aumentar,
            icone=None) -> ft.Row:
    """− value + row (breaks, cycles, goal, new/day…)."""
    controles = []
    if icone is not None:
        controles.append(ft.Icon(icone, size=20,
                                 color=ft.Colors.ON_SURFACE_VARIANT))
    controles.append(ft.Text(rotulo, size=14.5, expand=True))
    controles.append(ft.IconButton(
        ft.Icons.REMOVE_CIRCLE_OUTLINE, tooltip="Diminuir",
        width=48, height=48,
        on_click=lambda e: ao_diminuir()))
    controles.append(ft.Text(valor_texto, size=15,
                             weight=ft.FontWeight.W_600,
                             text_align=ft.TextAlign.CENTER, width=86))
    controles.append(ft.IconButton(
        ft.Icons.ADD_CIRCLE_OUTLINE, tooltip="Aumentar",
        width=48, height=48,
        on_click=lambda e: ao_aumentar()))
    return ft.Row(controls=controles, spacing=4,
                  vertical_alignment=ft.CrossAxisAlignment.CENTER)
