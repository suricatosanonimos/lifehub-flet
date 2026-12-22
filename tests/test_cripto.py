"""Criptografia local, PIN, cache, splash/onboarding/Sobre e build.

Cobre: AES-256-GCM (vetores NIST), banco cifrado (abrir, gravar,
chave errada, migração com rollback), API key cifrada, PIN
(ativar/trocar/desativar/esquecer=apagar), cache TTL/invalidação,
clima com TTL, tour das abas, tela Sobre/Privacidade, permissões e
splash no pyproject, ícone/LICENSE.
"""

import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import tomllib
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import flet as ft  # noqa: E402

from app import backup, clima, cripto, seguranca, telas  # noqa: E402
from app.cache import CacheTTL  # noqa: E402
from app.db import Banco  # noqa: E402
from app.layout import EstadoApp  # noqa: E402

RAIZ = os.path.join(os.path.dirname(__file__), "..")


def arvore(controle):
    yield controle
    for atributo in ("controls", "content"):
        filho = getattr(controle, atributo, None)
        if isinstance(filho, (list, tuple)):
            for item in filho:
                yield from arvore(item)
        elif filho is not None and atributo == "content" and \
                not isinstance(filho, (str, int, float)):
            yield from arvore(filho)


def textos(tela):
    return [c.value for c in arvore(tela)
            if isinstance(c, ft.Text) and c.value]


class TestAesGcm(unittest.TestCase):
    # Vetores NIST/McGrew-Viega (AES-256, IV 96 bits), conferidos
    # também contra a biblioteca `cryptography` fora do app.
    VETORES = [
        (bytes(32), bytes(12), b"", b"",
         "530f8afbc74536b9a963b4f1c4cb738b"),
        (bytes(32), bytes(12), bytes(16), b"",
         "cea7403d4d606b6e074ec5d3baf39d18"
         "d0d1c8a799996bf0265b98b5d48ab919"),
        (bytes(range(32)), bytes(range(12)),
         b"Meu Dia: tarefas e habitos!", b"mdia-teste",
         "0a67a33b818ca321ad35f6f9d48f191ea3b3a75c911936085714c4a916"
         "d52cbe5397fb7eb38a04bc82c236"),
    ]

    def test_vetores_nist(self):
        for chave, nonce, claro, aad, esperado in self.VETORES:
            saida = cripto._gcm(chave, nonce, claro, aad, True)
            self.assertEqual(saida.hex(), esperado)
            self.assertEqual(
                cripto._gcm(chave, nonce, saida[:-16], aad, False,
                            saida[-16:]), claro)

    def test_envelope_roundtrip_e_nonce_novo(self):
        chave = cripto.gerar_chave()
        a = cripto.cifrar_bytes(chave, b"dados", cripto.CONTEXTO_BANCO)
        b = cripto.cifrar_bytes(chave, b"dados", cripto.CONTEXTO_BANCO)
        self.assertNotEqual(a, b)  # nonce aleatório a cada gravação
        self.assertEqual(
            cripto.decifrar_bytes(chave, a, cripto.CONTEXTO_BANCO),
            b"dados")

    def test_chave_errada_adulterado_e_contexto_falham(self):
        chave = cripto.gerar_chave()
        envelope = cripto.cifrar_bytes(chave, b"segredo",
                                       cripto.CONTEXTO_BANCO)
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.decifrar_bytes(cripto.gerar_chave(), envelope,
                                  cripto.CONTEXTO_BANCO)
        adulterado = envelope[:-1] + bytes([envelope[-1] ^ 1])
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.decifrar_bytes(chave, adulterado,
                                  cripto.CONTEXTO_BANCO)
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.decifrar_bytes(chave, envelope, cripto.CONTEXTO_IA)
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.decifrar_bytes(chave, b"lixo", cripto.CONTEXTO_BANCO)

    def test_segredo_texto(self):
        chave = cripto.gerar_chave()
        guardado = cripto.cifrar_segredo(chave, "chave-de-teste")
        self.assertTrue(guardado.startswith(cripto.PREFIXO_SEGREDO))
        self.assertNotIn("chave-de-teste", guardado)
        self.assertEqual(cripto.decifrar_segredo(chave, guardado),
                         "chave-de-teste")
        self.assertEqual(cripto.decifrar_segredo(chave, ""), "")
        # Texto antigo em claro passa (migração regrava cifrado).
        self.assertEqual(cripto.decifrar_segredo(chave, "antiga"),
                         "antiga")
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.decifrar_segredo(cripto.gerar_chave(), guardado)


