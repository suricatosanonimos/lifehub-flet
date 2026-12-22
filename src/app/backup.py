"""Backup JSON do Meu Dia: exportar / importar (mesclar ou substituir).

- Exporta todas as tabelas de dados; de `config` só saem as chaves da
  lista permitida (CHAVES_CONFIG_BACKUP) — a API key da IA e qualquer
  outra chave desconhecida NUNCA entram no arquivo.
- Importar valida o pacote inteiro ANTES de tocar no banco: formato,
  versões, presença de TODAS as tabelas, tipos de cada coluna (pelo
  esquema real), ids únicos, chaves únicas naturais e referências
  entre tabelas. Backup vazio/parcial/com tipo errado é recusado com
  ValueError e nada é apagado — "substituir" só apaga depois de o
  pacote inteiro passar na validação, e tudo roda numa transação
  (erro no meio desfaz tudo, inclusive o que já tinha apagado).
  - "substituir": apaga os dados atuais e restaura o backup (ids
    iguais); configs fora da lista permitida (API key) ficam.
  - "mesclar": mantém o que existe e adiciona o backup com ids novos,
    remapeando as chaves estrangeiras. Mesclar o mesmo backup duas
    vezes não duplica nem quebra: linha idêntica à já existente é
    reconhecida (contagem de ocorrências) e chave natural repetida
    (hábito+data, humor do dia, orçamento, matéria) vira atualização.
"""

import json
import math
import sqlite3
from collections import Counter
from datetime import datetime

from app.db import CHAVES_ESTRANGEIRAS, TABELAS, VERSAO_ESQUEMA

FORMATO = "lifehub-backup"
VERSAO_BACKUP = 1

# Únicas chaves de config que podem sair/entrar num backup. Lista
# permitida (não filtro por substring): chave nova/desconhecida fica
# no aparelho até ser incluída aqui de propósito. "ia_chave" (API key)
# e "clima_cache" (cache velho) ficam de fora.
CHAVES_CONFIG_BACKUP = frozenset({
    "tema", "nome_usuario", "onboarding_concluido",
    "clima_cidade", "clima_ativo", "ia_provedor",
    "notificacoes_ativas", "notificacoes_som", "notificacoes_vibracao",
    "meta_foco_minutos", "flashcards_novos_dia",
    "pomodoro_foco_minutos", "pomodoro_pausa_minutos",
    "pomodoro_pausa_longa_minutos", "pomodoro_ciclos_ate_pausa_longa",
    "pomodoro_auto_pausa", "pomodoro_auto_foco", "pomodoro_som",
    "pomodoro_vibracao", "pomodoro_tela_acesa", "pomodoro_ruido",
    "pomodoro_ruido_volume",
})

# Chaves naturais únicas além do id: (tabela) -> colunas. No mesclar,
# conflito nelas atualiza a linha existente em vez de quebrar.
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


# -------------------------------------------------------------- validação
def _invalido(mensagem: str):
    raise ValueError(f"Arquivo de backup inválido: {mensagem}")


