"""Once per Kathmandu morning. Optional background worker uses a per-user LaunchAgent."""

import contextlib
import datetime as dt
import os
import plistlib
import subprocess
import sys
from pathlib import Path

from desk import ROOT, TZ, Held, check, read, save
from local_settings import MAC, home, settings
from pipeline import action
from provider_errors import describe
from run import Busy, lock

LABEL = "io.bihani.morning"


FIRST_HOUR, LAST_HOUR = 6, 12
ATTEMPTS = 3
WAIT = dt.timedelta(minutes=20)


def tick(now=None):
    """Run today's bulletin once. Retry a failed run until noon in Kathmandu."""
    now = (now or dt.datetime.now(TZ)).astimezone(TZ)
    if not settings()["schedule"] or not FIRST_HOUR <= now.hour < LAST_HOUR:
        return
    try:
        # The dashboard and the background job share this lock. A crash releases it.
        with lock(home() / "clock"):
            attempt(now, home() / "clock" / f"{now.date()}.json")
    except Busy:
        return


def attempt(now, mark):
    try:
        before = read(mark)
    except (FileNotFoundError, ValueError):
        before = None
    tries = before.get("attempts", 0) if before else 0
    if before:
        if before.get("done", True) or tries >= ATTEMPTS:
            return
        if now - dt.datetime.fromisoformat(before["started"]) < WAIT:
            return

    def log(msg, done=False):
        save(
            mark,
            {
                "message": msg,
                "time": dt.datetime.now(TZ).isoformat(),
                "started": now.isoformat(),
                "attempts": tries + 1,
                "done": done,
            },
        )

    log("Starting scheduled research")
    try:
        with awake():
            message = action("daily", log)
        log(message, done=True)
    except Busy:
        # Someone is using the dashboard. This does not count as an attempt.
        if before:
            save(mark, before)
        else:
            mark.unlink(missing_ok=True)
    except Held as err:
        log("Held · " + describe(err), done=True)
        raise
    except Exception as err:
        last = tries + 1 >= ATTEMPTS
        log(
            ("Stopped · " if last else "Will retry · ") + describe(err),
            done=last,
        )
        raise


@contextlib.contextmanager
def awake():
    """Keep an idle Mac from sleeping in the middle of a run."""
    helper = None
    if MAC:
        with contextlib.suppress(OSError):
            helper = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    try:
        yield
    finally:
        if helper:
            helper.terminate()
            helper.wait()


def schedule(enabled, autoupload=None):
    cfg = settings()
    cfg["schedule"] = bool(enabled)
    if autoupload is not None:
        cfg["autoupload"] = bool(autoupload)
    save(home() / "settings.json", cfg)


def install(enable):
    check(MAC, "Background scheduling needs macOS")
    agent = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
    domain = f"gui/{os.getuid()}"
    if enable:
        check(
            not any(
                x in ROOT.parents
                for x in [
                    Path.home() / "Downloads",
                    Path.home() / "Desktop",
                    Path.home() / "Documents",
                ]
            ),
            "Move the extracted project to your home folder and restart before installing a background job.",
        )
        agent.parent.mkdir(parents=True, exist_ok=True)
        plist = {
            "Label": LABEL,
            "ProgramArguments": [sys.executable, str(ROOT / "pipeline.py"), "tick"],
            "WorkingDirectory": str(ROOT),
            "RunAtLoad": True,
            "StartInterval": 180,
            "EnvironmentVariables": {"PATH": os.environ["PATH"]},
            "StandardErrorPath": str(home() / "clock-error.log"),
            "StandardOutPath": str(home() / "clock.log"),
        }
        agent.write_bytes(plistlib.dumps(plist))
    subprocess.run(
        ["launchctl", "bootout", domain + "/" + LABEL], check=False, capture_output=True
    )
    if enable:
        subprocess.run(["launchctl", "bootstrap", domain, str(agent)], check=True)
    else:
        agent.unlink(missing_ok=True)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("operation", choices=["install", "uninstall"])
    a = p.parse_args()
    install(a.operation == "install")
    print(
        "Keep the morning switch on in Settings to generate drafts."
        if a.operation == "install"
        else "Background worker removed."
    )
