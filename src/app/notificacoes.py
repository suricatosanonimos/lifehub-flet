"""Notificações do Meu Dia: nativas no Android, SnackBar como reserva.

Android empacotado usa a extensão oficial `flet-notifications` 1.1.4
(sobre flutter_local_notifications), instanciada UMA vez em main.py e
registrada em page.services. Com ela, lembretes agendados chegam com
som/vibração mesmo com o app fechado e sobrevivem a reiniciar o
aparelho. Fora do Android (web/desktop) ou sem a extensão, o aviso é
o SnackBar dentro do app (verificador periódico em main.py).

Limites reais (também explicados na tela de Permissões):
- Permissão negada = silêncio: Android 13+ exige POST_NOTIFICATIONS
  concedida; negando duas vezes, só reativa nas configurações.
- Horário exato é concessão: sem SCHEDULE_EXACT_ALARM liberado pelo
  usuário, o Android pode atrasar alguns minutos (modo inexato).
  Tentamos exato quando liberado e caímos para inexato sem quebrar.
- Som/vibração/importância do canal são imutáveis após a criação:
  por isso há um canal por combinação som/vibração escolhida.
- Modo silencioso/Não Perturbe e ajustes do canal pelo usuário mandam
  mais que o código. Force-stop cancela tudo até abrir o app de novo.
- Economia de bateria agressiva (ex.: Huawei/EMUI) pode atrasar
  avisos; liberar o app da otimização de bateria ajuda.
"""

from datetime import datetime, timedelta

CHAVE_ATIVAS = "notificacoes_ativas"
CHAVE_SOM = "notificacoes_som"
CHAVE_VIBRACAO = "notificacoes_vibracao"

# IDs estáveis e sem colisão entre tipos (cancelar sem guardar mapa).
# O esquema antigo somava bases de 100 mil: registro de id > 100 mil
# colidia com o tipo seguinte. Agora o id de 31 bits (limite do
# Android) é montado por campos: tipo (3 bits) | registro (24 bits,
# até 16,7 milhões) | ocorrência (4 bits, até 16 por registro — as
# 12 ocorrências futuras de um recorrente têm ids próprios).
_TIPOS_ID = {"tarefa": 1, "evento": 2, "vencimento": 3,
             "aniversario": 4, "habito": 5, "pomodoro": 6, "teste": 7}
# Id do Pomodoro no esquema antigo: a reconciliação não cancela um
# fim de foco já agendado por versão anterior do app.
_ID_POMODORO_LEGADO = 400000


def id_notificacao(tipo: str, registro_id: int = 0,
                   ocorrencia: int = 0) -> int:
    tipo_bits = _TIPOS_ID.get(tipo, 0)
    registro = int(registro_id or 0) & 0xFFFFFF
    ocorrencia = int(ocorrencia or 0) & 0xF
    return (tipo_bits << 28) | (registro << 4) | ocorrencia


def parse_lembrete(texto: str, agora: datetime | None = None) -> str:
    """Converte '14:30', '22/12 14:30' ou '22/12/2026 14:30' para ISO.

    Devolve '' para texto vazio e levanta ValueError para formato inválido.
    """
    texto = (texto or "").strip()
    if not texto:
        return ""
    agora = agora or datetime.now()
    for formato in ("%d/%m/%Y %H:%M", "%d/%m %H:%M", "%H:%M"):
        try:
            quando = datetime.strptime(texto, formato)
        except ValueError:
            continue
        if formato == "%H:%M":
            quando = quando.replace(
                year=agora.year, month=agora.month, day=agora.day
            )
        elif formato == "%d/%m %H:%M":
            quando = quando.replace(year=agora.year)
        return quando.isoformat(timespec="minutes")
    raise ValueError(
        "Use o formato 14:30, 22/12 14:30 ou 22/12/2026 14:30."
    )


def formatar_quando(iso: str) -> str:
    quando = datetime.fromisoformat(iso)
    return quando.strftime("%d/%m às %H:%M")


