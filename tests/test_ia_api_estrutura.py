"""Estrutura das chamadas de IA, espelhando as APIs reais.

Cada teste monta a requisição EXATAMENTE como o app monta (mesma
URL, cabeçalhos e corpo JSON) e responde com um payload fiel ao que
Gemini/GPT/Groq/xAI devolvem de verdade — incluindo os corpos de
erro reais. É isso que separa "erro de modelo" de "erro de
estrutura/chave": por exemplo, o Gemini responde chave inválida com
HTTP 400 + reason API_KEY_INVALID, e modelo aposentado com 404 +
status NOT_FOUND; os dois têm que virar mensagens diferentes.

Nenhuma chamada sai para a rede: urllib.request.urlopen é simulado
e a requisição capturada é conferida campo a campo.
"""

import http.client
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app import ia  # noqa: E402

CHAVES = {
    "gemini": "AIzaChaveDeTesteComTamanhoSuficiente123",
    "gpt": "sk-chave-de-teste-com-tamanho-suficiente",
    "groq": "gsk_chave_de_teste_com_tamanho_suficiente",
    "grok": "xai-chave-de-teste-com-tamanho-suficiente",
}


class RespostaFake:
    """Resposta HTTP simulada com corpo JSON fiel à API."""

    def __init__(self, payload):
        self._corpo = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._corpo


def capturar(payload):
    """urlopen simulado que guarda a requisição montada pelo app."""
    capturado = {}

    def urlopen(requisicao, timeout=None):
        capturado["url"] = requisicao.full_url
        capturado["metodo"] = requisicao.get_method()
        capturado["timeout"] = timeout
        capturado["cabecalhos"] = {
            nome.lower(): valor
            for nome, valor in requisicao.headers.items()}
        corpo = requisicao.data
        capturado["corpo"] = json.loads(corpo) if corpo else None
        return RespostaFake(payload)

    return capturado, urlopen


def erro_http(codigo, payload):
    return urllib.error.HTTPError(
        "https://exemplo.invalid", codigo, "erro", {},
        io.BytesIO(json.dumps(payload).encode("utf-8")))


# ------------------------------------------------- respostas fiéis (ok)

def resposta_gemini(texto="Olá!"):
    return {
        "candidates": [{
            "content": {"parts": [{"text": texto}], "role": "model"},
            "finishReason": "STOP",
            "index": 0,
        }],
        "usageMetadata": {
            "promptTokenCount": 5, "candidatesTokenCount": 3,
            "totalTokenCount": 8,
        },
        "modelVersion": "gemini-3.8-flash",
        "responseId": "abc123",
    }


def resposta_compativel(modelo, texto="Olá!"):
    # GPT, Groq e Grok/xAI respondem neste mesmo formato OpenAI.
    return {
        "id": "chatcmpl-abc123",
        "object": "chat.completion",
        "created": 1766400000,
        "model": modelo,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": texto},
            "finish_reason": "stop",
        }],
        "usage": {
            "prompt_tokens": 5, "completion_tokens": 3,
            "total_tokens": 8,
        },
    }


