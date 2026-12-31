"""One selected narrator per edition. No automatic fallback or repeat charge."""

import base64
import hashlib
import html
import json
import os
import re
import subprocess
import time
import urllib.request
import wave
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError

from desk import NETWORK, REJECTED, ROOT, check, patient, post, read, save
from local_settings import secret

MODELS = ROOT / "models"
MODEL = "ne_NP-chitwan-medium.onnx"
HASHES = {
    MODEL: "093c497b0cbe9385bb3af2f2cf3fbc400fe1e07803b2ab43e369c49991ba7e82",
    MODEL + ".json": "809d4d4b8656e85d9cb3aa48c716f3459e2c585609a22918558f2367e627e7b3",
}
MAX_ATTEMPTS = 2
PROVIDERS = ("piper", "elevenlabs", "azure")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fingerprint(o):
    return hashlib.sha256(
        json.dumps(o, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def download():
    MODELS.mkdir(exist_ok=True)
    for name, digest in HASHES.items():
        dst = MODELS / name
        if dst.exists() and sha(dst) == digest:
            continue
        tmp = dst.with_suffix(dst.suffix + ".part")
        url = (
            "https://huggingface.co/rhasspy/piper-voices/resolve/main/ne/ne_NP/chitwan/medium/"
            + name
        )
        with urllib.request.urlopen(url, timeout=120) as response, tmp.open("wb") as f:
            while chunk := response.read(524288):
                f.write(chunk)
        check(sha(tmp) == digest, "Voice download differs from pinned version")
        tmp.replace(dst)
    print("Chitwan model matched both expected file hashes.")


def profile(provider):
    if provider == "elevenlabs":
        vid = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
        check(
            re.fullmatch(r"[A-Za-z0-9_-]{8,80}", vid),
            "Set ELEVENLABS_VOICE_ID to one voice from your library",
        )
        model = os.getenv("ELEVENLABS_MODEL", "eleven_v3")
        check(model in ("eleven_v3", "eleven_v4"), "Use eleven_v3 or eleven_v4")
        return dict(provider=provider, model=model, voice=vid, language="ne")
    if provider == "azure":
        v = os.getenv("AZURE_VOICE", "ne-NP-HemkalaNeural")
        check(v in ("ne-NP-HemkalaNeural", "ne-NP-SagarNeural"), "Invalid Azure voice")
        return dict(provider=provider, model="ne-NP", voice=v, rate="-4%")
    check(provider == "piper", "Unknown speech provider")
    return dict(
        provider="piper",
        model=MODEL,
        voice="Chitwan",
        length_scale=1.16,
        noise_scale=0.40,
        noise_w_scale=0.23,
    )


def require_credentials(p):
    required = {
        "elevenlabs": ["ELEVENLABS_API_KEY"],
        "azure": ["AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"],
        "piper": [],
    }
    for k in required[p["provider"]]:
        check(
            (secret(k) if k == "ELEVENLABS_API_KEY" else os.getenv(k, "")).strip(),
            "Missing environment variable " + k,
        )
    if p["provider"] == "azure":
        check(
            re.fullmatch("[a-z0-9]+", os.environ["AZURE_SPEECH_REGION"]), "Bad region"
        )
    if p["provider"] == "piper":
        load_piper()


def sentences(text):
    check(
        not re.search(r"[0-9०-९A-Za-z<>\[\]{}]|https?:", text),
        "Spell numbers, acronyms and units out in spoken Nepali",
    )
    parts = [s.strip() + "।" for s in text.split("।") if s.strip()]
    check(
        text == " ".join(parts) and 1 <= len(parts) <= 6,
        "Use a single space after each Nepali sentence and end with ।",
    )
    check(
        all(2 <= len(s.split()) <= 23 for s in parts), "Use short, complete sentences"
    )
    return parts


def duration(path):
    with wave.open(str(path), "rb") as f:
        check(f.getsampwidth() == 2 and f.getnchannels() == 1, "Expected mono PCM")
        return f.getnframes() / f.getframerate()


@lru_cache(maxsize=1)
def load_piper():
    for name, digest in HASHES.items():
        file = MODELS / name
        check(
            file.exists() and sha(file) == digest,
            "Run python run.py download-voice first",
        )
    from piper_tts import PiperVoice

    return PiperVoice.load(MODELS / MODEL)


def piper(p, lines, output):
    from piper_tts import SynthesisConfig

    voice = load_piper()
    config = SynthesisConfig(
        length_scale=p["length_scale"],
        noise_scale=p["noise_scale"],
        noise_w_scale=p["noise_w_scale"],
        volume=0.88,
    )
    cues = []
    with wave.open(str(output), "wb") as f:
        f.setparams((1, 2, 22050, 0, "NONE", ""))
        for i, line in enumerate(lines):
            if i:
                f.writeframes(bytes(2 * round(0.23 * 22050)))
            start = f.getnframes() / 22050
            for chunk in voice.synthesize(line, config):
                check(chunk.sample_rate == 22050, "Piper sample rate changed")
                f.writeframes(chunk.audio_int16_bytes)
            end = f.getnframes() / 22050
            check(end > start + 0.25, "Empty spoken sentence")
            cues.append([start, end, line])
    return cues


def eleven_request(p, text):
    body = {"model_id": p["model"], "language_code": "ne"}
    if p["model"] == "eleven_v3":
        route = "text-to-speech/" + p["voice"]
        body["text"] = text
    else:
        route = "text-to-dialogue"
        body["inputs"] = [{"voice_id": p["voice"], "text": text}]
    return (
        "https://api.elevenlabs.io/v1/"
        + route
        + "/with-timestamps?output_format=mp3_44100_128",
        body,
    )


def alignment(lines, a):
    if not isinstance(a, dict):
        return []
    chars = a.get("characters", [])
    starts = a.get("character_start_times_seconds", [])
    ends = a.get("character_end_times_seconds", [])
    if (
        not chars
        or len(chars) != len(starts)
        or len(starts) != len(ends)
        or "".join(chars) != " ".join(lines)
    ):
        return []
    cues = []
    start = 0
    for i, c in enumerate(chars):
        if c.isspace() and i == start:
            start += 1
        if c.endswith("।"):
            if len(cues) == len(lines):
                return []
            cues.append([float(starts[start]), float(ends[i]), lines[len(cues)]])
            start = i + 1
    return cues if len(cues) == len(lines) else []


def eleven(p, lines, output):
    endpoint, body = eleven_request(p, " ".join(lines))
    data = json.loads(
        # A 429 was refused before synthesis, so waiting and asking again is free.
        patient(
            lambda: post(
                endpoint,
                {
                    "xi-api-key": secret("ELEVENLABS_API_KEY"),
                    "Content-Type": "application/json",
                },
                json.dumps(body, ensure_ascii=False).encode(),
                100,
            ),
            REJECTED,
            network=False,
        )
    )
    mp3 = base64.b64decode(data["audio_base64"], validate=True)
    check(len(mp3) > 2000, "Short or invalid audio from ElevenLabs")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "mp3",
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            str(output),
        ],
        input=mp3,
        check=True,
    )
    return alignment(lines, data.get("alignment"))


