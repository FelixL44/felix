"""Signiert release/latest.json für ein fertiges Update-Paket (release/Vivi-<version>.zip).

  uv run --project backend python macos/sign_release.py --new-key     # einmalig: Schlüsselpaar anlegen
  uv run --project backend python macos/sign_release.py "Was neu ist"  # je Version (macht build_dmg.sh)

Der private Schlüssel liegt nur auf dem Release-Mac (~/.config/vivi-release/signing.pem, gesichert aufbewahren!),
der öffentliche in backend/studirag/update-key.pem (gehört ins Repo und in jede Version)."""
import base64
import hashlib
import json
import os
import sys
import tomllib
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key

root = Path(__file__).resolve().parents[1]
public = root / "backend/studirag/update-key.pem"
keyfile = Path(os.environ.get("VIVI_SIGNING_KEY", Path.home() / ".config/vivi-release/signing.pem"))

if sys.argv[1:] == ["--new-key"]:
    if keyfile.exists():
        sys.exit(f"{keyfile} gibt es schon. Ein neuer Schlüssel würde alle installierten Versionen von Updates abschneiden.")
    key = Ed25519PrivateKey.generate()
    keyfile.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    sys.exit(f"Privater Schlüssel: {keyfile} (sichern!)\nÖffentlicher Schlüssel: {public} (committen)")

notes = " ".join(sys.argv[1:]).strip()
if not 1 <= len(notes) <= 2000:
    sys.exit("Bitte eine kurze Beschreibung angeben, was neu ist (1–2000 Zeichen).")
version = tomllib.loads((root / "backend/pyproject.toml").read_text())["project"]["version"]
key = load_pem_private_key(keyfile.read_bytes(), password=None)
with (root / f"release/Vivi-{version}.zip").open("rb") as archive:
    digest = hashlib.file_digest(archive, "sha256").hexdigest()
payload = json.dumps({"version": version, "notes": notes, "sha256": digest}, ensure_ascii=False).encode()
signature = key.sign(payload)
load_pem_public_key(public.read_bytes()).verify(signature, payload)  # passt der Schlüssel zur App?
manifest = root / "release/latest.json"
manifest.write_text(json.dumps({"payload": base64.b64encode(payload).decode(), "signature": base64.b64encode(signature).decode()}))
print(f"Signiert: {manifest} (Version {version})")
