"""Today weather via Open-Meteo (free, no key, no location).

The city is configurable (Mais → Configurações → Hoje e clima); no
GPS/location permission. Geocoding and forecast use urllib
(standard library, like app/ia.py). The last result is cached in
the config table: offline, Today shows the cache with its time.
Network failure never breaks the screen — returns cache or None.
"""

import json
import urllib.parse
import urllib.request
from datetime import datetime

CHAVE_CIDADE = "clima_cidade"
CHAVE_CACHE = "clima_cache"
CHAVE_ATIVO = "clima_ativo"

# Cache do clima (dentro do banco cifrado): dentro do TTL, atualizar()
# devolve o cache sem rede — abrir o app várias vezes não martela a
# Open-Meteo nem gasta dados. Cidade trocada invalida na hora.
TTL_CACHE_SEGUNDOS = 30 * 60

# Open-Meteo WMO codes -> (pt-BR description, ft.Icons icon).
# Icon as a name (string) so this module keeps not importing flet.
CONDICOES = {
    0: ("Céu limpo", "WB_SUNNY"),
    1: ("Quase limpo", "WB_SUNNY"),
    2: ("Parcialmente nublado", "WB_CLOUDY"),
    3: ("Nublado", "CLOUD"),
    45: ("Névoa", "FOGGY"),
    48: ("Névoa com geada", "FOGGY"),
    51: ("Garoa leve", "GRAIN"),
    53: ("Garoa", "GRAIN"),
    55: ("Garoa forte", "GRAIN"),
    56: ("Garoa congelante", "AC_UNIT"),
    57: ("Garoa congelante forte", "AC_UNIT"),
    61: ("Chuva leve", "UMBRELLA"),
    63: ("Chuva", "UMBRELLA"),
    65: ("Chuva forte", "UMBRELLA"),
    66: ("Chuva congelante", "AC_UNIT"),
    67: ("Chuva congelante forte", "AC_UNIT"),
    71: ("Neve leve", "AC_UNIT"),
    73: ("Neve", "AC_UNIT"),
    75: ("Neve forte", "AC_UNIT"),
    77: ("Grãos de neve", "AC_UNIT"),
    80: ("Pancadas leves", "UMBRELLA"),
    81: ("Pancadas de chuva", "UMBRELLA"),
    82: ("Pancadas fortes", "UMBRELLA"),
    85: ("Pancadas de neve", "AC_UNIT"),
    86: ("Pancadas de neve fortes", "AC_UNIT"),
    95: ("Trovoada", "THUNDERSTORM"),
    96: ("Trovoada com granizo", "THUNDERSTORM"),
    99: ("Trovoada com granizo forte", "THUNDERSTORM"),
}


def descrever(codigo) -> tuple[str, str]:
    try:
        return CONDICOES.get(int(codigo), ("Tempo variável", "CLOUD"))
    except (TypeError, ValueError):
        return ("Tempo variável", "CLOUD")


def _get_json(url: str, timeout: float = 6.0) -> dict:
    requisicao = urllib.request.Request(
        url, headers={"User-Agent": "MeuDia/0.6 (app pessoal)"})
    with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
        # Read ceiling: a giant unexpected response does not freeze the app.
        bruto = resposta.read(1024 * 1024)
    dados = json.loads(bruto.decode("utf-8"))
    if not isinstance(dados, dict):
        raise ValueError("Resposta do clima em formato inesperado.")
    return dados


