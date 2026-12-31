"""The web dashboard, CLI and local clock share these operations."""

import datetime as dt
import os

from desk import ROOT, TZ, check, collect, read, save
from local_settings import editions, narrator, secret, settings
from render import build
from run import lock, preflight, reviewed
from voices import cache_key, fingerprint, profile, sha


def edition_day(now=None):
    now = (now or dt.datetime.now(TZ)).astimezone(TZ)
    return (now - dt.timedelta(hours=6)).date().isoformat()


def today_folder():
    return editions() / edition_day()


def draft(day):
    folder = editions() / day
    if not (folder / "checked.json").is_file():
        return None
    # Drafts made before the four-section format cannot be built any more.
    if not all("section" in s for s in read(folder / "edition.json")["stories"]):
        return None
    return reviewed(folder, day)


def covered_before(day):
    """Yesterday's headlines, so each morning brings different news."""
    last = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    try:
        return [s["title"] for s in read(editions() / last / "edition.json")["stories"]]
    except (OSError, ValueError, KeyError):
        return []


def prepare(day, progress, fresh=False):
    folder = editions() / day
    if not fresh and (ready := draft(day)):
        return ready
    check(secret("OPENAI_API_KEY"), "Add your OpenAI API key under Settings.")
    folder.mkdir(parents=True, exist_ok=True)
    working = folder / "research"
    if fresh and working.exists():
        working.rename(
            folder / ("research-" + dt.datetime.now(TZ).strftime("%H%M%S-%f"))
        )
    # Keep the last complete edition usable until a complete replacement qualifies.
    e = collect(day, working, progress=progress, covered=covered_before(day))
    if (folder / "edition.json").exists() and read(folder / "edition.json") != e:
        (folder / "latest.json").unlink(missing_ok=True)
    save(folder / "edition.json", e)
    save(folder / "checked.json", {"edition": fingerprint(e)})
    return reviewed(folder, day)


def latest(folder):
    file = folder / "latest.json"
    if not file.exists():
        return None
    path = folder / read(file)["folder"]
    check(
        path.resolve().parent == folder.resolve() and path.is_dir(),
        "Invalid draft location",
    )
    return path


def select_output(path):
    save(
        path.parent / "latest.json",
        {"folder": path.name, "manifest": sha(path / "manifest.json")},
    )


def budget(p, e):
    count = sum(
        len(s["script"])
        for s in e["stories"]
        if not (
            editions() / ".audio" / cache_key(p, s["script"]) / "timing.json"
        ).exists()
    )
    check(
        count <= int(os.environ.get("MAX_TTS_CHARS", "5000")),
        "Uncached text exceeds MAX_TTS_CHARS. Check the scripts or import audio.",
    )


def deliver(folder, day, progress):
    """The scheduled handoff. Raising lets the clock retry, with the video kept."""
    from youtube import receipt, upload

    cfg = settings()
    if not cfg["autoupload"]:
        return "Automatic upload is off"
    if not cfg["channel"] or not secret("youtube-token"):
        return "Not uploaded. Connect YouTube in Settings."
    if receipt(day, cfg["channel"]).exists():
        return "Already sent. Check YouTube Studio."
    try:
        video = upload(
            folder, day, sha(folder / "manifest.json"), cfg["channel"], progress
        )
    except ValueError as ex:
        raise ValueError("The video is ready but was not uploaded. " + str(ex)) from ex
    return "Private upload received · " + video


def action(name, progress=print, params=None, files=None):
    params = params or {}
    with lock(editions()):
        day = edition_day()
        if name == "connect":
            from youtube import connect

            progress("Finish Google sign-in in your browser")
            return "Connected to " + connect()
        if name == "upload":
            from youtube import upload

            folder = latest(editions() / day)
            check(
                folder and params.get("confirmed") == "PRIVATE",
                "Review a current video first.",
            )
            video_id = upload(
                folder, day, params.get("digest"), params.get("channel"), progress
            )
            return "Private upload received · " + video_id
        if name in ("prepare", "fresh"):
            e = prepare(day, progress, name == "fresh")
            return f"{len(e['stories'])} scripts ready to review"
        check(
            name
            in (
                "daily",
                "generate",
                "render",
                "demo",
                "audition",
                "import",
                "import-sample",
            ),
            "Unknown action",
        )
        preflight()
        fixture = name == "demo"
        manual = name in ("import", "import-sample")
        if not fixture and not manual:
            check(
                secret("ELEVENLABS_API_KEY"),
                "Add your ElevenLabs API key, or prepare scripts and import MP3 files.",
            )
            p = narrator()
        if name in ("demo", "audition", "import-sample"):
            e = read(ROOT / "example/edition.json")
        elif name in ("daily", "generate"):
            e = prepare(day, progress)
        else:
            e = draft(day)
            check(e, "Prepare a complete script first.")
        if fixture:
            p = profile("piper")
        elif manual:
            check(
                files and len(files) == len(e["stories"]),
                "Choose one MP3 for each script.",
            )
            check(
                params.get("copy") == fingerprint(e),
                "Script changed. Check the recording order again.",
            )
            p = {
                "provider": "import",
                "model": "Imported MP3",
                "files": [sha(f) for f in files],
            }
        else:
            budget(p, e)
        out = build(e, p, editions(), fixture=fixture, imports=files, progress=progress)
        select_output(out)
        if e["sample"]:
            return "Sample ready for playback"
        ready = f"{len(e['stories'])}-story bulletin ready for review"
        if name == "daily":
            return ready + " · " + deliver(out, day, progress)
        return ready


def run_cli():
    import argparse

    from provider_errors import describe

    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=[
            "demo",
            "audition",
            "generate",
            "daily",
            "prepare",
            "render",
            "fresh",
            "connect",
            "tick",
        ],
    )
    args = parser.parse_args()
    try:
        if args.task == "tick":
            from clock import tick

            return tick()
        print(action(args.task))
        if args.task not in ("connect", "prepare", "fresh"):
            print(
                latest(
                    editions() / "samples"
                    if args.task in ("demo", "audition")
                    else today_folder()
                )
                / "review.html"
            )
    except Exception as exc:
        raise SystemExit(describe(exc)) from None


if __name__ == "__main__":
    run_cli()