def azure(p, lines, output):
    zone = os.environ["AZURE_SPEECH_REGION"]
    ssml = '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="ne-NP"><voice name="{}"><prosody rate="{}">{}</prosody></voice></speak>'.format(
        p["voice"], p["rate"], html.escape(" ".join(lines))
    )
    hdr = {
        "Ocp-Apim-Subscription-Key": os.environ["AZURE_SPEECH_KEY"],
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
        "User-Agent": "NepalMorningDesk",
    }
    buf = post(
        "https://" + zone + ".tts.speech.microsoft.com/cognitiveservices/v1",
        hdr,
        ssml.encode(),
        90,
    )
    check(buf[:4] == b"RIFF" and len(buf) > 20000, "Bad Azure speech response")
    output.write_bytes(buf)
    return []


def cache_key(p, script):
    return fingerprint([p, script, "voice-2"])


def speech(p, script, cache):
    """Return cached narration or request it.

    A lost reply may already have been charged. One repeat is allowed per script,
    so a dropped connection costs at most one extra clip.
    """
    lines = sentences(script)
    key = cache_key(p, script)
    folder = Path(cache) / key
    folder.mkdir(parents=True, exist_ok=True)
    meta = folder / "timing.json"
    file = folder / "source.wav"
    if meta.exists():
        m = read(meta)
        check(
            file.is_file() and sha(file) == m["digest"],
            "Damaged narration cache. Inspect " + str(folder),
        )
        return file, m
    require_credentials(p)
    lock = folder / "pending"
    attempts = int(lock.read_text().strip() or 1) if lock.exists() else 0
    check(
        attempts < MAX_ATTEMPTS,
        "Interrupted request. Check the provider history before clearing " + str(lock),
    )
    lock.write_text(str(attempts + 1))
    tmp = folder / "building.wav"
    try:
        cues = {"piper": piper, "elevenlabs": eleven, "azure": azure}[p["provider"]](
            p, lines, tmp
        )
        secs = duration(tmp)
        check(2 < secs < 80, "Implausible narration length")
        kind = "sentence audio" if p["provider"] == "piper" else "provider timestamps"
        cursor = 0
        for start, end, _ in cues:
            if not cursor <= start < end <= secs + 0.08:
                cues = []
                break
            cursor = end
        if not cues:
            kind = "estimate — review required"
            weights = [len(x.split()) for x in lines]
            cues = [
                [
                    secs * sum(weights[:i]) / sum(weights),
                    secs * sum(weights[: i + 1]) / sum(weights),
                    s,
                ]
                for i, s in enumerate(lines)
            ]
        tmp.replace(file)
        m = {"timing": kind, "cues": cues, "digest": sha(file), "duration": secs}
        save(meta, m)
        lock.unlink()
        return file, m
    except NETWORK as err:
        if isinstance(err, HTTPError) and 400 <= err.code < 500:
            lock.unlink(missing_ok=True)
            raise
        if attempts + 1 >= MAX_ATTEMPTS:
            raise
        time.sleep(10)
        return speech(p, script, cache)
    except BaseException:
        if p["provider"] == "piper":
            lock.unlink(missing_ok=True)
        raise
