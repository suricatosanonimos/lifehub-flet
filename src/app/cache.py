"""Cache mínimo em memória para suavidade (TTL + invalidação simples).

Regras:
- Só memória do processo: nada de dado sensível fora do banco
  cifrado. Fechou o app, o cache some — é esse o ponto.
- Cada entrada tem TTL; escrita no banco invalida as listas
  (app/db.py limpa o cache a cada commit), então nunca servimos
  lista velha depois de salvar algo.
- Ícones/imagens do app são locais (fonte de ícones do Flet e
  assets do pacote): não há download para cachear. O clima tem
  cache próprio dentro do banco cifrado, com TTL (app/clima.py).
"""

import threading
import time


class CacheTTL:
    """Cache chave->valor com validade por entrada, seguro p/ threads."""

    def __init__(self, relogio=time.monotonic):
        self._relogio = relogio
        self._lock = threading.Lock()
        self._itens = {}  # chave -> (expira_em, valor)

    def obter(self, chave, produtor, ttl: float = 30.0):
        """Valor do cache se fresco; senão produz, guarda e devolve."""
        agora = self._relogio()
        with self._lock:
            item = self._itens.get(chave)
            if item is not None and item[0] > agora:
                return item[1]
        valor = produtor()
        with self._lock:
            self._itens[chave] = (self._relogio() + ttl, valor)
        return valor

    def invalidar(self, prefixo: str | None = None):
        with self._lock:
            if prefixo is None:
                self._itens.clear()
            else:
                for chave in [c for c in self._itens
                              if str(c).startswith(prefixo)]:
                    del self._itens[chave]

    def __len__(self):
        with self._lock:
            return len(self._itens)
