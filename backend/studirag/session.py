"""Private session credentials shared with the launcher and local CLI."""
import hashlib
import hmac
import os
import secrets
import tempfile
from pathlib import Path


def session_file(data_dir: Path, port: int) -> Path:
    return data_dir / ".studirag" / f"session-{port}"


def publish(path: Path, token: str) -> None:
    fd, name = tempfile.mkstemp(dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(token)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def proof(token: str, challenge: str) -> str:
    return hmac.new(token.encode(), challenge.encode(), hashlib.sha256).hexdigest()


def new_secret() -> str:
    return secrets.token_hex(32)
