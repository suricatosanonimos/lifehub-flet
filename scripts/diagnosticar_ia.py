#!/usr/bin/env python3
"""Diagnóstico da IA do Meu Dia: a chave e o modelo funcionam?

Testa, com uma chamada mínima de verdade, o provedor escolhido
(Gemini, GPT, Groq ou Grok) usando EXATAMENTE o mesmo código do app
(``src/app/ia.py``) — se aqui funciona e no app não, o problema está
na configuração salva no aparelho; se aqui falha, a mensagem diz se
é chave, modelo, cota ou rede. Quando a API permite, lista os
modelos liberados para a chave e avisa se o modelo testado está
entre eles (modelo aposentado é a causa clássica de "parou de
funcionar do nada").

A chave NUNCA é impressa, gravada nem aceita como argumento de linha
de comando (argumento fica no histórico do terminal). Ela vem de:

1. variável de ambiente do provedor (``GEMINI_API_KEY`` ou
   ``GOOGLE_API_KEY``, ``OPENAI_API_KEY``, ``GROQ_API_KEY``,
   ``XAI_API_KEY``) ou da genérica ``MEU_DIA_IA_CHAVE``;
2. ``--chave-env NOME_DA_VARIAVEL``, para apontar outra variável;
3. prompt oculto (não aparece na tela ao digitar/colar).

Exemplos::

    python3 scripts/diagnosticar_ia.py --provedor gemini
    GROQ_API_KEY=gsk_... python3 scripts/diagnosticar_ia.py -p groq
    python3 scripts/diagnosticar_ia.py -p grok --modelo grok-4.3
    python3 scripts/diagnosticar_ia.py -p gpt --sem-listar-modelos

Código de saída: 0 = conexão funcionando; 2 = não conectou (o
motivo sai explicado em pt-BR); 3 = uso errado do script.
"""

import argparse
import getpass
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "src"))

from app import ia  # noqa: E402

VARIAVEIS_AMBIENTE = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "gpt": ("OPENAI_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "grok": ("XAI_API_KEY",),
}
VARIAVEL_GENERICA = "MEU_DIA_IA_CHAVE"


def obter_chave(provedor: str, nome_variavel: str | None) -> tuple:
    """(chave, de_onde_veio) sem nunca imprimir o valor."""
    if nome_variavel:
        valor = os.environ.get(nome_variavel, "")
        return valor, f"variável de ambiente {nome_variavel}"
    for nome in (*VARIAVEIS_AMBIENTE[provedor], VARIAVEL_GENERICA):
        if os.environ.get(nome):
            return os.environ[nome], f"variável de ambiente {nome}"
    try:
        valor = getpass.getpass(
            f"Cole a chave do {ia.nome_provedor(provedor)} "
            "(não aparece na tela): ")
    except (EOFError, KeyboardInterrupt):
        return "", "prompt oculto (cancelado)"
    return valor, "prompt oculto"


def diagnosticar(provedor: str, chave_bruta: str, origem: str,
                 modelo: str | None, listar: bool,
                 limite_lista: int) -> int:
    info = ia.PROVEDORES[provedor]
    chave = ia.limpar_chave(chave_bruta)
    print(f"Provedor: {info['nome']}")
    print(f"Chave: recebida via {origem}; "
          f"{len(chave)} caracteres depois da limpeza"
          + (" (havia espaço/quebra/aspas junto — o app limpa isso "
             "ao salvar)" if chave != (chave_bruta or "") else "")
          + ".")
    if not chave:
        print("❌ Nenhuma chave informada. Defina a variável de "
              "ambiente do provedor ou rode de novo e cole a chave "
              "no prompt oculto.")
        return 2
    aviso = ia.aviso_formato_chave(provedor, chave)
    if aviso:
        print(f"⚠️  Formato da chave: {aviso}")
    else:
        print(f"Formato da chave: ok (começa com {info['formato']}).")

    try:
        nome_modelo = ia.normalizar_modelo(provedor, modelo)
    except ia.ErroIA as erro:
        print(f"❌ {erro}")
        return 2
    if modelo and ia.modelo_aposentado(provedor, modelo):
        print(f"⚠️  O modelo “{modelo}” foi aposentado pelo "
              f"provedor; testando com o padrão {nome_modelo}.")
    print(f"Modelo testado: {nome_modelo}"
          + (" (padrão do app)" if not modelo else ""))

    modelos = None
    if listar:
        try:
            modelos = ia.listar_modelos(provedor, chave)
        except ia.ErroIA as erro:
            print(f"⚠️  Não consegui listar os modelos: {erro}")
        if modelos is not None:
            print(f"Modelos liberados para esta chave: "
                  f"{len(modelos)}")
            for nome in modelos[:limite_lista]:
                marca = "  ← testado" if nome == nome_modelo else ""
                print(f"   - {nome}{marca}")
            if len(modelos) > limite_lista:
                print(f"   … e mais {len(modelos) - limite_lista} "
                      "(use --limite-lista para ver mais).")
            if modelos and nome_modelo not in modelos:
                print(f"⚠️  O modelo {nome_modelo} NÃO está na lista "
                      "desta chave: ele pode ter sido aposentado ou "
                      "não estar liberado na sua conta. Copie um "
                      "nome da lista para o campo Modelo em Mais → "
                      "Configurações → IA e API.")

    print("Testando conexão (chamada mínima de verdade)…")
    try:
        sucesso = ia.testar_conexao(provedor, chave, nome_modelo)
    except ia.ErroIA as erro:
        print(f"❌ Não conectou: {erro}")
        print("Próximo passo: corrija o que a mensagem aponta, "
              "confira provedor/chave/modelo em Mais → "
              "Configurações → IA e API e use “Testar conexão” "
              "no app.")
        return 2
    print(f"✅ {sucesso}")
    print("Se no app ainda não funcionar com a mesma chave, o "
          "problema está na configuração salva no aparelho: abra "
          "Mais → Configurações → IA e API, confira o provedor "
          "selecionado, cole a chave de novo e toque em “Testar "
          "conexão”.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Testa chave e modelo de IA do Meu Dia sem "
                    "expor a chave.")
    parser.add_argument(
        "-p", "--provedor", required=True,
        choices=sorted(ia.PROVEDORES),
        help="provedor a testar: gemini, gpt, groq ou grok")
    parser.add_argument(
        "-m", "--modelo", default=None,
        help="modelo a testar (padrão: o modelo padrão do app "
             "para o provedor)")
    parser.add_argument(
        "--chave-env", default=None, metavar="VARIAVEL",
        help="nome da variável de ambiente que guarda a chave")
    parser.add_argument(
        "--sem-listar-modelos", action="store_true",
        help="não lista os modelos liberados para a chave")
    parser.add_argument(
        "--limite-lista", type=int, default=40, metavar="N",
        help="quantos modelos mostrar na lista (padrão: 40)")
    args = parser.parse_args(argv)

    chave, origem = obter_chave(args.provedor, args.chave_env)
    return diagnosticar(
        args.provedor, chave, origem, args.modelo,
        listar=not args.sem_listar_modelos,
        limite_lista=max(1, args.limite_lista))


if __name__ == "__main__":
    raise SystemExit(main())