class TestChaveArquivo(unittest.TestCase):
    def test_cria_0600_e_reusa(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = cripto.ChaveArquivo(tmp)
            chave = arquivo.obter_ou_criar()
            self.assertEqual(len(chave), 32)
            self.assertEqual(arquivo.obter_ou_criar(), chave)
            if os.name == "posix":
                modo = os.stat(arquivo.caminho).st_mode & 0o777
                self.assertEqual(modo, 0o600)

    def test_registro_roundtrip_e_legado(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = cripto.ChaveArquivo(tmp)
            registro = cripto.registro_sem_pin(cripto.gerar_chave())
            arquivo.gravar_registro(registro)
            self.assertEqual(arquivo.ler_registro(), registro)
            # Formato antigo: só a chave em base64.
            chave = cripto.gerar_chave()
            with open(arquivo.caminho, "w") as f:
                f.write(cripto.chave_para_texto(chave))
            legado = arquivo.ler_registro()
            self.assertFalse(cripto.registro_protegido(legado))
            self.assertEqual(cripto.abrir_registro(legado), chave)


class TestPin(unittest.TestCase):
    def test_ativar_abrir_errar_desativar(self):
        chave = cripto.gerar_chave()
        registro = cripto.registro_com_pin(chave, "1234")
        self.assertTrue(cripto.registro_protegido(registro))
        self.assertGreaterEqual(registro["iteracoes"], 600_000)
        self.assertNotIn(cripto.chave_para_texto(chave),
                         json.dumps(registro))
        self.assertEqual(cripto.abrir_registro(registro, "1234"), chave)
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.abrir_registro(registro, "9999")
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.abrir_registro(registro, None)
        sem = seguranca.trocar_protecao(registro, chave, "1234", None)
        self.assertEqual(cripto.abrir_registro(sem), chave)

    def test_trocar_exige_pin_atual(self):
        chave = cripto.gerar_chave()
        registro = cripto.registro_com_pin(chave, "1234")
        with self.assertRaises(cripto.ErroCriptografia):
            seguranca.trocar_protecao(registro, chave, "0000", "5678")
        novo = seguranca.trocar_protecao(registro, chave, "1234", "5678")
        self.assertEqual(cripto.abrir_registro(novo, "5678"), chave)
        with self.assertRaises(cripto.ErroCriptografia):
            cripto.abrir_registro(novo, "1234")

    def test_validar_pin_e_atraso(self):
        for invalido in ("", "12", "abcd", "1234567890123", "12 34"):
            with self.assertRaises(ValueError):
                cripto.validar_pin(invalido)
        self.assertEqual(cripto.validar_pin(" 123456 "), "123456")
        self.assertEqual(cripto.atraso_bloqueio(4), 0)
        self.assertEqual(cripto.atraso_bloqueio(5), 30)
        self.assertEqual(cripto.atraso_bloqueio(6), 60)
        self.assertEqual(cripto.atraso_bloqueio(99), 300)

    def test_apagar_dados_locais(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = os.path.join(tmp, "lifehub.db")
            chave = cripto.gerar_chave()
            banco = Banco(caminho, chave=chave)
            banco.criar_tarefa("Apagar depois")
            banco.fechar()
            cripto.ChaveArquivo(tmp).gravar_registro(
                cripto.registro_com_pin(chave, "1234"))
            apagados = seguranca.apagar_dados_locais(caminho)
            self.assertTrue(apagados)
            self.assertEqual(os.listdir(tmp), [])
            self.assertEqual(seguranca.apagar_dados_locais(caminho), [])


class TestBancoCifrado(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.tmp.name, "lifehub.db")
        self.chave = cripto.gerar_chave()

    def tearDown(self):
        self.tmp.cleanup()

    def test_novo_grava_e_reabre_sem_claro_no_disco(self):
        banco = Banco(self.caminho, chave=self.chave)
        banco.criar_tarefa("Comprar pão")
        banco.salvar_config("ia_chave_gemini", "segredo-teste")
        banco.fechar()
        self.assertEqual(os.listdir(self.tmp.name), ["lifehub.db.enc"])
        with open(self.caminho + ".enc", "rb") as f:
            bruto = f.read()
        self.assertNotIn("Comprar".encode(), bruto)
        self.assertNotIn(b"segredo-teste", bruto)
        self.assertNotIn(b"SQLite format 3", bruto)
        with self.assertRaises(sqlite3.DatabaseError):
            sqlite3.connect(self.caminho + ".enc").execute(
                "SELECT * FROM tarefas").fetchall()
        banco = Banco(self.caminho, chave=self.chave)
        self.assertEqual([t["titulo"] for t in banco.listar_tarefas()],
                         ["Comprar pão"])
        self.assertEqual(banco.obter_config("ia_chave_gemini"),
                         "segredo-teste")
        guardado = banco.conexao.execute(
            "SELECT valor FROM config WHERE chave='ia_chave_gemini'"
        ).fetchone()[0]
        self.assertTrue(guardado.startswith(cripto.PREFIXO_SEGREDO))
        banco.fechar()

    def test_chave_errada_nao_abre_nem_toca_no_arquivo(self):
        banco = Banco(self.caminho, chave=self.chave)
        banco.criar_tarefa("Protegida")
        banco.fechar()
        with open(self.caminho + ".enc", "rb") as f:
            antes = f.read()
        with self.assertRaises(cripto.ErroCriptografia):
            Banco(self.caminho, chave=cripto.gerar_chave())
        with open(self.caminho + ".enc", "rb") as f:
            self.assertEqual(f.read(), antes)
        banco = Banco(self.caminho, chave=self.chave)
        self.assertEqual(len(banco.listar_tarefas()), 1)
        banco.fechar()

    def test_migracao_do_claro_preserva_e_apaga_claro(self):
        banco = Banco(self.caminho)  # antigo, em claro
        banco.criar_tarefa("Antiga")
        banco.salvar_config("ia_chave", "legada-teste")
        banco.fechar()
        banco = Banco(self.caminho, chave=self.chave)
        self.assertEqual([t["titulo"] for t in banco.listar_tarefas()],
                         ["Antiga"])
        self.assertEqual(banco.obter_config("ia_chave"), "legada-teste")
        banco.fechar()
        self.assertEqual(os.listdir(self.tmp.name), ["lifehub.db.enc"])

    def test_migracao_com_falha_rollback_mantem_claro(self):
        banco = Banco(self.caminho)
        banco.criar_tarefa("Não perder")
        banco.fechar()
        with patch("app.db.cripto.cifrar_bytes",
                   side_effect=RuntimeError("falha simulada")):
            with self.assertRaises(RuntimeError):
                Banco(self.caminho, chave=self.chave)
        self.assertTrue(os.path.exists(self.caminho))
        self.assertFalse(os.path.exists(self.caminho + ".enc"))
        banco = Banco(self.caminho)  # claro continua legível
        self.assertEqual(len(banco.listar_tarefas()), 1)
        banco.fechar()
        # E a migração funciona na tentativa seguinte.
        banco = Banco(self.caminho, chave=self.chave)
        self.assertEqual(len(banco.listar_tarefas()), 1)
        banco.fechar()

    def test_escrita_persiste_sem_fechar(self):
        banco = Banco(self.caminho, chave=self.chave)
        banco.criar_tarefa("Persistir já")
        banco.sincronizar()
        outro = Banco(self.caminho, chave=self.chave)
        self.assertEqual(len(outro.listar_tarefas()), 1)
        outro.fechar()
        banco.fechar()

    def test_backup_sem_chave_e_importa_no_cifrado(self):
        banco = Banco(self.caminho, chave=self.chave)
        banco.criar_tarefa("No backup")
        banco.salvar_config("ia_chave_gpt", "nao-exportar")
        pacote = backup.exportar(banco)
        self.assertNotIn("nao-exportar", json.dumps(pacote))
        banco.fechar()
        outro_caminho = os.path.join(self.tmp.name, "outro.db")
        outro = Banco(outro_caminho, chave=cripto.gerar_chave())
        backup.importar(outro, pacote, "substituir")
        self.assertEqual(len(outro.listar_tarefas()), 1)
        outro.fechar()
        reaberto = Banco(outro_caminho, chave=outro._chave)
        self.assertEqual(len(reaberto.listar_tarefas()), 1)
        reaberto.fechar()


class TestCache(unittest.TestCase):
    def test_ttl_expira_e_invalida(self):
        agora = [1000.0]
        cache = CacheTTL(relogio=lambda: agora[0])
        chamadas = []
        produtor = lambda: chamadas.append(1) or len(chamadas)  # noqa: E731
        self.assertEqual(cache.obter("a", produtor, ttl=30), 1)
        self.assertEqual(cache.obter("a", produtor, ttl=30), 1)
        agora[0] += 31
        self.assertEqual(cache.obter("a", produtor, ttl=30), 2)
        cache.obter("listas:x", produtor, ttl=30)
        cache.invalidar("listas:")
        self.assertEqual(len(cache), 1)
        cache.invalidar()
        self.assertEqual(len(cache), 0)

    def test_lista_cacheada_invalida_ao_escrever(self):
        with tempfile.TemporaryDirectory() as tmp:
            banco = Banco(os.path.join(tmp, "t.db"))
            self.assertEqual(banco.listar_materias(), [])
            banco.criar_materia("Matemática")
            self.assertEqual(len(banco.listar_materias()), 1)
            banco.criar_tarefa("Hoje", prazo=datetime.now().date())
            self.assertEqual(len(banco.tarefas_do_dia()), 1)
            banco.fechar()

    def test_clima_ttl_sem_rede_e_cidade_trocada(self):
        with tempfile.TemporaryDirectory() as tmp:
            banco = Banco(os.path.join(tmp, "t.db"))
            banco.salvar_config(clima.CHAVE_CIDADE, "Ipiaú, BA")
            cache = {"cidade": "Ipiaú", "temperatura": 30,
                     "atualizado_em": datetime.now().isoformat(
                         timespec="minutes")}
            banco.salvar_config(clima.CHAVE_CACHE, json.dumps(cache))
            with patch.object(clima, "buscar_cidade",
                              side_effect=AssertionError("rede!")):
                self.assertEqual(clima.atualizar(banco)["temperatura"],
                                 30)
            velho = dict(cache, atualizado_em=(
                datetime.now() - timedelta(hours=2)).isoformat(
                    timespec="minutes"))
            self.assertFalse(clima.cache_fresco(velho, "Ipiaú, BA"))
            self.assertFalse(clima.cache_fresco(cache, "Jequié, BA"))
            banco.fechar()


class PaginaFalsa:
    def __init__(self):
        self.width, self.height = 390, 844
        self.web = True
        self.platform = None
        self.theme_mode = None
        self.services = []
        self.dialogos = []
        self.controls = []
        self.navigation_bar = None

    def show_dialog(self, dialogo):
        self.dialogos.append(dialogo)

    def pop_dialog(self):
        return self.dialogos.pop() if self.dialogos else None

    def update(self):
        pass

    def run_task(self, handler, *args, **kwargs):
        return asyncio.run(handler(*args, **kwargs))

    def add(self, *controles):
        self.controls.extend(controles)


class TestTelasEBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.banco = Banco(os.path.join(self.tmp.name, "t.db"))
        self.page = PaginaFalsa()

    def tearDown(self):
        self.banco.fechar()
        self.tmp.cleanup()

    def test_sobre_completo(self):
        tela = telas.tela_config_sobre(self.page, self.banco)
        junto = " ".join(textos(tela))
        for esperado in (f"Meu Dia {telas.VERSAO_APP}", "Dev Orbit Tech",
                         "@suricatos_anonimos", "Linktree",
                         "Política de privacidade", "Licença MIT"):
            self.assertIn(esperado, junto)
        urls = [c.url for c in arvore(tela)
                if isinstance(c, ft.OutlinedButton) and c.url]
        self.assertIn(telas.URL_GITHUB, urls)
        self.assertIn(telas.URL_INSTAGRAM, urls)
        self.assertIn(telas.URL_LINKTREE, urls)

    def test_privacidade_pin_tela(self):
        estado = EstadoApp()
        estado.seguranca = {"protegido": False,
                            "definir_pin": lambda a, n: None}
        tela = telas.tela_config_privacidade(
            self.page, self.banco, lambda: None, estado)
        junto = " ".join(textos(tela))
        self.assertIn("Bloqueio por PIN: desativado", junto)
        self.assertIn("esquecer o PIN", junto)

    def test_onboarding_tour_das_abas(self):
        estado = EstadoApp(onboarding_passo=1)
        tela = telas.tela_onboarding(self.page, self.banco, estado,
                                     lambda: None)
        junto = " ".join(textos(tela))
        for aba in ("Hoje", "Tarefas", "Estudar", "Vida", "Mais"):
            self.assertIn(aba, junto)
        self.assertEqual(telas.TOTAL_PASSOS_ONBOARDING, 4)

    def test_pyproject_splash_permissoes_versao(self):
        with open(os.path.join(RAIZ, "pyproject.toml"), "rb") as f:
            projeto = tomllib.load(f)
        self.assertEqual(projeto["project"]["version"],
                         telas.VERSAO_APP)
        self.assertIn("flet-secure-storage==1.1.4",
                      projeto["project"]["dependencies"])
        splash = projeto["tool"]["flet"]["splash"]
        self.assertEqual(splash["color"], "#F6F7FB")
        self.assertEqual(splash["dark_color"], "#14161C")
        permissoes = projeto["tool"]["flet"]["android"]["permission"]
        ativas = {k for k, v in permissoes.items() if v}
        self.assertEqual(ativas, {
            "android.permission.INTERNET",
            "android.permission.POST_NOTIFICATIONS",
            "android.permission.VIBRATE",
            "android.permission.RECEIVE_BOOT_COMPLETED",
            "android.permission.SCHEDULE_EXACT_ALARM",
        })
        self.assertFalse(
            permissoes["android.permission.ACCESS_FINE_LOCATION"])

    def test_icone_e_licenca(self):
        from PIL import Image
        # The app icon ships in the repo and is always checked. The store
        # graphics under docs/play-store/ are binary files uploaded through
        # the GitHub web UI (the snapshot push only carries UTF-8 text), so
        # they may be absent in CI: check their size when present, never
        # fail the suite just because they have not been uploaded yet.
        for caminho, tamanho, obrigatorio in (
                ("src/assets/icon.png", (1024, 1024), True),
                ("docs/play-store/icone-512.png", (512, 512), False),
                ("docs/play-store/icone-1024.png", (1024, 1024), False),
                ("docs/play-store/icone-appgallery-216.png", (216, 216),
                 False),
                ("docs/play-store/grafico-destaque-1024x500.png",
                 (1024, 500), False)):
            completo = os.path.join(RAIZ, caminho)
            if not obrigatorio and not os.path.exists(completo):
                continue
            with Image.open(completo) as img:
                self.assertEqual(img.size, tamanho, caminho)
        with open(os.path.join(RAIZ, "src/assets/icon.svg")) as f:
            svg = f.read()
        self.assertIn("<svg", svg)
        self.assertNotIn("base64", svg)  # vetor de verdade
        with open(os.path.join(RAIZ, "LICENSE")) as f:
            licenca = f.read()
        self.assertIn("MIT License", licenca)
        self.assertIn("Dev Orbit Tech", licenca)


class TestMainPin(unittest.TestCase):
    def test_bloqueio_pin_e_desbloqueio(self):
        import importlib
        app_main = importlib.import_module("main")
        with tempfile.TemporaryDirectory() as tmp:
            chave = cripto.gerar_chave()
            cripto.ChaveArquivo(tmp).gravar_registro(
                cripto.registro_com_pin(chave, "1234"))
            page = PaginaFalsa()
            with patch.dict(os.environ,
                            {"FLET_APP_STORAGE_DATA": tmp}):
                app_main.main(page)
                # Bloqueado: sem barra de navegação, pede PIN.
                self.assertIsNone(page.navigation_bar)
                junto = " ".join(textos(page.controls[-1]))
                self.assertIn("Digite seu PIN", junto)
                campo = next(c for c in arvore(page.controls[-1])
                             if isinstance(c, ft.TextField))
                campo.value = "1234"
                botao = next(c for c in arvore(page.controls[-1])
                             if isinstance(c, ft.FilledButton))
                botao.on_click(None)
                # Desbloqueou: aceite dos termos (primeira entrada).
                caixa = next(c for c in arvore(page.controls[-1])
                             if isinstance(c, ft.Checkbox))
                caixa.value = True
                caixa.on_change(type("E", (), {"control": caixa})())
                aceitar = next(c for c in arvore(page.controls[-1])
                               if isinstance(c, ft.FilledButton))
                aceitar.on_click(None)
                self.assertIsNotNone(page.navigation_bar)
                rotulos = [d.label
                           for d in page.navigation_bar.destinations]
                self.assertEqual(rotulos, ["Hoje", "Tarefas", "Estudar",
                                           "Vida", "Mais"])


class TestTermos(unittest.TestCase):
    def test_tela_aceite_exige_caixinha(self):
        page = PaginaFalsa()
        aceitou = []
        tela = telas.tela_aceite_termos(page, lambda: aceitou.append(1))
        junto = " ".join(textos(tela))
        for esperado in ("não rouba, não vende", "banco cifrado",
                         "sua própria", "sem GPS"):
            self.assertIn(esperado, junto)
        botao = next(c for c in arvore(tela)
                     if isinstance(c, ft.FilledButton))
        botao.on_click(None)
        self.assertEqual(aceitou, [])  # sem marcar, não aceita
        caixa = next(c for c in arvore(tela)
                     if isinstance(c, ft.Checkbox))
        caixa.value = True
        caixa.on_change(type("E", (), {"control": caixa})())
        botao.on_click(None)
        self.assertEqual(aceitou, [1])

    def test_termos_acessiveis_com_aceite_gravado(self):
        with tempfile.TemporaryDirectory() as tmp:
            banco = Banco(os.path.join(tmp, "t.db"))
            banco.salvar_config(telas.CHAVE_TERMOS_VERSAO,
                                telas.VERSAO_TERMOS)
            banco.salvar_config(telas.CHAVE_TERMOS_EM,
                                "2026-12-22T15:00:00")
            tela = telas.tela_termos(PaginaFalsa(), banco)
            junto = " ".join(textos(tela))
            self.assertIn("Você aceitou a versão", junto)
            self.assertIn("2026-12-22", junto)
            banco.fechar()


if __name__ == "__main__":
    unittest.main()
