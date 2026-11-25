"""Check the accepting process on the exact connection before releasing model input."""
import json
import os
import sys
import time
from pathlib import Path

import httpx
import psutil


def _executables() -> set[Path]:
    if sys.platform == "darwin":
        paths = [Path("/Applications/Ollama.app/Contents/Resources/ollama"),
                 Path("/opt/homebrew/bin/ollama"), Path("/usr/local/bin/ollama")]
    elif os.name == "nt":
        paths = [Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe"]
    else:
        paths = [Path("/usr/local/bin/ollama"), Path("/usr/bin/ollama")]
    return {p.resolve() for p in paths if p.is_file()}


def owns_connection(local, remote) -> bool:
    executables = _executables()
    owner = psutil.Process().username()
    for p in psutil.process_iter():
        try:
            if p.name().lower() not in {"ollama", "ollama.exe"} or p.username() != owner:
                continue
            if Path(p.exe()) not in executables:
                continue
            if any(c.laddr == remote and c.raddr == local and c.status == psutil.CONN_ESTABLISHED
                   for c in p.net_connections(kind="tcp")):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def request_options(body: dict) -> dict:
    verified = False
    message = "Félix konnte die lokale Ollama-Verbindung nicht bestätigen. Bitte die installierte Ollama-App starten."

    def trace(event, info):
        nonlocal verified
        if event != "connection.connect_tcp.complete":
            return
        stream = info["return_value"]
        local = stream.get_extra_info("client_addr")[:2]
        remote = stream.get_extra_info("server_addr")[:2]
        try:
            # TCP connect kann zurückkehren, bevor Ollama die Verbindung angenommen hat.
            for delay in (0, 0.02, 0.08):
                time.sleep(delay)
                if owns_connection(local, remote):
                    verified = True
                    return
        except (OSError, psutil.Error):
            pass
        raise httpx.ConnectError(message)

    def content():
        if not verified:
            raise httpx.ConnectError(message)
        yield json.dumps(body, ensure_ascii=False).encode()

    return {"extensions": {"trace": trace}, "content": content(), "headers": {"Content-Type": "application/json"}}