def _esquema(banco, tabela: str) -> dict:
    """{coluna: {tipo, obrigatoria, tem_padrao, pk}} do banco real."""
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
    if isinstance(valor, bool):  # bool é int em Python; JSON true não é 1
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
    """Valida o pacote inteiro sem tocar no banco; devolve `dados`.

    Qualquer problema vira ValueError com mensagem amigável — erro de
    SQLite/tipo nunca escapa cru para a tela.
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
    # Todas as tabelas precisam estar presentes (mesmo vazias): backup
    # parcial em "substituir" apagaria o que não veio no arquivo.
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
    # Referências entre tabelas precisam apontar para dentro do backup
    # (senão o mesclar anularia a ligação e o substituir quebraria).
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
    # Subtarefa não pode ser ancestral de si mesma (ciclo de pai_id).
    pai_de = {linha["id"]: linha.get("pai_id")
              for linha in dados["tarefas"]}
    for tarefa_id in pai_de:
        vistos, atual = set(), tarefa_id
        while pai_de.get(atual) is not None:
            atual = pai_de[atual]
            if atual in vistos or atual == tarefa_id:
                _invalido("subtarefas com ciclo de tarefa mãe.")
            vistos.add(atual)
    return dados


def contar_registros(banco, pacote) -> dict:
    """Valida o backup e devolve {tabela: nº de registros}.

    Para a tela mostrar o que vai entrar (e confirmar o "substituir")
    antes de importar. Levanta ValueError se o arquivo for inválido;
    não altera nada. Em `config` conta só as chaves permitidas.
    """
    dados = _validar(banco, pacote)
    contagem = {tabela: len(dados[tabela]) for tabela in TABELAS}
    contagem["config"] = sum(
        1 for linha in dados["config"]
        if _config_permitida(linha.get("chave")))
    return contagem


# -------------------------------------------------------------- importação
def importar(banco, pacote, modo: str = "mesclar") -> dict:
    """Importa o backup; devolve contagem de linhas por tabela."""
    if modo not in ("mesclar", "substituir"):
        raise ValueError("Modo de importação inválido.")
    dados = _validar(banco, pacote)  # antes de apagar qualquer coisa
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
        # CHECK/UNIQUE/FK do SQLite viram erro amigável; a transação
        # já desfez tudo (inclusive o apagar do "substituir").
        raise ValueError(
            "Arquivo de backup inválido: os dados não passaram nas "
            "regras do banco. Nada foi alterado.") from None
    return contagem


def _colunas(banco, tabela: str) -> list:
    return [linha[1] for linha in
            banco.conexao.execute(f"PRAGMA table_info({tabela})")]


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
    # Apaga de trás para frente (filhos antes dos pais). Em config só
    # saem as chaves permitidas: API key e chaves locais ficam.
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
        for linha in dados[tabela]:
            if tabela == "config" \
                    and not _config_permitida(linha.get("chave")):
                continue
            _inserir(banco, tabela, linha, manter_id=True)
            inseridas += 1
        contagem[tabela] = inseridas


def _padroes(banco, tabela: str) -> dict:
    """{coluna: valor padrão} para completar linha sem a coluna
    (backup antigo pode não ter coluna nova; sem completar, a
    assinatura da duplicata não bateria com a linha gravada)."""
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
    """Valores da linha sem o id (para reconhecer duplicata no mesclar).

    float que é inteiro vira int: 1 e 1.0 são o mesmo registro."""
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
    """Mães antes das filhas (pai_id já remapeado ao inserir)."""
    por_id = {linha["id"]: linha for linha in linhas}
    ordenadas, colocadas = [], set()

    def colocar(linha):
        if linha["id"] in colocadas:
            return
        pai = por_id.get(linha.get("pai_id"))
        if pai is not None:
            colocar(pai)
        colocadas.add(linha["id"])
        ordenadas.append(linha)

    for linha in linhas:
        colocar(linha)
    return ordenadas


def _mesclar(banco, dados: dict, contagem: dict):
    # mapa[tabela][id antigo] = id novo, para remapear FKs.
    mapa = {tabela: {} for tabela in TABELAS}
    for tabela in TABELAS:
        linhas = dados[tabela]
        if tabela == "tarefas":
            linhas = _ordenar_tarefas(linhas)
        colunas = _colunas(banco, tabela)
        padroes = _padroes(banco, tabela)
        # Ocorrências já existentes ANTES desta tabela entrar: mesclar
        # o mesmo backup de novo reconhece cada linha e não duplica,
        # mas duplicata legítima dentro do backup continua entrando
        # na quantidade certa (multiconjunto, não conjunto).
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
                # Config existente vence (não sobrescreve a do aparelho).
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
            # Matéria com mesmo nome+tipo é a mesma matéria.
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
                        # Upsert: backup manda nos demais campos.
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
            novo_id = _inserir(banco, tabela, linha, manter_id=False)
            mapa[tabela][linha_original["id"]] = novo_id
            inseridas += 1
        contagem[tabela] = inseridas