class TestEstruturaRequisicao(unittest.TestCase):
    def test_gemini_requisicao(self):
        capturado, urlopen = capturar(resposta_gemini())
        with patch("urllib.request.urlopen", urlopen):
            texto = ia.perguntar("gemini", CHAVES["gemini"], "oi")
        self.assertEqual(texto, "Olá!")
        self.assertEqual(
            capturado["url"],
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-3.8-flash:generateContent")
        self.assertEqual(capturado["metodo"], "POST")
        # Chave no cabeçalho próprio, nunca na URL nem em Authorization.
        self.assertEqual(capturado["cabecalhos"]["x-goog-api-key"],
                         CHAVES["gemini"])
        self.assertNotIn("authorization", capturado["cabecalhos"])
        self.assertNotIn(CHAVES["gemini"], capturado["url"])
        self.assertEqual(capturado["cabecalhos"]["content-type"],
                         "application/json")
        # Sem UA próprio o Groq/Cloudflare bloqueia com 403.
        self.assertTrue(
            capturado["cabecalhos"]["user-agent"].startswith("MeuDia/"))
        self.assertEqual(
            capturado["corpo"],
            {"contents": [{"parts": [{"text": "oi"}]}]})

    def test_compativeis_requisicao(self):
        esperado = {
            "gpt": ("https://api.openai.com/v1/chat/completions",
                    "gpt-6-luna"),
            "groq": ("https://api.groq.com/openai/v1/chat/completions",
                     "openai/gpt-oss-20b"),
            "grok": ("https://api.x.ai/v1/chat/completions",
                     "grok-4.3"),
        }
        for provedor, (url, modelo) in esperado.items():
            with self.subTest(provedor=provedor):
                capturado, urlopen = capturar(
                    resposta_compativel(modelo))
                with patch("urllib.request.urlopen", urlopen):
                    texto = ia.perguntar(
                        provedor, CHAVES[provedor], "oi")
                self.assertEqual(texto, "Olá!")
                self.assertEqual(capturado["url"], url)
                self.assertEqual(capturado["metodo"], "POST")
                self.assertEqual(
                    capturado["cabecalhos"]["authorization"],
                    f"Bearer {CHAVES[provedor]}")
                self.assertNotIn(CHAVES[provedor], capturado["url"])
                self.assertTrue(capturado["cabecalhos"]["user-agent"]
                                .startswith("MeuDia/"))
                self.assertEqual(capturado["corpo"], {
                    "model": modelo,
                    "messages": [{"role": "user", "content": "oi"}],
                })

    def test_modelo_editado_vai_na_requisicao(self):
        capturado, urlopen = capturar(
            resposta_compativel("llama-3.3-70b-versatile"))
        with patch("urllib.request.urlopen", urlopen):
            ia.perguntar("groq", CHAVES["groq"], "oi",
                         modelo="llama-3.3-70b-versatile")
        self.assertEqual(capturado["corpo"]["model"],
                         "llama-3.3-70b-versatile")

    def test_chave_colada_com_sujeira_e_limpa_antes_do_cabecalho(self):
        capturado, urlopen = capturar(resposta_gemini())
        suja = f'  "{CHAVES["gemini"][:20]}\n{CHAVES["gemini"][20:]}"  '
        with patch("urllib.request.urlopen", urlopen):
            ia.perguntar("gemini", suja, "oi")
        self.assertEqual(capturado["cabecalhos"]["x-goog-api-key"],
                         CHAVES["gemini"])

    def test_queda_de_conexao_tenta_mais_uma_vez(self):
        # Groq/Cloudflare às vezes corta a conexão sem responder.
        with patch("urllib.request.urlopen",
                   side_effect=[http.client.RemoteDisconnected(
                       "fechou"),
                       RespostaFake(resposta_compativel(
                           "openai/gpt-oss-20b"))]) as urlopen:
            texto = ia.perguntar("groq", CHAVES["groq"], "oi")
        self.assertEqual(texto, "Olá!")
        self.assertEqual(urlopen.call_count, 2)

    def test_timeout_vai_para_o_urlopen(self):
        capturado, urlopen = capturar(resposta_gemini())
        with patch("urllib.request.urlopen", urlopen):
            ia.perguntar("gemini", CHAVES["gemini"], "oi")
        self.assertEqual(capturado["timeout"], ia.TIMEOUT_SEGUNDOS)


class TestEstruturaResposta(unittest.TestCase):
    def test_gemini_varias_partes_sem_pensamento(self):
        payload = resposta_gemini()
        payload["candidates"][0]["content"]["parts"] = [
            {"text": "raciocínio interno", "thought": True},
            {"text": "Parte 1. "},
            {"text": "Parte 2."},
        ]
        _, urlopen = capturar(payload)
        with patch("urllib.request.urlopen", urlopen):
            self.assertEqual(
                ia.perguntar("gemini", CHAVES["gemini"], "oi"),
                "Parte 1. Parte 2.")

    def test_compativel_conteudo_em_partes(self):
        payload = resposta_compativel("gpt-6-luna")
        payload["choices"][0]["message"]["content"] = [
            {"type": "text", "text": "Oi, "},
            {"type": "text", "text": "tudo bem?"},
        ]
        _, urlopen = capturar(payload)
        with patch("urllib.request.urlopen", urlopen):
            self.assertEqual(
                ia.perguntar("gpt", CHAVES["gpt"], "oi"),
                "Oi, tudo bem?")

    def test_gemini_bloqueado_e_vazio(self):
        bloqueado = {"promptFeedback": {"blockReason": "SAFETY"}}
        _, urlopen = capturar(bloqueado)
        with patch("urllib.request.urlopen", urlopen):
            with self.assertRaises(ia.ErroIA) as ctx:
                ia.perguntar("gemini", CHAVES["gemini"], "oi")
        self.assertIn("bloqueou", str(ctx.exception))

        vazio = resposta_gemini("")
        _, urlopen = capturar(vazio)
        with patch("urllib.request.urlopen", urlopen):
            with self.assertRaises(ia.ErroIA):
                ia.perguntar("gemini", CHAVES["gemini"], "oi")

    def test_estrutura_inesperada_nao_quebra_nem_vaza_json(self):
        for provedor, payload in (
                ("gemini", {"candidates": []}),
                ("gpt", {"choices": []}),
                ("groq", {"erro": "formato outro"}),
                ("grok", {"choices": [{"message": {}}]})):
            with self.subTest(provedor=provedor):
                _, urlopen = capturar(payload)
                with patch("urllib.request.urlopen", urlopen):
                    with self.assertRaises(ia.ErroIA) as ctx:
                        ia.perguntar(provedor, CHAVES[provedor], "oi")
                self.assertNotIn("{", str(ctx.exception))
                self.assertNotIn(CHAVES[provedor], str(ctx.exception))


# ------------------------------------------------ erros fiéis das APIs

def erro_gemini(codigo, status, mensagem, reason=None):
    erro = {"code": codigo, "message": mensagem, "status": status}
    if reason:
        erro["details"] = [{
            "@type": "type.googleapis.com/google.rpc.ErrorInfo",
            "reason": reason,
            "domain": "googleapis.com",
        }]
    return {"error": erro}


def erro_compativel(mensagem, tipo, codigo):
    return {"error": {"message": mensagem, "type": tipo,
                      "param": None, "code": codigo}}


class TestErrosClassificados(unittest.TestCase):
    """Erro de chave × modelo × cota × permissão: mensagens distintas,
    nunca o JSON/mensagem crua da API, nunca a chave."""

    def _mensagem(self, provedor, codigo, payload, modelo=None):
        with patch("urllib.request.urlopen",
                   side_effect=erro_http(codigo, payload)):
            with self.assertRaises(ia.ErroIA) as ctx:
                ia.perguntar(provedor, CHAVES[provedor], "oi",
                             modelo=modelo)
        mensagem = str(ctx.exception)
        self.assertNotIn("{", mensagem)
        self.assertNotIn(CHAVES[provedor], mensagem)
        return mensagem

    def test_gemini_chave_invalida_e_400_mas_fala_da_chave(self):
        # O caso real: AI Studio com chave errada/incompleta.
        mensagem = self._mensagem("gemini", 400, erro_gemini(
            400, "INVALID_ARGUMENT",
            "API key not valid. Please pass a valid API key.",
            reason="API_KEY_INVALID"))
        self.assertIn("recusou a chave", mensagem)
        self.assertIn("Google AI Studio", mensagem)
        self.assertNotIn("API key not valid", mensagem)

    def test_gemini_modelo_aposentado_404(self):
        mensagem = self._mensagem("gemini", 404, erro_gemini(
            404, "NOT_FOUND",
            "models/modelo-velho is not found for API version v1beta, "
            "or is not supported for generateContent."),
            modelo="modelo-velho")
        self.assertIn("modelo-velho", mensagem)
        self.assertIn("não foi encontrado", mensagem)
        self.assertIn("gemini-3.8-flash", mensagem)

    def test_gemini_cota_e_permissao(self):
        cota = self._mensagem("gemini", 429, erro_gemini(
            429, "RESOURCE_EXHAUSTED",
            "You exceeded your current quota, please check your plan "
            "and billing details."))
        self.assertIn("sem cota", cota)
        permissao = self._mensagem("gemini", 403, erro_gemini(
            403, "PERMISSION_DENIED",
            "The caller does not have permission"))
        self.assertIn("negou o acesso", permissao)

    def test_compativeis_chave_modelo_cota(self):
        casos = [
            ("gpt", 401, erro_compativel(
                "Incorrect API key provided: sk-***.",
                "invalid_request_error", "invalid_api_key"),
             "recusou a chave"),
            ("gpt", 404, erro_compativel(
                "The model `modelo-velho` does not exist or you do "
                "not have access to it.",
                "invalid_request_error", "model_not_found"),
             "não foi encontrado"),
            ("gpt", 429, erro_compativel(
                "You exceeded your current quota, please check your "
                "plan and billing details.",
                "insufficient_quota", "insufficient_quota"),
             "sem cota"),
            ("groq", 401, erro_compativel(
                "Invalid API Key", "invalid_request_error",
                "invalid_api_key"),
             "recusou a chave"),
            ("groq", 400, erro_compativel(
                "The model `llama3-8b-8192` has been decommissioned "
                "and is no longer supported.",
                "invalid_request_error", "model_decommissioned"),
             "não foi encontrado"),
            ("grok", 401, erro_compativel(
                "Incorrect API key provided.",
                "invalid_request_error", "invalid_api_key"),
             "recusou a chave"),
            ("grok", 404, erro_compativel(
                "The model modelo-velho does not exist.",
                "invalid_request_error", "model_not_found"),
             "não foi encontrado"),
        ]
        for provedor, codigo, payload, trecho in casos:
            with self.subTest(provedor=provedor, codigo=codigo):
                mensagem = self._mensagem(
                    provedor, codigo, payload,
                    modelo="modelo-velho" if codigo == 404 else None)
                self.assertIn(trecho, mensagem)
                self.assertNotIn("Incorrect API key", mensagem)
                self.assertNotIn("decommissioned", mensagem)

    def test_limite_de_chamadas_e_servico_fora(self):
        limite = self._mensagem("groq", 429, erro_compativel(
            "Rate limit reached for model openai/gpt-oss-20b.",
            "tokens", "rate_limit_exceeded"))
        self.assertIn("Limite de uso", limite)
        fora = self._mensagem("grok", 503, erro_compativel(
            "Service unavailable", "server_error", None))
        self.assertIn("problema", fora)


class TestListarModelos(unittest.TestCase):
    def test_gemini_lista_so_quem_gera_texto(self):
        payload = {"models": [
            {"name": "models/gemini-3.8-flash",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/text-embedding-004",
             "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/gemini-3.8-pro",
             "supportedGenerationMethods": ["generateContent",
                                            "countTokens"]},
        ]}
        capturado, urlopen = capturar(payload)
        with patch("urllib.request.urlopen", urlopen):
            modelos = ia.listar_modelos("gemini", CHAVES["gemini"])
        self.assertEqual(modelos,
                         ["gemini-3.8-flash", "gemini-3.8-pro"])
        self.assertEqual(capturado["metodo"], "GET")
        self.assertIn("generativelanguage.googleapis.com/v1beta/models",
                      capturado["url"])
        self.assertEqual(capturado["cabecalhos"]["x-goog-api-key"],
                         CHAVES["gemini"])
        self.assertNotIn(CHAVES["gemini"], capturado["url"])

    def test_compativeis_lista_ids(self):
        esperado = {
            "gpt": "https://api.openai.com/v1/models",
            "groq": "https://api.groq.com/openai/v1/models",
            "grok": "https://api.x.ai/v1/models",
        }
        for provedor, url in esperado.items():
            with self.subTest(provedor=provedor):
                payload = {"object": "list", "data": [
                    {"id": "modelo-b", "object": "model"},
                    {"id": "modelo-a", "object": "model"},
                ]}
                capturado, urlopen = capturar(payload)
                with patch("urllib.request.urlopen", urlopen):
                    modelos = ia.listar_modelos(
                        provedor, CHAVES[provedor])
                self.assertEqual(modelos, ["modelo-a", "modelo-b"])
                self.assertEqual(capturado["url"], url)
                self.assertEqual(
                    capturado["cabecalhos"]["authorization"],
                    f"Bearer {CHAVES[provedor]}")

    def test_listar_com_chave_invalida_erro_claro(self):
        with patch("urllib.request.urlopen", side_effect=erro_http(
                400, erro_gemini(400, "INVALID_ARGUMENT",
                                 "API key not valid.",
                                 reason="API_KEY_INVALID"))):
            with self.assertRaises(ia.ErroIA) as ctx:
                ia.listar_modelos("gemini", CHAVES["gemini"])
        self.assertIn("recusou a chave", str(ctx.exception))


class TestTestarConexao(unittest.TestCase):
    def test_sucesso_diz_provedor_e_modelo(self):
        _, urlopen = capturar(resposta_compativel(
            "openai/gpt-oss-20b", "OK"))
        with patch("urllib.request.urlopen", urlopen):
            mensagem = ia.testar_conexao("groq", CHAVES["groq"])
        self.assertIn("Conexão funcionando", mensagem)
        self.assertIn("Groq", mensagem)
        self.assertIn("openai/gpt-oss-20b", mensagem)

    def test_falha_sobe_erro_classificado(self):
        with patch("urllib.request.urlopen", side_effect=erro_http(
                401, erro_compativel("Invalid API Key",
                                     "invalid_request_error",
                                     "invalid_api_key"))):
            with self.assertRaises(ia.ErroIA) as ctx:
                ia.testar_conexao("groq", CHAVES["groq"])
        self.assertIn("recusou a chave", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
