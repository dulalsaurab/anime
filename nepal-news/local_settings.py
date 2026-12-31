"""Local configuration. Never send keys or refresh tokens back to the web UI."""

import json
import os
import re
import sys
from pathlib import Path

from desk import ROOT, check, read, save

SERVICE = "io.bihani.news"
MAC = sys.platform == "darwin"
SESSION = {}
SECRETS = ("OPENAI_API_KEY", "ELEVENLABS_API_KEY", "youtube-client", "youtube-token")


def home():
    p = Path(os.getenv("BIHANI_HOME", "~/.bihani")).expanduser().resolve()
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    return p


def editions():
    return home() / "editions"


def secret(name):
    check(name in SECRETS, "Unknown credential")
    if name in SESSION:
        return SESSION[name]
    if MAC:
        from keyring.backends.macOS import Keyring

        saved = Keyring().get_password(SERVICE, name)
        if saved:
            SESSION[name] = saved
            return saved
    return os.getenv(name, "") if name.endswith("API_KEY") else ""


def put(name, value):
    check(name in SECRETS, "Unknown credential")
    if MAC:
        from keyring.backends.macOS import Keyring

        vault = Keyring()
        if value:
            vault.set_password(SERVICE, name, value)
        elif vault.get_password(SERVICE, name) is not None:
            vault.delete_password(SERVICE, name)
    if value:
        SESSION[name] = value
    else:
        SESSION.pop(name, None)


def settings():
    first = ROOT / "starter.json"
    cfg = {
        "voice": os.getenv(
            "ELEVENLABS_VOICE_ID", read(first)["voice"] if first.exists() else ""
        ),
        "channel": os.getenv("YOUTUBE_CHANNEL_ID", ""),
        "model": "eleven_v3",
        "schedule": False,
        "autoupload": True,
    }
    path = home() / "settings.json"
    if path.exists():
        cfg.update(read(path))
    return cfg


def desktop_client(raw):
    try:
        c = json.loads(raw)["installed"]
        # Only allow Google endpoints. Discard unneeded fields in the pasted JSON.
        check(
            re.fullmatch(
                r"[A-Za-z0-9._-]+\.apps\.googleusercontent\.com", c["client_id"]
            ),
            "Invalid Google Desktop client ID",
        )
        check(
            isinstance(c["client_secret"], str) and 5 <= len(c["client_secret"]) < 512,
            "Missing Google client secret",
        )
        return json.dumps(
            {
                "installed": {
                    "client_id": c["client_id"],
                    "client_secret": c["client_secret"],
                    "auth_uri": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": ["http://localhost"],
                }
            }
        )
    except (KeyError, TypeError, ValueError, UnicodeError):
        raise ValueError(
            "Choose a Google OAuth Desktop app client JSON downloaded from Google Cloud."
        ) from None


def configure(form, client=None):
    old = settings()
    cfg = old.copy()
    for k in ["voice", "channel", "model"]:
        if k in form:
            cfg[k] = form[k].strip()
    check(
        not cfg["voice"]
        or (
            re.fullmatch("[A-Za-z0-9_-]{8,80}", cfg["voice"])
            and not cfg["voice"].startswith(("sk_", "sk-"))
        ),
        "Paste the voice ID from My Voices, not a key.",
    )
    check(
        not cfg["channel"] or re.fullmatch("UC[A-Za-z0-9_-]{22}", cfg["channel"]),
        "Use the 24-character channel ID starting with UC.",
    )
    check(cfg["model"] in ["eleven_v3", "eleven_v4"], "Unsupported model")
    changes = {}
    if client:
        changes["youtube-client"] = desktop_client(client)
    for k in SECRETS[:2]:
        value = form.get(k, "").strip()
        if value:
            check(
                12 <= len(value) <= 1024
                and value.isascii()
                and not re.search(r"\s", value),
                "Enter a valid provider key without whitespace.",
            )
            changes[k] = value
    if form.get("schedule") == "yes":
        check(
            cfg["voice"] and all(changes.get(k) or secret(k) for k in SECRETS[:2]),
            "Daily drafts need both API keys and a voice ID.",
        )
    if client or old["channel"] != cfg["channel"]:
        changes["youtube-token"] = ""
    for k, v in changes.items():
        put(k, v)
    save(home() / "settings.json", cfg)
    return cfg


def narrator():
    cfg = settings()
    check(cfg["voice"], "Add an ElevenLabs voice ID in Settings.")
    return dict(
        provider="elevenlabs", model=cfg["model"], voice=cfg["voice"], language="ne"
    )


def status():
    cfg = settings()
    return {
        **cfg,
        "keychain": MAC,
        "research": bool(secret("OPENAI_API_KEY")),
        "speech": bool(secret("ELEVENLABS_API_KEY")),
        "google": bool(secret("youtube-client")),
        "connected": bool(secret("youtube-token")) and bool(cfg["channel"]),
    }


def clear():
    for name in SECRETS:
        put(name, "")
    (home() / "settings.json").unlink(missing_ok=True)
