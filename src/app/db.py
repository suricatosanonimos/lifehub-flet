"""Banco de dados local do Meu Dia (SQLite, biblioteca padrão).

Arquivo em FLET_APP_STORAGE_DATA (pasta privada do app no Android) ou
na pasta atual em dev. Esquema versionado com PRAGMA user_version:
migrações numeradas, transacionais e que PRESERVAM os dados existentes
(o esquema antigo, sem user_version, é a "versão 1" implícita).

Fundação (fase 1) já cria/expande todas as tabelas das próximas fases:
matérias, listas/projetos, tarefas (subtarefa/prioridade/prazo),
hábitos, eventos com recorrência, objetivos com valor/marcos,
finanças, humor, aniversários, vencimentos (medicamentos/documentos),
notas (tags/fixada/matéria/template), baralhos+flashcards com SRS,
sessões de foco e config. A API é por entidade, testável sem interface,
e os métodos antigos mantêm a mesma assinatura.

Criptografia em repouso: com `chave` (32 bytes, ver app/cripto.py e
main.py), o banco vive em memória e só encosta no disco cifrado com
AES-256-GCM (`lifehub.db.enc`): abre desserializando o envelope,
grava um retrato cifrado novo após cada escrita (coalescido em
thread de fundo, atômico via tmp+replace+fsync). Texto claro nunca
vai para o disco. Banco antigo em claro migra na primeira abertura
com chave: backup temporário, verificação por leitura de volta e
só então o claro é apagado; qualquer falha deixa o banco antigo
intacto (rollback) e levanta o erro. Sem chave (dev/testes), o
comportamento é o de sempre: arquivo SQLite comum.
"""

import calendar as _calendar
import math
import os
import shutil
import sqlite3
import threading
import zlib
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from app import cripto
from app.cache import CacheTTL

VERSAO_ESQUEMA = 4

# Configs que são segredo: gravadas cifradas (envelope próprio) mesmo
# dentro do banco já cifrado — defesa em profundidade para a API key.
CHAVES_SECRETAS = frozenset({
    "ia_chave",  # gaveta antiga (migrada por app/ia.py)
    "ia_chave_gemini", "ia_chave_gpt", "ia_chave_groq",
    "ia_chave_grok",
})

# Espera para coalescer gravações seguidas num retrato cifrado só.
_ATRASO_PERSISTENCIA = 0.25

# Quantas ocorrências futuras de cada lembrete recorrente são
# agendadas de uma vez (notificação nativa não se reagenda sozinha;
# a reconciliação na abertura do app repõe a janela).
OCORRENCIAS_LEMBRETE = 12

# Tabelas exportáveis no backup, em ordem de dependência (FKs depois).
TABELAS = [
    "materias", "listas", "baralhos", "financas_contas", "objetivos",
    "tarefas", "habitos", "eventos", "notas", "flashcards",
    "flashcard_revisoes", "objetivo_marcos", "objetivo_revisoes",
    "habito_registros",
    "financas_transacoes", "financas_orcamentos", "humor",
    "aniversarios", "vencimentos", "sessoes_foco", "config",
]

# FKs por tabela: coluna -> tabela referenciada (para backup/migração).
CHAVES_ESTRANGEIRAS = {
    "baralhos": {"materia_id": "materias"},
    "objetivos": {"materia_id": "materias"},
    "tarefas": {"pai_id": "tarefas", "lista_id": "listas",
                "materia_id": "materias"},
    "eventos": {"materia_id": "materias"},
    "notas": {"materia_id": "materias"},
    "flashcards": {"baralho_id": "baralhos", "materia_id": "materias"},
    "flashcard_revisoes": {"cartao_id": "flashcards"},
    "objetivo_marcos": {"objetivo_id": "objetivos"},
    "objetivo_revisoes": {"objetivo_id": "objetivos"},
    "habito_registros": {"habito_id": "habitos"},
    "financas_transacoes": {"conta_id": "financas_contas",
                            "conta_destino_id": "financas_contas",
                            "objetivo_id": "objetivos"},
    "sessoes_foco": {"tarefa_id": "tarefas", "materia_id": "materias"},
}


def caminho_banco() -> str:
    pasta = os.getenv("FLET_APP_STORAGE_DATA") or os.getcwd()
    os.makedirs(pasta, exist_ok=True)
    return os.path.join(pasta, "lifehub.db")


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _hoje() -> str:
    return date.today().isoformat()


def _escapar_like(termo: str) -> str:
    """Escapa %, _ e \\ para o termo ser literal num LIKE ... ESCAPE '\\'.

    Sem isso, buscar "%" casa tudo e "_" casa qualquer caractere.
    """
    return (termo.replace("\\", "\\\\").replace("%", "\\%")
            .replace("_", "\\_"))


def _padrao_like(termo: str) -> str:
    return f"%{_escapar_like(termo)}%"


def _float_finito(valor, campo: str = "valor") -> float:
    """float rejeitando nan/inf/bool (quebram somas e o SQLite)."""
    if isinstance(valor, bool):
        raise ValueError(f"Informe um {campo} válido.")
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"Informe um {campo} válido.") from None
    if not math.isfinite(numero):
        raise ValueError(f"Informe um {campo} válido.")
    return numero


def _data_iso(valor, campo: str = "data", permitir_vazio: bool = False) -> str:
    """Normaliza date/datetime/'AAAA-MM-DD' validando a data de verdade.

    Rejeita 31/02 e afins com ValueError em vez de gravar texto que
    nenhuma tela consegue interpretar depois.
    """
    if valor is None or valor == "":
        if permitir_vazio:
            return ""
        raise ValueError(f"Informe uma {campo} válida.")
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    texto = str(valor).strip()[:10]
    try:
        return date.fromisoformat(texto).isoformat()
    except ValueError:
        raise ValueError(f"Informe uma {campo} válida.") from None


def _somar_meses(dia: date, meses: int) -> date | None:
    """Mesmo dia do mês N meses depois; None se o mês não tem esse dia
    (ex.: 31/01 + 1 mês não vira 28/02 — a ocorrência é pulada, como
    já fazia _ocorre_no_dia)."""
    total = (dia.year * 12 + dia.month - 1) + meses
    ano, mes = divmod(total, 12)
    mes += 1
    if dia.day > _calendar.monthrange(ano, mes)[1]:
        return None
    return date(ano, mes, dia.day)


