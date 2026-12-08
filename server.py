import os
import re
from urllib.parse import quote, urlsplit

import requests
from mcp.server.fastmcp import FastMCP

APP_NAME = "XiaoZhi Music Radio"
PORT = int(os.environ.get("PORT", "10000"))

mcp = FastMCP(
    APP_NAME,
    host="0.0.0.0",
    port=PORT,
    stateless_http=True,
    json_response=True,
)

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "XiaoZhi-Music-Radio-MCP/1.0 (personal project)"
})
TIMEOUT = 15


def _clean(value: str, max_len: int = 120) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip()[:max_len]


def _valid_stream_url(value: str) -> str:
    """Comprueba que sea una URL HTTP/HTTPS completa."""
    value = (value or "").strip()
    if not value or re.search(r"\s", value):
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return ""
        return value
    except ValueError:
        return ""


@mcp.tool()
def buscar_musica(consulta: str, max_resultados: int = 5) -> str:
    """Busca archivos MP3 con licencia Creative Commons o de dominio público en Internet Archive. Para reproducir, usa self.music.play_url con la URL limpia."""

    consulta = _clean(consulta)
    if not consulta:
        return "Escribe el nombre de una canción, artista o estilo musical."

    max_resultados = max(1, min(int(max_resultados), 5))
    params = {
        "q": f'mediatype:audio AND (title:({consulta}) OR creator:({consulta}))',
        "fl[]": ["identifier", "title", "creator", "licenseurl"],
        "rows": 15,
        "page": 1,
        "output": "json",
    }

    try:
        response = SESSION.get(
            "https://archive.org/advancedsearch.php",
            params=params,
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        docs = response.json().get("response", {}).get("docs", [])
    except (requests.RequestException, ValueError) as exc:
        return f"No se pudo consultar el catálogo musical: {exc}"

    results = []
    for item in docs:
        identifier = item.get("identifier")
        if not identifier:
            continue

        try:
            meta_response = SESSION.get(
                f"https://archive.org/metadata/{quote(identifier, safe='')}",
                timeout=TIMEOUT,
            )
            meta_response.raise_for_status()
            metadata = meta_response.json()
        except (requests.RequestException, ValueError):
            continue

        license_url = str(
            metadata.get("metadata", {}).get("licenseurl", "")
        ).lower()

        if (
            "creativecommons.org/licenses/" not in license_url
            and "publicdomain" not in license_url
        ):
            continue

        mp3_files = [
            file for file in metadata.get("files", [])
            if str(file.get("name", "")).lower().endswith(".mp3")
            and file.get("private") != "true"
            and file.get("size")
        ]
        if not mp3_files:
            continue

        mp3_files.sort(
            key=lambda file: int(file.get("size", 0))
            if str(file.get("size", "0")).isdigit() else 0,
            reverse=True,
        )

        filename = mp3_files[0]["name"]
        direct_url = (
            f"https://archive.org/download/{quote(identifier, safe='')}/"
            f"{quote(filename, safe='')}"
        )

        results.append(
            f"{len(results) + 1}. {item.get('title') or identifier} — "
            f"{item.get('creator') or 'Artista no indicado'}\n"
            f"URL_MP3: {direct_url}\nLicencia: {license_url}"
        )
        if len(results) >= max_resultados:
            break

    if not results:
        return (
            "No he encontrado archivos MP3 con licencia Creative Commons "
            "o de dominio público para esa búsqueda. Prueba con otro artista o estilo."
        )

    return (
        "Resultados musicales encontrados. Para reproducir, llama a "
        "self.music.play_url y pasa únicamente la dirección que aparece "
        "después de URL_MP3, sin Markdown ni texto adicional.\n\n"
        + "\n\n".join(results)
    )


def _search_stations(name: str):
    response = SESSION.get(
        "https://de1.api.radio-browser.info/json/stations/search",
        params={
            "name": name,
            "limit": 100,
            "hidebroken": "true",
            "order": "clickcount",
            "reverse": "true",
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def _find_los40_principales():
    # Consultas separadas para no depender de una única búsqueda aproximada.
    queries = ["LOS40 Principales", "LOS40", "Los 40 España"]
    candidates = {}
    for query in queries:
        for station in _search_stations(query):
            stream = _valid_stream_url(
                station.get("url_resolved") or station.get("url")
            )
            if not stream:
                continue
            if str(station.get("codec", "")).upper() != "MP3":
                continue
            candidates[stream] = station

    if not candidates:
        return None

    def score(station):
        name = _clean(station.get("name", "")).lower()
        country = _clean(station.get("country", "")).lower()
        tags = _clean(station.get("tags", "")).lower()
        points = 0

        if country in ("spain", "españa", "espana"):
            points += 100
        else:
            points -= 100

        if "los40" in name or "los 40" in name:
            points += 60
        if "principales" in name:
            points += 50

        # Evita elegir emisoras temáticas cuando se pide la emisora principal.
        if "dance" in name or "dance" in tags:
            points -= 120
        if "classic" in name or "clásic" in name or "clasico" in name:
            points -= 50
        if "urban" in name:
            points -= 40

        if station.get("url_resolved"):
            points += 5
        if int(station.get("bitrate") or 0) >= 96:
            points += 2
        return points

    ranked = sorted(candidates.values(), key=score, reverse=True)
    best = ranked[0]

    # No devolver una emisora de otro país ni una variante temática por error.
    best_country = _clean(best.get("country", "")).lower()
    best_name = _clean(best.get("name", "")).lower()
    if best_country not in ("spain", "españa", "espana"):
        return None
    if not ("los40" in best_name or "los 40" in best_name):
        return None
    if "dance" in best_name:
        return None

    return best


def _radio_result(nombre_emisora: str) -> str:
    nombre = _clean(nombre_emisora)
    if not nombre:
        return "Indica el nombre de la emisora."

    normalized = nombre.lower()
    if "los 40" in normalized or "los40" in normalized:
        try:
            station = _find_los40_principales()
        except (requests.RequestException, ValueError) as exc:
            return f"No se pudo consultar el directorio de emisoras: {exc}"

        if not station:
            return (
                "No he encontrado una emisión MP3 verificada de LOS40 "
                "Principales España. No voy a inventar una dirección. "
                "Prueba de nuevo más tarde."
            )

        stream = _valid_stream_url(
            station.get("url_resolved") or station.get("url")
        )
        if not stream:
            return "La emisora encontrada no tiene una URL de streaming válida."

        title = _clean(station.get("name") or "LOS40")
        country = _clean(station.get("country") or "España")
        return (
            "Emisora encontrada.\n"
            f"Nombre: {title}\nPaís: {country}\n"
            f"URL_MP3: {stream}\n"
            "Llama a self.music.play_url pasando solamente la URL_MP3, "
            "sin corchetes, paréntesis ni formato Markdown."
        )

    # Búsqueda genérica para otras emisoras.
    try:
        stations = _search_stations(nombre)
    except (requests.RequestException, ValueError) as exc:
        return f"No se pudo consultar el directorio de emisoras: {exc}"

    for station in stations:
        stream = _valid_stream_url(
            station.get("url_resolved") or station.get("url")
        )
        if stream and str(station.get("codec", "")).upper() == "MP3":
            return (
                f"Emisora: {_clean(station.get('name') or nombre)}\n"
                f"País: {_clean(station.get('country') or 'No indicado')}\n"
                f"URL_MP3: {stream}\n"
                "Llama a self.music.play_url pasando solamente la URL_MP3, "
                "sin Markdown."
            )

    return "No he encontrado una emisión MP3 disponible para esa emisora."


@mcp.tool()
def reproducir_radio_espana(emisora: str) -> str:
    """Busca una emisora española. Para LOS40 devuelve una URL MP3 directa si encuentra una coincidencia válida. Después llama a self.music.play_url usando solo la URL, sin Markdown."""
    return _radio_result(emisora)


@mcp.tool()
def poner_radio(nombre_emisora: str) -> str:
    """Alias de reproducir_radio_espana para mantener compatibilidad con configuraciones anteriores."""
    return _radio_result(nombre_emisora)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
