"""Die „Hülle“ ums Sprachmodell: lokales Ollama (Standard) und lokale OpenAI-kompatible Server.

Ein weiterer Provider braucht nur eine Klasse mit list_models(), chat_stream() und complete_json() und einen Eintrag in PROVIDERS.
Embeddings laufen immer über Ollama: Beim Indexieren gehen ganze Dokumente an das Modell, die sollen den
Rechner nie verlassen.
"""

import json
import re
from collections.abc import Iterator

import httpx

from . import ollama_peer

TIMEOUT = httpx.Timeout(600, connect=5)  # Intel-Mac: Laden + Lesen des Prompts kann Minuten dauern
# Qwen-Modelle rutschen selten ins Chinesische (beim Test 24.10.2026 mitten in einer deutschen Antwort);
# solche Antworten werden verworfen bzw. neu angefangen, in deutschen und englischen Unterlagen kommt die Schrift nicht vor
FOREIGN_SCRIPT = re.compile(r"[　-〿㐀-䶿一-鿿＀-￯]")
SLOW_TIMEOUT = httpx.Timeout(1800, connect=5)  # Antworten ohne Streaming (Karteikarten) kommen erst ganz am Ende
EMBEDDING_FAMILIES = {"bert", "nomic-bert", "xlm-roberta"}  # gehören nicht ins Chat-Modell-Dropdown
# Cloud-Anbieter, denen sie Ordner freigeben kann (folders.freigabe). Pro Anbieter statt pro Modell, weil die Ausschnitte
# an die Firma gehen; der Serverstandort steht im Namen, damit sie danach entscheiden kann (z. B. EU ja, USA nein).
ANBIETER = {"anthropic": "Claude (Anthropic, USA)", "mistral": "Mistral (EU)"}
CLOUD = ("Dieses Modell läuft in der Ollama-Cloud, nicht auf diesem Rechner: Ollama würde deine Unterlagen an ollama.com "
         "schicken. Vivi nutzt nur lokale Modelle. Bitte in den Einstellungen ein lokales Modell wählen.")


def is_cloud(name: str, info: dict) -> bool:
    """Ollama-Cloud-Modell? Ollama leitet sie an ollama.com weiter, die Peer-Prüfung sieht nur den lokalen Ollama-Prozess.

    Erkennbar an remote_host/remote_model (in /api/tags und /api/show), zur Sicherheit auch am Namen („…-cloud“).
    """
    return bool(info.get("remote_host") or info.get("remote_model")) or short(name).lower().endswith(("-cloud", ":cloud"))
INCOMPLETE_REPLY = "Die Antwort wurde nicht vollständig übertragen. Bitte noch einmal versuchen."
EMPTY_REPLY = "Das Modell hat keine Antwort geliefert. Bitte noch einmal versuchen."


class ProviderError(Exception):
    """Modell nicht erreichbar oder Fehler beim Modell; die Meldung sieht die Nutzerin (HTTP 503)."""


class EmbedderUnavailable(ProviderError):
    """Ollama fehlt oder das Embedding-Modell ist nicht geladen; die Indexierung pausiert."""


def local_url(url: str) -> str:
    """Nur Loopback; denselben URL-Parser wie die HTTP-Anfragen verwenden."""
    try:
        parsed = httpx.URL(url)
        if (parsed.scheme in ("http", "https") and parsed.host in ("localhost", "127.0.0.1", "::1")
                and (parsed.port is None or 1 <= parsed.port <= 65535)
                and not parsed.userinfo and not parsed.query and not parsed.fragment):
            # localhost nicht über DNS/hosts auflösen: Dokumente bleiben garantiert an Loopback adressiert.
            return str(parsed.copy_with(host="127.0.0.1" if parsed.host == "localhost" else parsed.host)).rstrip("/")
    except (httpx.InvalidURL, ValueError, TypeError):
        pass
    raise ProviderError("Vivi erlaubt nur Modell-Server auf diesem Rechner. Bitte eine lokale Adresse mit 127.0.0.1, localhost oder [::1] verwenden.")


