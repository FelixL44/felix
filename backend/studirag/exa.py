"""Internetsuche über Exa: nur wenn sie im Chat „Internetsuche“ einschaltet.

Hinaus geht nur die Suchanfrage (ihre Frage, bei Rückfragen mit der vorigen); nie Dateien, Notizen oder Antworten.
Zurück kommen Ausschnitte („highlights“) der gefundenen Seiten; sie werden wie Fundstellen aus ihren Unterlagen
nummeriert, und das lokale Modell schreibt die Antwort.
"""

from urllib.parse import urlsplit

import httpx

from .storage import UserError

URL = "https://api.exa.ai/search"
# ~ so lang wie ein Abschnitt aus ihren Unterlagen (~500 Tokens): die Wartezeit auf dem i9 wächst mit dem Prompt
CHARS = 2000


def search(key: str, query: str, count: int, http: httpx.Client | None = None) -> list[dict]:
    """[{url, label, text}] der besten Seiten; feste deutsche Fehlermeldungen statt Antworttext von Exa."""
    if not key:
        raise UserError("Für die Internetsuche fehlt der Exa-Schlüssel. Bitte unter Einstellungen → Internetsuche eintragen.")
    body = {"query": query[:2000], "type": "auto", "numResults": count, "contents": {"highlights": {"maxCharacters": CHARS}}}
    # ohne Umgebungs-Proxies und Weiterleitungen: die Anfrage geht genau an api.exa.ai, nirgends sonst hin
    with http or httpx.Client(timeout=httpx.Timeout(30, connect=10), trust_env=False, follow_redirects=False) as client:
        try:
            r = client.post(URL, headers={"x-api-key": key}, json=body)
        except httpx.HTTPError:
            raise UserError("Exa ist nicht erreichbar. Ist der Laptop online? Sonst die Internetsuche oben ausschalten.") from None
    if r.status_code in (401, 403):
        raise UserError("Exa lehnt den API-Schlüssel ab. Bitte unter Einstellungen → Internetsuche prüfen.")
    if r.status_code == 402:
        raise UserError("Das Guthaben bei Exa ist aufgebraucht. Bitte auf dashboard.exa.ai nachsehen.")
    if r.status_code == 429:
        raise UserError("Zu viele Suchen in kurzer Zeit. Bitte gleich noch einmal versuchen.")
    if r.status_code != 200:  # Antworttext nicht zeigen: unbekannter Inhalt von außen
        raise UserError(f"Die Internetsuche hat nicht geklappt (Fehler {r.status_code}). Bitte gleich noch einmal versuchen.")
    found = []
    for hit in r.json().get("results", []):
        url, text = str(hit.get("url", "")), "\n".join(str(h) for h in hit.get("highlights") or [])
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or not text.strip():
            continue  # nur echte Webadressen: die Oberfläche öffnet sie per Klick
        title = " ".join(str(hit.get("title") or "").split())[:150] or parts.hostname
        found.append({"url": url, "label": f"{title} ({parts.hostname.removeprefix('www.')})", "text": text})
    return found
