"""Bihani runs on the Mac's loopback interface. No external web assets."""

import os
import re
import secrets
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

import clock
import local_settings as cfg
from desk import ROOT, check, read
from pipeline import action, draft, edition_day, latest
from provider_errors import describe
from voices import fingerprint, sha
from youtube import receipt

APP = Flask(__name__)
APP.config.update(
    MAX_CONTENT_LENGTH=128 * 1024 * 1024,
    MAX_FORM_MEMORY_SIZE=131072,
    TRUSTED_HOSTS=["127.0.0.1"],
)
TOKEN = secrets.token_urlsafe(32)
PORT = int(os.environ.get("BIHANI_PORT", "8745"))
LOCK = threading.Lock()
job = {"busy": False, "message": "", "error": False, "action": ""}


@APP.before_request
def protect():
    if request.host != f"127.0.0.1:{PORT}":
        abort(403)
    if request.method not in ("GET", "HEAD"):
        if request.headers.get(
            "Origin"
        ) != f"http://127.0.0.1:{PORT}" or not secrets.compare_digest(
            request.headers.get("X-Bihani", ""), TOKEN
        ):
            abort(403)
    if request.headers.get("Sec-Fetch-Site") == "cross-site" and request.path != "/":
        abort(403)


@APP.after_request
def headers(res):
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'; style-src 'self'; script-src 'self'",
        }
    )
    return res


@APP.errorhandler(Exception)
def failure(exc):
    if isinstance(exc, HTTPException):
        return jsonify(error=exc.name), exc.code
    return jsonify(error=describe(exc)), 400


@APP.get("/")
def index():
    return render_template("index.html", token=TOKEN)


@APP.get("/font/<weight>")
def font(weight):
    if weight not in ("bold", "regular"):
        abort(404)
    return send_file(
        ROOT / "assets" / ("NotoSansDevanagari-" + weight.title() + ".ttf")
    )


def current(slot):
    if slot == "today":
        return latest(cfg.editions() / edition_day())
    if slot == "sample":
        return latest(cfg.editions() / "samples")
    abort(404)


@APP.get("/media/<slot>/<name>")
def media(slot, name):
    if slot == "starter":
        if name not in ("poster.jpg", "demo.mp4"):
            abort(404)
        return send_file(ROOT / "assets" / name, conditional=True)
    folder = current(slot)
    if not folder or not re.fullmatch(
        r"(?:bulletin\.mp4|captions\.ne\.srt|(?:0[1-9]|10)\.(?:png|wav)|youtube\.json|edition\.json|timeline\.json|qa\.json)",
        name,
    ):
        abort(404)
    target = folder / name
    if not target.is_file() or target.is_symlink():
        abort(404)
    return send_file(target, conditional=True, as_attachment="download" in request.args)


def response_state():
    day = edition_day()
    root = cfg.editions() / day
    settings = cfg.status()
    info = {
        "config": settings,
        "date": day,
        "job": dict(job),
        "sample": read(ROOT / "example/edition.json"),
        "edition": draft(day),
        "audio": {},
        "rejected": [],
    }
    archive = (
        read(root / "research/desk.json")
        if (root / "research/desk.json").exists()
        else None
    )
    if archive:
        info["rejected"] = [
            f"{label} · {reason[:140]}" for label, reason in archive["held"]
        ]
    if (root / "research/articles.json").exists():
        info["publishers"] = [
            f"{name} · {row['problem']}"
            for name, row in read(root / "research/articles.json")["sources"].items()
            if row["problem"]
        ]
    for slot, copy in [("today", "edition"), ("sample", "sample")]:
        path = current(slot)
        if info[copy]:
            info[copy + "Id"] = fingerprint(info[copy])
        if path and info[copy] and read(path / "edition.json") == info[copy]:
            detail = {
                "digest": sha(path / "manifest.json"),
                "qa": read(path / "qa.json"),
                "timeline": read(path / "timeline.json"),
            }
            if slot == "today":
                detail["metadata"] = read(path / "youtube.json")
            info["audio"][slot] = detail
    if settings["channel"]:
        r = receipt(day, settings["channel"])
        if r.exists():
            try:
                info["receipt"] = read(r)
            except ValueError:
                info["receipt"] = {"state": "started"}
    last = cfg.home() / "clock" / f"{day}.json"
    if last.is_file() and last.stat().st_size:
        info["clock"] = read(last)
    return info