class Banco:
    PRAZOS = ("curto", "medio", "longo")
    PRIORIDADES = ("nenhuma", "baixa", "media", "alta")
    TIPOS_MATERIA = ("estudo", "idioma", "outro")
    RECORRENCIAS = ("nenhuma", "diaria", "semanal", "mensal", "anual")
    TIPOS_TRANSACAO = ("receita", "despesa", "transferencia")
    TIPOS_VENCIMENTO = ("medicamento", "documento", "item", "outro")

    def __init__(self, caminho: str | None = None,
                 chave: bytes | None = None):
        self.caminho = caminho or caminho_banco()
        self.caminho_cifrado = self.caminho + ".enc"
        # Chave só faz sentido com arquivo de verdade (não :memory:).
        self._chave = chave if (chave and self.caminho != ":memory:") \
            else None
        # Uma conexão compartilhada (UI + threads): lock em toda operação.
        self._lock = threading.RLock()
        self._profundidade_transacao = 0
        self._persist_lock = threading.Lock()
        self._geracao = 0          # escritas confirmadas
        self._geracao_gravada = 0  # última geração já no disco cifrado
        self._timer_persistencia = None
        self._erro_persistencia = None
        self._fechado = False
        # Listas frequentes em memória (TTL curto); toda escrita
        # limpa (ver _apos_commit). Nunca vai para o disco.
        self._cache = CacheTTL()
        if self._chave:
            self.conexao = self._abrir_cifrado()
        else:
            self.conexao = sqlite3.connect(
                self.caminho, check_same_thread=False)
        self.conexao.row_factory = sqlite3.Row
        with self._lock:
            self.conexao.execute("PRAGMA foreign_keys = ON")
            if not self._chave:
                try:
                    self.conexao.execute("PRAGMA journal_mode = WAL")
                except sqlite3.Error:
                    pass  # ex.: banco em memória
            esquema_mudou = self._migrar()
            segredo_mudou = self._migrar_segredos()
        if self._chave and (esquema_mudou or segredo_mudou
                            or not os.path.exists(self.caminho_cifrado)):
            # Envelope no disco já na abertura quando algo mudou
            # (banco novo, migração de esquema ou de segredo); abertura
            # comum não regrava nada.
            self._geracao += 1
            self.sincronizar()

    @property
    def cifrado(self) -> bool:
        return self._chave is not None

    # ------------------------------------------- abertura/migração cifrada
    def _abrir_cifrado(self):
        """Conexão em memória a partir do envelope, migrando se preciso.

        Chave errada/arquivo adulterado: ErroCriptografia, sem tocar
        em nenhum arquivo. Claro residual de uma migração interrompida
        (crash entre gravar o envelope e apagar o claro) é removido
        depois que o envelope abre e confere.
        """
        if os.path.exists(self.caminho_cifrado):
            with open(self.caminho_cifrado, "rb") as arquivo:
                envelope = arquivo.read()
            dados = self._desempacotar(cripto.decifrar_bytes(
                self._chave, envelope, cripto.CONTEXTO_BANCO))
            conexao = self._desserializar(dados)
            self._limpar_residuos_claros()
            return conexao
        if os.path.exists(self.caminho):
            return self._migrar_para_cifrado()
        return sqlite3.connect(":memory:", check_same_thread=False)

    @staticmethod
    def _empacotar(dados: bytes) -> bytes:
        # O retrato SQLite é majoritariamente zeros (páginas vazias):
        # comprimir antes de cifrar corta ~10x o custo da cifra pura.
        return zlib.compress(dados, 6)

    @staticmethod
    def _desempacotar(dados: bytes) -> bytes:
        try:
            return zlib.decompress(dados)
        except zlib.error as erro:
            raise cripto.ErroCriptografia(
                "Banco cifrado corrompido.") from erro

    @staticmethod
    def _desserializar(dados: bytes):
        conexao = sqlite3.connect(":memory:", check_same_thread=False)
        try:
            conexao.deserialize(dados)
            resultado = conexao.execute(
                "PRAGMA integrity_check").fetchone()
            if not resultado or resultado[0] != "ok":
                raise cripto.ErroCriptografia(
                    "Banco cifrado abriu, mas falhou na verificação "
                    "de integridade.")
        except BaseException:
            conexao.close()
            raise
        return conexao

    def _limpar_residuos_claros(self):
        for residuo in (self.caminho, self.caminho + "-wal",
                        self.caminho + "-shm",
                        self.caminho + ".bak-antes-cripto"):
            try:
                os.remove(residuo)
            except OSError:
                pass

    def _migrar_para_cifrado(self):
        """Banco antigo em claro -> envelope cifrado, com rollback.

        Backup temporário (0600) -> retrato -> envelope gravado e
        conferido por leitura de volta (decifra e compara) -> só
        então claro e backup são apagados. Qualquer falha apaga o
        envelope parcial, mantém claro+backup e levanta o erro:
        na próxima abertura tenta de novo do mesmo ponto.
        """
        backup = self.caminho + ".bak-antes-cripto"
        temporario = self.caminho_cifrado + ".tmp"
        try:
            antiga = sqlite3.connect(self.caminho,
                                     check_same_thread=False)
            try:
                antiga.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                # Retrato em modo WAL não desserializa em memória;
                # DELETE grava o cabeçalho compatível.
                antiga.execute("PRAGMA journal_mode = DELETE")
                dados = antiga.serialize()
            finally:
                antiga.close()
            if not os.path.exists(backup):
                shutil.copyfile(self.caminho, backup)
                try:
                    os.chmod(backup, 0o600)
                except OSError:
                    pass
            envelope = cripto.cifrar_bytes(
                self._chave, self._empacotar(dados), cripto.CONTEXTO_BANCO)
            self._gravar_atomico(self.caminho_cifrado, envelope)
            with open(self.caminho_cifrado, "rb") as arquivo:
                conferido = self._desempacotar(cripto.decifrar_bytes(
                    self._chave, arquivo.read(), cripto.CONTEXTO_BANCO))
            if conferido != dados:
                raise cripto.ErroCriptografia(
                    "A migração para o banco cifrado não conferiu; "
                    "o banco antigo foi mantido.")
            conexao = self._desserializar(dados)
        except BaseException:
            for parcial in (temporario, self.caminho_cifrado):
                try:
                    os.remove(parcial)
                except OSError:
                    pass
            raise
        self._limpar_residuos_claros()
        return conexao

    @staticmethod
    def _gravar_atomico(caminho: str, dados: bytes):
        """tmp 0600 + fsync + replace + fsync da pasta: ou o arquivo
        novo inteiro, ou o antigo — nunca metade."""
        temporario = caminho + ".tmp"
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                     0o600)
        try:
            os.write(fd, dados)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporario, caminho)
        try:
            os.chmod(caminho, 0o600)
        except OSError:
            pass
        try:
            fd_pasta = os.open(os.path.dirname(
                os.path.abspath(caminho)), os.O_RDONLY)
            try:
                os.fsync(fd_pasta)
            finally:
                os.close(fd_pasta)
        except OSError:
            pass  # nem toda plataforma deixa fsync em pasta

    # ------------------------------------------------ persistência cifrada
    def _apos_commit(self):
        """Após uma escrita: invalida o cache de listas e agenda o
        retrato cifrado (coalescido)."""
        self._cache.invalidar()
        if not self._chave or self._fechado:
            return
        with self._lock:
            self._geracao += 1
            if self._timer_persistencia is not None:
                self._timer_persistencia.cancel()
            timer = threading.Timer(_ATRASO_PERSISTENCIA,
                                    self._persistir_em_fundo)
            timer.daemon = True
            self._timer_persistencia = timer
            timer.start()

    def _persistir_em_fundo(self):
        try:
            self.sincronizar()
        except Exception as erro:  # fica sujo; próxima escrita/fechar tenta
            self._erro_persistencia = erro

    def sincronizar(self):
        """Grava agora o retrato cifrado, se houver escrita pendente."""
        if not self._chave:
            return
        with self._persist_lock:
            with self._lock:
                if self._geracao == self._geracao_gravada:
                    return
                geracao = self._geracao
                dados = self.conexao.serialize()
            envelope = cripto.cifrar_bytes(
                self._chave, self._empacotar(dados), cripto.CONTEXTO_BANCO)
            self._gravar_atomico(self.caminho_cifrado, envelope)
            with self._lock:
                self._geracao_gravada = max(self._geracao_gravada, geracao)
            self._erro_persistencia = None

    def _migrar_segredos(self) -> bool:
        """API key antiga em claro -> envelope próprio, na abertura."""
        if not self._chave:
            return False
        mudou = False
        for chave_config in CHAVES_SECRETAS:
            linha = self.conexao.execute(
                "SELECT valor FROM config WHERE chave = ?",
                (chave_config,)).fetchone()
            if linha and linha[0] and not linha[0].startswith(
                    cripto.PREFIXO_SEGREDO):
                self.conexao.execute(
                    "UPDATE config SET valor = ? WHERE chave = ?",
                    (cripto.cifrar_segredo(self._chave, linha[0]),
                     chave_config))
                mudou = True
        self.conexao.commit()
        return mudou

    # ---------------------------------------------------------- migração
    def _versao(self) -> int:
        return self.conexao.execute("PRAGMA user_version").fetchone()[0]

    def _migrar(self) -> bool:
        versao = self._versao()
        if versao >= VERSAO_ESQUEMA:
            return False
        # Transacional: ou migra tudo, ou o banco antigo fica intacto.
        try:
            self.conexao.execute("BEGIN")
            if versao < 1:
                self._migracao_v1()
            if versao < 2:
                self._migracao_v2()
            if versao < 3:
                self._migracao_v3()
            if versao < 4:
                self._migracao_v4()
            self.conexao.execute(f"PRAGMA user_version = {VERSAO_ESQUEMA}")
            self.conexao.commit()
            return True
        except Exception:
            self.conexao.rollback()
            raise

    def _script(self, script: str):
        """executescript faria COMMIT implícito e quebraria a atomicidade
        da migração; executar comando a comando mantém a transação."""
        for comando in script.split(";"):
            comando = comando.strip()
            if comando:
                self.conexao.execute(comando)

    def _colunas(self, tabela: str) -> set:
        return {linha[1] for linha in
                self.conexao.execute(f"PRAGMA table_info({tabela})")}

    def _adicionar_colunas(self, tabela: str, colunas: dict):
        existentes = self._colunas(tabela)
        for nome, definicao in colunas.items():
            if nome not in existentes:
                self.conexao.execute(
                    f"ALTER TABLE {tabela} ADD COLUMN {nome} {definicao}")

    def _migracao_v1(self):
        """Esquema original (bancos antigos já têm; novos nascem aqui)."""
        self._script(
            """
            CREATE TABLE IF NOT EXISTS tarefas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                feita INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL,
                tempo_focado_segundos INTEGER NOT NULL DEFAULT 0,
                lembrete TEXT NOT NULL DEFAULT '',
                notificado INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS notas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                conteudo TEXT NOT NULL DEFAULT '',
                atualizada_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS flashcards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pergunta TEXT NOT NULL,
                resposta TEXT NOT NULL,
                acertos INTEGER NOT NULL DEFAULT 0,
                erros INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS config (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS objetivos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                prazo TEXT NOT NULL DEFAULT 'curto',
                concluido INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                dia TEXT NOT NULL,
                hora TEXT NOT NULL DEFAULT '',
                notificado INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        # Bancos ainda mais antigos podem não ter as colunas ad-hoc.
        self._adicionar_colunas("tarefas", {
            "tempo_focado_segundos": "INTEGER NOT NULL DEFAULT 0",
            "lembrete": "TEXT NOT NULL DEFAULT ''",
            "notificado": "INTEGER NOT NULL DEFAULT 0",
        })
        self._adicionar_colunas("eventos", {
            "notificado": "INTEGER NOT NULL DEFAULT 0",
        })

    def _migracao_v2(self):
        """Fundação da reforma: tabelas novas + expansão das existentes."""
        self._script(
            """
            CREATE TABLE IF NOT EXISTS materias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                cor TEXT NOT NULL DEFAULT '#569CD6',
                tipo TEXT NOT NULL DEFAULT 'estudo'
                    CHECK (tipo IN ('estudo','idioma','outro')),
                icone TEXT NOT NULL DEFAULT '',
                arquivada INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_materias_nome
                ON materias (nome COLLATE NOCASE, tipo);

            CREATE TABLE IF NOT EXISTS listas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                tipo TEXT NOT NULL DEFAULT 'lista'
                    CHECK (tipo IN ('lista','projeto')),
                cor TEXT NOT NULL DEFAULT '#569CD6',
                icone TEXT NOT NULL DEFAULT '',
                ordem INTEGER NOT NULL DEFAULT 0,
                arquivada INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS baralhos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                materia_id INTEGER REFERENCES materias(id) ON DELETE SET NULL,
                descricao TEXT NOT NULL DEFAULT '',
                cor TEXT NOT NULL DEFAULT '',
                arquivado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS habitos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                cor TEXT NOT NULL DEFAULT '#4EC9B0',
                icone TEXT NOT NULL DEFAULT '',
                meta_valor REAL NOT NULL DEFAULT 1,
                meta_unidade TEXT NOT NULL DEFAULT 'vez',
                frequencia TEXT NOT NULL DEFAULT 'diaria'
                    CHECK (frequencia IN ('diaria','semanal')),
                dias_semana TEXT NOT NULL DEFAULT '',
                lembrete_hora TEXT NOT NULL DEFAULT '',
                arquivado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS habito_registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habito_id INTEGER NOT NULL
                    REFERENCES habitos(id) ON DELETE CASCADE,
                data TEXT NOT NULL,
                valor REAL NOT NULL DEFAULT 1,
                nota TEXT NOT NULL DEFAULT '',
                UNIQUE (habito_id, data)
            );

            CREATE TABLE IF NOT EXISTS objetivo_marcos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                objetivo_id INTEGER NOT NULL
                    REFERENCES objetivos(id) ON DELETE CASCADE,
                titulo TEXT NOT NULL,
                valor_alvo REAL,
                concluido INTEGER NOT NULL DEFAULT 0,
                concluido_em TEXT NOT NULL DEFAULT '',
                ordem INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS financas_contas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                tipo TEXT NOT NULL DEFAULT 'corrente',
                saldo_inicial_centavos INTEGER NOT NULL DEFAULT 0,
                cor TEXT NOT NULL DEFAULT '#4EC9B0',
                icone TEXT NOT NULL DEFAULT '',
                arquivada INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS financas_transacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL
                    CHECK (tipo IN ('receita','despesa','transferencia')),
                valor_centavos INTEGER NOT NULL CHECK (valor_centavos > 0),
                descricao TEXT NOT NULL DEFAULT '',
                categoria TEXT NOT NULL DEFAULT 'Outros',
                data TEXT NOT NULL,
                conta_id INTEGER
                    REFERENCES financas_contas(id) ON DELETE SET NULL,
                conta_destino_id INTEGER
                    REFERENCES financas_contas(id) ON DELETE SET NULL,
                objetivo_id INTEGER
                    REFERENCES objetivos(id) ON DELETE SET NULL,
                criada_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS financas_orcamentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                categoria TEXT NOT NULL,
                limite_centavos INTEGER NOT NULL CHECK (limite_centavos >= 0),
                periodo TEXT NOT NULL DEFAULT 'mensal',
                UNIQUE (categoria, periodo)
            );

            CREATE TABLE IF NOT EXISTS humor (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT NOT NULL UNIQUE,
                nota INTEGER NOT NULL CHECK (nota BETWEEN 1 AND 5),
                texto TEXT NOT NULL DEFAULT '',
                energia INTEGER CHECK (energia IS NULL OR energia BETWEEN 1 AND 5),
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS aniversarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                dia INTEGER NOT NULL CHECK (dia BETWEEN 1 AND 31),
                mes INTEGER NOT NULL CHECK (mes BETWEEN 1 AND 12),
                ano INTEGER,
                relacao TEXT NOT NULL DEFAULT '',
                lembrete_dias_antes INTEGER NOT NULL DEFAULT 1,
                notas TEXT NOT NULL DEFAULT '',
                criado_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS vencimentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL DEFAULT 'item'
                    CHECK (tipo IN ('medicamento','documento','item','outro')),
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                vence_em TEXT NOT NULL,
                lembrete_dias_antes INTEGER NOT NULL DEFAULT 7,
                recorrencia TEXT NOT NULL DEFAULT 'nenhuma',
                arquivado INTEGER NOT NULL DEFAULT 0,
                notificado INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS flashcard_revisoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cartao_id INTEGER NOT NULL
                    REFERENCES flashcards(id) ON DELETE CASCADE,
                qualidade INTEGER NOT NULL,
                revisado_em TEXT NOT NULL,
                intervalo_antes REAL NOT NULL DEFAULT 0,
                intervalo_depois REAL NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sessoes_foco (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tarefa_id INTEGER REFERENCES tarefas(id) ON DELETE SET NULL,
                materia_id INTEGER REFERENCES materias(id) ON DELETE SET NULL,
                inicio TEXT NOT NULL,
                fim TEXT NOT NULL DEFAULT '',
                duracao_segundos INTEGER NOT NULL DEFAULT 0,
                tipo TEXT NOT NULL DEFAULT 'foco'
                    CHECK (tipo IN ('foco','pausa')),
                concluida INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL
            );
            """
        )
        # Expansão das tabelas existentes (dados preservados).
        self._adicionar_colunas("tarefas", {
            "descricao": "TEXT NOT NULL DEFAULT ''",
            "pai_id": "INTEGER REFERENCES tarefas(id) ON DELETE CASCADE",
            "lista_id": "INTEGER REFERENCES listas(id) ON DELETE SET NULL",
            "materia_id": "INTEGER REFERENCES materias(id) ON DELETE SET NULL",
            "prioridade": "TEXT NOT NULL DEFAULT 'media'",
            "quando": "TEXT NOT NULL DEFAULT ''",
            "prazo": "TEXT NOT NULL DEFAULT ''",
            "concluida_em": "TEXT NOT NULL DEFAULT ''",
            "arquivada": "INTEGER NOT NULL DEFAULT 0",
            "ordem": "INTEGER NOT NULL DEFAULT 0",
            "pomodoros_estimados": "INTEGER NOT NULL DEFAULT 0",
        })
        self._adicionar_colunas("eventos", {
            "descricao": "TEXT NOT NULL DEFAULT ''",
            "fim_dia": "TEXT NOT NULL DEFAULT ''",
            "fim_hora": "TEXT NOT NULL DEFAULT ''",
            "local": "TEXT NOT NULL DEFAULT ''",
            "cor": "TEXT NOT NULL DEFAULT ''",
            "materia_id": "INTEGER REFERENCES materias(id) ON DELETE SET NULL",
            "recorrencia": "TEXT NOT NULL DEFAULT 'nenhuma'",
            "recorrencia_ate": "TEXT NOT NULL DEFAULT ''",
            "lembrete_minutos_antes": "INTEGER",
        })
        self._adicionar_colunas("objetivos", {
            "descricao": "TEXT NOT NULL DEFAULT ''",
            "valor_atual": "REAL NOT NULL DEFAULT 0",
            "valor_alvo": "REAL",
            "unidade": "TEXT NOT NULL DEFAULT ''",
            "data_alvo": "TEXT NOT NULL DEFAULT ''",
            "materia_id": "INTEGER REFERENCES materias(id) ON DELETE SET NULL",
            "arquivado": "INTEGER NOT NULL DEFAULT 0",
            "concluido_em": "TEXT NOT NULL DEFAULT ''",
        })
        self._adicionar_colunas("notas", {
            "tags": "TEXT NOT NULL DEFAULT ''",
            "fixada": "INTEGER NOT NULL DEFAULT 0",
            "materia_id": "INTEGER REFERENCES materias(id) ON DELETE SET NULL",
            "template": "TEXT NOT NULL DEFAULT ''",
            "arquivada": "INTEGER NOT NULL DEFAULT 0",
            "criada_em": "TEXT NOT NULL DEFAULT ''",
        })
        self._adicionar_colunas("flashcards", {
            "baralho_id": "INTEGER REFERENCES baralhos(id) ON DELETE SET NULL",
            "materia_id": "INTEGER REFERENCES materias(id) ON DELETE SET NULL",
            "estado": "TEXT NOT NULL DEFAULT 'novo'",
            "intervalo_dias": "REAL NOT NULL DEFAULT 0",
            "facilidade": "REAL NOT NULL DEFAULT 2.5",
            "repeticoes": "INTEGER NOT NULL DEFAULT 0",
            "proxima_revisao": "TEXT NOT NULL DEFAULT ''",
            "ultima_revisao": "TEXT NOT NULL DEFAULT ''",
        })
        self._script(
            """
            CREATE INDEX IF NOT EXISTS idx_tarefas_pai ON tarefas(pai_id);
            CREATE INDEX IF NOT EXISTS idx_tarefas_lista ON tarefas(lista_id);
            CREATE INDEX IF NOT EXISTS idx_tarefas_prazo ON tarefas(prazo);
            CREATE INDEX IF NOT EXISTS idx_flashcards_revisao
                ON flashcards(proxima_revisao);
            CREATE INDEX IF NOT EXISTS idx_flashcards_baralho
                ON flashcards(baralho_id);
            CREATE INDEX IF NOT EXISTS idx_eventos_dia ON eventos(dia);
            CREATE INDEX IF NOT EXISTS idx_transacoes_data
                ON financas_transacoes(data);
            CREATE INDEX IF NOT EXISTS idx_sessoes_inicio
                ON sessoes_foco(inicio);
            CREATE INDEX IF NOT EXISTS idx_vencimentos_data
                ON vencimentos(vence_em);
            """
        )
        # Notas antigas: criada_em herda a última atualização conhecida.
        self.conexao.execute(
            "UPDATE notas SET criada_em = atualizada_em WHERE criada_em = ''")

    def _migracao_v3(self):
        """Fase 2: revisões periódicas de objetivos (semanal/mensal)."""
        self._script(
            """
            CREATE TABLE IF NOT EXISTS objetivo_revisoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                objetivo_id INTEGER NOT NULL
                    REFERENCES objetivos(id) ON DELETE CASCADE,
                tipo TEXT NOT NULL DEFAULT 'semanal'
                    CHECK (tipo IN ('semanal','mensal')),
                texto TEXT NOT NULL DEFAULT '',
                valor_atual REAL,
                criado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_objetivo_revisoes
                ON objetivo_revisoes(objetivo_id, criado_em);
            """
        )

    def _migracao_v4(self):
        """Índices para as consultas agregadas/filtradas (sem tocar dados).

        Cobre FKs e filtros quentes que antes varriam a tabela inteira:
        saldos por conta, juntado por objetivo, hábitos, lembretes,
        contagens e busca por matéria.
        """
        self._script(
            """
            CREATE INDEX IF NOT EXISTS idx_transacoes_conta
                ON financas_transacoes(conta_id);
            CREATE INDEX IF NOT EXISTS idx_transacoes_conta_destino
                ON financas_transacoes(conta_destino_id);
            CREATE INDEX IF NOT EXISTS idx_transacoes_objetivo
                ON financas_transacoes(objetivo_id);
            CREATE INDEX IF NOT EXISTS idx_habito_registros_data
                ON habito_registros(data);
            CREATE INDEX IF NOT EXISTS idx_tarefas_lembrete
                ON tarefas(lembrete);
            CREATE INDEX IF NOT EXISTS idx_tarefas_materia
                ON tarefas(materia_id);
            CREATE INDEX IF NOT EXISTS idx_eventos_recorrencia
                ON eventos(recorrencia, dia);
            CREATE INDEX IF NOT EXISTS idx_notas_materia
                ON notas(materia_id);
            CREATE INDEX IF NOT EXISTS idx_marcos_objetivo
                ON objetivo_marcos(objetivo_id);
            CREATE INDEX IF NOT EXISTS idx_revisoes_cartao
                ON flashcard_revisoes(cartao_id, revisado_em);
            CREATE INDEX IF NOT EXISTS idx_sessoes_tarefa
                ON sessoes_foco(tarefa_id);
            CREATE INDEX IF NOT EXISTS idx_sessoes_materia
                ON sessoes_foco(materia_id);
            CREATE INDEX IF NOT EXISTS idx_vencimentos_arquivado
                ON vencimentos(arquivado, vence_em);
            CREATE INDEX IF NOT EXISTS idx_aniversarios_mes_dia
                ON aniversarios(mes, dia);
            CREATE INDEX IF NOT EXISTS idx_flashcards_materia
                ON flashcards(materia_id);
            CREATE INDEX IF NOT EXISTS idx_flashcards_estado
                ON flashcards(estado, proxima_revisao);
            """
        )

    # ------------------------------------------------------------ helpers
    @contextmanager
    def _transacao(self):
        """Transação (aninhável via SAVEPOINT) sob o lock do banco.

        Toda operação com mais de uma escrita passa por aqui: ou grava
        tudo, ou nada — importação que falha no meio não deixa metade
        dos registros para trás. Dentro dela, _executar não commita.
        """
        with self._lock:
            nivel = self._profundidade_transacao
            if nivel == 0 and not self.conexao.in_transaction:
                self.conexao.execute("BEGIN")
                savepoint = None
            else:
                savepoint = f"lifehub_sp_{nivel}"
                self.conexao.execute(f"SAVEPOINT {savepoint}")
            self._profundidade_transacao = nivel + 1
            try:
                yield
            except BaseException:
                self._profundidade_transacao = nivel
                if savepoint is None:
                    self.conexao.rollback()
                else:
                    self.conexao.execute(
                        f"ROLLBACK TO SAVEPOINT {savepoint}")
                    self.conexao.execute(f"RELEASE SAVEPOINT {savepoint}")
                raise
            self._profundidade_transacao = nivel
            if savepoint is None:
                self.conexao.commit()
                self._apos_commit()
            else:
                self.conexao.execute(f"RELEASE SAVEPOINT {savepoint}")

    def _executar(self, sql: str, params=()):
        with self._lock:
            cur = self.conexao.execute(sql, params)
            if self._profundidade_transacao == 0:
                self.conexao.commit()
                self._apos_commit()
            return cur

    def _consultar(self, sql: str, params=()):
        with self._lock:
            return self.conexao.execute(sql, params).fetchall()

    def _consultar_um(self, sql: str, params=()):
        with self._lock:
            return self.conexao.execute(sql, params).fetchone()

    def fechar(self):
        with self._lock:
            if self._fechado:
                return
            self._fechado = True
            if self._timer_persistencia is not None:
                self._timer_persistencia.cancel()
                self._timer_persistencia = None
        # Fora do _lock: sincronizar pega _persist_lock e depois
        # _lock; segurar _lock aqui travaria com a thread de fundo.
        try:
            self.sincronizar()  # retrato final antes de fechar
        finally:
            with self._lock:
                self.conexao.close()

    def _lista_cacheada(self, chave, produtor):
        """Lista frequente com TTL de 30s, invalidada a cada escrita.
        Dentro de transação não cacheia (rollback não pode deixar
        lista fantasma). Devolve cópia rasa: quem chama pode ordenar
        ou filtrar sem estragar o cache."""
        if self._profundidade_transacao or self.conexao.in_transaction:
            return produtor()
        return list(self._cache.obter(chave, produtor, ttl=30.0))

    # ------------------------------------------------------------- matérias
    def listar_materias(self, tipo: str | None = None,
                        incluir_arquivadas: bool = False):
        sql = "SELECT * FROM materias WHERE 1=1"
        params = []
        if not incluir_arquivadas:
            sql += " AND arquivada = 0"
        if tipo in self.TIPOS_MATERIA:
            sql += " AND tipo = ?"
            params.append(tipo)
        return self._lista_cacheada(
            ("materias", tipo, incluir_arquivadas),
            lambda: self._consultar(
                sql + " ORDER BY tipo, nome COLLATE NOCASE", params))

    def criar_materia(self, nome: str, cor: str = "#569CD6",
                      tipo: str = "estudo", icone: str = "") -> int:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Dê um nome para a matéria.")
        tipo = tipo if tipo in self.TIPOS_MATERIA else "estudo"
        existente = self._consultar_um(
            "SELECT id FROM materias WHERE nome = ? COLLATE NOCASE"
            " AND tipo = ?", (nome, tipo))
        if existente:
            return existente["id"]
        cur = self._executar(
            "INSERT INTO materias (nome, cor, tipo, icone, criada_em)"
            " VALUES (?, ?, ?, ?, ?)", (nome, cor, tipo, icone, _agora()))
        return cur.lastrowid

    def atualizar_materia(self, materia_id: int, nome=None, cor=None,
                          tipo=None, icone=None, arquivada=None):
        campos, params = [], []
        for coluna, valor in (("nome", nome), ("cor", cor),
                              ("icone", icone)):
            if valor is not None:
                campos.append(f"{coluna} = ?")
                params.append(valor.strip() if isinstance(valor, str)
                              else valor)
        if tipo in self.TIPOS_MATERIA:
            campos.append("tipo = ?")
            params.append(tipo)
        if arquivada is not None:
            campos.append("arquivada = ?")
            params.append(1 if arquivada else 0)
        if campos:
            self._executar(
                f"UPDATE materias SET {', '.join(campos)} WHERE id = ?",
                (*params, materia_id))

    def excluir_materia(self, materia_id: int):
        self._executar("DELETE FROM materias WHERE id = ?", (materia_id,))

    # --------------------------------------------------------- listas/projetos
    def listar_listas(self, tipo: str | None = None):
        sql = "SELECT * FROM listas WHERE arquivada = 0"
        params = []
        if tipo in ("lista", "projeto"):
            sql += " AND tipo = ?"
            params.append(tipo)
        return self._lista_cacheada(
            ("listas", tipo),
            lambda: self._consultar(
                sql + " ORDER BY ordem, nome COLLATE NOCASE", params))

    def criar_lista(self, nome: str, tipo: str = "lista",
                    cor: str = "#569CD6", icone: str = "") -> int:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Dê um nome para a lista.")
        tipo = tipo if tipo in ("lista", "projeto") else "lista"
        cur = self._executar(
            "INSERT INTO listas (nome, tipo, cor, icone, criada_em)"
            " VALUES (?, ?, ?, ?, ?)", (nome, tipo, cor, icone, _agora()))
        return cur.lastrowid

    def excluir_lista(self, lista_id: int):
        self._executar("DELETE FROM listas WHERE id = ?", (lista_id,))

    # --------------------------------------------------------------- tarefas
    def listar_tarefas(self, lista_id=None, materia_id=None,
                       pai_id="todas", incluir_arquivadas: bool = False,
                       incluir_subtarefas: bool = True):
        sql = "SELECT * FROM tarefas WHERE 1=1"
        params = []
        if not incluir_arquivadas:
            sql += " AND arquivada = 0"
        if lista_id is not None:
            sql += " AND lista_id = ?"
            params.append(lista_id)
        if materia_id is not None:
            sql += " AND materia_id = ?"
            params.append(materia_id)
        if pai_id != "todas":
            if pai_id is None:
                sql += " AND pai_id IS NULL"
            else:
                sql += " AND pai_id = ?"
                params.append(pai_id)
        elif not incluir_subtarefas:
            sql += " AND pai_id IS NULL"
        return self._consultar(
            sql + " ORDER BY feita, CASE prioridade WHEN 'alta' THEN 0"
                  " WHEN 'media' THEN 1 WHEN 'baixa' THEN 2 ELSE 3 END,"
                  " prazo = '', prazo, ordem, id DESC", params)

    def criar_tarefa(self, titulo: str, lembrete: str = "", *,
                     descricao: str = "", pai_id=None, lista_id=None,
                     materia_id=None, prioridade: str = "media",
                     quando: str = "", prazo: str = "",
                     pomodoros_estimados: int = 0) -> int:
        titulo = (titulo or "").strip()
        if not titulo:
            raise ValueError("Escreva a tarefa antes de adicionar.")
        prioridade = (prioridade if prioridade in self.PRIORIDADES
                      else "media")
        cur = self._executar(
            "INSERT INTO tarefas (titulo, criada_em, lembrete, descricao,"
            " pai_id, lista_id, materia_id, prioridade, quando, prazo,"
            " pomodoros_estimados) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (titulo, _agora(), lembrete or "", descricao, pai_id, lista_id,
             materia_id, prioridade, quando or "", prazo or "",
             int(pomodoros_estimados or 0)))
        return cur.lastrowid

    def atualizar_tarefa(self, tarefa_id: int, **campos):
        permitidos = {"titulo", "descricao", "lembrete", "lista_id",
                      "materia_id", "prioridade", "quando", "prazo",
                      "arquivada", "ordem", "pomodoros_estimados", "pai_id"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "prioridade" and valor not in self.PRIORIDADES:
                valor = "media"
            if coluna == "arquivada":
                valor = 1 if valor else 0
            if coluna == "lembrete":
                # Lembrete novo/mudado volta a poder avisar.
                sets.append("notificado = 0")
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            self._executar(
                f"UPDATE tarefas SET {', '.join(sets)} WHERE id = ?",
                (*params, tarefa_id))

    def alternar_tarefa(self, tarefa_id: int, feita: bool):
        self._executar(
            "UPDATE tarefas SET feita = ?, concluida_em = ? WHERE id = ?",
            (1 if feita else 0, _agora() if feita else "", tarefa_id))

    def excluir_tarefa(self, tarefa_id: int):
        # Subtarefas caem junto (ON DELETE CASCADE).
        self._executar("DELETE FROM tarefas WHERE id = ?", (tarefa_id,))

    def subtarefas(self, tarefa_id: int):
        return self.listar_tarefas(pai_id=tarefa_id)

    def registrar_foco(self, tarefa_id: int, segundos: int):
        """Soma tempo focado (Pomodoro) à tarefa."""
        if segundos <= 0 or not tarefa_id:
            return
        self._executar(
            "UPDATE tarefas SET tempo_focado_segundos ="
            " tempo_focado_segundos + ? WHERE id = ?",
            (int(segundos), tarefa_id))

    def tarefas_pendentes(self) -> int:
        return self._consultar_um(
            "SELECT COUNT(*) FROM tarefas WHERE feita = 0"
            " AND arquivada = 0 AND pai_id IS NULL")[0]

    def tarefas_do_dia(self, dia: date | None = None):
        """Pendentes com prazo/quando até o dia (visão Hoje)."""
        dia_iso = (dia or date.today()).isoformat()
        return self._lista_cacheada(
            ("tarefas_do_dia", dia_iso),
            lambda: self._consultar(
                "SELECT * FROM tarefas WHERE feita = 0 AND arquivada = 0"
                " AND pai_id IS NULL AND ((prazo != '' AND substr(prazo,1,10) <= ?)"
                " OR (quando != '' AND substr(quando,1,10) <= ?))"
                " ORDER BY prazo = '', prazo, id", (dia_iso, dia_iso)))

    # ----------------------------------------------------------------- notas
    def listar_notas(self, materia_id=None, tag: str = "",
                     incluir_arquivadas: bool = False):
        sql = "SELECT * FROM notas WHERE 1=1"
        params = []
        if not incluir_arquivadas:
            sql += " AND arquivada = 0"
        if materia_id is not None:
            sql += " AND materia_id = ?"
            params.append(materia_id)
        if tag:
            sql += (" AND (',' || replace(tags, ' ', '') || ',')"
                    " LIKE ? ESCAPE '\\'")
            params.append(f"%,{_escapar_like(tag.strip())},%")
        return self._consultar(
            sql + " ORDER BY fixada DESC, atualizada_em DESC", params)

    def criar_nota(self, titulo: str, conteudo: str, *, tags: str = "",
                   fixada: bool = False, materia_id=None,
                   template: str = "") -> int:
        agora = _agora()
        cur = self._executar(
            "INSERT INTO notas (titulo, conteudo, atualizada_em, criada_em,"
            " tags, fixada, materia_id, template)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ((titulo or "").strip() or "Sem título", conteudo or "", agora,
             agora, tags or "", 1 if fixada else 0, materia_id,
             template or ""))
        return cur.lastrowid

    def atualizar_nota(self, nota_id: int, titulo: str, conteudo: str, *,
                       tags=None, fixada=None, materia_id="manter",
                       arquivada=None):
        sets = ["titulo = ?", "conteudo = ?", "atualizada_em = ?"]
        params = [(titulo or "").strip() or "Sem título", conteudo or "",
                  _agora()]
        if tags is not None:
            sets.append("tags = ?")
            params.append(tags)
        if fixada is not None:
            sets.append("fixada = ?")
            params.append(1 if fixada else 0)
        if materia_id != "manter":
            sets.append("materia_id = ?")
            params.append(materia_id)
        if arquivada is not None:
            sets.append("arquivada = ?")
            params.append(1 if arquivada else 0)
        self._executar(
            f"UPDATE notas SET {', '.join(sets)} WHERE id = ?",
            (*params, nota_id))

    def excluir_nota(self, nota_id: int):
        self._executar("DELETE FROM notas WHERE id = ?", (nota_id,))

    # ------------------------------------------------------- baralhos/cartões
    def listar_baralhos(self, materia_id=None,
                        incluir_arquivados: bool = False):
        # Números estilo Anki: novos · aprendendo · vencidos (revisão
        # vencida, sem contar novos) + total e maduros (intervalo >= 21d).
        sql = ("SELECT b.*, COUNT(f.id) AS total_cartoes,"
               " SUM(CASE WHEN f.estado != 'novo'"
               "      AND f.proxima_revisao != ''"
               "      AND substr(f.proxima_revisao,1,10) <= ? THEN 1"
               "      ELSE 0 END) AS vencidos,"
               " SUM(CASE WHEN f.estado = 'novo' THEN 1 ELSE 0 END) AS novos,"
               " SUM(CASE WHEN f.estado = 'aprendendo' THEN 1 ELSE 0 END)"
               "      AS aprendendo,"
               " SUM(CASE WHEN f.estado = 'revisao' THEN 1 ELSE 0 END)"
               "      AS em_revisao,"
               " SUM(CASE WHEN f.intervalo_dias >= 21 THEN 1 ELSE 0 END)"
               "      AS maduros"
               " FROM baralhos b LEFT JOIN flashcards f ON f.baralho_id = b.id"
               " WHERE 1=1")
        if not incluir_arquivados:
            sql += " AND b.arquivado = 0"
        params = [_hoje()]
        if materia_id is not None:
            sql += " AND b.materia_id = ?"
            params.append(materia_id)
        return self._consultar(
            sql + " GROUP BY b.id ORDER BY b.nome COLLATE NOCASE", params)

    def criar_baralho(self, nome: str, materia_id=None, descricao: str = "",
                      cor: str = "") -> int:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Dê um nome para o baralho.")
        cur = self._executar(
            "INSERT INTO baralhos (nome, materia_id, descricao, cor, criado_em)"
            " VALUES (?, ?, ?, ?, ?)",
            (nome, materia_id, descricao, cor, _agora()))
        return cur.lastrowid

    def excluir_baralho(self, baralho_id: int, excluir_cartoes: bool = False):
        with self._transacao():
            if excluir_cartoes:
                self._executar(
                    "DELETE FROM flashcards WHERE baralho_id = ?",
                    (baralho_id,))
            self._executar("DELETE FROM baralhos WHERE id = ?",
                           (baralho_id,))

    def listar_flashcards(self, baralho_id=None, materia_id=None):
        sql = "SELECT * FROM flashcards WHERE 1=1"
        params = []
        if baralho_id is not None:
            sql += " AND baralho_id = ?"
            params.append(baralho_id)
        if materia_id is not None:
            sql += " AND materia_id = ?"
            params.append(materia_id)
        return self._consultar(
            sql + " ORDER BY proxima_revisao = '', proxima_revisao,"
                  " erros DESC, id", params)

    def criar_flashcard(self, pergunta: str, resposta: str, *,
                        baralho_id=None, materia_id=None) -> int:
        pergunta, resposta = (pergunta or "").strip(), (resposta or "").strip()
        if not pergunta or not resposta:
            raise ValueError("Preencha pergunta e resposta do cartão.")
        if materia_id is None and baralho_id is not None:
            baralho = self._consultar_um(
                "SELECT materia_id FROM baralhos WHERE id = ?", (baralho_id,))
            materia_id = baralho["materia_id"] if baralho else None
        cur = self._executar(
            "INSERT INTO flashcards (pergunta, resposta, criado_em,"
            " baralho_id, materia_id, proxima_revisao)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (pergunta, resposta, _agora(), baralho_id, materia_id, _hoje()))
        return cur.lastrowid

    def atualizar_flashcard(self, cartao_id: int, pergunta=None,
                            resposta=None, baralho_id="manter",
                            materia_id="manter"):
        sets, params = [], []
        if pergunta is not None:
            sets.append("pergunta = ?")
            params.append(pergunta.strip())
        if resposta is not None:
            sets.append("resposta = ?")
            params.append(resposta.strip())
        if baralho_id != "manter":
            sets.append("baralho_id = ?")
            params.append(baralho_id)
        if materia_id != "manter":
            sets.append("materia_id = ?")
            params.append(materia_id)
        if sets:
            self._executar(
                f"UPDATE flashcards SET {', '.join(sets)} WHERE id = ?",
                (*params, cartao_id))

    def cartoes_para_revisar(self, limite_novos: int = 10, baralho_id=None,
                             dia: date | None = None):
        """Fila do dia: vencidos + teto de cartões novos."""
        dia_iso = (dia or date.today()).isoformat()
        filtro, params = "", [dia_iso]
        if baralho_id is not None:
            filtro = " AND baralho_id = ?"
            params.append(baralho_id)
        vencidos = self._consultar(
            "SELECT * FROM flashcards WHERE estado != 'novo'"
            " AND proxima_revisao != '' AND substr(proxima_revisao,1,10) <= ?"
            + filtro + " ORDER BY proxima_revisao, erros DESC", params)
        novos = self._consultar(
            "SELECT * FROM flashcards WHERE estado = 'novo'" + filtro
            + " ORDER BY id LIMIT ?",
            ([baralho_id] if baralho_id is not None else [])
            + [max(0, int(limite_novos))])
        return vencidos + novos

    def registrar_resposta(self, cartao_id: int, acertou: bool):
        """Compatível com a tela atual; agenda via SRS (Bom/De novo)."""
        self.registrar_revisao(cartao_id, 2 if acertou else 0)

    # Qualidade SRS: 0=De novo, 1=Difícil, 2=Bom, 3=Fácil (SM-2 simples).
    @staticmethod
    def _calcular_srs(cartao, qualidade: int) -> dict:
        """SM-2 simplificado, puro: o que aconteceria com esta nota.

        Usado tanto para gravar a revisão quanto para mostrar o
        intervalo em cada um dos 4 botões antes de tocar.
        """
        qualidade = max(0, min(3, int(qualidade)))
        facilidade = float(cartao["facilidade"] or 2.5)
        intervalo_antes = float(cartao["intervalo_dias"] or 0)
        repeticoes = int(cartao["repeticoes"] or 0)
        if qualidade == 0:
            facilidade = max(1.3, facilidade - 0.2)
            intervalo = 10 / (24 * 60)  # volta em ~10 minutos
            repeticoes = 0
            estado = "aprendendo"
            proxima = (datetime.now() + timedelta(minutes=10)).isoformat(
                timespec="minutes")
        else:
            facilidade = max(1.3, min(2.8, facilidade
                                      + {1: -0.15, 2: 0.0, 3: 0.15}[qualidade]))
            if repeticoes == 0:
                intervalo = {1: 1.0, 2: 1.0, 3: 4.0}[qualidade]
            elif repeticoes == 1:
                intervalo = {1: 3.0, 2: 6.0, 3: 10.0}[qualidade]
            else:
                fator = {1: 1.2, 2: facilidade, 3: facilidade * 1.3}[qualidade]
                intervalo = max(1.0, round(intervalo_antes * fator, 2))
            repeticoes += 1
            estado = "revisao"
            proxima = (date.today() + timedelta(days=int(round(intervalo)))
                       ).isoformat()
        return {"intervalo_dias": intervalo, "facilidade": facilidade,
                "repeticoes": repeticoes, "estado": estado,
                "proxima_revisao": proxima,
                "intervalo_antes": intervalo_antes}

    @staticmethod
    def rotulo_intervalo(intervalo_dias: float) -> str:
        """'10 min', '1 d', '6 d', '1,2 mês', '1,5 ano' (botões SRS)."""
        dias = float(intervalo_dias or 0)
        if dias < 1:
            minutos = max(1, round(dias * 24 * 60))
            return f"{minutos} min"
        if dias < 30:
            return f"{int(round(dias))} d"
        if dias < 365:
            meses = dias / 30.44
            texto = f"{meses:.1f}".replace(".", ",").rstrip("0").rstrip(",")
            return f"{texto} {'mês' if texto == '1' else 'meses'}"
        anos = dias / 365.25
        texto = f"{anos:.1f}".replace(".", ",").rstrip("0").rstrip(",")
        return f"{texto} {'ano' if anos < 2 else 'anos'}"

    def previsao_intervalos(self, cartao) -> dict:
        """{qualidade: (intervalo_dias, rotulo)} sem gravar nada."""
        return {
            qualidade: (
                calculo["intervalo_dias"],
                self.rotulo_intervalo(calculo["intervalo_dias"]))
            for qualidade in range(4)
            for calculo in [self._calcular_srs(cartao, qualidade)]
        }

    def registrar_revisao(self, cartao_id: int, qualidade: int) -> dict:
        qualidade = max(0, min(3, int(qualidade)))
        cartao = self._consultar_um(
            "SELECT * FROM flashcards WHERE id = ?", (cartao_id,))
        if cartao is None:
            raise ValueError("Cartão não encontrado.")
        calculo = self._calcular_srs(cartao, qualidade)
        facilidade = calculo["facilidade"]
        intervalo_antes = calculo["intervalo_antes"]
        intervalo = calculo["intervalo_dias"]
        repeticoes = calculo["repeticoes"]
        estado = calculo["estado"]
        proxima = calculo["proxima_revisao"]
        coluna = "acertos" if qualidade >= 1 else "erros"
        with self._transacao():
            self._executar(
                f"UPDATE flashcards SET {coluna} = {coluna} + 1,"
                " estado = ?, intervalo_dias = ?, facilidade = ?,"
                " repeticoes = ?, proxima_revisao = ?, ultima_revisao = ?"
                " WHERE id = ?",
                (estado, intervalo, facilidade, repeticoes, proxima,
                 _agora(), cartao_id))
            self._executar(
                "INSERT INTO flashcard_revisoes (cartao_id, qualidade,"
                " revisado_em, intervalo_antes, intervalo_depois)"
                " VALUES (?, ?, ?, ?, ?)",
                (cartao_id, qualidade, _agora(), intervalo_antes, intervalo))
        return {"intervalo_dias": intervalo, "facilidade": facilidade,
                "proxima_revisao": proxima, "estado": estado}

    def excluir_flashcard(self, cartao_id: int):
        self._executar("DELETE FROM flashcards WHERE id = ?", (cartao_id,))

    # ------------------------------------------------------------ calendário
    @staticmethod
    def _ocorre_no_dia(evento, dia: date) -> bool:
        try:
            inicio = date.fromisoformat(evento["dia"])
        except (ValueError, TypeError):
            return False
        if dia < inicio:
            return False
        ate = evento["recorrencia_ate"] if "recorrencia_ate" in evento.keys() else ""
        if ate and dia.isoformat() > ate[:10]:
            return False
        recorrencia = (evento["recorrencia"]
                       if "recorrencia" in evento.keys() else "nenhuma")
        if recorrencia == "diaria":
            return True
        if recorrencia == "semanal":
            return dia.weekday() == inicio.weekday()
        if recorrencia == "mensal":
            return dia.day == inicio.day
        if recorrencia == "anual":
            return (dia.day, dia.month) == (inicio.day, inicio.month)
        return dia == inicio

    @staticmethod
    def _iter_datas_evento(evento, a_partir: date):
        """Datas de ocorrência >= a_partir, saltando de período em
        período (sem varrer dia a dia por até 371 dias por evento)."""
        try:
            inicio = date.fromisoformat(str(evento["dia"])[:10])
        except (ValueError, TypeError):
            return
        chaves = evento.keys()
        ate_texto = evento["recorrencia_ate"] \
            if "recorrencia_ate" in chaves else ""
        try:
            ate = date.fromisoformat(str(ate_texto)[:10]) if ate_texto \
                else None
        except ValueError:
            ate = None
        recorrencia = evento["recorrencia"] \
            if "recorrencia" in chaves else "nenhuma"

        def dentro(dia):
            return dia is not None and dia >= a_partir \
                and (ate is None or dia <= ate)

        if recorrencia == "diaria":
            dia = max(inicio, a_partir)
            while ate is None or dia <= ate:
                yield dia
                dia += timedelta(days=1)
        elif recorrencia == "semanal":
            if a_partir > inicio:
                semanas = -(-(a_partir - inicio).days // 7)
                dia = inicio + timedelta(weeks=semanas)
            else:
                dia = inicio
            while ate is None or dia <= ate:
                yield dia
                dia += timedelta(weeks=1)
        elif recorrencia in ("mensal", "anual"):
            passo = 1 if recorrencia == "mensal" else 12
            meses = max(0, (a_partir.year - inicio.year) * 12
                        + a_partir.month - inicio.month - passo)
            # Alinha ao passo (anual sempre no mesmo mês do início).
            meses -= meses % passo
            while True:
                dia = _somar_meses(inicio, meses)
                if dia is not None and ate is not None and dia > ate:
                    return
                if meses > 12 * 200:  # trava de segurança
                    return
                if dentro(dia):
                    yield dia
                meses += passo
        elif dentro(inicio):
            yield inicio

    def _eventos_candidatos(self, inicio: date, fim: date | None = None):
        """Eventos que podem ocorrer na janela (filtro no SQL, com
        índice, em vez de carregar a tabela inteira)."""
        sql = ("SELECT * FROM eventos WHERE dia <= ?"
               " AND (recorrencia_ate = '' OR recorrencia_ate >= ?)"
               " AND (recorrencia != 'nenhuma' OR dia >= ?)"
               " ORDER BY hora, id")
        teto = (fim or date.max).isoformat()
        return self._consultar(
            sql, (teto, inicio.isoformat(), inicio.isoformat()))

    def listar_eventos_do_dia(self, dia: date):
        return [e for e in self._eventos_candidatos(dia, dia)
                if self._ocorre_no_dia(e, dia)]

    def dias_com_evento(self, ano: int, mes: int) -> set[int]:
        primeiro = date(ano, mes, 1)
        ultimo = date(ano, mes, _calendar.monthrange(ano, mes)[1])
        return {item["data"].day
                for item in self.ocorrencias_entre(primeiro, ultimo)}

    def criar_evento(self, titulo: str, dia: date, hora: str = "", *,
                     descricao: str = "", fim_dia: str = "",
                     fim_hora: str = "", local: str = "", cor: str = "",
                     materia_id=None, recorrencia: str = "nenhuma",
                     recorrencia_ate: str = "",
                     lembrete_minutos_antes=None) -> int:
        titulo = (titulo or "").strip()
        if not titulo:
            raise ValueError("Escreva o compromisso antes de adicionar.")
        recorrencia = (recorrencia if recorrencia in self.RECORRENCIAS
                       else "nenhuma")
        cur = self._executar(
            "INSERT INTO eventos (titulo, dia, hora, descricao, fim_dia,"
            " fim_hora, local, cor, materia_id, recorrencia,"
            " recorrencia_ate, lembrete_minutos_antes)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (titulo, _data_iso(dia, "data do compromisso"),
             (hora or "").strip(), descricao,
             _data_iso(fim_dia, "data final", permitir_vazio=True),
             fim_hora, local, cor, materia_id, recorrencia,
             _data_iso(recorrencia_ate, "data final da recorrência",
                       permitir_vazio=True),
             lembrete_minutos_antes))
        return cur.lastrowid

    def excluir_evento(self, evento_id: int):
        self._executar("DELETE FROM eventos WHERE id = ?", (evento_id,))

    def proximos_eventos(self, limite: int = 5, a_partir: date | None = None):
        """Próximas ocorrências (expande recorrência, sem janela fixa:
        compromisso único distante também entra)."""
        inicio = a_partir or date.today()
        limite = max(0, int(limite))
        return self._lista_cacheada(
            ("proximos_eventos", limite, inicio.isoformat()),
            lambda: self._proximos_eventos_sem_cache(limite, inicio))

    def _proximos_eventos_sem_cache(self, limite, inicio):
        ocorrencias = []
        for evento in self._eventos_candidatos(inicio):
            for quantidade, dia in enumerate(
                    self._iter_datas_evento(evento, inicio), start=1):
                ocorrencias.append((dia, evento))
                if quantidade >= limite:
                    break
        ocorrencias.sort(
            key=lambda item: (item[0], item[1]["hora"] or "", item[1]["id"]))
        return [evento for _, evento in ocorrencias[:limite]]

    # -------------------------------------------------------------- objetivos
    def listar_objetivos(self, prazo: str | None = None,
                         incluir_arquivados: bool = False):
        sql = "SELECT * FROM objetivos WHERE 1=1"
        params = []
        if not incluir_arquivados:
            sql += " AND arquivado = 0"
        if prazo in self.PRAZOS:
            sql += " AND prazo = ?"
            params.append(prazo)
        return self._consultar(sql + " ORDER BY concluido, id DESC", params)

    def criar_objetivo(self, titulo: str, prazo: str = "curto", *,
                       descricao: str = "", valor_atual: float = 0,
                       valor_alvo=None, unidade: str = "",
                       data_alvo: str = "", materia_id=None) -> int:
        titulo = (titulo or "").strip()
        if not titulo:
            raise ValueError("Escreva o objetivo antes de adicionar.")
        prazo = prazo if prazo in self.PRAZOS else "curto"
        cur = self._executar(
            "INSERT INTO objetivos (titulo, prazo, criado_em, descricao,"
            " valor_atual, valor_alvo, unidade, data_alvo, materia_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (titulo, prazo, _agora(), descricao,
             _float_finito(valor_atual or 0),
             None if valor_alvo is None else _float_finito(valor_alvo),
             unidade,
             _data_iso(data_alvo, "data alvo", permitir_vazio=True),
             materia_id))
        return cur.lastrowid

    def atualizar_objetivo(self, objetivo_id: int, **campos):
        permitidos = {"titulo", "descricao", "prazo", "valor_atual",
                      "valor_alvo", "unidade", "data_alvo", "materia_id",
                      "arquivado"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "prazo" and valor not in self.PRAZOS:
                valor = "curto"
            if coluna == "arquivado":
                valor = 1 if valor else 0
            if coluna in ("valor_atual", "valor_alvo") \
                    and valor is not None:
                valor = _float_finito(valor)
            if coluna == "data_alvo":
                valor = _data_iso(valor, "data alvo", permitir_vazio=True)
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            self._executar(
                f"UPDATE objetivos SET {', '.join(sets)} WHERE id = ?",
                (*params, objetivo_id))

    def registrar_progresso_objetivo(self, objetivo_id: int,
                                     valor_atual: float):
        self.atualizar_objetivo(objetivo_id, valor_atual=float(valor_atual))

    @staticmethod
    def progresso_objetivo(objetivo) -> float:
        """0..1 a partir de valor_atual/valor_alvo (ou concluído)."""
        if objetivo["concluido"]:
            return 1.0
        alvo = objetivo["valor_alvo"]
        if not alvo:
            return 0.0
        return max(0.0, min(1.0, float(objetivo["valor_atual"] or 0) / alvo))

    def listar_marcos(self, objetivo_id: int):
        return self._consultar(
            "SELECT * FROM objetivo_marcos WHERE objetivo_id = ?"
            " ORDER BY ordem, id", (objetivo_id,))

    def criar_marco(self, objetivo_id: int, titulo: str,
                    valor_alvo=None) -> int:
        cur = self._executar(
            "INSERT INTO objetivo_marcos (objetivo_id, titulo, valor_alvo)"
            " VALUES (?, ?, ?)", (objetivo_id, titulo.strip(), valor_alvo))
        return cur.lastrowid

    def alternar_marco(self, marco_id: int, concluido: bool):
        self._executar(
            "UPDATE objetivo_marcos SET concluido = ?, concluido_em = ?"
            " WHERE id = ?",
            (1 if concluido else 0, _agora() if concluido else "", marco_id))

    def alternar_objetivo(self, objetivo_id: int, concluido: bool):
        self._executar(
            "UPDATE objetivos SET concluido = ?, concluido_em = ?"
            " WHERE id = ?",
            (1 if concluido else 0, _agora() if concluido else "",
             objetivo_id))

    def excluir_objetivo(self, objetivo_id: int):
        self._executar("DELETE FROM objetivos WHERE id = ?", (objetivo_id,))

    # ---------------------------------------------------------------- hábitos
    def listar_habitos(self):
        return self._lista_cacheada(
            ("habitos",),
            lambda: self._consultar(
                "SELECT * FROM habitos WHERE arquivado = 0"
                " ORDER BY nome COLLATE NOCASE"))

    def criar_habito(self, nome: str, *, descricao: str = "",
                     cor: str = "#4EC9B0", icone: str = "",
                     meta_valor: float = 1, meta_unidade: str = "vez",
                     frequencia: str = "diaria", dias_semana: str = "",
                     lembrete_hora: str = "") -> int:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Dê um nome para o hábito.")
        frequencia = frequencia if frequencia in ("diaria", "semanal") \
            else "diaria"
        cur = self._executar(
            "INSERT INTO habitos (nome, descricao, cor, icone, meta_valor,"
            " meta_unidade, frequencia, dias_semana, lembrete_hora, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nome, descricao, cor, icone, _float_finito(meta_valor), meta_unidade,
             frequencia, dias_semana, lembrete_hora, _agora()))
        return cur.lastrowid

    def registrar_habito(self, habito_id: int, valor: float = 1,
                         dia: date | None = None, nota: str = ""):
        self._executar(
            "INSERT INTO habito_registros (habito_id, data, valor, nota)"
            " VALUES (?, ?, ?, ?) ON CONFLICT(habito_id, data)"
            " DO UPDATE SET valor = excluded.valor, nota = excluded.nota",
            (habito_id, (dia or date.today()).isoformat(),
             _float_finito(valor), nota))

    def registros_habito(self, habito_id: int, dias: int = 30):
        desde = (date.today() - timedelta(days=dias - 1)).isoformat()
        return self._consultar(
            "SELECT * FROM habito_registros WHERE habito_id = ? AND data >= ?"
            " ORDER BY data", (habito_id, desde))

    @staticmethod
    def _sequencia_de_datas(datas: set, hoje: date) -> int:
        sequencia, dia = 0, hoje
        if dia.isoformat() not in datas:
            dia -= timedelta(days=1)
        while dia.isoformat() in datas:
            sequencia += 1
            dia -= timedelta(days=1)
        return sequencia

    def sequencia_habito(self, habito_id: int,
                         hoje: date | None = None) -> int:
        """Dias seguidos com registro (hoje ainda pode estar pendente).

        Lê as datas em ordem decrescente e para no primeiro buraco,
        em vez de carregar o histórico inteiro do hábito."""
        hoje = hoje or date.today()
        with self._lock:
            cursor = self.conexao.execute(
                "SELECT data FROM habito_registros WHERE habito_id = ?"
                " AND valor > 0 AND data <= ? ORDER BY data DESC",
                (habito_id, hoje.isoformat()))
            esperado = hoje
            sequencia = 0
            for linha in cursor:
                dia = date.fromisoformat(linha[0])
                if sequencia == 0 and dia == hoje - timedelta(days=1):
                    esperado = dia  # hoje pendente não quebra a sequência
                if dia != esperado:
                    break
                sequencia += 1
                esperado -= timedelta(days=1)
            cursor.close()
            return sequencia

    def excluir_habito(self, habito_id: int):
        self._executar("DELETE FROM habitos WHERE id = ?", (habito_id,))

    # ---------------------------------------------------------------- finanças
    @staticmethod
    def _centavos(valor_reais: float) -> int:
        return int(round(_float_finito(valor_reais) * 100))

    def listar_contas(self):
        return self._consultar(
            "SELECT * FROM financas_contas WHERE arquivada = 0"
            " ORDER BY nome COLLATE NOCASE")

    def criar_conta(self, nome: str, tipo: str = "corrente",
                    saldo_inicial: float = 0, cor: str = "#4EC9B0") -> int:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Dê um nome para a conta.")
        cur = self._executar(
            "INSERT INTO financas_contas (nome, tipo,"
            " saldo_inicial_centavos, cor, criada_em) VALUES (?, ?, ?, ?, ?)",
            (nome, tipo, self._centavos(saldo_inicial), cor, _agora()))
        return cur.lastrowid

    # Efeito de cada lançamento no saldo da conta dona (centavos).
    _EFEITO_CONTA = (
        "CASE WHEN tipo = 'receita' AND conta_id = {id} THEN valor_centavos"
        " WHEN tipo = 'despesa' AND conta_id = {id} THEN -valor_centavos"
        " WHEN tipo = 'transferencia' AND conta_id = {id}"
        "      THEN -valor_centavos ELSE 0 END"
        " + CASE WHEN tipo = 'transferencia'"
        "      AND conta_destino_id = {id} THEN valor_centavos ELSE 0 END")

    def saldo_conta_centavos(self, conta_id: int) -> int:
        """Saldo inicial + efeito dos lançamentos, numa consulta só
        (antes carregava todas as transações da conta para somar)."""
        efeito = self._EFEITO_CONTA.format(id="?")
        linha = self._consultar_um(
            "SELECT c.saldo_inicial_centavos + COALESCE(("
            f" SELECT SUM({efeito}) FROM financas_transacoes"
            "  WHERE conta_id = ? OR conta_destino_id = ?), 0)"
            " FROM financas_contas c WHERE c.id = ?",
            (conta_id,) * 7)
        return int(linha[0]) if linha else 0

    def _recalcular_objetivo_financeiro(self, objetivo_id):
        """Objetivo em R$ ligado a lançamentos: valor_atual acompanha
        o juntado. Chamado ao criar/editar/excluir/desvincular
        lançamento — antes só a tela recalculava, e excluir deixava
        o objetivo com valor fantasma."""
        if not objetivo_id:
            return
        objetivo = self.obter_objetivo(objetivo_id)
        if objetivo is None or objetivo["unidade"] != "R$":
            return
        juntado = self.juntado_para_objetivo_centavos(objetivo_id)
        self._executar(
            "UPDATE objetivos SET valor_atual = ? WHERE id = ?",
            (juntado / 100, objetivo_id))

    def criar_transacao(self, tipo: str, valor: float, *,
                        descricao: str = "", categoria: str = "Outros",
                        data_transacao: date | None = None, conta_id=None,
                        conta_destino_id=None, objetivo_id=None) -> int:
        if tipo not in self.TIPOS_TRANSACAO:
            raise ValueError("Tipo de transação inválido.")
        centavos = self._centavos(valor)
        if centavos <= 0:
            raise ValueError("Informe um valor maior que zero.")
        with self._transacao():
            cur = self._executar(
                "INSERT INTO financas_transacoes (tipo, valor_centavos,"
                " descricao, categoria, data, conta_id, conta_destino_id,"
                " objetivo_id, criada_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (tipo, centavos, descricao.strip(),
                 categoria.strip() or "Outros",
                 _data_iso(data_transacao or date.today(),
                           "data do lançamento"),
                 conta_id, conta_destino_id, objetivo_id, _agora()))
            self._recalcular_objetivo_financeiro(objetivo_id)
            return cur.lastrowid

    def listar_transacoes(self, mes: str | None = None, limite: int = 200):
        sql = "SELECT * FROM financas_transacoes WHERE 1=1"
        params = []
        if mes:  # 'YYYY-MM'
            sql += " AND substr(data, 1, 7) = ?"
            params.append(mes)
        return self._consultar(
            sql + " ORDER BY data DESC, id DESC LIMIT ?",
            (*params, int(limite)))

    def resumo_financeiro_mes(self, mes: str | None = None) -> dict:
        mes = mes or date.today().strftime("%Y-%m")
        linhas = self._consultar(
            "SELECT tipo, SUM(valor_centavos) AS total"
            " FROM financas_transacoes WHERE substr(data,1,7) = ?"
            " GROUP BY tipo", (mes,))
        totais = {linha["tipo"]: linha["total"] or 0 for linha in linhas}
        receitas = totais.get("receita", 0)
        despesas = totais.get("despesa", 0)
        return {"mes": mes, "receitas_centavos": receitas,
                "despesas_centavos": despesas,
                "saldo_mes_centavos": receitas - despesas}

    def definir_orcamento(self, categoria: str, limite: float,
                          periodo: str = "mensal"):
        self._executar(
            "INSERT INTO financas_orcamentos (categoria, limite_centavos,"
            " periodo) VALUES (?, ?, ?) ON CONFLICT(categoria, periodo)"
            " DO UPDATE SET limite_centavos = excluded.limite_centavos",
            (categoria.strip(), self._centavos(limite), periodo))

    def listar_orcamentos(self, periodo: str = "mensal"):
        return self._consultar(
            "SELECT * FROM financas_orcamentos WHERE periodo = ?"
            " ORDER BY categoria COLLATE NOCASE", (periodo,))

    def excluir_transacao(self, transacao_id: int):
        with self._transacao():
            atual = self.obter_transacao(transacao_id)
            self._executar("DELETE FROM financas_transacoes WHERE id = ?",
                           (transacao_id,))
            if atual is not None:
                self._recalcular_objetivo_financeiro(atual["objetivo_id"])

    # ------------------------------------------------- humor/aniversários/etc
    def registrar_humor(self, nota: int, texto: str = "",
                        dia: date | None = None, energia=None):
        nota = max(1, min(5, int(nota)))
        agora = _agora()
        self._executar(
            "INSERT INTO humor (data, nota, texto, energia, criado_em,"
            " atualizado_em) VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(data) DO UPDATE SET nota = excluded.nota,"
            " texto = excluded.texto, energia = excluded.energia,"
            " atualizado_em = excluded.atualizado_em",
            ((dia or date.today()).isoformat(), nota, texto, energia,
             agora, agora))

    def humor_do_dia(self, dia: date | None = None):
        return self._consultar_um(
            "SELECT * FROM humor WHERE data = ?",
            ((dia or date.today()).isoformat(),))

    def listar_humor(self, dias: int = 30):
        desde = (date.today() - timedelta(days=dias - 1)).isoformat()
        return self._consultar(
            "SELECT * FROM humor WHERE data >= ? ORDER BY data", (desde,))

    def criar_aniversario(self, nome: str, dia: int, mes: int,
                          ano: int | None = None, relacao: str = "",
                          lembrete_dias_antes: int = 1,
                          notas: str = "") -> int:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Informe o nome da pessoa.")
        try:
            date(2024, int(mes), int(dia))  # valida dia/mês (bissexto)
        except (TypeError, ValueError):
            raise ValueError(
                "Informe um dia e mês de aniversário válidos.") from None
        cur = self._executar(
            "INSERT INTO aniversarios (nome, dia, mes, ano, relacao,"
            " lembrete_dias_antes, notas, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (nome, int(dia), int(mes), ano, relacao,
             int(lembrete_dias_antes), notas, _agora()))
        return cur.lastrowid

    def listar_aniversarios(self):
        return self._consultar(
            "SELECT * FROM aniversarios ORDER BY mes, dia, nome COLLATE NOCASE")

    def proximos_aniversarios(self, limite: int = 5,
                              hoje: date | None = None) -> list[dict]:
        hoje = hoje or date.today()
        resultado = []
        for aniversario in self.listar_aniversarios():
            for ano in (hoje.year, hoje.year + 1):
                try:
                    quando = date(ano, aniversario["mes"], aniversario["dia"])
                except ValueError:  # 29/02 em ano não bissexto → 28/02
                    quando = date(ano, aniversario["mes"], 28)
                if quando >= hoje:
                    resultado.append({
                        "aniversario": aniversario, "data": quando,
                        "faltam_dias": (quando - hoje).days})
                    break
        resultado.sort(key=lambda item: item["data"])
        return resultado[:limite]

    def excluir_aniversario(self, aniversario_id: int):
        self._executar("DELETE FROM aniversarios WHERE id = ?",
                       (aniversario_id,))

    def criar_vencimento(self, titulo: str, vence_em: date,
                         tipo: str = "item", descricao: str = "",
                         lembrete_dias_antes: int = 7,
                         recorrencia: str = "nenhuma") -> int:
        titulo = (titulo or "").strip()
        if not titulo:
            raise ValueError("Informe o que vence.")
        tipo = tipo if tipo in self.TIPOS_VENCIMENTO else "item"
        recorrencia = (recorrencia if recorrencia in self.RECORRENCIAS
                       else "nenhuma")
        cur = self._executar(
            "INSERT INTO vencimentos (tipo, titulo, descricao, vence_em,"
            " lembrete_dias_antes, recorrencia, criado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (tipo, titulo, descricao,
             _data_iso(vence_em, "data de vencimento"),
             int(lembrete_dias_antes), recorrencia, _agora()))
        return cur.lastrowid

    def listar_vencimentos(self, incluir_arquivados: bool = False):
        sql = "SELECT * FROM vencimentos WHERE 1=1"
        if not incluir_arquivados:
            sql += " AND arquivado = 0"
        return self._consultar(sql + " ORDER BY vence_em, id")

    def excluir_vencimento(self, vencimento_id: int):
        self._executar("DELETE FROM vencimentos WHERE id = ?",
                       (vencimento_id,))

    # ---------------------------------------------------------- sessões foco
    def registrar_sessao_foco(self, duracao_segundos: int, *,
                              tarefa_id=None, materia_id=None,
                              inicio: str = "", fim: str = "",
                              tipo: str = "foco",
                              concluida: bool = True) -> int:
        tipo = tipo if tipo in ("foco", "pausa") else "foco"
        with self._transacao():
            cur = self._executar(
                "INSERT INTO sessoes_foco (tarefa_id, materia_id, inicio,"
                " fim, duracao_segundos, tipo, concluida, criada_em)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (tarefa_id, materia_id, inicio or _agora(), fim or _agora(),
                 int(duracao_segundos), tipo, 1 if concluida else 0,
                 _agora()))
            if tarefa_id and tipo == "foco":
                self.registrar_foco(tarefa_id, int(duracao_segundos))
            return cur.lastrowid

    def minutos_foco_no_dia(self, dia: date | None = None) -> int:
        linha = self._consultar_um(
            "SELECT COALESCE(SUM(duracao_segundos), 0) FROM sessoes_foco"
            " WHERE tipo = 'foco' AND substr(inicio, 1, 10) = ?",
            ((dia or date.today()).isoformat(),))
        return int(linha[0]) // 60

    def listar_sessoes_foco(self, limite: int = 50):
        return self._consultar(
            "SELECT * FROM sessoes_foco ORDER BY inicio DESC LIMIT ?",
            (int(limite),))

    # ---------------------------------------------------------------- config
    def obter_config(self, chave: str, padrao: str = "") -> str:
        linha = self._consultar_um(
            "SELECT valor FROM config WHERE chave = ?", (chave,))
        if not linha:
            return padrao
        valor = linha[0]
        if chave in CHAVES_SECRETAS and valor.startswith(
                cripto.PREFIXO_SEGREDO):
            if not self._chave:
                return padrao  # sem a chave do aparelho, segredo não abre
            return cripto.decifrar_segredo(self._chave, valor)
        return valor

    def salvar_config(self, chave: str, valor: str):
        if chave in CHAVES_SECRETAS and self._chave and valor:
            valor = cripto.cifrar_segredo(self._chave, valor)
        self._executar(
            "INSERT INTO config (chave, valor) VALUES (?, ?)"
            " ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, valor))

    def obter_tema(self) -> str:
        from app.tema import CHAVE, PADRAO, normalizar

        return normalizar(self.obter_config(CHAVE, PADRAO))

    def salvar_tema(self, tema: str) -> str:
        from app.tema import CHAVE, normalizar

        tema = normalizar(tema)
        self.salvar_config(CHAVE, tema)
        return tema

    # ----------------------------------------------------- notificações/avisos
    def notificacoes_ativas(self) -> bool:
        from app.notificacoes import CHAVE_ATIVAS

        return self.obter_config(CHAVE_ATIVAS, "1") != "0"

    def salvar_notificacoes_ativas(self, ativas: bool):
        from app.notificacoes import CHAVE_ATIVAS

        self.salvar_config(CHAVE_ATIVAS, "1" if ativas else "0")

    @staticmethod
    def _avancar_data(dia: date, recorrencia: str) -> date:
        """Próximo ciclo de um vencimento recorrente (mensal/anual
        grudam no fim do mês, como renovar_vencimento)."""
        if recorrencia == "diaria":
            return dia + timedelta(days=1)
        if recorrencia == "semanal":
            return dia + timedelta(weeks=1)
        if recorrencia == "mensal":
            ano = dia.year + (dia.month // 12)
            mes = dia.month % 12 + 1
            return date(ano, mes,
                        min(dia.day, _calendar.monthrange(ano, mes)[1]))
        if recorrencia == "anual":
            try:
                return dia.replace(year=dia.year + 1)
            except ValueError:  # 29/02
                return dia.replace(year=dia.year + 1, day=28)
        return dia

    def lembretes_futuros(self, agora: datetime | None = None) -> list[dict]:
        """Lembretes ainda por vir (para agendar notificação nativa).

        Recorrentes geram as próximas OCORRENCIAS_LEMBRETE ocorrências
        (antes só a próxima: sem abrir o app, o segundo aviso nunca
        existia). Cada item traz "ocorrencia" (0, 1, 2, ...) para a
        notificação de cada ocorrência ter id próprio e estável.
        Registro inválido é pulado, nunca derruba os demais.
        """
        agora = agora or datetime.now()
        futuros = []

        def adicionar(tipo, registro_id, titulo, quando, ocorrencia=0):
            futuros.append({
                "tipo": tipo, "id": registro_id, "titulo": titulo,
                "quando": quando.isoformat(timespec="minutes"),
                "ocorrencia": ocorrencia})

        for tarefa in self._consultar(
                "SELECT id, titulo, lembrete FROM tarefas"
                " WHERE feita = 0 AND arquivada = 0"
                " AND lembrete != '' AND lembrete > ? ORDER BY lembrete",
                (agora.isoformat(timespec="minutes"),)):
            futuros.append({"tipo": "tarefa", "id": tarefa["id"],
                            "titulo": f"Tarefa: {tarefa['titulo']}",
                            "quando": tarefa["lembrete"], "ocorrencia": 0})

        # Eventos: candidatos filtrados no SQL; ocorrências saltando
        # de período em período. Começa um dia antes para o lembrete
        # "minutos antes" de hoje cedo ainda poder ser futuro... na
        # prática, minutos_antes grande pode puxar de dias à frente,
        # então a varredura de ocorrências não tem teto de janela.
        for evento in self._eventos_candidatos(
                agora.date() - timedelta(days=1)):
            hora = evento["hora"] or "09:00"
            try:
                minutos_antes = int(evento["lembrete_minutos_antes"] or 0)
            except (TypeError, ValueError):
                minutos_antes = 0
            geradas = 0
            for tentativas, dia in enumerate(self._iter_datas_evento(
                    evento, agora.date() - timedelta(days=1))):
                if tentativas > 5000:  # minutos_antes absurdo: desiste
                    break
                try:
                    quando = datetime.fromisoformat(
                        f"{dia.isoformat()}T{hora}")
                except ValueError:
                    break  # hora inválida: pula o evento inteiro
                quando -= timedelta(minutes=minutos_antes)
                if quando <= agora:
                    if evento["recorrencia"] == "nenhuma":
                        break
                    continue
                adicionar("evento", evento["id"],
                          f"Compromisso: {evento['titulo']}",
                          quando, geradas)
                geradas += 1
                if geradas >= OCORRENCIAS_LEMBRETE:
                    break

        for vencimento in self.listar_vencimentos():
            try:
                vence = date.fromisoformat(vencimento["vence_em"])
                dias_antes = int(vencimento["lembrete_dias_antes"] or 0)
            except (TypeError, ValueError):
                continue
            recorrencia = vencimento["recorrencia"]
            # Salto direto para perto de hoje (diário/semanal vencido
            # há anos não precisa avançar ciclo a ciclo).
            if recorrencia in ("diaria", "semanal") \
                    and vence < agora.date():
                passo = 1 if recorrencia == "diaria" else 7
                ciclos = -(-(agora.date() - vence).days // passo)
                vence += timedelta(days=ciclos * passo)
            geradas = 0
            # Ciclos passados de recorrente ainda não renovado: avança
            # até o primeiro aviso futuro (com trava de segurança).
            for _ in range(OCORRENCIAS_LEMBRETE + 400):
                quando = datetime.combine(
                    vence - timedelta(days=dias_antes),
                    datetime.min.time().replace(hour=9))
                if quando > agora:
                    adicionar("vencimento", vencimento["id"],
                              f"Vencimento: {vencimento['titulo']}",
                              quando, geradas)
                    geradas += 1
                    if geradas >= OCORRENCIAS_LEMBRETE:
                        break
                if recorrencia not in self.RECORRENCIAS[1:]:
                    break
                vence = self._avancar_data(vence, recorrencia)

        for aniversario in self.listar_aniversarios():
            try:
                dias_antes = int(aniversario["lembrete_dias_antes"] or 0)
            except (TypeError, ValueError):
                dias_antes = 0
            geradas = 0
            ano = agora.year - 1
            while geradas < OCORRENCIAS_LEMBRETE and ano < agora.year + 20:
                ano += 1
                try:
                    data = date(ano, aniversario["mes"], aniversario["dia"])
                except ValueError:  # 29/02 em ano não bissexto → 28/02
                    try:
                        data = date(ano, aniversario["mes"], 28)
                    except ValueError:
                        break
                quando = datetime.combine(
                    data - timedelta(days=dias_antes),
                    datetime.min.time().replace(hour=9))
                if quando > agora:
                    adicionar("aniversario", aniversario["id"],
                              f"Aniversário: {aniversario['nome']}",
                              quando, geradas)
                    geradas += 1

        for habito in self.listar_habitos():
            if not habito["lembrete_hora"]:
                continue
            permitidos = set()
            for parte in (habito["dias_semana"] or "").split(","):
                parte = parte.strip()
                if parte.isdigit() and int(parte) in range(7):
                    permitidos.add(int(parte))
            geradas = 0
            # No pior caso (1 dia/semana) 12 ocorrências levam ~84 dias.
            for deslocamento in range(0, OCORRENCIAS_LEMBRETE * 7 + 7):
                dia = agora.date() + timedelta(days=deslocamento)
                if permitidos and dia.weekday() not in permitidos:
                    continue
                try:
                    quando = datetime.fromisoformat(
                        f"{dia.isoformat()}T{habito['lembrete_hora']}")
                except ValueError:
                    break  # hora inválida: pula o hábito
                if quando <= agora:
                    continue
                adicionar("habito", habito["id"],
                          f"Hábito: {habito['nome']}", quando, geradas)
                geradas += 1
                if geradas >= OCORRENCIAS_LEMBRETE:
                    break

        futuros.sort(key=lambda item: (item["quando"], item["tipo"],
                                       item["id"], item["ocorrencia"]))
        return futuros

    def lembretes_vencidos(self, agora: datetime | None = None) -> list[dict]:
        """Tarefas/compromissos com horário já chegado e ainda não avisados.

        Usado pelo fallback dentro do app (web/desktop ou sem permissão
        de notificação nativa); no Android o agendamento nativo cuida.
        """
        agora = agora or datetime.now()
        vencidos = []
        for tarefa in self._consultar(
                "SELECT * FROM tarefas WHERE feita = 0 AND notificado = 0"
                " AND lembrete != '' AND lembrete <= ? ORDER BY lembrete",
                (agora.isoformat(timespec="minutes"),)):
            vencidos.append({
                "tipo": "tarefa", "id": tarefa["id"],
                "titulo": f"Tarefa: {tarefa['titulo']}",
                "quando": tarefa["lembrete"]})
        for evento in self._consultar(
                "SELECT * FROM eventos WHERE notificado = 0"
                " AND recorrencia = 'nenhuma' AND dia <= ?"
                " ORDER BY dia, hora", (agora.date().isoformat(),)):
            hora = evento["hora"] or "09:00"
            try:
                quando = datetime.fromisoformat(f"{evento['dia']}T{hora}")
            except ValueError:
                continue
            if quando <= agora:
                vencidos.append({
                    "tipo": "evento", "id": evento["id"],
                    "titulo": f"Compromisso: {evento['titulo']}",
                    "quando": quando.isoformat(timespec="minutes")})
        for vencimento in self._consultar(
                "SELECT * FROM vencimentos WHERE notificado = 0"
                " AND arquivado = 0 ORDER BY vence_em"):
            try:
                vence = date.fromisoformat(vencimento["vence_em"])
            except ValueError:
                continue
            quando = datetime.combine(
                vence - timedelta(
                    days=int(vencimento["lembrete_dias_antes"] or 0)),
                datetime.min.time().replace(hour=9))
            if quando <= agora:
                vencidos.append({
                    "tipo": "vencimento", "id": vencimento["id"],
                    "titulo": f"Vencimento: {vencimento['titulo']}",
                    "quando": quando.isoformat(timespec="minutes")})
        return vencidos

    def marcar_notificado(self, tipo: str, item_id: int):
        tabela = {"tarefa": "tarefas", "evento": "eventos",
                  "vencimento": "vencimentos"}.get(tipo, "tarefas")
        self._executar(
            f"UPDATE {tabela} SET notificado = 1 WHERE id = ?", (item_id,))

    # ------------------------------------------------------- fase 2: leitura
    def _obter(self, tabela: str, registro_id: int):
        return self._consultar_um(
            f"SELECT * FROM {tabela} WHERE id = ?", (registro_id,))

    def obter_tarefa(self, tarefa_id: int):
        return self._obter("tarefas", tarefa_id)

    def obter_evento(self, evento_id: int):
        return self._obter("eventos", evento_id)

    def obter_objetivo(self, objetivo_id: int):
        return self._obter("objetivos", objetivo_id)

    def obter_habito(self, habito_id: int):
        return self._obter("habitos", habito_id)

    def obter_aniversario(self, aniversario_id: int):
        return self._obter("aniversarios", aniversario_id)

    def obter_vencimento(self, vencimento_id: int):
        return self._obter("vencimentos", vencimento_id)

    def obter_conta(self, conta_id: int):
        return self._obter("financas_contas", conta_id)

    def obter_transacao(self, transacao_id: int):
        return self._obter("financas_transacoes", transacao_id)

    def obter_lista(self, lista_id: int):
        return self._obter("listas", lista_id)

    def obter_materia(self, materia_id: int):
        return self._obter("materias", materia_id)

    def mapa_materias(self) -> dict:
        return {m["id"]: m for m in self.listar_materias(
            incluir_arquivadas=True)}

    def mapa_listas(self) -> dict:
        return {l["id"]: l for l in self._consultar(
            "SELECT * FROM listas ORDER BY ordem, nome COLLATE NOCASE")}

    # -------------------------------------------------------- fase 2: tarefas
    def contagem_subtarefas(self) -> dict:
        """{tarefa_id: (feitas, total)} para os selos da lista."""
        resultado = {}
        for linha in self._consultar(
                "SELECT pai_id, COUNT(*) AS total,"
                " SUM(feita) AS feitas FROM tarefas"
                " WHERE pai_id IS NOT NULL AND arquivada = 0"
                " GROUP BY pai_id"):
            resultado[linha["pai_id"]] = (int(linha["feitas"] or 0),
                                          int(linha["total"]))
        return resultado

    def tarefas_arquivadas(self):
        return self._consultar(
            "SELECT * FROM tarefas WHERE arquivada = 1 AND pai_id IS NULL"
            " ORDER BY id DESC")

    def atualizar_lista(self, lista_id: int, **campos):
        permitidos = {"nome", "tipo", "cor", "icone", "arquivada", "ordem"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "arquivada":
                valor = 1 if valor else 0
            if coluna == "tipo" and valor not in ("lista", "projeto"):
                valor = "lista"
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            self._executar(
                f"UPDATE listas SET {', '.join(sets)} WHERE id = ?",
                (*params, lista_id))

    # --------------------------------------------------------- fase 2: agenda
    def atualizar_evento(self, evento_id: int, **campos):
        permitidos = {"titulo", "dia", "hora", "descricao", "fim_dia",
                      "fim_hora", "local", "cor", "materia_id",
                      "recorrencia", "recorrencia_ate",
                      "lembrete_minutos_antes"}
        sets, params = ["notificado = 0"], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "recorrencia" and valor not in self.RECORRENCIAS:
                valor = "nenhuma"
            if coluna == "dia":
                valor = _data_iso(valor, "data do compromisso")
            if coluna in ("fim_dia", "recorrencia_ate"):
                valor = _data_iso(valor, "data", permitir_vazio=True)
            sets.append(f"{coluna} = ?")
            params.append(valor)
        self._executar(
            f"UPDATE eventos SET {', '.join(sets)} WHERE id = ?",
            (*params, evento_id))

    def ocorrencias_entre(self, inicio: date, fim: date) -> list[dict]:
        """[{data, evento}] expandindo recorrência, ordenado por dia/hora."""
        ocorrencias = []
        for evento in self._eventos_candidatos(inicio, fim):
            for dia in self._iter_datas_evento(evento, inicio):
                if dia > fim:
                    break
                ocorrencias.append({"data": dia, "evento": evento})
        ocorrencias.sort(
            key=lambda o: (o["data"], o["evento"]["hora"] or "99:99",
                           o["evento"]["id"]))
        return ocorrencias

    def aniversarios_entre(self, inicio: date, fim: date) -> list[dict]:
        resultado = []
        for aniversario in self.listar_aniversarios():
            for ano in range(inicio.year, fim.year + 1):
                try:
                    quando = date(ano, aniversario["mes"],
                                  aniversario["dia"])
                except ValueError:
                    quando = date(ano, aniversario["mes"], 28)
                if inicio <= quando <= fim:
                    resultado.append({"data": quando,
                                      "aniversario": aniversario})
        resultado.sort(key=lambda item: item["data"])
        return resultado

    # -------------------------------------------------------- fase 2: hábitos
    def atualizar_habito(self, habito_id: int, **campos):
        permitidos = {"nome", "descricao", "cor", "icone", "meta_valor",
                      "meta_unidade", "frequencia", "dias_semana",
                      "lembrete_hora", "arquivado"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "arquivado":
                valor = 1 if valor else 0
            if coluna == "frequencia" and valor not in ("diaria", "semanal"):
                valor = "diaria"
            if coluna == "meta_valor":
                valor = _float_finito(valor)
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            self._executar(
                f"UPDATE habitos SET {', '.join(sets)} WHERE id = ?",
                (*params, habito_id))

    def registro_habito_no_dia(self, habito_id: int, dia: date | None = None):
        return self._consultar_um(
            "SELECT * FROM habito_registros WHERE habito_id = ? AND data = ?",
            (habito_id, (dia or date.today()).isoformat()))

    def apagar_registro_habito(self, habito_id: int,
                               dia: date | None = None):
        self._executar(
            "DELETE FROM habito_registros WHERE habito_id = ? AND data = ?",
            (habito_id, (dia or date.today()).isoformat()))

    def habitos_com_estado(self, dia: date | None = None) -> list[dict]:
        """Hábitos + valor de hoje + feito na semana + sequência.

        Três consultas no total (hábitos, agregados da semana/hoje e
        datas para as sequências), não três por hábito."""
        dia = dia or date.today()
        segunda = dia - timedelta(days=dia.weekday())
        habitos = self.listar_habitos()
        if not habitos:
            return []
        agregados = {
            linha["habito_id"]: linha for linha in self._consultar(
                "SELECT habito_id,"
                " SUM(CASE WHEN data = ? THEN valor ELSE 0 END)"
                "   AS valor_hoje,"
                " SUM(CASE WHEN data BETWEEN ? AND ? AND valor > 0"
                "      THEN 1 ELSE 0 END) AS dias_semana,"
                " SUM(CASE WHEN data BETWEEN ? AND ? AND valor > 0"
                "      THEN valor ELSE 0 END) AS total_semana"
                " FROM habito_registros WHERE data <= ?"
                " GROUP BY habito_id",
                (dia.isoformat(), segunda.isoformat(), dia.isoformat(),
                 segunda.isoformat(), dia.isoformat(), dia.isoformat()))
        }
        datas_por_habito: dict[int, set] = {}
        for linha in self._consultar(
                "SELECT habito_id, data FROM habito_registros"
                " WHERE valor > 0 AND data <= ?",
                (dia.isoformat(),)):
            datas_por_habito.setdefault(linha["habito_id"], set()).add(
                linha["data"])
        resultado = []
        for habito in habitos:
            agregado = agregados.get(habito["id"])
            valor_hoje = float(agregado["valor_hoje"] or 0) \
                if agregado else 0.0
            resultado.append({
                "habito": habito,
                "valor_hoje": valor_hoje,
                "feito_hoje": valor_hoje > 0,
                "dias_semana": int(agregado["dias_semana"] or 0)
                if agregado else 0,
                "total_semana": float(agregado["total_semana"] or 0)
                if agregado else 0.0,
                "sequencia": self._sequencia_de_datas(
                    datas_por_habito.get(habito["id"], set()), dia),
            })
        return resultado

    def historico_habito(self, habito_id: int, dias: int = 28) -> list[dict]:
        """Últimos N dias [{data, valor}] (0 quando não registrou)."""
        registros = {
            r["data"]: float(r["valor"])
            for r in self.registros_habito(habito_id, dias)
        }
        hoje = date.today()
        return [
            {"data": hoje - timedelta(days=deslocamento),
             "valor": registros.get(
                 (hoje - timedelta(days=deslocamento)).isoformat(), 0.0)}
            for deslocamento in range(dias - 1, -1, -1)
        ]

    # ------------------------------------------------------ fase 2: objetivos
    def excluir_marco(self, marco_id: int):
        self._executar("DELETE FROM objetivo_marcos WHERE id = ?",
                       (marco_id,))

    def registrar_revisao_objetivo(self, objetivo_id: int,
                                   tipo: str = "semanal", texto: str = "",
                                   valor_atual=None) -> int:
        tipo = tipo if tipo in ("semanal", "mensal") else "semanal"
        with self._transacao():
            if valor_atual is not None:
                self.registrar_progresso_objetivo(objetivo_id, valor_atual)
            cur = self._executar(
                "INSERT INTO objetivo_revisoes (objetivo_id, tipo, texto,"
                " valor_atual, criado_em) VALUES (?, ?, ?, ?, ?)",
                (objetivo_id, tipo, (texto or "").strip(), valor_atual,
                 _agora()))
            return cur.lastrowid

    def listar_revisoes_objetivo(self, objetivo_id: int, limite: int = 20):
        return self._consultar(
            "SELECT * FROM objetivo_revisoes WHERE objetivo_id = ?"
            " ORDER BY criado_em DESC, id DESC LIMIT ?",
            (objetivo_id, int(limite)))

    def juntado_para_objetivo_centavos(self, objetivo_id: int) -> int:
        """Guardado via finanças: receitas/transferências ligadas menos
        despesas ligadas (lançamentos com objetivo_id)."""
        linha = self._consultar_um(
            "SELECT COALESCE(SUM(CASE WHEN tipo = 'despesa'"
            " THEN -valor_centavos ELSE valor_centavos END), 0)"
            " FROM financas_transacoes WHERE objetivo_id = ?",
            (objetivo_id,))
        return int(linha[0] or 0)

    # ------------------------------------------------------- fase 2: finanças
    def atualizar_conta(self, conta_id: int, **campos):
        permitidos = {"nome", "tipo", "cor", "icone", "arquivada",
                      "saldo_inicial_centavos"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "arquivada":
                valor = 1 if valor else 0
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            self._executar(
                f"UPDATE financas_contas SET {', '.join(sets)} WHERE id = ?",
                (*params, conta_id))

    def excluir_conta(self, conta_id: int):
        self._executar("DELETE FROM financas_contas WHERE id = ?",
                       (conta_id,))

    def saldo_total_centavos(self) -> int:
        """Soma dos saldos das contas ativas numa consulta só
        (antes: uma varredura de transações por conta)."""
        efeito = self._EFEITO_CONTA.format(id="c.id")
        linha = self._consultar_um(
            "SELECT COALESCE(SUM(c.saldo_inicial_centavos + COALESCE(("
            f" SELECT SUM({efeito}) FROM financas_transacoes t"
            "  WHERE t.conta_id = c.id OR t.conta_destino_id = c.id), 0)), 0)"
            " FROM financas_contas c WHERE c.arquivada = 0")
        return int(linha[0] or 0)

    def atualizar_transacao(self, transacao_id: int, **campos):
        permitidos = {"tipo", "valor_centavos", "descricao", "categoria",
                      "data", "conta_id", "conta_destino_id", "objetivo_id"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "tipo" and valor not in self.TIPOS_TRANSACAO:
                continue
            if coluna == "data":
                valor = _data_iso(valor, "data do lançamento")
            if coluna == "valor_centavos":
                valor = int(valor)
                if valor <= 0:
                    raise ValueError("Informe um valor maior que zero.")
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            with self._transacao():
                atual = self.obter_transacao(transacao_id)
                self._executar(
                    f"UPDATE financas_transacoes SET {', '.join(sets)}"
                    " WHERE id = ?", (*params, transacao_id))
                # Recalcula o objetivo antigo (desvinculado/valor novo)
                # e o novo, se a ligação mudou.
                objetivos = {atual["objetivo_id"] if atual else None,
                             campos.get("objetivo_id")}
                for objetivo_id in objetivos:
                    self._recalcular_objetivo_financeiro(objetivo_id)

    def gastos_por_categoria(self, mes: str | None = None) -> list[dict]:
        mes = mes or date.today().strftime("%Y-%m")
        return [
            {"categoria": linha["categoria"],
             "total_centavos": int(linha["total"] or 0)}
            for linha in self._consultar(
                "SELECT categoria, SUM(valor_centavos) AS total"
                " FROM financas_transacoes WHERE tipo = 'despesa'"
                " AND substr(data, 1, 7) = ? GROUP BY categoria"
                " ORDER BY total DESC", (mes,))
        ]

    def excluir_orcamento(self, orcamento_id: int):
        self._executar("DELETE FROM financas_orcamentos WHERE id = ?",
                       (orcamento_id,))

    def categorias_financeiras(self) -> list[str]:
        padrao = ["Moradia", "Alimentação", "Transporte", "Estudos",
                  "Saúde", "Lazer", "Trabalho", "Outros"]
        usadas = [linha[0] for linha in self._consultar(
            "SELECT DISTINCT categoria FROM financas_transacoes"
            " ORDER BY categoria COLLATE NOCASE")]
        return usadas + [c for c in padrao if c not in usadas]

    # ------------------------------------------- fase 2: humor/aniv./vencim.
    def humor_do_mes(self, ano: int, mes: int) -> dict:
        """{dia_do_mes: registro} para o calendário de humor."""
        return {
            int(linha["data"][8:10]): linha
            for linha in self._consultar(
                "SELECT * FROM humor WHERE substr(data, 1, 7) = ?",
                (f"{ano:04d}-{mes:02d}",))
        }

    def excluir_humor(self, dia: date):
        self._executar("DELETE FROM humor WHERE data = ?",
                       (dia.isoformat(),))

    def atualizar_aniversario(self, aniversario_id: int, **campos):
        permitidos = {"nome", "dia", "mes", "ano", "relacao",
                      "lembrete_dias_antes", "notas"}
        # Valida o dia/mês RESULTANTE (31/02 não entra, nem trocando
        # só o mês de quem nasceu dia 31).
        if "dia" in campos or "mes" in campos:
            atual = self.obter_aniversario(aniversario_id)
            if atual is None:
                raise ValueError("Aniversário não encontrado.")
            try:
                dia = int(campos.get("dia", atual["dia"]))
                mes = int(campos.get("mes", atual["mes"]))
                date(2024, mes, dia)  # ano bissexto: 29/02 é válido
            except (TypeError, ValueError):
                raise ValueError(
                    "Informe um dia e mês de aniversário válidos.") from None
            campos = {**campos, "dia": dia, "mes": mes}
        if campos.get("ano") is not None:
            try:
                campos = {**campos, "ano": int(campos["ano"])}
            except (TypeError, ValueError):
                raise ValueError("Informe um ano válido.") from None
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna in permitidos:
                sets.append(f"{coluna} = ?")
                params.append(valor)
        if sets:
            self._executar(
                f"UPDATE aniversarios SET {', '.join(sets)} WHERE id = ?",
                (*params, aniversario_id))

    def atualizar_vencimento(self, vencimento_id: int, **campos):
        permitidos = {"tipo", "titulo", "descricao", "vence_em",
                      "lembrete_dias_antes", "recorrencia", "arquivado"}
        sets, params = ["notificado = 0"], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "arquivado":
                valor = 1 if valor else 0
            if coluna == "vence_em":
                valor = _data_iso(valor, "data de vencimento")
            if coluna == "recorrencia" and valor not in self.RECORRENCIAS:
                valor = "nenhuma"
            sets.append(f"{coluna} = ?")
            params.append(valor)
        self._executar(
            f"UPDATE vencimentos SET {', '.join(sets)} WHERE id = ?",
            (*params, vencimento_id))

    def renovar_vencimento(self, vencimento_id: int) -> str:
        """Empurra o vencimento conforme a recorrência (ou +30 dias)."""
        vencimento = self.obter_vencimento(vencimento_id)
        if vencimento is None:
            return ""
        try:
            atual = date.fromisoformat(vencimento["vence_em"])
        except ValueError:
            atual = date.today()
        recorrencia = vencimento["recorrencia"]
        if recorrencia in self.RECORRENCIAS[1:]:
            novo = self._avancar_data(atual, recorrencia)
        else:
            novo = atual + timedelta(days=30)
        self.atualizar_vencimento(vencimento_id, vence_em=novo,
                                  arquivado=False)
        return novo.isoformat()

    # -------------------------------------------------- fase 2: foco e streak
    def minutos_foco_entre(self, inicio: date, fim: date) -> int:
        linha = self._consultar_um(
            "SELECT COALESCE(SUM(duracao_segundos), 0) FROM sessoes_foco"
            " WHERE tipo = 'foco' AND substr(inicio, 1, 10) BETWEEN ? AND ?",
            (inicio.isoformat(), fim.isoformat()))
        return int(linha[0]) // 60

    def dias_de_estudo(self) -> set:
        """Dias com revisão de cartão ou foco >= 10 min (streak)."""
        dias = {linha[0] for linha in self._consultar(
            "SELECT DISTINCT substr(revisado_em, 1, 10)"
            " FROM flashcard_revisoes")}
        for linha in self._consultar(
                "SELECT substr(inicio, 1, 10) AS dia,"
                " SUM(duracao_segundos) AS total FROM sessoes_foco"
                " WHERE tipo = 'foco' GROUP BY dia HAVING total >= 600"):
            dias.add(linha["dia"])
        return {d for d in dias if d}

    def sequencia_estudo(self, hoje: date | None = None) -> int:
        """Dias seguidos estudando (hoje ainda pode estar pendente)."""
        hoje = hoje or date.today()
        dias = self.dias_de_estudo()
        sequencia, dia = 0, hoje
        if dia.isoformat() not in dias:
            dia -= timedelta(days=1)
        while dia.isoformat() in dias:
            sequencia += 1
            dia -= timedelta(days=1)
        return sequencia

    def meta_foco_minutos(self) -> int:
        try:
            return max(5, int(self.obter_config("meta_foco_minutos", "50")))
        except ValueError:
            return 50

    # ------------------------------------------------------------------ busca
    def buscar(self, termo: str, limite: int = 30) -> list[dict]:
        """Busca (LIKE) agrupável: tarefas, notas, cartões, eventos,
        objetivos, hábitos, aniversários e vencimentos.

        Devolve [{tipo, id, titulo, subtitulo}] — a tela de busca
        agrupa por tipo e navega para a tela dona do registro.
        """
        termo = (termo or "").strip()
        if not termo:
            return []
        # Termo escapado: "%" e "_" digitados são literais, não curingas.
        padrao = _padrao_like(termo)
        esc = " ESCAPE '\\'"
        # Uma consulta só (UNION ALL) em vez de uma por tipo; a ordem
        # das fontes é preservada pela coluna "ordem".
        fontes = [
            ("tarefa",
             "SELECT id, titulo, descricao AS subtitulo FROM tarefas"
             f" WHERE arquivada = 0 AND (titulo LIKE ?{esc}"
             f" OR descricao LIKE ?{esc})"),
            ("nota",
             "SELECT id, titulo, conteudo AS subtitulo FROM notas"
             f" WHERE arquivada = 0 AND (titulo LIKE ?{esc}"
             f" OR conteudo LIKE ?{esc} OR tags LIKE ?{esc})"),
            ("flashcard",
             "SELECT id, pergunta AS titulo, resposta AS subtitulo"
             f" FROM flashcards WHERE pergunta LIKE ?{esc}"
             f" OR resposta LIKE ?{esc}"),
            ("evento",
             "SELECT id, titulo, (dia || ' ' || hora) AS subtitulo"
             f" FROM eventos WHERE titulo LIKE ?{esc}"
             f" OR descricao LIKE ?{esc} OR local LIKE ?{esc}"),
            ("objetivo",
             "SELECT id, titulo, descricao AS subtitulo FROM objetivos"
             f" WHERE arquivado = 0 AND (titulo LIKE ?{esc}"
             f" OR descricao LIKE ?{esc})"),
            ("habito",
             "SELECT id, nome AS titulo, descricao AS subtitulo"
             f" FROM habitos WHERE arquivado = 0 AND nome LIKE ?{esc}"),
            ("aniversario",
             "SELECT id, nome AS titulo, relacao AS subtitulo"
             f" FROM aniversarios WHERE nome LIKE ?{esc}"),
            ("vencimento",
             "SELECT id, titulo, vence_em AS subtitulo FROM vencimentos"
             f" WHERE arquivado = 0 AND titulo LIKE ?{esc}"),
        ]
        partes, params = [], []
        for ordem, (tipo, sql) in enumerate(fontes):
            partes.append(
                f"SELECT {ordem} AS ordem, '{tipo}' AS tipo, id, titulo,"
                f" subtitulo FROM ({sql})")
            params += [padrao] * sql.count("?")
        linhas = self._consultar(
            " UNION ALL ".join(partes) + " ORDER BY ordem, id LIMIT ?",
            (*params, int(limite)))
        return [{
            "tipo": linha["tipo"], "id": linha["id"],
            "titulo": linha["titulo"],
            "subtitulo": (linha["subtitulo"] or "").replace("\n", " ")[:90],
        } for linha in linhas]
    # ------------------------------------------------------- fase 3: estudos
    def obter_baralho(self, baralho_id: int):
        return self._obter("baralhos", baralho_id)

    def obter_nota(self, nota_id: int):
        return self._obter("notas", nota_id)

    def obter_flashcard(self, cartao_id: int):
        return self._obter("flashcards", cartao_id)

    def atualizar_baralho(self, baralho_id: int, **campos):
        permitidos = {"nome", "descricao", "cor", "materia_id", "arquivado"}
        sets, params = [], []
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna == "arquivado":
                valor = 1 if valor else 0
            if coluna == "nome":
                valor = (valor or "").strip()
                if not valor:
                    raise ValueError("Dê um nome para o baralho.")
            sets.append(f"{coluna} = ?")
            params.append(valor)
        if sets:
            self._executar(
                f"UPDATE baralhos SET {', '.join(sets)} WHERE id = ?",
                (*params, baralho_id))

    def atualizar_nota_campos(self, nota_id: int, **campos):
        """Autosave/ações rápidas sem exigir título+conteúdo juntos."""
        permitidos = {"titulo", "conteudo", "tags", "fixada",
                      "materia_id", "arquivada", "template"}
        sets, params = ["atualizada_em = ?"], [_agora()]
        for coluna, valor in campos.items():
            if coluna not in permitidos:
                continue
            if coluna in ("fixada", "arquivada"):
                valor = 1 if valor else 0
            if coluna == "titulo":
                valor = (valor or "").strip() or "Sem título"
            sets.append(f"{coluna} = ?")
            params.append(valor)
        self._executar(
            f"UPDATE notas SET {', '.join(sets)} WHERE id = ?",
            (*params, nota_id))

    def buscar_notas(self, termo: str = "", materia_id=None,
                     tag: str = "", incluir_arquivadas: bool = False):
        sql = "SELECT * FROM notas WHERE 1=1"
        params = []
        if not incluir_arquivadas:
            sql += " AND arquivada = 0"
        if materia_id is not None:
            sql += " AND materia_id = ?"
            params.append(materia_id)
        if tag:
            sql += (" AND (',' || replace(tags, ' ', '') || ',')"
                    " LIKE ? ESCAPE '\\'")
            params.append(f"%,{_escapar_like(tag.strip())},%")
        termo = (termo or "").strip()
        if termo:
            sql += (" AND (titulo LIKE ? ESCAPE '\\'"
                    " OR conteudo LIKE ? ESCAPE '\\'"
                    " OR tags LIKE ? ESCAPE '\\')")
            params += [_padrao_like(termo)] * 3
        return self._consultar(
            sql + " ORDER BY fixada DESC, atualizada_em DESC", params)

    def listar_tags_notas(self) -> list[str]:
        tags = set()
        for linha in self._consultar(
                "SELECT tags FROM notas WHERE tags != ''"):
            tags.update(t.strip() for t in linha[0].split(",") if t.strip())
        return sorted(tags, key=str.lower)

    def limite_novos_dia(self) -> int:
        try:
            return max(0, min(200, int(self.obter_config(
                "flashcards_novos_dia", "10"))))
        except ValueError:
            return 10

    def novos_introduzidos_hoje(self, dia: date | None = None) -> int:
        """Cartões novos cuja primeira revisão foi hoje (teto diário)."""
        linha = self._consultar_um(
            "SELECT COUNT(DISTINCT cartao_id) FROM flashcard_revisoes"
            " WHERE substr(revisado_em, 1, 10) = ?"
            " AND intervalo_antes = 0",
            ((dia or date.today()).isoformat(),))
        return int(linha[0] or 0)

    def fila_do_dia(self, baralho_id=None, materia_id=None,
                    dia: date | None = None):
        """Fila de revisão: vencidos + novos até o teto do dia.

        O teto de novos é global (como no Anki por baralho-pai):
        novos já introduzidos hoje descontam do limite.
        """
        dia = dia or date.today()
        restantes = max(0, self.limite_novos_dia()
                        - self.novos_introduzidos_hoje(dia))
        fila = self.cartoes_para_revisar(
            limite_novos=restantes, baralho_id=baralho_id, dia=dia)
        if materia_id is not None:
            fila = [c for c in fila if c["materia_id"] == materia_id]
        return fila

    def _tamanho_fila(self, dia: date, vencidos: int, novos: int) -> int:
        """len(fila_do_dia) sem carregar os cartões."""
        restantes = max(0, self.limite_novos_dia()
                        - self.novos_introduzidos_hoje(dia))
        return vencidos + min(restantes, novos)

    def resumo_fila(self, dia: date | None = None) -> dict:
        dia = dia or date.today()
        amanha = dia + timedelta(days=1)
        linha = self._consultar_um(
            "SELECT"
            " SUM(estado != 'novo' AND proxima_revisao != ''"
            "     AND substr(proxima_revisao,1,10) <= ?) AS vencidos,"
            " SUM(estado = 'novo') AS novos,"
            " SUM(estado = 'aprendendo') AS aprendendo,"
            " SUM(estado != 'novo'"
            "     AND substr(proxima_revisao,1,10) = ?) AS amanha,"
            " COUNT(*) AS total,"
            " (SELECT COUNT(*) FROM flashcard_revisoes"
            "   WHERE substr(revisado_em,1,10) = ?) AS revisados_hoje"
            " FROM flashcards",
            (dia.isoformat(), amanha.isoformat(), dia.isoformat()))
        vencidos = int(linha["vencidos"] or 0)
        novos = int(linha["novos"] or 0)
        return {
            "vencidos": vencidos,
            "novos": novos,
            "aprendendo": int(linha["aprendendo"] or 0),
            "revisados_hoje": int(linha["revisados_hoje"] or 0),
            "amanha": int(linha["amanha"] or 0),
            "total": int(linha["total"] or 0),
            "fila": self._tamanho_fila(dia, vencidos, novos),
        }

    @staticmethod
    def interpretar_importacao(texto: str) -> tuple[list, int]:
        """'frente;verso' por linha (tab também serve de separador).

        Devolve ([(frente, verso)], linhas_ignoradas). Linhas vazias
        não contam como ignoradas; sem separador ou lado vazio, sim.
        """
        pares, ignoradas = [], 0
        for linha in (texto or "").splitlines():
            linha = linha.strip()
            if not linha:
                continue
            separador = ";" if ";" in linha else (
                "\t" if "\t" in linha else None)
            if separador is None:
                ignoradas += 1
                continue
            frente, verso = (parte.strip()
                             for parte in linha.split(separador, 1))
            if not frente or not verso:
                ignoradas += 1
                continue
            pares.append((frente, verso))
        return pares, ignoradas

    def importar_flashcards(self, texto: str, baralho_id=None,
                            materia_id=None) -> dict:
        """Importa colando texto; duplicata exata no baralho é pulada.

        Tudo numa transação: falhar no meio não deixa importação
        pela metade."""
        pares, ignoradas = self.interpretar_importacao(texto)
        existentes = {
            (c["pergunta"].strip().lower(), c["resposta"].strip().lower())
            for c in self._consultar(
                "SELECT pergunta, resposta FROM flashcards"
                " WHERE baralho_id = ?", (baralho_id,))
        } if baralho_id is not None else set()
        if materia_id is None and baralho_id is not None:
            baralho = self._consultar_um(
                "SELECT materia_id FROM baralhos WHERE id = ?", (baralho_id,))
            materia_id = baralho["materia_id"] if baralho else None
        criados = duplicados = 0
        with self._transacao():
            for frente, verso in pares:
                chave = (frente.lower(), verso.lower())
                if chave in existentes:
                    duplicados += 1
                    continue
                self.criar_flashcard(frente, verso, baralho_id=baralho_id,
                                     materia_id=materia_id)
                existentes.add(chave)
                criados += 1
        return {"criados": criados, "ignorados": ignoradas,
                "duplicados": duplicados}

    def resumo_materia(self, materia_id: int) -> dict:
        """Números da tela da matéria (baralhos/notas/tarefas/foco)."""
        contar = lambda sql, p=(materia_id,): int(  # noqa: E731
            self._consultar_um(sql, p)[0] or 0)
        hoje = _hoje()
        return {
            "baralhos": contar(
                "SELECT COUNT(*) FROM baralhos WHERE materia_id = ?"
                " AND arquivado = 0"),
            "cartoes": contar(
                "SELECT COUNT(*) FROM flashcards WHERE materia_id = ?"),
            "cartoes_vencidos": contar(
                "SELECT COUNT(*) FROM flashcards WHERE materia_id = ?"
                " AND estado != 'novo' AND proxima_revisao != ''"
                " AND substr(proxima_revisao,1,10) <= ?",
                (materia_id, hoje)),
            "cartoes_novos": contar(
                "SELECT COUNT(*) FROM flashcards WHERE materia_id = ?"
                " AND estado = 'novo'"),
            "notas": contar(
                "SELECT COUNT(*) FROM notas WHERE materia_id = ?"
                " AND arquivada = 0"),
            "tarefas_pendentes": contar(
                "SELECT COUNT(*) FROM tarefas WHERE materia_id = ?"
                " AND feita = 0 AND arquivada = 0 AND pai_id IS NULL"),
            "minutos_foco": contar(
                "SELECT COALESCE(SUM(duracao_segundos),0) / 60"
                " FROM sessoes_foco WHERE materia_id = ?"
                " AND tipo = 'foco'"),
            "sessoes_foco": contar(
                "SELECT COUNT(*) FROM sessoes_foco WHERE materia_id = ?"
                " AND tipo = 'foco'"),
        }

    # ------------------------------------------------- fase 3: foco (config)
    _CONFIG_FOCO = {
        # chave config -> (padrao, minimo, maximo)
        "foco_minutos": (25, 1, 480),
        "pausa_minutos": (5, 1, 120),
        "pausa_longa_minutos": (15, 1, 180),
        "ciclos_ate_pausa_longa": (4, 2, 12),
    }

    def config_foco(self) -> dict:
        config = {}
        for chave, (padrao, minimo, maximo) in self._CONFIG_FOCO.items():
            try:
                valor = int(self.obter_config("pomodoro_" + chave,
                                              str(padrao)))
            except ValueError:
                valor = padrao
            config[chave] = max(minimo, min(maximo, valor))
        config["auto_pausa"] = self.obter_config(
            "pomodoro_auto_pausa", "0") == "1"
        config["auto_foco"] = self.obter_config(
            "pomodoro_auto_foco", "0") == "1"
        config["som"] = self.obter_config("pomodoro_som", "1") != "0"
        config["vibracao"] = self.obter_config(
            "pomodoro_vibracao", "1") != "0"
        config["tela_acesa"] = self.obter_config(
            "pomodoro_tela_acesa", "0") == "1"
        ruido = self.obter_config("pomodoro_ruido", "nenhum")
        config["ruido"] = ruido if ruido in (
            "nenhum", "branco", "rosa", "marrom") else "nenhum"
        try:
            volume = float(self.obter_config("pomodoro_ruido_volume",
                                             "0.5"))
        except ValueError:
            volume = 0.5
        config["ruido_volume"] = max(0.0, min(1.0, volume))
        config["meta_minutos"] = self.meta_foco_minutos()
        return config

    def salvar_config_foco(self, **valores):
        with self._transacao():
            self._salvar_config_foco(valores)

    def _salvar_config_foco(self, valores):
        for chave, valor in valores.items():
            if chave in self._CONFIG_FOCO:
                _, minimo, maximo = self._CONFIG_FOCO[chave]
                valor = max(minimo, min(maximo, int(valor)))
                self.salvar_config("pomodoro_" + chave, str(valor))
            elif chave in ("auto_pausa", "auto_foco", "som", "vibracao",
                           "tela_acesa"):
                self.salvar_config("pomodoro_" + chave,
                                   "1" if valor else "0")
            elif chave == "ruido" and valor in (
                    "nenhum", "branco", "rosa", "marrom"):
                self.salvar_config("pomodoro_ruido", valor)
            elif chave == "ruido_volume":
                self.salvar_config(
                    "pomodoro_ruido_volume",
                    str(max(0.0, min(1.0, float(valor)))))
            elif chave == "meta_minutos":
                self.salvar_config(
                    "meta_foco_minutos",
                    str(max(5, min(1440, int(valor)))))

    def minutos_foco_por_dia(self, dias: int = 84,
                             hoje: date | None = None) -> list[dict]:
        """[{data, minutos}] dos últimos N dias (heatmap de foco)."""
        hoje = hoje or date.today()
        inicio = hoje - timedelta(days=dias - 1)
        totais = {
            linha["dia"]: int(linha["total"] or 0) // 60
            for linha in self._consultar(
                "SELECT substr(inicio,1,10) AS dia,"
                " SUM(duracao_segundos) AS total FROM sessoes_foco"
                " WHERE tipo = 'foco' AND substr(inicio,1,10) BETWEEN ? AND ?"
                " GROUP BY dia", (inicio.isoformat(), hoje.isoformat()))
        }
        return [{"data": inicio + timedelta(days=i),
                 "minutos": totais.get(
                     (inicio + timedelta(days=i)).isoformat(), 0)}
                for i in range(dias)]

    def sessoes_foco_detalhadas(self, limite: int = 30,
                                materia_id=None):
        sql = ("SELECT s.*, t.titulo AS tarefa_titulo,"
               " m.nome AS materia_nome, m.cor AS materia_cor"
               " FROM sessoes_foco s"
               " LEFT JOIN tarefas t ON t.id = s.tarefa_id"
               " LEFT JOIN materias m ON m.id = s.materia_id"
               " WHERE s.tipo = 'foco'")
        params = []
        if materia_id is not None:
            sql += " AND s.materia_id = ?"
            params.append(materia_id)
        return self._consultar(
            sql + " ORDER BY s.inicio DESC, s.id DESC LIMIT ?",
            (*params, int(limite)))

    def estatisticas_semana(self, hoje: date | None = None) -> dict:
        """Últimos 7 dias: tarefas, foco, revisões e hábitos (+ por dia)."""
        hoje = hoje or date.today()
        inicio = hoje - timedelta(days=6)
        ini, fim = inicio.isoformat(), hoje.isoformat()
        contar = lambda sql, p=(ini, fim): int(  # noqa: E731
            self._consultar_um(sql, p)[0] or 0)
        foco_por_dia = self.minutos_foco_por_dia(7, hoje)
        revisoes_por_dia = {
            linha["dia"]: int(linha["total"] or 0)
            for linha in self._consultar(
                "SELECT substr(revisado_em,1,10) AS dia, COUNT(*) AS total"
                " FROM flashcard_revisoes"
                " WHERE substr(revisado_em,1,10) BETWEEN ? AND ?"
                " GROUP BY dia", (ini, fim))
        }
        tarefas_por_dia = {
            linha["dia"]: int(linha["total"] or 0)
            for linha in self._consultar(
                "SELECT substr(concluida_em,1,10) AS dia, COUNT(*) AS total"
                " FROM tarefas WHERE concluida_em != ''"
                " AND substr(concluida_em,1,10) BETWEEN ? AND ?"
                " GROUP BY dia", (ini, fim))
        }
        por_dia = [{
            "data": item["data"],
            "foco_minutos": item["minutos"],
            "revisoes": revisoes_por_dia.get(item["data"].isoformat(), 0),
            "tarefas": tarefas_por_dia.get(item["data"].isoformat(), 0),
        } for item in foco_por_dia]
        return {
            "inicio": inicio, "fim": hoje, "por_dia": por_dia,
            "tarefas_concluidas": contar(
                "SELECT COUNT(*) FROM tarefas WHERE concluida_em != ''"
                " AND substr(concluida_em,1,10) BETWEEN ? AND ?"),
            "minutos_foco": sum(d["foco_minutos"] for d in por_dia),
            "sessoes_foco": contar(
                "SELECT COUNT(*) FROM sessoes_foco WHERE tipo = 'foco'"
                " AND substr(inicio,1,10) BETWEEN ? AND ?"),
            "revisoes": contar(
                "SELECT COUNT(*) FROM flashcard_revisoes"
                " WHERE substr(revisado_em,1,10) BETWEEN ? AND ?"),
            "habitos_checkins": contar(
                "SELECT COUNT(*) FROM habito_registros"
                " WHERE data BETWEEN ? AND ? AND valor > 0"),
            "sequencia_estudo": self.sequencia_estudo(hoje),
        }

    def contagens(self) -> dict:
        """Números para hubs/badges sem carregar listas inteiras.

        Uma consulta agregada para todas as contagens (antes eram
        ~12 consultas + fila/eventos carregados só para contar)."""
        hoje = date.today()
        linha = self._consultar_um(
            "SELECT"
            " (SELECT COUNT(*) FROM tarefas WHERE feita = 0"
            "   AND arquivada = 0 AND pai_id IS NULL) AS tarefas_pendentes,"
            " (SELECT COUNT(*) FROM flashcards WHERE estado != 'novo'"
            "   AND proxima_revisao != ''"
            "   AND substr(proxima_revisao,1,10) <= ?) AS cartoes_vencidos,"
            " (SELECT COUNT(*) FROM flashcards"
            "   WHERE estado = 'novo') AS cartoes_novos,"
            " (SELECT COUNT(*) FROM notas WHERE arquivada = 0) AS notas,"
            " (SELECT COUNT(*) FROM objetivos WHERE concluido = 0"
            "   AND arquivado = 0) AS objetivos_abertos,"
            " (SELECT COUNT(*) FROM habitos"
            "   WHERE arquivado = 0) AS habitos,"
            " (SELECT COUNT(*) FROM materias"
            "   WHERE arquivada = 0) AS materias,"
            " (SELECT COALESCE(SUM(duracao_segundos), 0) / 60"
            "   FROM sessoes_foco WHERE tipo = 'foco'"
            "   AND substr(inicio, 1, 10) = ?) AS minutos_foco_hoje,"
            " (SELECT COUNT(*) FROM aniversarios) AS aniversarios,"
            " (SELECT COUNT(*) FROM vencimentos"
            "   WHERE arquivado = 0) AS vencimentos,"
            " (SELECT COUNT(*) FROM baralhos"
            "   WHERE arquivado = 0) AS baralhos",
            (hoje.isoformat(), hoje.isoformat()))
        resultado = {chave: int(linha[chave] or 0) for chave in linha.keys()}
        resultado["eventos_hoje"] = len(self.listar_eventos_do_dia(hoje))
        resultado["sequencia_estudo"] = self.sequencia_estudo(hoje)
        resultado["fila_hoje"] = self._tamanho_fila(
            hoje, resultado["cartoes_vencidos"], resultado["cartoes_novos"])
        return resultado
