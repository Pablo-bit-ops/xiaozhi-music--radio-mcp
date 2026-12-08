# XiaoZhi Music Radio MCP

Servidor MCP independiente para Render usando el runtime nativo **Python 3** (sin Docker).

Herramientas:
- `buscar_musica`: busca archivos MP3 que indiquen licencia Creative Commons o dominio público en Internet Archive.
- `poner_radio`: busca emisoras y devuelve streams MP3 del directorio Radio Browser.

El servidor devuelve las URL. La reproducción real debe realizarla el firmware XiaoZhi Music del ESP32 mediante la herramienta local `self.music.play_url`.

## Configuración en Render

- **Language:** Python 3
- **Root Directory:** vacío
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python server.py`
- **Compute:** Free, si está disponible
- **Environment Variables:** ninguna necesaria para este código. Render proporciona `PORT` automáticamente.

El servidor escucha en `0.0.0.0` y usa el puerto indicado por `PORT` (por defecto 10000). El endpoint MCP de Streamable HTTP es `/mcp`.

## Nota de integración

Este servidor MCP devuelve enlaces de audio; no controla directamente el ESP32 ni usa `XIAOZHI_TOKEN` en el código actual. La conexión del endpoint MCP con XiaoZhi y la llamada a `self.music.play_url` deben configurarse en el lado de XiaoZhi.

## Música y licencias

`buscar_musica` solo devuelve archivos MP3 que declaran una licencia Creative Commons o de dominio público. La disponibilidad de cada stream puede cambiar. `poner_radio` filtra emisoras MP3 porque el reproductor del firmware utiliza decodificación MP3.
