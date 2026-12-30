"""Optional local clock. Starts a draft once per morning. Never uploads."""

import datetime as dt
import subprocess
import sys
import time

from desk import ROOT, TZ


def due(now, last):
    local = now.astimezone(TZ)
    return local.hour == 6 and local.minute < 30 and last != local.date()


def main():
    last = None
    print("Waiting for 06:00 Asia/Kathmandu. Ctrl-C stops this process.", flush=True)
    while True:
        now = dt.datetime.now(TZ)
        if due(now, last):
            last = now.date()
            result = subprocess.run(
                [sys.executable, str(ROOT / "run.py"), "daily"], cwd=ROOT
            )
            print(
                now.isoformat(),
                "Draft ready"
                if result.returncode == 0
                else "Edition held. Review logs and the dated output folder.",
                flush=True,
            )
        time.sleep(20)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
