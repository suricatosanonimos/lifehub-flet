"""Backup JSON do LifeHub: exportar / importar (mesclar ou substituir).

- Exporta todas as tabelas de dados; a API key da IA (e qualquer config
  com cara de segredo) NUNCA entra no arquivo.
- Importar valida o formato antes de tocar no banco e roda numa
  transação: arquivo inválido não altera nada.
  - "substituir": apaga os dados atuais e restaura o backup (ids iguais).
  - "mesclar": mantém o que existe e adiciona o backup com ids novos,
    remapeando as chaves estrangeiras (matéria da tarefa continua a
    matéria certa, subtarefa continua filha da mesma tarefa etc.).
"""

import json
from datetime import datetime

from app.db import CHAVES_ESTRANGEIRAS, TABELAS, VERSAO_ESQUEMA

FORMATO = "lifehub-backup"
VERSAO_BACKUP = 1

# Configs que nunca saem do aparelho.
_SEGREDOS = ("chave", "key", "token", "senha", "password", "secret")


def _eh_segredo(chave: str) -> bool:
    chave = (chave or "").lower()
    return any(parte in chave for parte in _SEGREDOS)


def exportar(banco) -> dict:
    dados = {}
    with banco._lock:
        for tabela in TABELAS:
            linhas = [dict(linha) for linha in banco.conexao.execute(
                f"SELECT * FROM {tabela}")]
            if tabela == "config":
                linhas = [linha for linha in linhas
                          if not _eh_segredo(linha.get("chave", ""))]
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


def _validar(pacote) -> dict:
    if isinstance(pacote, (str, bytes)):
        try:
            pacote = json.loads(pacote)
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Arquivo de backup inválido (não é JSON).") from exc
    if not isinstance(pacote, dict) or pacote.get("formato") != FORMATO:
        raise ValueError("Este arquivo não é um backup do LifeHub.")
    if int(pacote.get("versao") or 0) > VERSAO_BACKUP:
        raise ValueError(
            "Backup de uma versão mais nova do LifeHub; atualize o app.")
    dados = pacote.get("dados")
    if not isinstance(dados, dict):
        raise ValueError("Backup sem dados.")
    for tabela, linhas in dados.items():
        if tabela not in TABELAS:
            continue  # tabela desconhecida é ignorada, não quebra
        if not isinstance(linhas, list) or not all(
                isinstance(linha, dict) for linha in linhas):
            raise ValueError(f"Backup inválido na tabela {tabela}.")
    return dados


def _colunas(banco, tabela: str) -> list:
    return [linha[1] for linha in
            banco.conexao.execute(f"PRAGMA table_info({tabela})")]


def importar(banco, pacote, modo: str = "mesclar") -> dict:
    """Importa o backup; devolve contagem de linhas por tabela."""
    if modo not in ("mesclar", "substituir"):
        raise ValueError("Modo de importação inválido.")
    dados = _validar(pacote)
    contagem = {}
    with banco._lock:
        conexao = banco.conexao
        try:
            conexao.execute("BEGIN")
            conexao.execute("PRAGMA defer_foreign_keys = ON")
            if modo == "substituir":
                _substituir(banco, dados, contagem)
            else:
                _mesclar(banco, dados, contagem)
            conexao.commit()
        except Exception:
            conexao.rollback()
            raise
    return contagem


def _inserir(banco, tabela: str, linha: dict, manter_id: bool):
    colunas = [c for c in _colunas(banco, tabela)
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
    # Apaga de trás para frente (filhos antes dos pais); config mantém
    # os segredos locais (API key não vem no backup e não pode sumir).
    for tabela in reversed(TABELAS):
        if tabela == "config":
            chaves = [linha[0] for linha in conexao.execute(
                "SELECT chave FROM config")]
            for chave in chaves:
                if not _eh_segredo(chave):
                    conexao.execute(
                        "DELETE FROM config WHERE chave = ?", (chave,))
        else:
            conexao.execute(f"DELETE FROM {tabela}")
    for tabela in TABELAS:
        linhas = dados.get(tabela) or []
        for linha in linhas:
            if tabela == "config" and _eh_segredo(linha.get("chave", "")):
                continue
            _inserir(banco, tabela, linha, manter_id=True)
        contagem[tabela] = len(linhas)


def _mesclar(banco, dados: dict, contagem: dict):
    # mapa[tabela][id antigo] = id novo, para remapear FKs.
    mapa = {tabela: {} for tabela in TABELAS}
    tarefas_pendentes_pai = []
    for tabela in TABELAS:
        linhas = dados.get(tabela) or []
        inseridas = 0
        for linha_original in linhas:
            linha = dict(linha_original)
            if tabela == "config":
                if _eh_segredo(linha.get("chave", "")):
                    continue
                # Config existente vence (não sobrescreve a do aparelho).
                banco.conexao.execute(
                    "INSERT OR IGNORE INTO config (chave, valor)"
                    " VALUES (?, ?)",
                    (linha.get("chave", ""), linha.get("valor", "")))
                inseridas += 1
                continue
            if tabela == "materias":
                existente = banco.conexao.execute(
                    "SELECT id FROM materias WHERE nome = ? COLLATE NOCASE"
                    " AND tipo = ?",
                    (linha.get("nome", ""), linha.get("tipo", "estudo"))
                ).fetchone()
                if existente:
                    mapa[tabela][linha.get("id")] = existente[0]
                    continue
            for coluna, referenciada in CHAVES_ESTRANGEIRAS.get(
                    tabela, {}).items():
                antigo = linha.get(coluna)
                if antigo is None:
                    continue
                if tabela == "tarefas" and coluna == "pai_id":
                    linha[coluna] = None  # resolvido na segunda passada
                    tarefas_pendentes_pai.append((linha, antigo))
                    continue
                linha[coluna] = mapa[referenciada].get(antigo)
            novo_id = _inserir(banco, tabela, linha, manter_id=False)
            if linha_original.get("id") is not None:
                mapa[tabela][linha_original["id"]] = novo_id
            if tabela == "tarefas" and tarefas_pendentes_pai \
                    and tarefas_pendentes_pai[-1][0] is linha:
                tarefas_pendentes_pai[-1] = (novo_id,
                                             tarefas_pendentes_pai[-1][1])
            inseridas += 1
        contagem[tabela] = inseridas
    # Segunda passada: subtarefas apontam para o novo id da mãe.
    for novo_id, pai_antigo in tarefas_pendentes_pai:
        pai_novo = mapa["tarefas"].get(pai_antigo)
        if pai_novo and pai_novo != novo_id:
            banco.conexao.execute(
                "UPDATE tarefas SET pai_id = ? WHERE id = ?",
                (pai_novo, novo_id))