def short(name: str) -> str:
    return name.removesuffix(":latest")


def not_installed(model: str) -> str:
    """„nicht installiert“ muss drinbleiben: daran erkennt telemetry.error_code den Fall."""
    if short(model).startswith("felix-"):  # Fachmodelle gibt es nicht zum Herunterladen (training/)
        return f"Das Fachmodell „{model}“ ist in Ollama nicht installiert. Es wird mit „ollama create“ angelegt (siehe training/)."
    return f"Das Chat-Modell „{model}“ ist in Ollama nicht installiert. Im Terminal: ollama pull {model}"


def _ollama_post(url: str, *, json: dict, timeout, trust_env=False, follow_redirects=False):
    with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
        return client.post(url, **ollama_peer.request_options(json))


def ollama_embed(texts: list[str], url: str, model: str) -> list[list[float]]:
    try:
        url = local_url(url)
    except ProviderError as e:
        raise EmbedderUnavailable(str(e)) from None
    if is_cloud(model, {}):  # nur am Namen: ein /api/show je Paket würde das Einlesen bremsen; Cloud-Suchmodelle gibt es nicht
        raise EmbedderUnavailable(CLOUD)
    try:
        r = _ollama_post(f"{url}/api/embed", json={"model": model, "input": texts, "keep_alive": "30m"}, timeout=TIMEOUT, trust_env=False, follow_redirects=False)
    except httpx.TransportError:
        raise EmbedderUnavailable("Ollama ist nicht erreichbar oder die Verbindung konnte nicht bestätigt werden. Bitte die Ollama-App starten.") from None
    if r.status_code == 404:
        raise EmbedderUnavailable(f"Das Modell „{model}“ fehlt in Ollama. Im Terminal laden mit: ollama pull {model}")
    r.raise_for_status()
    return r.json()["embeddings"]


def warm_up(settings: dict, model: str) -> None:
    """Lädt Such- und Sprachmodell in Ollama, bevor die erste Frage kommt (Fehler egal: dann lädt die Frage selbst).

    Das erste Laden kostet sonst bis zu einer Minute (Windows-Test: erste Antwort 50 s, danach 5–7 s).
    num_ctx muss zur echten Anfrage passen, sonst lädt Ollama das Modell noch einmal neu (gemessen).
    """
    try:
        url = local_url(settings["ollama_url"])
    except ProviderError:
        return  # Vorladen darf nie stören; der Konfigurationsfehler steht im Banner.
    calls = []
    if model and settings["provider"] == "ollama" and not is_cloud(model, {}):  # Cloud-Modell: nicht einmal vorladen
        options = {"num_ctx": settings["num_ctx"]}
        calls.append(("/api/chat", {"model": model, "messages": [], "keep_alive": "30m", "options": options}))
    # Suchmodell erst danach: lädt Ollama das große Modell als zweites, wirft es das kleine wieder hinaus (gemessen)
    calls.append(("/api/embed", {"model": settings["embed_model"], "input": "x", "keep_alive": "30m"}))
    for path, body in calls:
        try:
            httpx.post(f"{url}{path}", json=body, timeout=TIMEOUT, trust_env=False, follow_redirects=False)
        except httpx.HTTPError:
            pass


def _open_stream(url: str, body: dict, headers: dict, unreachable: str) -> tuple[httpx.Client, httpx.Response]:
    """Startet eine Streaming-Anfrage; Verbindungsfehler werden schon hier zu ProviderError (vor dem ersten Token)."""
    url = local_url(url)
    client = httpx.Client(timeout=TIMEOUT, trust_env=False, follow_redirects=False)
    try:
        options = ollama_peer.request_options(body) if url.endswith("/api/chat") else {"json": body, "headers": headers}
        return client, client.send(client.build_request("POST", url, **options), stream=True)
    except httpx.TransportError:
        client.close()
        raise ProviderError(unreachable) from None


