"""Meu Dia JSON backup: export / import (merge or replace).

- Exports every data table; from `config` only allowlisted keys
  (CHAVES_CONFIG_BACKUP) leave — the AI API key and any other
  unknown key NEVER enter the file.
- Import validates the whole package BEFORE touching the database:
  format, versions, presence of ALL tables, each column's type (from
  the real schema), unique ids, unique natural keys and references
  between tables. Empty/partial/wrong-typed backups are refused with
  ValueError and nothing is deleted — "replace" only deletes after
  the whole package passes validation, and everything runs in one
  transaction (a mid-way error undoes everything, including deletes).
  - "replace": deletes current data and restores the backup (same
    ids); non-allowlisted configs (API key) stay.
  - "merge": keeps what exists and adds the backup with new ids,
    remapping foreign keys. Merging the same backup twice neither
    duplicates nor breaks: a row identical to an existing one is
    recognized (occurrence counting) and a repeated natural key
    (habit+date, day mood, budget, subject) becomes an update.
"""

import json
import math
import sqlite3
from collections import Counter
from datetime import datetime

from app.db import CHAVES_ESTRANGEIRAS, TABELAS, VERSAO_ESQUEMA

FORMATO = "lifehub-backup"
VERSAO_BACKUP = 1

# Only config keys that may leave/enter a backup. Allowlist
# (not a substring filter): a new/unknown key stays
# on the device until deliberately included here. "ia_chave" (API key)
# and "clima_cache" (stale cache) stay out.
CHAVES_CONFIG_BACKUP = frozenset({
    "tema", "nome_usuario", "onboarding_concluido",
    "clima_cidade", "clima_ativo", "ia_provedor",
    "ia_modelo_gemini", "ia_modelo_gpt", "ia_modelo_groq",
    "ia_modelo_grok",
    "notificacoes_ativas", "notificacoes_som", "notificacoes_vibracao",
    "meta_foco_minutos", "flashcards_novos_dia",
    "pomodoro_foco_minutos", "pomodoro_pausa_minutos",
    "pomodoro_pausa_longa_minutos", "pomodoro_ciclos_ate_pausa_longa",
    "pomodoro_auto_pausa", "pomodoro_auto_foco", "pomodoro_som",
    "pomodoro_vibracao", "pomodoro_tela_acesa", "pomodoro_ruido",
    "pomodoro_ruido_volume",
})

# Unique natural keys beyond id: (table) -> columns. On merge,
# a conflict on them updates the existing row instead of breaking.
_CHAVES_NATURAIS = {
    "materias": ("nome", "tipo"),
    "habito_registros": ("habito_id", "data"),
    "humor": ("data",),
    "financas_orcamentos": ("categoria", "periodo"),
}


def _config_permitida(chave) -> bool:
    return isinstance(chave, str) and chave in CHAVES_CONFIG_BACKUP


def exportar(banco) -> dict:
    dados = {}
    with banco._lock:
        for tabela in TABELAS:
            linhas = [dict(linha) for linha in banco.conexao.execute(
                f"SELECT * FROM {tabela}")]
            if tabela == "config":
                linhas = [linha for linha in linhas
                          if _config_permitida(linha.get("chave"))]
            dados[tabela] = linhas
    return {
        "formato": FORMATO,
        "versao": VERSAO_BACKUP,
        "versao_esquema": VERSAO_ESQUEMA,
        "exportado_em": datetime.now().isoformat(timespec="seconds"),
        "dados": dados,
    }


def exportar_json(banco) -> str:
    return json.dumps(exportar(banco), ensure_ascii=False, indent=2)


# -------------------------------------------------------------- validation
def _invalido(mensagem: str):
    raise ValueError(f"Arquivo de backup inválido: {mensagem}")


def _esquema(banco, tabela: str) -> dict:
    """{column: {type, required, has_default, pk}} from the real database."""
    esquema = {}
    for linha in banco.conexao.execute(f"PRAGMA table_info({tabela})"):
        esquema[linha[1]] = {
            "tipo": (linha[2] or "").upper(),
            "obrigatoria": bool(linha[3]),
            "tem_padrao": linha[4] is not None,
            "pk": bool(linha[5]),
        }
    return esquema


