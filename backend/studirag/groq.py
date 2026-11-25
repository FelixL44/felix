"""Aufnahmen über Groq abschreiben: nur eigene Aufnahmen, nur auf ausdrücklichen Wunsch pro Datei.

Läuft im Lese-Kindprozess anstelle der lokalen Spracherkennung (indexing.transcribe). Groq nimmt im Free-Tier
höchstens 25 MB je Anfrage. Deshalb rechnet Félix die Aufnahme auf 16 kHz mono herunter (macht Groq intern ohnehin)
und schickt sie in Stücken von ~10 min als FLAC: ~1,2 MB/min bei Sprache, höchstens 1,9 MB/min (= unkomprimiert),
also auch ein 10,5-min-Stück sicher unter 25 MB. Geschnitten wird an der leisesten Stelle nahe der Marke, damit kein
Wort halbiert wird; die Zeiten jedes Stücks werden um seinen Anfang verschoben.
"""

import json
import sqlite3
import time
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import httpx
import numpy as np

from .indexing import IndexingError

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3"  # genauer als „-turbo“; beide kosten im Free-Tier nichts
RATE = 16_000
PIECE_S = 600
SEARCH_S = 30  # Schnitt an der leisesten Zehntelsekunde ±30 s um die Marke
MAX_WAIT_S = 3600  # Rate-Limit: höchstens so lange am Stück warten, dann neuer Versuch über „Erneut versuchen“


def api_key(conn: sqlite3.Connection) -> str:
    """Gespeicherter Schlüssel (settings.groq_api_key) ohne settings.py zu importieren (das importiert api.py)."""
    row = conn.execute("SELECT value FROM settings WHERE key = 'groq_api_key'").fetchone()
    return json.loads(row[0]) if row else ""


def cut_points(audio: np.ndarray) -> list[int]:
    """Anfänge der Stücke (Index in audio): alle ~10 min an der leisesten Stelle in der Nähe."""
    frame = RATE // 10
    starts = [0]
    while len(audio) - starts[-1] > (PIECE_S + SEARCH_S) * RATE:
        lo = starts[-1] + (PIECE_S - SEARCH_S) * RATE
        window = audio[lo : lo + 2 * SEARCH_S * RATE]
        energy = (window[: len(window) // frame * frame].reshape(-1, frame) ** 2).mean(axis=1)
        starts.append(lo + int(energy.argmin()) * frame)
    return starts


def flac(piece: np.ndarray) -> bytes:
    import av

    buf = BytesIO()
    with av.open(buf, "w", format="flac") as out:
        stream = out.add_stream("flac", rate=RATE, layout="mono")
        frame = av.AudioFrame.from_ndarray((np.clip(piece, -1, 1) * 32767).astype(np.int16)[None, :], format="s16", layout="mono")
        frame.sample_rate = RATE
        for packet in [*stream.encode(frame), *stream.encode(None)]:
            out.mux(packet)
    return buf.getvalue()


def segments(path: Path, report: Callable[..., None], key: str, http: httpx.Client | None = None) -> list[tuple[float, str]]:
    """(Start in Sekunden, Text) für die ganze Aufnahme. report(anteil, wartet_s=None) zeigt den Fortschritt."""
    from faster_whisper.audio import decode_audio

    audio = decode_audio(str(path), sampling_rate=RATE)
    starts = [*cut_points(audio), len(audio)]
    found: list[tuple[float, str]] = []
    # ohne Umgebungs-Proxies und Weiterleitungen: die Aufnahme geht genau an api.groq.com, nirgends sonst hin
    with http or httpx.Client(timeout=httpx.Timeout(300, connect=15), trust_env=False, follow_redirects=False) as client:
        for start, end in zip(starts, starts[1:]):
            report(start / len(audio))
            body = _post(client, key, flac(audio[start:end]), lambda wait: report(start / len(audio), wait))
            found += [(start / RATE + float(s["start"]), str(s["text"])) for s in body.get("segments", [])]
    report(1.0)
    return found


def _post(client: httpx.Client, key: str, data: bytes, waiting: Callable[[int], None]) -> dict:
    waited = 0
    while True:
        try:
            r = client.post(
                URL,
                headers={"Authorization": f"Bearer {key}"},
                data={"model": MODEL, "response_format": "verbose_json", "temperature": "0"},
                files={"file": ("stueck.flac", data, "audio/flac")},
            )
        except httpx.HTTPError:
            raise IndexingError("Groq ist nicht erreichbar. Ist der Laptop online? Sonst „Doch lokal abschreiben“ wählen.") from None
        if r.status_code == 429 and waited < MAX_WAIT_S:  # Minuten-Limit erreicht: warten, wie Groq es sagt
            wait = min(int(float(r.headers.get("retry-after", 60))) + 1, MAX_WAIT_S)
            waiting(wait)
            time.sleep(wait)
            waited += wait
            continue
        if r.status_code in (401, 403):
            raise IndexingError("Groq lehnt den API-Schlüssel ab. Bitte unter Einstellungen → Aufnahmen prüfen.")
        if r.status_code == 429:
            raise IndexingError("Das Groq-Limit ist für heute erreicht. „Erneut versuchen“ geht später weiter, oder „Doch lokal abschreiben“.")
        if r.status_code != 200:  # Antworttext nicht zeigen: unbekannter Inhalt von außen
            raise IndexingError(f"Groq konnte die Aufnahme nicht abschreiben (Fehler {r.status_code}). „Erneut versuchen“ oder „Doch lokal abschreiben“.")
        return r.json()