def _fail(client: httpx.Client, response: httpx.Response) -> str:
    """Liest die Fehlermeldung des Servers und schließt die Verbindung."""
    try:
        body = response.read().decode(errors="replace")
        return json.loads(body).get("error", body) if body.startswith("{") else body
    finally:
        response.close()
        client.close()


def _check_finish(reason: str | None) -> None:
    if reason in ("length", "max_tokens"):
        raise ProviderError("Das Modell hat sein Ausgabelimit erreicht. Die Antwort ist unvollständig. Bitte die Frage oder den Auftrag verkürzen und erneut versuchen.")
    if reason in ("content_filter", "tool_calls", "function_call"):
        raise ProviderError("Das Modell hat die Textantwort nicht vollständig ausgegeben. Bitte noch einmal versuchen.")


class Ollama:
    def __init__(self, settings: dict):
        self.url, self.settings = local_url(settings["ollama_url"]), settings

    def list_models(self) -> list[str]:
        try:
            response = httpx.get(f"{self.url}/api/tags", timeout=5, trust_env=False, follow_redirects=False)
        except httpx.TransportError:
            raise ProviderError("Ollama ist nicht erreichbar oder die Verbindung konnte nicht bestätigt werden. Bitte die Ollama-App starten.") from None
        if response.status_code != 200:
            raise ProviderError(f"Ollama meldet einen Fehler (HTTP {response.status_code}).")
        models = response.json()["models"]
        return sorted(
            short(m["name"]) for m in models
            if m.get("details", {}).get("family") not in EMBEDDING_FAMILIES and not is_cloud(m["name"], m)
        )

    def thinks(self, model: str) -> bool:
        """Kann das Modell „denken“ (z. B. qwen3)? Manche denken immer, auch mit think=false.

        Läuft vor jeder Chat-/Lernanfrage und bricht bei Cloud-Modellen ab, bevor Inhalte rausgehen. Lässt sich das
        Modell nicht prüfen, wird auch nichts gesendet.
        """
        if is_cloud(model, {}):
            raise ProviderError(CLOUD)
        try:
            response = httpx.post(f"{self.url}/api/show", json={"model": model}, timeout=10, trust_env=False, follow_redirects=False)
            info = response.json() if response.status_code == 200 else {}  # 404 = nicht installiert, meldet die Anfrage selbst
        except (httpx.HTTPError, ValueError):
            raise ProviderError("Ollama ist nicht erreichbar, das Modell ließ sich nicht prüfen. Bitte die Ollama-App starten.") from None
        if not isinstance(info, dict):
            info = {}
        if is_cloud(model, info):
            raise ProviderError(CLOUD)
        return "thinking" in info.get("capabilities", [])

    def chat_stream(self, model: str, messages: list[dict]) -> Iterator[str]:
        self.thinks(model)  # bricht bei Cloud-Modellen ab, bevor Inhalte rausgehen
        body = {
            "model": model,
            "messages": messages,
            "stream": True,
            # Nie denken lassen: Ollama 0.40 hält sich bei qwen3.5 sauber an think=false (keine Gedanken in der Antwort,
            # 77 statt 747 Tokens, 12.12.2026). Bis dahin stand hier think=true, weil qwen3:4b unter älterem Ollama
            # seine Gedanken trotz false in die Antwort schrieb; ein trotzdem geliefertes „thinking“ wird unten verworfen.
            "think": False,
            "keep_alive": "30m",  # Modell bleibt geladen; Neuladen kostet auf dem Intel-Mac viele Sekunden
            "options": {"temperature": self.settings["temperature"], "num_ctx": self.settings["num_ctx"]},
        }
        client, response = _open_stream(
            f"{self.url}/api/chat", body, {}, f"Ollama ist nicht erreichbar ({self.url}). Bitte die Ollama-App starten."
        )
        if response.status_code == 404:
            _fail(client, response)
            raise ProviderError(not_installed(model))
        if response.status_code != 200:
            raise ProviderError(f"Ollama meldet einen Fehler: {_fail(client, response)}")

        def tokens():
            finished = has_text = False
            pending = ""  # Leerraum vor dem ersten Wort noch nicht als Antwort speichern.
            try:
                for line in response.iter_lines():
                    if not line:
                        continue
                    data = _parse_json(line)
                    if "error" in data:  # z. B. zu wenig Arbeitsspeicher mitten in der Antwort
                        raise ProviderError(f"Ollama meldet einen Fehler: {data['error']}")
                    if text := (data.get("message") or {}).get("content"):  # message.thinking wird nicht gezeigt
                        pending += text
                        if has_text or pending.strip():
                            has_text = True
                            text, pending = pending, ""
                            yield text
                    if data.get("done"):
                        _check_finish(data.get("done_reason"))
                        finished = True
                        break
                if not finished:
                    raise ProviderError(INCOMPLETE_REPLY)
                if not has_text:
                    raise ProviderError(EMPTY_REPLY)
            except httpx.TransportError:
                raise ProviderError(INCOMPLETE_REPLY) from None
            finally:
                response.close()
                client.close()

        return tokens()

    def complete_json(self, model: str, messages: list[dict], schema: dict) -> dict:
        """Antwort im vorgegebenen JSON-Schema (Ollama erzwingt das Format beim Erzeugen)."""
        self.thinks(model)  # bricht bei Cloud-Modellen ab, bevor Inhalte rausgehen
        body = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,  # wie chat_stream
            "format": schema,
            "keep_alive": "30m",
            "options": {"temperature": self.settings["temperature"], "num_ctx": self.settings["num_ctx"]},
        }
        try:
            r = _ollama_post(f"{self.url}/api/chat", json=body, timeout=SLOW_TIMEOUT, trust_env=False, follow_redirects=False)
        except httpx.TransportError:
            raise ProviderError(f"Ollama ist nicht erreichbar ({self.url}). Bitte die Ollama-App starten.") from None
        if r.status_code == 404:
            raise ProviderError(not_installed(model))
        if r.status_code != 200:
            raise ProviderError(f"Ollama meldet einen Fehler: {r.text[:300]}")
        data = _parse_json(r.text)
        _check_finish(data.get("done_reason"))
        if data.get("done") is False:
            raise ProviderError(INCOMPLETE_REPLY)
        return _parse_json((data.get("message") or {}).get("content"))


