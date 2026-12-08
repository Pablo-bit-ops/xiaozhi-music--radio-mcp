
import os
import sys
import json
import time
import subprocess
import requests

PORT = int(os.environ.get("PORT", "10000"))
ENDPOINT = os.environ.get("MCP_ENDPOINT", "").strip()

if not ENDPOINT.startswith("wss://"):
    raise SystemExit("Falta MCP_ENDPOINT o no es una dirección WSS válida.")

server = subprocess.Popen([sys.executable, "server.py"])

try:
    ready = False

    for _ in range(60):
        if server.poll() is not None:
            raise SystemExit("El servidor MCP se ha detenido.")

        try:
            requests.get(
                f"http://127.0.0.1:{PORT}/",
                timeout=2
            )
            ready = True
            break
        except requests.RequestException:
            time.sleep(1)

    if not ready:
        raise SystemExit("El servidor MCP no ha arrancado.")

    config = {
        "mcpServers": {
            "musica-radio": {
                "type": "streamablehttp",
                "url": f"http://127.0.0.1:{PORT}/mcp"
            }
        }
    }

    config_path = "/tmp/mcp_config.json"

    with open(config_path, "w", encoding="utf-8") as file:
        json.dump(config, file)

    env = os.environ.copy()
    env["MCP_CONFIG"] = config_path

    bridge = subprocess.Popen([
        sys.executable,
        "-m",
        "mcp2xiaozhi",
        "run",
        "musica-radio"
    ], env=env)

    exit_code = bridge.wait()

finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