def buscar_cidade(nome: str) -> dict | None:
    """Open-Meteo geocoding: name -> {nome, uf, pais, lat, lon}."""
    nome = (nome or "").strip()
    if not nome:
        return None
    url = ("https://geocoding-api.open-meteo.com/v1/search?"
           + urllib.parse.urlencode({
               "name": nome, "count": 1, "language": "pt",
               "format": "json"}))
    dados = _get_json(url)
    resultados = dados.get("results")
    if not isinstance(resultados, list) or not resultados:
        return None
    lugar = resultados[0]
    if not isinstance(lugar, dict):
        return None
    try:
        latitude = float(lugar["latitude"])
        longitude = float(lugar["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    return {
        "nome": lugar.get("name") or nome,
        "uf": lugar.get("admin1", ""),
        "pais": lugar.get("country", ""),
        "latitude": latitude,
        "longitude": longitude,
    }


def interpretar_previsao(dados: dict, cidade: dict) -> dict:
    """API response -> lean dict for the screen and the cache."""
    atual = dados.get("current")
    atual = atual if isinstance(atual, dict) else {}
    diario = dados.get("daily")
    diario = diario if isinstance(diario, dict) else {}
    descricao, icone = descrever(atual.get("weather_code"))

    def primeiro(chave):
        valores = diario.get(chave)
        return valores[0] if isinstance(valores, list) and valores else None

    minima = primeiro("temperature_2m_min")
    maxima = primeiro("temperature_2m_max")
    chuva = primeiro("precipitation_probability_max")
    return {
        "cidade": cidade["nome"],
        "uf": cidade.get("uf", ""),
        "temperatura": atual.get("temperature_2m"),
        "sensacao": atual.get("apparent_temperature"),
        "descricao": descricao,
        "icone": icone,
        "minima": minima,
        "maxima": maxima,
        "chuva_prob": chuva,
        "atualizado_em": datetime.now().isoformat(timespec="minutes"),
    }


def buscar_previsao(cidade: dict) -> dict:
    url = ("https://api.open-meteo.com/v1/forecast?"
           + urllib.parse.urlencode({
               "latitude": cidade["latitude"],
               "longitude": cidade["longitude"],
               "current": "temperature_2m,apparent_temperature,weather_code",
               "daily": ("temperature_2m_max,temperature_2m_min,"
                         "precipitation_probability_max"),
               "forecast_days": 1,
               "timezone": "auto",
           }))
    return interpretar_previsao(_get_json(url), cidade)


def ler_cache(banco) -> dict | None:
    bruto = banco.obter_config(CHAVE_CACHE, "")
    if not bruto:
        return None
    try:
        cache = json.loads(bruto)
    except ValueError:
        return None
    return cache if isinstance(cache, dict) and cache.get("cidade") else None


def cache_fresco(cache: dict | None, cidade_nome: str,
                 agora: datetime | None = None) -> bool:
    """Cache dentro do TTL e da mesma cidade configurada?"""
    if not cache:
        return False
    cidade_cache = (cache.get("cidade") or "").strip().lower()
    if cidade_cache != (cidade_nome or "").split(",")[0].strip().lower():
        return False
    try:
        atualizado = datetime.fromisoformat(
            cache.get("atualizado_em") or "")
    except ValueError:
        return False
    idade = ((agora or datetime.now()) - atualizado).total_seconds()
    return 0 <= idade < TTL_CACHE_SEGUNDOS


def atualizar(banco) -> dict | None:
    """Fetch the configured city + forecast and store the cache.
    
    Returns the new forecast; on any failure (no city, no network,
    city not found) returns the previous cache (or None).
    """
    cidade_nome = banco.obter_config(CHAVE_CIDADE, "").strip()
    if not cidade_nome or banco.obter_config(CHAVE_ATIVO, "1") == "0":
        return ler_cache(banco)
    cache = ler_cache(banco)
    if cache_fresco(cache, cidade_nome):
        return cache  # dentro do TTL: sem rede, sem gasto de dados
    try:
        cidade = buscar_cidade(cidade_nome)
        if cidade is None:
            return ler_cache(banco)
        previsao = buscar_previsao(cidade)
    except Exception:
        return ler_cache(banco)
    try:
        banco.salvar_config(CHAVE_CACHE, json.dumps(previsao))
    except Exception:
        pass  # forecast still shows; only the offline cache is lost
    return previsao