def _validar_tipo(tabela, coluna, info, valor):
    if valor is None:
        if info["obrigatoria"] or info["pk"]:
            _invalido(f"{tabela}.{coluna} não pode ser nulo.")
        return
    tipo = info["tipo"]
    if isinstance(valor, bool):  # bool is int in Python; JSON true is not 1
        _invalido(f"{tabela}.{coluna} com tipo inválido.")
    if "INT" in tipo:
        if not isinstance(valor, int):
            _invalido(f"{tabela}.{coluna} deveria ser número inteiro.")
    elif any(parte in tipo for parte in ("REAL", "FLOA", "DOUB")):
        if not isinstance(valor, (int, float)) \
                or not math.isfinite(float(valor)):
            _invalido(f"{tabela}.{coluna} deveria ser número válido.")
    elif any(parte in tipo for parte in ("CHAR", "TEXT", "CLOB")):
        if not isinstance(valor, str):
            _invalido(f"{tabela}.{coluna} deveria ser texto.")
    elif not isinstance(valor, (str, int, float)):
        _invalido(f"{tabela}.{coluna} com tipo inválido.")


def _validar(banco, pacote) -> dict:
    """Validate the whole package without touching the DB; return `dados`.
    
    Any problem becomes a ValueError with a friendly message — raw
    SQLite/type errors never escape to the screen.
    """
    if isinstance(pacote, (str, bytes)):
        try:
            pacote = json.loads(pacote)
        except (ValueError, UnicodeDecodeError):
            raise ValueError(
                "Arquivo de backup inválido (não é JSON).") from None
    if not isinstance(pacote, dict) or pacote.get("formato") != FORMATO:
        raise ValueError("Este arquivo não é um backup do Meu Dia.")
    versao = pacote.get("versao")
    if not isinstance(versao, int) or isinstance(versao, bool) \
            or versao < 1:
        _invalido("versão do backup ausente ou inválida.")
    if versao > VERSAO_BACKUP:
        raise ValueError(
            "Backup de uma versão mais nova do Meu Dia; atualize o app.")
    versao_esquema = pacote.get("versao_esquema")
    if versao_esquema is not None:
        if not isinstance(versao_esquema, int) \
                or isinstance(versao_esquema, bool):
            _invalido("versão de esquema inválida.")
        if versao_esquema > VERSAO_ESQUEMA:
            raise ValueError(
                "Backup de uma versão mais nova do Meu Dia; "
                "atualize o app.")
    dados = pacote.get("dados")
    if not isinstance(dados, dict) or not dados:
        raise ValueError("Backup sem dados.")
    # Every table must be present (even empty): a partial
    # backup in "replace" would delete whatever is missing from the file.
    faltantes = [tabela for tabela in TABELAS if tabela not in dados]
    if faltantes:
        _invalido("faltam tabelas no backup ("
                  + ", ".join(faltantes) + ").")
    for tabela in TABELAS:
        linhas = dados[tabela]
        if not isinstance(linhas, list):
            _invalido(f"tabela {tabela} deveria ser uma lista.")
        esquema = _esquema(banco, tabela)
        ids_vistos = set()
        naturais_vistas = set()
        for linha in linhas:
            if not isinstance(linha, dict):
                _invalido(f"linha inválida na tabela {tabela}.")
            desconhecidas = set(linha) - set(esquema)
            if desconhecidas:
                _invalido(f"coluna desconhecida em {tabela}: "
                          + ", ".join(sorted(desconhecidas)) + ".")
            for coluna, info in esquema.items():
                if coluna not in linha:
                    if info["obrigatoria"] and not info["tem_padrao"] \
                            and not info["pk"]:
                        _invalido(f"falta {tabela}.{coluna} numa linha.")
                    continue
                _validar_tipo(tabela, coluna, info, linha[coluna])
            if tabela == "config":
                chave = linha.get("chave")
                if not isinstance(chave, str) or not chave:
                    _invalido("config sem chave válida.")
                if chave in ids_vistos:
                    _invalido(f"config repetida: {chave}.")
                ids_vistos.add(chave)
            else:
                registro_id = linha.get("id")
                if not isinstance(registro_id, int) or registro_id <= 0:
                    _invalido(f"id inválido na tabela {tabela}.")
                if registro_id in ids_vistos:
                    _invalido(f"id repetido na tabela {tabela}.")
                ids_vistos.add(registro_id)
            natural = _CHAVES_NATURAIS.get(tabela)
            if natural and all(coluna in linha for coluna in natural):
                chave_natural = tuple(
                    linha[coluna].lower()
                    if isinstance(linha[coluna], str) else linha[coluna]
                    for coluna in natural)
                if chave_natural in naturais_vistas:
                    _invalido(f"registro repetido na tabela {tabela}.")
                naturais_vistas.add(chave_natural)
    # References between tables must point inside the backup
    # (otherwise merge would null the link and replace would break).
    ids_por_tabela = {
        tabela: {linha["id"] for linha in dados[tabela]}
        for tabela in TABELAS if tabela != "config"
    }
    for tabela, fks in CHAVES_ESTRANGEIRAS.items():
        for linha in dados[tabela]:
            for coluna, referenciada in fks.items():
                alvo = linha.get(coluna)
                if alvo is not None \
                        and alvo not in ids_por_tabela[referenciada]:
                    _invalido(
                        f"{tabela}.{coluna} aponta para registro que "
                        "não está no backup.")
    # A subtask cannot be its own ancestor (pai_id cycle).
    pai_de = {linha["id"]: linha.get("pai_id")
              for linha in dados["tarefas"]}
    # Linear cycle check (white/gray/black); the old per-task walk
    # was O(n^2) on a long subtask chain.
    estado = {}
    for tarefa_id in pai_de:
        atual, caminho = tarefa_id, []
        while atual is not None and estado.get(atual, 0) == 0:
            estado[atual] = 1
            caminho.append(atual)
            atual = pai_de.get(atual)
        if atual is not None and estado.get(atual) == 1 \
                and atual in caminho:
            _invalido("subtarefas com ciclo de tarefa mãe.")
        for visitado in caminho:
            estado[visitado] = 2
    return dados