def _parse_json(text: str | None) -> dict:
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        raise ProviderError("Das Modell hat keine lesbare Antwort geliefert. Bitte noch einmal versuchen.") from None
    if not isinstance(data, dict) or not data:
        raise ProviderError("Das Modell hat keine lesbare Antwort geliefert. Bitte noch einmal versuchen.")
    return data


class OpenAICompatible:
    def __init__(self, settings: dict):
        if not settings["openai_url"]:
            raise ProviderError("Bitte in den Einstellungen die Adresse des Servers eintragen (meist mit /v1 am Ende).")
        self.url, self.settings = local_url(settings["openai_url"]), settings
        # Ollamas eigene /v1-Schnittstelle nur über den Ollama-Provider: nur dort prüft Vivi Cloud-Modelle per /api/show
        # und den annehmenden Prozess (ollama_peer). Über /v1 könnte ein Cloud-Modell Unterlagen an ollama.com geben.
        try:
            ollama = httpx.URL(local_url(settings["ollama_url"]))
        except ProviderError:
            ollama = None
        own = httpx.URL(self.url)
        if ollama is not None and own.port == ollama.port:  # beide sind per local_url Loopback: gleicher Port = Ollama (auch [::1] vs. 127.0.0.1)
            raise ProviderError("Diese Adresse ist Ollama. Bitte bei „Wo läuft das Modell?“ die Option „Ollama auf diesem Rechner“ wählen: "
                                "nur dort kann Vivi Cloud-Modelle zuverlässig erkennen und ablehnen.")
        self.headers = {"Authorization": f"Bearer {settings['openai_api_key']}"} if settings["openai_api_key"] else {}

    def _error(self, status: int, detail: str) -> ProviderError:
        if status in (401, 403):
            return ProviderError("Der Server hat die Anmeldung abgelehnt. Bitte den API-Schlüssel prüfen.")
        if status == 404:
            return ProviderError("Adresse oder Modell nicht gefunden. Die Adresse endet meist auf /v1.")
        return ProviderError(f"Der Server meldet einen Fehler: {detail}")

    def list_models(self) -> list[str]:
        try:
            r = httpx.get(f"{self.url}/models", headers=self.headers, timeout=10, trust_env=False, follow_redirects=False)
        except httpx.TransportError:
            raise ProviderError(f"Der Server unter {self.url} ist nicht erreichbar.") from None
        if r.status_code != 200:
            raise self._error(r.status_code, r.text)
        return sorted(m["id"] for m in r.json()["data"] if not is_cloud(m["id"], m))

    def chat_stream(self, model: str, messages: list[dict]) -> Iterator[str]:
        if is_cloud(model, {}):  # nur am Namen: fremde Server kennen kein /api/show
            raise ProviderError(CLOUD)
        body = {"model": model, "messages": messages, "stream": True, "temperature": self.settings["temperature"]}
        client, response = _open_stream(
            f"{self.url}/chat/completions", body, self.headers, f"Der Server unter {self.url} ist nicht erreichbar."
        )
        if response.status_code != 200:
            raise self._error(response.status_code, _fail(client, response))

        def tokens():
            finished = has_text = False
            pending = ""
            try:
                for line in response.iter_lines():  # Server-Sent Events: „data: {…}“, Ende mit „data: [DONE]“
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        finished = True
                        break
                    data = _parse_json(payload)
                    if "error" in data:
                        raise ProviderError("Der Server meldet einen Fehler während der Antwort. Bitte noch einmal versuchen.")
                    choices = data.get("choices") or [{}]
                    if text := (choices[0].get("delta") or {}).get("content"):
                        pending += text
                        if has_text or pending.strip():
                            has_text = True
                            text, pending = pending, ""
                            yield text
                    reason = choices[0].get("finish_reason")
                    _check_finish(reason)
                    if reason is not None:
                        finished = True
                        break
                if not finished:
                    raise ProviderError(INCOMPLETE_REPLY)
                if not has_text:
                    raise ProviderError(EMPTY_REPLY)
            except httpx.TransportError:
                raise ProviderError(INCOMPLETE_REPLY) from None
            finally:
                response.close()
                client.close()

        return tokens()


    def complete_json(self, model: str, messages: list[dict], schema: dict) -> dict:
        if is_cloud(model, {}):
            raise ProviderError(CLOUD)
        body = {
            "model": model,
            "messages": messages,
            "temperature": self.settings["temperature"],
            "response_format": {"type": "json_schema", "json_schema": {"name": "antwort", "schema": schema}},
        }
        try:
            r = httpx.post(f"{self.url}/chat/completions", json=body, headers=self.headers, timeout=SLOW_TIMEOUT, trust_env=False, follow_redirects=False)
        except httpx.TransportError:
            raise ProviderError(f"Der Server unter {self.url} ist nicht erreichbar.") from None
        if r.status_code != 200:
            raise self._error(r.status_code, r.text[:300])
        choice = (_parse_json(r.text).get("choices") or [{}])[0]
        _check_finish(choice.get("finish_reason"))
        return _parse_json((choice.get("message") or {}).get("content"))


PROVIDERS = {"ollama": Ollama, "openai": OpenAICompatible}


def get_provider(settings: dict):
    return PROVIDERS[settings["provider"]](settings)
