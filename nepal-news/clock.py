"""Once per Kathmandu morning. Optional background worker uses a per-user LaunchAgent."""

import datetime as dt
import os
import plistlib
import subprocess
import sys
from pathlib import Path

from desk import ROOT, TZ, check, save
from local_settings import MAC, home, settings
from pipeline import action
from provider_errors import describe

LABEL = "io.bihani.morning"


def tick(now=None):
    now = (now or dt.datetime.now(TZ)).astimezone(TZ)
    if not settings()["schedule"] or now.hour != 6 or now.minute >= 30:
        return
    mark = home() / "clock" / f"{now.date()}.json"
    mark.parent.mkdir(exist_ok=True)
    try:
        mark.touch(exist_ok=False)
    except FileExistsError:
        return

    def log(msg):
        save(mark, {"message": msg, "time": dt.datetime.now(TZ).isoformat()})

    try:
        log("Starting scheduled research")
        log(action("generate", log))
    except Exception as err:
        log("Held · " + describe(err))
        raise


def schedule(enabled):
    cfg = settings()
    cfg["schedule"] = bool(enabled)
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
