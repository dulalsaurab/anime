"""Local Nepal news desk. A voice is chosen by auditioning a single story."""

import argparse
import contextlib
import fcntl
import os
import shutil
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError

from desk import ROOT, TZ, check, collect, cutoff, day_now, dt, read, save, validate
from render import build, verify
from voices import PROVIDERS, cache_key, download, fingerprint, profile, sentences, sha


def preflight():
    for name in ["node", "ffmpeg", "ffprobe"]:
        check(shutil.which(name), "Install " + name)
    import subprocess

    subprocess.run(
        [
            "node",
            "-e",
            """const {GlobalFonts:f}=require('@napi-rs/canvas');
    if(!['Noto Sans Devanagari','Kohinoor Devanagari','Devanagari Sangam MN','Nirmala UI'].some(x=>f.has(x)))throw Error('Install Noto Sans Devanagari');""",
        ],
        cwd=ROOT,
        check=True,
    )
    check(
        "libx264"
        in subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True),
        "FFmpeg needs libx264",
    )


@contextlib.contextmanager
def lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".run.lock").open("a") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another job is running in this output folder")
        yield


def approved(root, p):
    receipt = root / "approved-voice.json"
    check(
        receipt.is_file(),
        "Audition and approve one voice before running a full edition",
    )
    chosen = read(receipt)
    check(
        chosen["profile"] == fingerprint(p),
        "Voice or settings changed. Audition this voice first.",
    )
    sample = root / "samples" / chosen["folder"]
    check(sha(sample / "manifest.json") == chosen["manifest"], "The audition changed")
    verify(sample)


def reviewed(folder, day):
    e = validate(read(folder / "edition.json"))
    check(e["sample"] is False and e["date"] == day, "Require a current live edition")
    check(
        read(folder / "checked.json")["edition"] == fingerprint(e),
        "Copy changed after verification. Recheck the edition.",
    )
    for s in e["stories"]:
        sentences(s["script"])
    return e


def research_day(root, day):
    folder = root / day
    check(dt.datetime.now(TZ) >= cutoff(day), "Wait for 06:00 Nepal time")
    if (folder / "checked.json").exists():
        return reviewed(folder, day)
    check(os.getenv("OPENAI_API_KEY"), "Missing OPENAI_API_KEY")
    folder.mkdir(exist_ok=True)
    e = collect(day, folder)
    save(folder / "checked.json", {"edition": fingerprint(e)})
    return reviewed(folder, day)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=[
            "demo",
            "sample",
            "download-voice",
            "approve-voice",
            "prepare",
            "daily",
            "render",
            "check",
        ],
    )
    parser.add_argument(
        "--provider", choices=PROVIDERS, default=os.getenv("NEWS_VOICE", "piper")
    )
    args = parser.parse_args()
    root = Path(os.getenv("NEWS_OUT", ROOT / "out")).expanduser().resolve()
    task = args.task
    if task == "check":
        preflight()
        validate(read(ROOT / "example/edition.json"))
        print("Offline prerequisites OK")
        return
    with lock(root):
        if task == "download-voice":
            return download()
        date = day_now()
        if task == "prepare":
            research_day(root, date)
            print("Checked draft", root / date / "edition.json")
            return
        preflight()
        if task in ("demo", "sample", "approve-voice"):
            check(
                task != "demo" or args.provider == "piper",
                "Use sample for a new voice. The recorded demo is Piper only.",
            )
            e = read(ROOT / "example/edition.json")
            p = profile(args.provider)
            if task == "approve-voice":
                folder = (
                    root
                    / "samples"
                    / (p["provider"] + "-" + fingerprint([e, p, False])[:12])
                )
                check(
                    folder.is_dir(),
                    "Run sample with this provider and listen before approval",
                )
                verify(folder)
                check(
                    input(
                        "After listening for accent, names, numbers and pacing, type APPROVE for this narrator: "
                    )
                    == "APPROVE",
                    "Approval cancelled",
                )
                save(
                    root / "approved-voice.json",
                    {
                        "profile": fingerprint(p),
                        "folder": folder.name,
                        "manifest": sha(folder / "manifest.json"),
                    },
                )
                print("Narrator selected locally.")
                return
            fixture = task == "demo"
        else:
            p = profile(args.provider)
            approved(root, p)
            e = (
                research_day(root, date)
                if task == "daily"
                else reviewed(root / date, date)
            )
            fixture = False
        if not fixture and p["provider"] != "piper":
            count = sum(
                len(s["script"])
                for s in e["stories"]
                if not (
                    root / ".audio" / cache_key(p, s["script"]) / "timing.json"
                ).exists()
            )
            check(
                count <= int(os.getenv("MAX_TTS_CHARS", "2600")),
                "Speech character budget exceeded",
            )
            print("Uncached script characters:", count)
        out = build(e, p, root, fixture)
        print("Listen and review:", out / "review.html")
        print("Local video:", out / "bulletin.mp4")


if __name__ == "__main__":
    try:
        main()
    except HTTPError as err:
        sys.exit(
            "Provider returned HTTP "
            + str(err.code)
            + ". Check access and quota before another attempt."
        )
    except (URLError, ValueError, KeyError, ImportError, OSError) as err:
        sys.exit("Held — " + str(err))