class ServicoNotificacoes:
    """Camada única de avisos; telas chamam agendar/cancelar sem saber
    se por baixo é notificação nativa ou SnackBar."""

    def __init__(self, page, banco, notificar_fallback=None):
        self.page = page
        self.banco = banco
        self._fallback = notificar_fallback
        self._servico = None
        self._canais_criados = set()
        self._inicializado = False
        if self.eh_android:
            try:
                from flet_notifications import Notifications

                self._servico = Notifications()
                servicos = getattr(page, "services", None)
                if servicos is not None:
                    servicos.append(self._servico)
            except Exception:
                self._servico = None  # sem extensão: cai para SnackBar

    # ------------------------------------------------------------ estado
    @property
    def eh_android(self) -> bool:
        if getattr(self.page, "web", False):
            return False
        plataforma = getattr(self.page, "platform", None)
        return str(getattr(plataforma, "value", plataforma)).lower() \
            in ("android", "android_tv")

    @property
    def nativo(self) -> bool:
        return self._servico is not None

    @property
    def modo(self) -> str:
        return "nativo" if self.nativo else "snackbar"

    @property
    def ativas(self) -> bool:
        return self.banco.notificacoes_ativas()

    @property
    def som(self) -> bool:
        return self.banco.obter_config(CHAVE_SOM, "1") != "0"

    @property
    def vibracao(self) -> bool:
        return self.banco.obter_config(CHAVE_VIBRACAO, "1") != "0"

    def _canal_id(self) -> str:
        return f"lembretes_s{1 if self.som else 0}v{1 if self.vibracao else 0}"

    def _opcoes(self):
        from flet_notifications import AndroidOptions, NotificationOptions

        return NotificationOptions(android=AndroidOptions(
            channel=self._canal_id(), silent=not self.som))

    # -------------------------------------------------------- ciclo de vida
    async def inicializar(self) -> bool:
        """Cria o canal (com som) e reconcilia agendamentos.

        Idempotente no sucesso; se falhar, NÃO marca como
        inicializado — a próxima chamada tenta de novo (antes, uma
        falha na abertura desligava as notificações até reiniciar).
        """
        if self._inicializado:
            return True
        if not self.nativo:
            return False
        try:
            await self._garantir_canal()
            await self.reconciliar()
        except Exception:
            return False
        self._inicializado = True
        return True

    async def _garantir_canal(self):
        canal_id = self._canal_id()
        if canal_id in self._canais_criados or not self.nativo:
            return
        from flet_notifications import AndroidImportance, NotificationChannel

        await self._servico.create_channel(NotificationChannel(
            id=canal_id,
            name="Lembretes",
            description="Lembretes de tarefas, compromissos e foco",
            importance=AndroidImportance.HIGH,
            play_sound=self.som,
            enable_vibration=self.vibracao,
        ))
        self._canais_criados.add(canal_id)

    async def pedir_permissao(self) -> bool:
        """Pede POST_NOTIFICATIONS (chamar de um gesto do usuário)."""
        if not self.nativo:
            return False
        try:
            return bool(await self._servico.request_permissions(
                alert=True, sound=True, badge=True))
        except Exception:
            return False

    async def permissao_concedida(self) -> bool | None:
        if not self.nativo:
            return None
        try:
            return bool(await self._servico.are_notifications_enabled())
        except Exception:
            return None

    async def pode_horario_exato(self) -> bool | None:
        if not self.nativo:
            return None
        try:
            return bool(await self._servico.can_schedule_exact_alarms())
        except Exception:
            return None

    async def pedir_horario_exato(self) -> bool:
        if not self.nativo:
            return False
        try:
            return bool(
                await self._servico.request_exact_alarm_permission())
        except Exception:
            return False

    async def abrir_configuracoes_sistema(self):
        if self.nativo:
            try:
                await self._servico.open_settings()
            except Exception:
                pass

    # ------------------------------------------------------------ agendar
    async def _modo_agendamento(self):
        from flet_notifications import AndroidScheduleMode

        if await self.pode_horario_exato():
            return AndroidScheduleMode.EXACT_ALLOW_WHILE_IDLE
        return AndroidScheduleMode.INEXACT_ALLOW_WHILE_IDLE

    @staticmethod
    def _payload(tipo: str, registro_id: int, ocorrencia: int,
                 quando: datetime) -> str:
        """Identidade completa do agendamento. A reconciliação compara
        o payload pendente com o desejado para não reagendar o que
        já está certo (o sistema não devolve a data agendada)."""
        return (f"{tipo}:{registro_id}:{ocorrencia}:"
                f"{quando.isoformat(timespec='minutes')}")

    async def agendar(self, tipo: str, registro_id: int, titulo: str,
                      quando: datetime, corpo: str = "",
                      ocorrencia: int = 0, _modo=None,
                      _opcoes=None) -> bool:
        """Agenda (ou reagenda) um aviso; False se ficou no fallback."""
        if not self.ativas or quando <= datetime.now():
            return False
        if not self.nativo:
            return False  # fallback: verificador/SnackBar cuida
        try:
            await self._garantir_canal()
            await self._servico.schedule(
                id_notificacao(tipo, registro_id, ocorrencia),
                when=quando, title=titulo, body=corpo or None,
                payload=self._payload(tipo, registro_id, ocorrencia,
                                      quando),
                options=_opcoes if _opcoes is not None else self._opcoes(),
                schedule_mode=_modo if _modo is not None
                else await self._modo_agendamento(),
            )
            return True
        except Exception:
            return False

    async def cancelar(self, tipo: str, registro_id: int = 0,
                       ocorrencia: int | None = None):
        """Cancela uma ocorrência; sem `ocorrencia`, cancela todas as
        do registro (recorrente tem várias agendadas)."""
        if not self.nativo:
            return
        ocorrencias = [ocorrencia] if ocorrencia is not None \
            else range(12)  # OCORRENCIAS_LEMBRETE (db.py)
        for numero in ocorrencias:
            try:
                await self._servico.cancel(
                    id_notificacao(tipo, registro_id, numero))
            except Exception:
                pass

    async def cancelar_todas(self):
        if not self.nativo:
            return
        try:
            await self._servico.cancel_all_pending()
        except Exception:
            pass

    async def mostrar_agora(self, titulo: str, corpo: str = ""):
        if self.nativo and self.ativas:
            try:
                await self._garantir_canal()
                await self._servico.show(
                    id_notificacao("teste"), title=titulo,
                    body=corpo or None, options=self._opcoes())
                return
            except Exception:
                pass
        if self._fallback:
            self._fallback(self.page, titulo)

    async def reconciliar(self) -> dict:
        """Banco × pendentes do sistema, incremental.

        Agenda só o que falta/mudou (payload+titulo iguais ao
        pendente = mantém, sem reagendar tudo a cada abertura),
        cancela órfãos e pula registro inválido sem derrubar os
        demais. Devolve {agendadas, mantidas, canceladas, falhas}.
        """
        resumo = {"agendadas": 0, "mantidas": 0,
                  "canceladas": 0, "falhas": 0}
        if not self.nativo:
            return resumo
        if not self.ativas:
            await self.cancelar_todas()
            return resumo
        desejadas = {}
        for lembrete in self.banco.lembretes_futuros():
            try:
                quando = datetime.fromisoformat(lembrete["quando"])
                ocorrencia = int(lembrete.get("ocorrencia") or 0)
                identificador = id_notificacao(
                    lembrete["tipo"], lembrete["id"], ocorrencia)
            except (KeyError, TypeError, ValueError):
                resumo["falhas"] += 1
                continue  # registro inválido não derruba os outros
            desejadas[identificador] = (lembrete, quando, ocorrencia)
        try:
            pendentes = await self._servico.get_pending()
        except Exception:
            pendentes = []
        pendente_por_id = {}
        for pendente in pendentes:
            pendente_por_id[pendente.id] = pendente
            if pendente.id not in desejadas and pendente.id not in (
                    id_notificacao("pomodoro"), _ID_POMODORO_LEGADO):
                try:
                    await self._servico.cancel(pendente.id)
                    resumo["canceladas"] += 1
                except Exception:
                    resumo["falhas"] += 1
        # Modo/opções uma vez só (eram 2 consultas + 1 ponte por item).
        try:
            modo = await self._modo_agendamento()
            opcoes = self._opcoes()
        except Exception:
            modo = opcoes = None
        for identificador, (lembrete, quando, ocorrencia) \
                in desejadas.items():
            pendente = pendente_por_id.get(identificador)
            if pendente is not None \
                    and getattr(pendente, "payload", None) == self._payload(
                        lembrete["tipo"], lembrete["id"], ocorrencia,
                        quando) \
                    and getattr(pendente, "title", None) \
                    == lembrete["titulo"]:
                resumo["mantidas"] += 1
                continue
            if await self.agendar(
                    lembrete["tipo"], lembrete["id"], lembrete["titulo"],
                    quando, ocorrencia=ocorrencia,
                    _modo=modo, _opcoes=opcoes):
                resumo["agendadas"] += 1
            else:
                resumo["falhas"] += 1
        return resumo

    # ---------------------------------------------- atalhos síncronos (telas)
    def _rodar(self, corrotina):
        executar = getattr(self.page, "run_task", None)
        if executar is not None:
            async def _executar():
                await corrotina

            executar(_executar)  # run_task exige função de corrotina
        else:  # testes/página falsa: fecha a corrotina sem rodar
            corrotina.close()

    def agendar_lembrete(self, tipo: str, registro_id: int, titulo: str,
                         quando_iso: str):
        if not quando_iso:
            return
        try:
            quando = datetime.fromisoformat(quando_iso)
        except ValueError:
            return
        self._rodar(self.agendar(tipo, registro_id, titulo, quando))

    def cancelar_lembrete(self, tipo: str, registro_id: int = 0):
        self._rodar(self.cancelar(tipo, registro_id))

    def agendar_fim_pomodoro(self, segundos: int, fase: str):
        quando = datetime.now() + timedelta(seconds=max(1, int(segundos)))
        titulo = ("Foco concluído! Hora da pausa."
                  if fase == "foco" else "Pausa concluída! De volta ao foco.")
        self._rodar(self.agendar("pomodoro", 0, titulo, quando))

    def cancelar_fim_pomodoro(self):
        self._rodar(self.cancelar("pomodoro", 0))

    def reagendar_tudo(self):
        self._rodar(self.reconciliar())