@APP.get("/api/state")
def state():
    return jsonify(response_state())


@APP.get("/api/progress")
def progress():
    return jsonify(job)


@APP.post("/api/settings")
def update():
    if not LOCK.acquire(blocking=False):
        return jsonify(error="Wait for the current job to finish."), 409
    try:
        if request.form.get("clear") == "yes":
            cfg.clear()
        else:
            upload = request.files.get("desktop")
            data = upload.read(32769) if upload and upload.filename else None
            check(
                not data or len(data) <= 32768, "Choose a small Desktop app JSON file."
            )
            cfg.configure(request.form, data)
            clock.schedule(
                request.form.get("schedule") == "yes",
                request.form.get("autoupload") == "yes",
            )
        job.update(message="", error=False, action="")
        return jsonify(ok=True)
    finally:
        LOCK.release()


def process(task, params, files, tmp):
    def note(message):
        job.update(message=message)

    try:
        result = action(task, note, params, files)
        job.update(message=result, error=False)
    except Exception as exc:
        job.update(error=True, message=describe(exc))
    finally:
        if tmp:
            tmp.cleanup()
        job.update(busy=False)
        LOCK.release()


@APP.post("/api/run/<task>")
def run(task):
    if task not in (
        "demo",
        "audition",
        "connect",
        "generate",
        "fresh",
        "prepare",
        "render",
        "import",
        "import-sample",
        "upload",
    ):
        abort(404)
    if not LOCK.acquire(blocking=False):
        return jsonify(error="A job is running."), 409
    files = None
    tmp = None
    try:
        params = request.form.to_dict()
        if task in ("import", "import-sample"):
            tmp = tempfile.TemporaryDirectory(dir=cfg.home())
            files = []
            count = 1
            if task == "import":
                edition = draft(edition_day())
                check(edition, "Prepare a complete script first.")
                count = len(edition["stories"])
            for idx in range(1, count + 1):
                f = request.files.get(f"audio{idx}")
                check(
                    f is not None and f.filename.lower().endswith(".mp3"),
                    "Choose each MP3 in order.",
                )
                dst = Path(tmp.name) / f"{idx}.mp3"
                f.save(dst)
                check(
                    1000 < dst.stat().st_size < 12582912,
                    "Each MP3 must be under 12 MB.",
                )
                files.append(dst)
        job.update(busy=True, message="Starting…", action=task, error=False)
        threading.Thread(
            target=process, args=(task, params, files, tmp), daemon=False
        ).start()
    except BaseException:
        if tmp:
            tmp.cleanup()
        LOCK.release()
        raise
    return jsonify(ok=True), 202


def scheduler():
    while True:
        try:
            if LOCK.acquire(blocking=False):
                try:
                    clock.tick()
                finally:
                    LOCK.release()
        except Exception as exc:
            print("Morning run held.", describe(exc), flush=True)
        time.sleep(30)


def main():
    from waitress import create_server

    os.umask(0o077)
    server = create_server(
        APP,
        host="127.0.0.1",
        port=PORT,
        threads=6,
        max_request_body_size=132 * 1024 * 1024,
    )
    threading.Thread(target=scheduler, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/"
    print("Bihani is running at", url, "— press Ctrl-C to stop.", flush=True)
    if not os.getenv("BIHANI_NO_BROWSER"):
        webbrowser.open(url)
    server.run()


if __name__ == "__main__":
    main()