def contar_registros(banco, pacote) -> dict:
    """Validate the backup and return {table: record count}.
    
    Lets the screen show what will come in (and confirm "replace")
    before importing. Raises ValueError if the file is invalid;
    changes nothing. In `config` counts only allowlisted keys.
    """
    dados = _validar(banco, pacote)
    contagem = {tabela: len(dados[tabela]) for tabela in TABELAS}
    contagem["config"] = sum(
        1 for linha in dados["config"]
        if _config_permitida(linha.get("chave")))
    return contagem


# -------------------------------------------------------------- import
def importar(banco, pacote, modo: str = "mesclar") -> dict:
    """Import the backup; return the row count per table."""
    if modo not in ("mesclar", "substituir"):
        raise ValueError("Modo de importação inválido.")
    dados = _validar(banco, pacote)  # before deleting anything
    contagem = {}
    try:
        with banco._transacao():
            banco.conexao.execute("PRAGMA defer_foreign_keys = ON")
            if modo == "substituir":
                _substituir(banco, dados, contagem)
            else:
                _mesclar(banco, dados, contagem)
            violacoes = banco.conexao.execute(
                "PRAGMA foreign_key_check").fetchall()
            if violacoes:
                _invalido("referências quebradas entre tabelas.")
    except sqlite3.Error:
        # SQLite CHECK/UNIQUE/FK become a friendly error; the transaction
        # already undid everything (including the "replace" deletes).
        raise ValueError(
            "Arquivo de backup inválido: os dados não passaram nas "
            "regras do banco. Nada foi alterado.") from None
    return contagem


def _colunas(banco, tabela: str) -> list:
    return [linha[1] for linha in
            banco.conexao.execute(f"PRAGMA table_info({tabela})")]


def _inserir(banco, tabela: str, linha: dict, manter_id: bool,
             colunas_tabela: list | None = None):
    # Callers in a loop pass the columns once; a PRAGMA per row was
    # an N+1 on large backups.
    if colunas_tabela is None:
        colunas_tabela = _colunas(banco, tabela)
    colunas = [c for c in colunas_tabela
               if c in linha and (manter_id or c != "id")]
    if not colunas:
        return None
    marcadores = ", ".join("?" for _ in colunas)
    cur = banco.conexao.execute(
        f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({marcadores})",
        [linha[c] for c in colunas])
    return cur.lastrowid


def _substituir(banco, dados: dict, contagem: dict):
    conexao = banco.conexao
    # Delete back to front (children before parents). In config only
    # allowlisted keys leave: API key and local keys stay.
    for tabela in reversed(TABELAS):
        if tabela == "config":
            marcadores = ", ".join("?" for _ in CHAVES_CONFIG_BACKUP)
            conexao.execute(
                f"DELETE FROM config WHERE chave IN ({marcadores})",
                tuple(CHAVES_CONFIG_BACKUP))
        else:
            conexao.execute(f"DELETE FROM {tabela}")
    for tabela in TABELAS:
        inseridas = 0
        colunas = _colunas(banco, tabela)
        for linha in dados[tabela]:
            if tabela == "config" \
                    and not _config_permitida(linha.get("chave")):
                continue
            _inserir(banco, tabela, linha, manter_id=True,
                     colunas_tabela=colunas)
            inseridas += 1
        contagem[tabela] = inseridas


def _padroes(banco, tabela: str) -> dict:
    """{column: default value} to fill a row missing the column
    (old backups may lack a new column; without filling, the
    duplicate signature would not match the stored row).
    """
    padroes = {}
    for linha in banco.conexao.execute(f"PRAGMA table_info({tabela})"):
        bruto = linha[4]
        if bruto is None:
            padroes[linha[1]] = None
        elif isinstance(bruto, str) and len(bruto) >= 2 \
                and bruto.startswith("'") and bruto.endswith("'"):
            padroes[linha[1]] = bruto[1:-1].replace("''", "'")
        else:
            try:
                padroes[linha[1]] = int(bruto)
            except (TypeError, ValueError):
                try:
                    padroes[linha[1]] = float(bruto)
                except (TypeError, ValueError):
                    padroes[linha[1]] = None
    return padroes


