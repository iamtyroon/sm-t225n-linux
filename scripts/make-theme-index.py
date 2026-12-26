#!/usr/bin/env python3
"""Look up the Omarchy themes on GitHub and write store/themes.json, the list the theme store opens with.
Needs gh, signed in. Only colors and links are kept, no pictures: those stay with their makers."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shell"))
import themes

PAGES = int(sys.argv[1]) if len(sys.argv) > 1 else 3


def gh(path):
    return json.loads(subprocess.run(["gh", "api", path], capture_output=True, check=True, encoding="utf-8").stdout)


def look(hit):
    repo = hit["full_name"]
    try:
        theme = themes.parse(themes.fetch(themes.raw_url(repo, "colors.toml"), 100_000).decode("utf-8", "replace"))
        tree = theme and gh(f"repos/{repo}/git/trees/HEAD?recursive=1")["tree"]
        e = theme and themes.entry(repo, theme, [f["path"] for f in tree if f["type"] == "blob"], hit["stargazers_count"])
        return e if e and e["walls"] else None
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None


hits = [h for p in range(1, PAGES + 1) for h in gh(f"search/repositories?q=topic:omarchy-theme&sort=stars&per_page=100&page={p}")["items"]]
with ThreadPoolExecutor(12) as pool:
    found = {e["id"]: e for e in pool.map(look, hits) if e}
out = ROOT / "store/themes.json"
out.parent.mkdir(exist_ok=True)
out.write_text("[\n" + ",\n".join(json.dumps(e) for e in found.values()) + "\n]\n", encoding="utf-8", newline="\n")
print(len(found), "themes from", len(hits), "projects,", out.stat().st_size // 1024, "KB")
