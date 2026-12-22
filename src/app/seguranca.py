"""Bloqueio por PIN e recuperação (apagar e recomeçar).

O PIN não é só uma tela: com ele ativado, a chave-mestra do banco
fica embrulhada por uma chave derivada do PIN (app/cripto.py). Sem
o PIN o banco não abre — nem copiando os arquivos do aparelho.
Esqueceu o PIN, não há recuperação dos dados (por desenho, avisado
antes de ativar); o caminho seguro é apagar tudo e recomeçar, que
é o que `apagar_dados_locais` faz de forma completa e idempotente.

Este módulo é lógica pura (testável sem tela): quem guarda o
registro da chave (armazenamento seguro ou arquivo) é main.py, que
injeta os callbacks no EstadoApp para a tela de Privacidade usar.
"""

import os

from app import cripto

AVISO_PIN = (
    "Se você esquecer o PIN, não há como recuperar: os dados ficam "
    "inacessíveis e o único caminho é apagar tudo e recomeçar do "
    "zero. Guarde o PIN num lugar seguro."
)


def trocar_protecao(registro: dict, chave_mestra: bytes,
                    pin_atual: str | None,
                    pin_novo: str | None) -> dict:
    """Ativa (pin_novo), troca ou desativa (pin_novo=None) o PIN.

    Confere o PIN atual quando já há um (ErroCriptografia se errado)
    e devolve o novo registro para persistir. A chave-mestra não
    muda: o banco continua o mesmo, só o embrulho muda.
    """
    if cripto.registro_protegido(registro):
        aberta = cripto.abrir_registro(registro, pin_atual)
        if aberta != chave_mestra:
            raise cripto.ErroCriptografia("PIN atual incorreto.")
    if pin_novo is None:
        return cripto.registro_sem_pin(chave_mestra)
    return cripto.registro_com_pin(chave_mestra, pin_novo)


def arquivos_de_dados(caminho_banco: str) -> list:
    """Todos os arquivos que guardam dados/chave deste banco."""
    pasta = os.path.dirname(os.path.abspath(caminho_banco))
    return [
        caminho_banco,
        caminho_banco + ".enc",
        caminho_banco + "-wal",
        caminho_banco + "-shm",
        caminho_banco + ".bak-antes-cripto",
        os.path.join(pasta, cripto.ChaveArquivo.NOME),
        os.path.join(pasta, cripto.ChaveArquivo.NOME + ".tmp"),
        caminho_banco + ".enc.tmp",
    ]


def apagar_dados_locais(caminho_banco: str) -> list:
    """Apaga banco (claro e cifrado), backup de migração e a chave.

    Devolve os caminhos efetivamente apagados. Idempotente: arquivo
    ausente não é erro. Quem chama também deve limpar o registro no
    armazenamento seguro (main.py), senão a chave antiga volta.
    """
    apagados = []
    for caminho in arquivos_de_dados(caminho_banco):
        try:
            os.remove(caminho)
            apagados.append(caminho)
        except FileNotFoundError:
            pass
    return apagados
