import os
import re
from urllib.parse import quote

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
SESSION.headers.update({"User-Agent": "XiaoZhi-Music-Radio-MCP/1.0 (personal project)"})
TIMEOUT = 15


def _clean(value: str, max_len: int = 120) -> str:
    value = re.sub(r"\s+", " ", (value or "")).strip()
    return value[:max_len]


@mcp.tool()
def buscar_musica(consulta: str, max_resultados: int = 5) -> str:
    """Busca música con licencia Creative Commons o de dominio público en Internet Archive y devuelve enlaces MP3 directos. El dispositivo puede reproducirlos con self.music.play_url."""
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
                f"https://archive.org/metadata/{quote(identifier, safe='')}", timeout=TIMEOUT
            )
            meta_response.raise_for_status()
            metadata = meta_response.json()
        except (requests.RequestException, ValueError):
            continue

        license_url = str(metadata.get("metadata", {}).get("licenseurl", "")).lower()
        # Only include items explicitly marked as Creative Commons or public domain.
        if "creativecommons.org/licenses/" not in license_url and "publicdomain" not in license_url:
            continue

        mp3_files = [
            f for f in metadata.get("files", [])
            if str(f.get("name", "")).lower().endswith(".mp3")
            and f.get("private") != "true"
            and f.get("size")
        ]
        if not mp3_files:
            continue
        mp3_files.sort(key=lambda f: int(f.get("size", 0)) if str(f.get("size", "0")).isdigit() else 0, reverse=True)
        filename = mp3_files[0]["name"]
        title = item.get("title") or identifier
        creator = item.get("creator") or "Artista no indicado"
        direct_url = f"https://archive.org/download/{quote(identifier, safe='')}/{quote(filename, safe='') }"
        results.append(f"{len(results)+1}. {title} — {creator}\nURL MP3: {direct_url}\nLicencia: {license_url}")
        if len(results) >= max_resultados:
            break

    if not results:
        return (
            "No he encontrado archivos MP3 con licencia Creative Commons o de dominio público "
            "para esa búsqueda. Prueba con otro artista o estilo."
        )
    return (
    "Resultados musicales encontrados. REGLA OBLIGATORIA: "
    "para reproducir una canción, llama inmediatamente a self.music.play_url. "
    "El parámetro url debe contener exclusivamente la dirección HTTP o HTTPS "
    "que aparece después de URL MP3. No incluyas corchetes, paréntesis, "
    "Markdown ni texto adicional dentro de url.\n\n"
    + "\n\n".join(results)
)


@mcp.tool()
def poner_radio(nombre_emisora: str) -> str:
    """Busca emisoras de radio por nombre y devuelve una dirección de streaming MP3 compatible cuando está disponible. Para reproducirla, usa self.music.play_url en el dispositivo."""
    nombre_emisora = _clean(nombre_emisora)
    if not nombre_emisora:
        return "Indica el nombre de la emisora o el tipo de radio que buscas."

    url = "https://de1.api.radio-browser.info/json/stations/search"
    params = {
        "name": nombre_emisora,
        "limit": 10,
        "hidebroken": "true",
        "order": "clickcount",
        "reverse": "true",
    }
    try:
        response = SESSION.get(url, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        stations = response.json()
    except (requests.RequestException, ValueError) as exc:
        return f"No se pudo consultar el directorio de emisoras: {exc}"

    results = []
    for station in stations:
        stream_url = station.get("url_resolved") or station.get("url")
        codec = str(station.get("codec", "")).upper()
        if not stream_url or not stream_url.startswith(("http://", "https://")):
            continue
        # The ESP32 firmware's music decoder handles MP3 streams.
        if codec != "MP3":
            continue
        title = station.get("name") or "Emisora sin nombre"
        country = station.get("country") or "País no indicado"
        bitrate = station.get("bitrate") or "?"
        results.append(
            f"{len(results)+1}. {title} ({country}, {bitrate} kbps)\nURL MP3: {stream_url}"
        )
        if len(results) >= 5:
            break

    if not results:
        return (
            "No he encontrado una emisión MP3 disponible para ese nombre. "
            "Prueba con el nombre exacto de la emisora."
        )
    return (
    "Emisoras MP3 encontradas. REGLA OBLIGATORIA: "
    "llama inmediatamente a self.music.play_url con la dirección "
    "que aparece después de URL MP3. El parámetro url debe contener "
    "exclusivamente la dirección HTTP o HTTPS, sin Markdown, "
    "corchetes, paréntesis ni texto adicional.\n\n"
    + "\n\n".join(results)
)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
