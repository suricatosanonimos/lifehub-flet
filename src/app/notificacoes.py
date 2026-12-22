"""Meu Dia notifications: native on Android, SnackBar as fallback.

Packaged Android uses the official `flet-notifications` 1.1.4
extension (over flutter_local_notifications), instantiated ONCE in
main.py and registered in page.services. With it, scheduled
reminders arrive with sound/vibration even with the app closed and
survive device restarts. Off Android (web/desktop) or without the
extension, the notice is the in-app SnackBar (periodic checker in
main.py).

Real limits (also explained on the Permissions screen):
- Permission denied = silence: Android 13+ requires granted
  POST_NOTIFICATIONS; denying twice, only settings re-enable it.
- Exact time is a grant: without user-allowed SCHEDULE_EXACT_ALARM,
  Android may delay a few minutes (inexact mode).
  We try exact when allowed and fall back to inexact without breaking.
- Channel sound/vibration/importance are immutable after creation:
  hence one channel per chosen sound/vibration combination.
- Silent mode/Do Not Disturb and user channel tweaks override code.
  Force-stop cancels everything until the app is opened again.
- Aggressive battery saving (e.g. Huawei/EMUI) may delay notices;
  exempting the app from battery optimization helps.
"""

from datetime import datetime, timedelta

CHAVE_ATIVAS = "notificacoes_ativas"
CHAVE_SOM = "notificacoes_som"
CHAVE_VIBRACAO = "notificacoes_vibracao"

# Stable IDs with no collision between types (cancel without a map).
# The old scheme added 100k bases: a record id > 100k
# collided with the next type. Now the 31-bit id (Android limit)
# is built from fields: type (3 bits) | record (24 bits,
# up to 16.7 million) | occurrence (4 bits, up to 16 per record — the
# 12 future occurrences of a recurring item have their own ids).
_TIPOS_ID = {"tarefa": 1, "evento": 2, "vencimento": 3,
             "aniversario": 4, "habito": 5, "pomodoro": 6, "teste": 7}
# Pomodoro id in the old scheme: reconciliation does not cancel a
# focus end already scheduled by a previous app version.
_ID_POMODORO_LEGADO = 400000


def id_notificacao(tipo: str, registro_id: int = 0,
                   ocorrencia: int = 0) -> int:
    tipo_bits = _TIPOS_ID.get(tipo, 0)
    registro = int(registro_id or 0) & 0xFFFFFF
    ocorrencia = int(ocorrencia or 0) & 0xF
    return (tipo_bits << 28) | (registro << 4) | ocorrencia


def parse_lembrete(texto: str, agora: datetime | None = None) -> str:
    """Convert '14:30', '22/12 14:30' or '22/12/2026 14:30' to ISO.
    
    Returns '' for empty text and raises ValueError for invalid format.
    """
    texto = (texto or "").strip()
    if not texto:
        return ""
    agora = agora or datetime.now()
    for formato in ("%d/%m/%Y %H:%M", "%d/%m %H:%M", "%H:%M"):
        # %d/%m parses into year 1900 (not a leap year), so Feb 29
        # always failed; append the current year before parsing.
        candidato = texto
        if formato == "%d/%m %H:%M":
            dia_mes, _, hora = texto.partition(" ")
            candidato = f"{dia_mes}/{agora.year} {hora}"
            formato_parse = "%d/%m/%Y %H:%M"
        else:
            formato_parse = formato
        try:
            quando = datetime.strptime(candidato, formato_parse)
        except ValueError:
            continue
        if formato == "%H:%M":
            quando = quando.replace(
                year=agora.year, month=agora.month, day=agora.day
            )
        return quando.isoformat(timespec="minutes")
    raise ValueError(
        "Use o formato 14:30, 22/12 14:30 ou 22/12/2026 14:30."
    )


def formatar_quando(iso: str) -> str:
    try:
        quando = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    return quando.strftime("%d/%m às %H:%M")


class ServicoNotificacoes:
    """Single notice layer; screens call schedule/cancel without knowing
    whether underneath is a native notification or a SnackBar.
    """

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
                self._servico = None  # no extension: fall back to SnackBar

    # ------------------------------------------------------------ state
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

    # -------------------------------------------------------- lifecycle
    async def inicializar(self) -> bool:
        """Create the channel (with sound) and reconcile schedules.
        
        Idempotent on success; if it fails, does NOT mark itself
        initialized — the next call retries (before, a startup failure
        turned notifications off until restart).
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
        """Request POST_NOTIFICATIONS (call from a user gesture)."""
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

    # ------------------------------------------------------------ schedule
    async def _modo_agendamento(self):
        from flet_notifications import AndroidScheduleMode

        if await self.pode_horario_exato():
            return AndroidScheduleMode.EXACT_ALLOW_WHILE_IDLE
        return AndroidScheduleMode.INEXACT_ALLOW_WHILE_IDLE

    @staticmethod
    def _payload(tipo: str, registro_id: int, ocorrencia: int,
                 quando: datetime) -> str:
        """Full schedule identity. Reconciliation compares the pending
        payload with the desired one so as not to reschedule what is
        already right (the system does not return the scheduled date).
        """
        return (f"{tipo}:{registro_id}:{ocorrencia}:"
                f"{quando.isoformat(timespec='minutes')}")

    async def agendar(self, tipo: str, registro_id: int, titulo: str,
                      quando: datetime, corpo: str = "",
                      ocorrencia: int = 0, _modo=None,
                      _opcoes=None) -> bool:
        """Schedule (or reschedule) a notice; False if it stayed on fallback."""
        if quando.tzinfo is not None:
            # Compare/schedule in local naive time like the rest of
            # the app; aware vs naive comparison raised TypeError.
            quando = quando.astimezone().replace(tzinfo=None)
        if not self.ativas or quando <= datetime.now():
            return False
        if not self.nativo:
            return False  # fallback: checker/SnackBar handles it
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
        """Cancel one occurrence; without `ocorrencia`, cancel all of the
        record's (a recurring item has several scheduled).
        """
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
        """Database × system pendings, incremental.
        
        Schedules only what is missing/changed (payload+title equal to the
        pending one = keep, without rescheduling everything on each open),
        cancels orphans and skips an invalid record without taking the
        others down. Returns {agendadas, mantidas, canceladas, falhas}.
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
                continue  # invalid record does not take the others down
            desejadas[identificador] = (lembrete, quando, ocorrencia)
        try:
            pendentes = await self._servico.get_pending() or []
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
        # Mode/options once only (were 2 queries + 1 bridge call per item).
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

    # ---------------------------------------------- sync shortcuts (screens)
    def _rodar(self, corrotina):
        executar = getattr(self.page, "run_task", None)
        if executar is not None:
            async def _executar():
                await corrotina

            executar(_executar)  # run_task requires a coroutine function
        else:  # tests/fake page: close the coroutine without running it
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
