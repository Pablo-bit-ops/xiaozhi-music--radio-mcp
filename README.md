# XiaoZhi Music Radio MCP

Servidor MCP independiente para Render. Ofrece dos herramientas:

- `buscar_musica`: busca archivos MP3 que indiquen licencia Creative Commons o dominio público en Internet Archive.
- `poner_radio`: busca emisoras y devuelve streams MP3 del directorio Radio Browser.

El servidor devuelve las URL. La reproducción real la realiza el firmware XiaoZhi Music del ESP32 mediante la herramienta local `self.music.play_url`.

## Despliegue en Render

- Runtime: Docker
- Dockerfile Path: `./Dockerfile`
- Root Directory: vacío
- Build Command / Start Command: no hacen falta con Docker
- Environment Variables: no añadir `XIAOZHI_TOKEN` hasta confirmar que el método de conexión de XiaoZhi exige esa variable.

El endpoint MCP se publica en `/mcp`. Render proporciona la variable `PORT`; el servidor la utiliza automáticamente.

## Importante

La herramienta `buscar_musica` solo devuelve archivos MP3 que declaran una licencia Creative Commons o de dominio público. La disponibilidad de cada stream puede cambiar. `poner_radio` filtra emisoras MP3 porque el reproductor del firmware utiliza decodificación MP3.
