#!/usr/bin/env python3
"""Opens the browser, for the shell and for links in other apps: browse.py [address]
Angelfish 26.08 crashes when it gets an address while running, and opens one behind last time's tabs when it isn't.
So its list of tabs is written first, with the right one in front."""
import json, os, signal, subprocess, sys, time
from pathlib import Path

TABS = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "angelfish/tabs.json"
KEEP = 4  # tabs all load at once, so keep only the latest few


def running():
    out = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "angelfish"], capture_output=True, text=True).stdout
    return [int(p) for p in out.split()]


def main(address):
    pids = running()
    if not pids or address:
        for p in pids:
            os.kill(p, signal.SIGTERM)
        end = time.time() + 5
        while running() and time.time() < end:
            time.sleep(.1)
        try:
            old = json.loads(TABS.read_text())
            tabs, front = list(old["tabs"]), int(old["currentTab"])
        except (OSError, ValueError, LookupError, TypeError):  # missing or damaged
            tabs, front = [], 0
        if not pids:  # a fresh start: only the page that was in front
            tabs = [] if address else tabs[front:front + 1]
        if address:
            tabs = tabs[-KEEP:] + [dict(isDeveloperToolsOpen=False, isMobile=False, title="", url=address)]
        if tabs:
            TABS.parent.mkdir(parents=True, exist_ok=True)
            TABS.write_text(json.dumps(dict(currentTab=len(tabs) - 1, tabs=tabs)))
    os.execvp("angelfish", ["angelfish"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
