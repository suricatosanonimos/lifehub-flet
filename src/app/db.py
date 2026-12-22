"""Banco de dados local do LifeHub (SQLite, biblioteca padrão).

O arquivo do banco fica no diretório de dados gravável do app:
- No app empacotado (Android etc.), o Flet define FLET_APP_STORAGE_DATA
  apontando para a pasta privada e durável do aplicativo.
- Rodando localmente (web/Codespace), cai para a pasta atual do projeto.
"""

import os
import sqlite3
from datetime import date, datetime


def caminho_banco() -> str:
    pasta = os.getenv("FLET_APP_STORAGE_DATA") or os.getcwd()
    os.makedirs(pasta, exist_ok=True)
    return os.path.join(pasta, "lifehub.db")


class Banco:
    def __init__(self, caminho: str | None = None):
        self.caminho = caminho or caminho_banco()
        self.conexao = sqlite3.connect(self.caminho, check_same_thread=False)
        self.conexao.row_factory = sqlite3.Row
        self._criar_tabelas()

    def _criar_tabelas(self):
        self.conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS tarefas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                feita INTEGER NOT NULL DEFAULT 0,
                criada_em TEXT NOT NULL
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
                hora TEXT NOT NULL DEFAULT ''
            );
            """
        )
        # Migração simples: tempo focado (Pomodoro) por tarefa.
        colunas = {
            linha[1]
            for linha in self.conexao.execute("PRAGMA table_info(tarefas)")
        }
        if "tempo_focado_segundos" not in colunas:
            self.conexao.execute(
                "ALTER TABLE tarefas ADD COLUMN tempo_focado_segundos"
                " INTEGER NOT NULL DEFAULT 0"
            )
        # Migração: lembrete/notificação de tarefas e eventos.
        if "lembrete" not in colunas:
            self.conexao.execute(
                "ALTER TABLE tarefas ADD COLUMN lembrete TEXT NOT NULL DEFAULT ''"
            )
        if "notificado" not in colunas:
            self.conexao.execute(
                "ALTER TABLE tarefas ADD COLUMN notificado"
                " INTEGER NOT NULL DEFAULT 0"
            )
        colunas_eventos = {
            linha[1]
            for linha in self.conexao.execute("PRAGMA table_info(eventos)")
        }
        if "notificado" not in colunas_eventos:
            self.conexao.execute(
                "ALTER TABLE eventos ADD COLUMN notificado"
                " INTEGER NOT NULL DEFAULT 0"
            )
        self.conexao.commit()

    # ---------- Tarefas ----------
    def listar_tarefas(self):
        return self.conexao.execute(
            "SELECT * FROM tarefas ORDER BY feita, id DESC"
        ).fetchall()

    def criar_tarefa(self, titulo: str, lembrete: str = ""):
        self.conexao.execute(
            "INSERT INTO tarefas (titulo, criada_em, lembrete) VALUES (?, ?, ?)",
            (
                titulo.strip(),
                datetime.now().isoformat(timespec="seconds"),
                lembrete or "",
            ),
        )
        self.conexao.commit()

    def alternar_tarefa(self, tarefa_id: int, feita: bool):
        self.conexao.execute(
            "UPDATE tarefas SET feita = ? WHERE id = ?", (1 if feita else 0, tarefa_id)
        )
        self.conexao.commit()

    def excluir_tarefa(self, tarefa_id: int):
        self.conexao.execute("DELETE FROM tarefas WHERE id = ?", (tarefa_id,))
        self.conexao.commit()

    def registrar_foco(self, tarefa_id: int, segundos: int):
        """Soma tempo focado (Pomodoro) à tarefa."""
        if segundos <= 0:
            return
        self.conexao.execute(
            "UPDATE tarefas SET tempo_focado_segundos ="
            " tempo_focado_segundos + ? WHERE id = ?",
            (int(segundos), tarefa_id),
        )
        self.conexao.commit()

    def tarefas_pendentes(self) -> int:
        return self.conexao.execute(
            "SELECT COUNT(*) FROM tarefas WHERE feita = 0"
        ).fetchone()[0]

    # ---------- Notas ----------
    def listar_notas(self):
        return self.conexao.execute(
            "SELECT * FROM notas ORDER BY atualizada_em DESC"
        ).fetchall()

    def criar_nota(self, titulo: str, conteudo: str):
        agora = datetime.now().isoformat(timespec="seconds")
        cur = self.conexao.execute(
            "INSERT INTO notas (titulo, conteudo, atualizada_em) VALUES (?, ?, ?)",
            (titulo.strip() or "Sem título", conteudo, agora),
        )
        self.conexao.commit()
        return cur.lastrowid

    def atualizar_nota(self, nota_id: int, titulo: str, conteudo: str):
        self.conexao.execute(
            "UPDATE notas SET titulo = ?, conteudo = ?, atualizada_em = ? WHERE id = ?",
            (
                titulo.strip() or "Sem título",
                conteudo,
                datetime.now().isoformat(timespec="seconds"),
                nota_id,
            ),
        )
        self.conexao.commit()

    def excluir_nota(self, nota_id: int):
        self.conexao.execute("DELETE FROM notas WHERE id = ?", (nota_id,))
        self.conexao.commit()

    # ---------- Flashcards ----------
    def listar_flashcards(self):
        return self.conexao.execute(
            "SELECT * FROM flashcards ORDER BY erros DESC, id"
        ).fetchall()

    def criar_flashcard(self, pergunta: str, resposta: str):
        self.conexao.execute(
            "INSERT INTO flashcards (pergunta, resposta, criado_em) VALUES (?, ?, ?)",
            (
                pergunta.strip(),
                resposta.strip(),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        self.conexao.commit()

    def registrar_resposta(self, cartao_id: int, acertou: bool):
        coluna = "acertos" if acertou else "erros"
        self.conexao.execute(
            f"UPDATE flashcards SET {coluna} = {coluna} + 1 WHERE id = ?",
            (cartao_id,),
        )
        self.conexao.commit()

    def excluir_flashcard(self, cartao_id: int):
        self.conexao.execute("DELETE FROM flashcards WHERE id = ?", (cartao_id,))
        self.conexao.commit()

    # ---------- Calendário / eventos ----------
    def listar_eventos_do_dia(self, dia: date):
        return self.conexao.execute(
            "SELECT * FROM eventos WHERE dia = ? ORDER BY hora, id",
            (dia.isoformat(),),
        ).fetchall()

    def dias_com_evento(self, ano: int, mes: int) -> set[int]:
        linhas = self.conexao.execute(
            "SELECT DISTINCT dia FROM eventos WHERE dia LIKE ?",
            (f"{ano:04d}-{mes:02d}-%",),
        ).fetchall()
        return {int(linha[0][-2:]) for linha in linhas}

    def criar_evento(self, titulo: str, dia: date, hora: str = ""):
        self.conexao.execute(
            "INSERT INTO eventos (titulo, dia, hora) VALUES (?, ?, ?)",
            (titulo.strip(), dia.isoformat(), hora.strip()),
        )
        self.conexao.commit()

    def excluir_evento(self, evento_id: int):
        self.conexao.execute("DELETE FROM eventos WHERE id = ?", (evento_id,))
        self.conexao.commit()

    def proximos_eventos(self, limite: int = 5):
        return self.conexao.execute(
            "SELECT * FROM eventos WHERE dia >= ? ORDER BY dia, hora LIMIT ?",
            (date.today().isoformat(), limite),
        ).fetchall()


    # ---------- Configurações (ex.: provedor e API key da IA) ----------
    def obter_config(self, chave: str, padrao: str = "") -> str:
        linha = self.conexao.execute(
            "SELECT valor FROM config WHERE chave = ?", (chave,)
        ).fetchone()
        return linha[0] if linha else padrao

    def salvar_config(self, chave: str, valor: str):
        self.conexao.execute(
            "INSERT INTO config (chave, valor) VALUES (?, ?)"
            " ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, valor),
        )
        self.conexao.commit()

    # ---------- Tema (claro / escuro / sistema) ----------
    def obter_tema(self) -> str:
        from app.tema import CHAVE, PADRAO, normalizar

        return normalizar(self.obter_config(CHAVE, PADRAO))

    def salvar_tema(self, tema: str) -> str:
        from app.tema import CHAVE, normalizar

        tema = normalizar(tema)
        self.salvar_config(CHAVE, tema)
        return tema


    # ---------- Notificações / lembretes ----------
    def notificacoes_ativas(self) -> bool:
        from app.notificacoes import CHAVE_ATIVAS

        return self.obter_config(CHAVE_ATIVAS, "1") != "0"

    def salvar_notificacoes_ativas(self, ativas: bool):
        from app.notificacoes import CHAVE_ATIVAS

        self.salvar_config(CHAVE_ATIVAS, "1" if ativas else "0")

    def lembretes_vencidos(self, agora: datetime | None = None) -> list[dict]:
        """Tarefas/compromissos com horário já chegado e ainda não avisados."""
        agora = agora or datetime.now()
        vencidos = []
        for tarefa in self.conexao.execute(
            "SELECT * FROM tarefas WHERE feita = 0 AND notificado = 0"
            " AND lembrete != '' AND lembrete <= ? ORDER BY lembrete",
            (agora.isoformat(timespec="minutes"),),
        ).fetchall():
            vencidos.append(
                {
                    "tipo": "tarefa",
                    "id": tarefa["id"],
                    "titulo": f"🔔 Tarefa: {tarefa['titulo']}",
                    "quando": tarefa["lembrete"],
                }
            )
        for evento in self.conexao.execute(
            "SELECT * FROM eventos WHERE notificado = 0 AND dia <= ?"
            " ORDER BY dia, hora",
            (agora.date().isoformat(),),
        ).fetchall():
            hora = evento["hora"] or "09:00"
            try:
                quando = datetime.fromisoformat(f"{evento['dia']}T{hora}")
            except ValueError:
                continue
            if quando <= agora:
                vencidos.append(
                    {
                        "tipo": "evento",
                        "id": evento["id"],
                        "titulo": f"📅 Compromisso: {evento['titulo']}",
                        "quando": quando.isoformat(timespec="minutes"),
                    }
                )
        return vencidos

    def marcar_notificado(self, tipo: str, item_id: int):
        tabela = "tarefas" if tipo == "tarefa" else "eventos"
        self.conexao.execute(
            f"UPDATE {tabela} SET notificado = 1 WHERE id = ?", (item_id,)
        )
        self.conexao.commit()


    # ---------- Objetivos (curto / médio / longo prazo) ----------
    PRAZOS = ("curto", "medio", "longo")

    def listar_objetivos(self, prazo: str | None = None):
        if prazo in self.PRAZOS:
            return self.conexao.execute(
                "SELECT * FROM objetivos WHERE prazo = ?"
                " ORDER BY concluido, id DESC",
                (prazo,),
            ).fetchall()
        return self.conexao.execute(
            "SELECT * FROM objetivos ORDER BY concluido, id DESC"
        ).fetchall()

    def criar_objetivo(self, titulo: str, prazo: str = "curto"):
        prazo = prazo if prazo in self.PRAZOS else "curto"
        self.conexao.execute(
            "INSERT INTO objetivos (titulo, prazo, criado_em) VALUES (?, ?, ?)",
            (
                titulo.strip(),
                prazo,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        self.conexao.commit()

    def alternar_objetivo(self, objetivo_id: int, concluido: bool):
        self.conexao.execute(
            "UPDATE objetivos SET concluido = ? WHERE id = ?",
            (1 if concluido else 0, objetivo_id),
        )
        self.conexao.commit()

    def excluir_objetivo(self, objetivo_id: int):
        self.conexao.execute(
            "DELETE FROM objetivos WHERE id = ?", (objetivo_id,)
        )
        self.conexao.commit()