def _assinatura(linha: dict, colunas: list) -> tuple:
    """Row values without the id (to recognize merge duplicates).
    
    A float that is integral becomes int: 1 and 1.0 are the same record.
    """
    valores = []
    for coluna in colunas:
        if coluna == "id":
            continue
        valor = linha.get(coluna)
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        valores.append(valor)
    return tuple(valores)


def _ordenar_tarefas(linhas: list) -> list:
    """Parents before children (pai_id already remapped on insert)."""
    por_id = {linha["id"]: linha for linha in linhas}
    ordenadas, colocadas = [], set()
    # Iterative: a subtask chain deeper than the recursion limit
    # (~1000) crashed the merge with RecursionError.
    for linha in linhas:
        cadeia = []
        atual = linha
        while atual is not None and atual["id"] not in colocadas:
            cadeia.append(atual)
            atual = por_id.get(atual.get("pai_id"))
        for item in reversed(cadeia):
            colocadas.add(item["id"])
            ordenadas.append(item)
    return ordenadas


def _mesclar(banco, dados: dict, contagem: dict):
    # map[table][old id] = new id, to remap FKs.
    mapa = {tabela: {} for tabela in TABELAS}
    for tabela in TABELAS:
        linhas = dados[tabela]
        if tabela == "tarefas":
            linhas = _ordenar_tarefas(linhas)
        colunas = _colunas(banco, tabela)
        padroes = _padroes(banco, tabela)
        # Occurrences already present BEFORE this table enters: merging
        # the same backup again recognizes each row and does not duplicate,
        # but a legitimate duplicate inside the backup still enters
        # in the right quantity (multiset, not set).
        existentes = Counter()
        id_por_assinatura = {}
        if tabela != "config":
            for registro in banco.conexao.execute(
                    f"SELECT * FROM {tabela}"):
                registro = dict(registro)
                assinatura = _assinatura(registro, colunas)
                existentes[assinatura] += 1
                id_por_assinatura.setdefault(assinatura, registro["id"])
        inseridas = 0
        for linha_original in linhas:
            linha = dict(linha_original)
            if tabela == "config":
                if not _config_permitida(linha.get("chave")):
                    continue
                # Existing config wins (does not overwrite the device's).
                cur = banco.conexao.execute(
                    "INSERT OR IGNORE INTO config (chave, valor)"
                    " VALUES (?, ?)",
                    (linha["chave"], linha.get("valor", "")))
                inseridas += cur.rowcount
                continue
            for coluna in colunas:
                if coluna != "id" and coluna not in linha:
                    linha[coluna] = padroes.get(coluna)
            for coluna, referenciada in CHAVES_ESTRANGEIRAS.get(
                    tabela, {}).items():
                antigo = linha.get(coluna)
                if antigo is not None:
                    linha[coluna] = mapa[referenciada].get(antigo)
            # Same name+type subject is the same subject.
            natural = _CHAVES_NATURAIS.get(tabela)
            if natural:
                condicao = " AND ".join(
                    f"{coluna} = ?" + (" COLLATE NOCASE"
                                       if tabela == "materias"
                                       and coluna == "nome" else "")
                    for coluna in natural)
                existente = banco.conexao.execute(
                    f"SELECT * FROM {tabela} WHERE {condicao}",
                    [linha.get(coluna) for coluna in natural]).fetchone()
                if existente is not None:
                    existente = dict(existente)
                    mapa[tabela][linha_original["id"]] = existente["id"]
                    if _assinatura(existente, colunas) != \
                            _assinatura(linha, colunas) \
                            and tabela != "materias":
                        # Upsert: the backup wins on the other fields.
                        campos = [c for c in colunas
                                  if c != "id" and c in linha]
                        banco.conexao.execute(
                            f"UPDATE {tabela} SET "
                            + ", ".join(f"{c} = ?" for c in campos)
                            + " WHERE id = ?",
                            [linha[c] for c in campos]
                            + [existente["id"]])
                        inseridas += 1
                    continue
            assinatura = _assinatura(linha, colunas)
            if existentes[assinatura] > 0:
                existentes[assinatura] -= 1
                mapa[tabela][linha_original["id"]] = \
                    id_por_assinatura[assinatura]
                continue
            novo_id = _inserir(banco, tabela, linha, manter_id=False,
                               colunas_tabela=colunas)
            mapa[tabela][linha_original["id"]] = novo_id
            inseridas += 1
        contagem[tabela] = inseridas
