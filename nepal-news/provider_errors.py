"""Keep vendor error details useful without displaying request headers, URLs or secrets."""

import json
import re
from urllib.error import HTTPError, URLError


def describe(err):
    if isinstance(err, HTTPError):
        provider = (
            "ElevenLabs"
            if err.url.startswith("https://api.elevenlabs.io/")
            else "OpenAI"
            if err.url.startswith("https://api.openai.com/")
            else "Provider"
        )
        try:
            obj = json.loads(err.read(32768))
            detail = obj.get("detail") or obj.get("error") or obj
            reason = (
                detail.get("code") or detail.get("status") or detail.get("type") or ""
            )
            reason = reason if re.fullmatch("[a-z_]{3,48}", reason) else ""
        except Exception:
            reason = ""
        msg = {
            400: "Check the selected model and input.",
            401: "Check the key and its permissions.",
            402: "Check available credits and the key’s credit cap.",
            403: "Check model and voice access for this plan.",
            404: "Check the model or voice ID.",
            429: "Check request limits and billing quota.",
        }.get(err.code, "No confirmed result. Check provider history before retrying.")
        if provider == "ElevenLabs" and err.code in (402, 403):
            msg += " Free API accounts cannot use Voice Library voices. You can import web recordings instead."
        return f"{provider} HTTP {err.code} {reason} — {msg}"
    if isinstance(err, URLError):
        return "Network error. Review provider history before retrying."
    if isinstance(err, ValueError):
        text = str(err)
        if not re.search(
            r"(?i)(sk[-_]|bearer |access_token|refresh_token|client_secret|https?://)",
            text,
        ):
            return text[:400]
    if isinstance(err, FileNotFoundError):
        return "A required file is missing. Run setup and check the output directory."
    return f"{type(err).__name__} — check your setup and provider account. No automatic retry was made."
