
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
    """Comprueba que la dirección sea una URL HTTP/HTTPS válida."""
    value = (value or "").strip()

    if not value or re.search(r"\s", value):
        return ""

    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ("http", "https"):
            return ""
        if not parsed.netloc:
            return ""
        return value
    except ValueError:
        return ""


@mcp.tool()
def buscar_musica(consulta: str, max_resultados: int = 5) -> str:
    """Busca música con licencia Creative Commons o de dominio público en Internet Archive y devuelve enlaces MP3 directos. Para reproducir, usa self.music.play_url con la URL limpia."""

    consulta = _clean(consulta)
    if not consulta:
        return "Escribe el nombre de una canción, artista o estilo musical."

    max_resultados = max(1, min(int(max_resultados), 5))

    search_url = "https://archive.org/advancedsearch.php"
    params = {
        "q": f'mediatype:audio AND (title:({consulta}) OR creator:({consulta}))',
        "fl[]": ["identifier", "title", "creator", "licenseurl"],
        "rows": 15,
        "page": 1,
        "output": "json",
    }

    try:
        response = SESSION.get(search_url, params=params, timeout=TIMEOUT)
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
            f"https://archive.org/download/"
            f"{quote(identifier, safe='')}/"
            f"{quote(filename, safe='')}"
        )

        results.append(
            f"{len(results) + 1}. {item.get('title') or identifier} "
            f"— {item.get('creator') or 'Artista no indicado'}\n"
            f"URL_MP3: {direct_url}\n"
            f"Licencia: {license_url}"
        )

        if len(results) >= max_resultados:
            break

    if not results:
        return (
            "No he encontrado archivos MP3 con licencia Creative Commons "
            "o de dominio público para esa búsqueda. Prueba con otro artista o estilo."
        )

    return (
        "Resultados musicales encontrados.\n"
        "Para reproducir una canción, llama a self.music.play_url.\n"
        "Copia únicamente la dirección completa que aparece después de URL_MP3:.\n"
        "No añadas Markdown, corchetes, paréntesis ni texto adicional al parámetro url.\n\n"
        + "\n\n".join(results)
    )


def _search_stations(name: str):
    endpoint = "https://de1.api.radio-browser.info/json/stations/search"

    params = {
        "name": name,
        "limit": 50,
        "hidebroken": "true",
        "order": "clickcount",
        "reverse": "true",
    }

    response = SESSION.get(endpoint, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


@mcp.tool()
def poner_radio(nombre_emisora: str) -> str:
    """Busca una emisora de radio. Devuelve una sola dirección de streaming MP3 limpia. Después llama inmediatamente a self.music.play_url pasando exclusivamente esa dirección en el parámetro url."""

    nombre = _clean(nombre_emisora)

    if not nombre:
        return "Indica el nombre de la emisora."

    queries = [nombre]

    normalized = nombre.lower()

    if "los 40" in normalized or "los40" in normalized:
        queries.extend(["Los 40", "LOS40"])

    # Evitar consultas repetidas.
    queries = list(dict.fromkeys(queries))

    stations_found = []
    seen_urls = set()

    try:
        for query in queries:
            stations = _search_stations(query)

            for station in stations:
                stream_url = _valid_stream_url(
                    station.get("url_resolved") or station.get("url")
                )

                codec = str(station.get("codec", "")).upper()

                if not stream_url or codec != "MP3":
                    continue

                if stream_url in seen_urls:
                    continue

                seen_urls.add(stream_url)
                stations_found.append(station)

            if stations_found:
                break

    except (requests.RequestException, ValueError) as exc:
        return f"No se pudo consultar el directorio de emisoras: {exc}"

    if not stations_found:
        return (
            "No he encontrado una emisión MP3 disponible para esa emisora. "
            "Prueba con un nombre más corto."
        )

    wants_spain = any(
        word in normalized
        for word in ("españa", "spain", "española", "espanola")
    )

    def score(station):
        station_name = _clean(station.get("name", "")).lower()
        country = _clean(station.get("country", "")).lower()

        points = 0

        if "los 40" in normalized or "los40" in normalized:
            if "los 40" in station_name or "los40" in station_name:
                points += 10

        if wants_spain and country in ("spain", "españa", "espana"):
            points += 20

        if "principales" in normalized and "principales" in station_name:
            points += 15

        if station.get("url_resolved"):
            points += 2

        return points

    stations_found.sort(key=score, reverse=True)
    station = stations_found[0]

    stream_url = _valid_stream_url(
        station.get("url_resolved") or station.get("url")
    )

    if not stream_url:
        return "La emisora encontrada no tiene una dirección MP3 válida."

    title = _clean(station.get("name") or "Emisora sin nombre")
    country = _clean(station.get("country") or "País no indicado")

    # Una sola emisora y una sola URL. Sin listas ni Markdown.
    return (
        "EMISORA ENCONTRADA.\n"
        f"Nombre: {title}\n"
        f"País: {country}\n"
        "INSTRUCCIÓN: llama ahora a self.music.play_url.\n"
        "El parámetro url debe contener exclusivamente esta dirección:\n"
        f"URL_MP3: {stream_url}"
    )


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
