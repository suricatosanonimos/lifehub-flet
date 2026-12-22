"""Friendly .meudia backup file: export/import, password, preview,
legacy JSON compatibility and the gentle 30-day reminder."""

import os
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from io import BytesIO

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import backup  # noqa: E402
from app.db import Banco  # noqa: E402


class BaseBackup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "a.db"))
        self.banco.criar_tarefa("Comprar pão")
        self.banco.criar_tarefa("Estudar Flet")

    def tearDown(self):
        self.tmp.cleanup()

    def outro_banco(self):
        return Banco(os.path.join(self.tmp.name, "b.db"))


class TestArquivoMeudia(BaseBackup):
    def test_nome_amigavel_com_data(self):
        nome = backup.nome_arquivo_backup(datetime(2026, 12, 22))
        self.assertEqual(nome, "meu-dia-backup-2026-12-22.meudia")

    def test_exportar_e_importar_mesclar(self):
        dados = backup.exportar_arquivo(self.banco)
        self.assertTrue(zipfile.is_zipfile(BytesIO(dados)))
        outro = self.outro_banco()
        previa = backup.previa(outro, dados)
        self.assertEqual(dict(previa["itens"])["tarefas"], 2)
        self.assertTrue(previa["exportado_em"])
        contagem = backup.importar(outro, previa["pacote"], "mesclar")
        self.assertEqual(contagem["tarefas"], 2)
        # Merging again does not duplicate.
        backup.importar(outro, previa["pacote"], "mesclar")
        self.assertEqual(
            outro.conexao.execute(
                "SELECT COUNT(*) FROM tarefas").fetchone()[0], 2)

    def test_importar_substituir(self):
        dados = backup.exportar_arquivo(self.banco)
        outro = self.outro_banco()
        outro.criar_tarefa("Apagar na substituição")
        previa = backup.previa(outro, dados)
        backup.importar(outro, previa["pacote"], "substituir")
        titulos = [linha[0] for linha in outro.conexao.execute(
            "SELECT titulo FROM tarefas ORDER BY titulo")]
        self.assertEqual(titulos, ["Comprar pão", "Estudar Flet"])

    def test_json_antigo_continua_importando(self):
        texto = backup.exportar_json(self.banco)
        outro = self.outro_banco()
        previa = backup.previa(outro, texto.encode("utf-8"))
        self.assertEqual(dict(previa["itens"])["tarefas"], 2)
        backup.importar(outro, previa["pacote"], "mesclar")
        self.assertEqual(
            outro.conexao.execute(
                "SELECT COUNT(*) FROM tarefas").fetchone()[0], 2)

    def test_arquivo_errado_e_recusado_sem_tocar(self):
        outro = self.outro_banco()
        outro.criar_tarefa("Fica")
        for lixo in (b"", b"oi", b"PK\x03\x04lixo", b'{"a": 1}'):
            with self.assertRaises(ValueError):
                backup.previa(outro, lixo)
        self.assertEqual(
            outro.conexao.execute(
                "SELECT COUNT(*) FROM tarefas").fetchone()[0], 1)


class TestBackupComSenha(BaseBackup):
    def test_senha_certa_abre_errada_nao(self):
        dados = backup.exportar_arquivo(self.banco, senha="segredo1")
        # The plain data is not readable inside the file.
        self.assertNotIn("Comprar pão".encode(), dados)
        with self.assertRaises(backup.SenhaNecessaria):
            backup.previa(self.outro_banco(), dados)
        with self.assertRaises(ValueError):
            backup.previa(self.outro_banco(), dados, senha="errada")
        previa = backup.previa(self.outro_banco(), dados,
                               senha="segredo1")
        self.assertEqual(dict(previa["itens"])["tarefas"], 2)


class TestLembreteBackup(BaseBackup):
    def test_sem_dados_nao_lembra(self):
        vazio = self.outro_banco()
        self.assertFalse(backup.deve_lembrar_backup(vazio))

    def test_com_dados_e_sem_backup_lembra(self):
        self.assertTrue(backup.deve_lembrar_backup(self.banco))

    def test_backup_recente_nao_lembra_e_antigo_lembra(self):
        hoje = datetime(2026, 12, 22)
        backup.registrar_backup_feito(self.banco, hoje)
        self.assertFalse(backup.deve_lembrar_backup(self.banco, hoje))
        self.assertTrue(backup.deve_lembrar_backup(
            self.banco, hoje + timedelta(days=31)))

    def test_dispensar_adia_um_mes(self):
        hoje = datetime(2026, 12, 22)
        backup.dispensar_lembrete(self.banco, hoje)
        self.assertFalse(backup.deve_lembrar_backup(self.banco, hoje))
        self.assertTrue(backup.deve_lembrar_backup(
            self.banco, hoje + timedelta(days=31)))

    def test_chaves_do_lembrete_fora_do_backup(self):
        backup.registrar_backup_feito(self.banco)
        pacote = backup.exportar(self.banco)
        chaves = {linha["chave"] for linha in pacote["dados"]["config"]}
        self.assertNotIn(backup.CHAVE_ULTIMO_BACKUP, chaves)


if __name__ == "__main__":
    unittest.main()
