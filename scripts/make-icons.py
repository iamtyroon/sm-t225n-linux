#!/usr/bin/env python3
"""Collect the line icons from Lucide (ISC) into shell/assets/icons.json.
Usage: make-icons.py folder   (the "icons" folder of the npm package lucide-static 1.96.0)"""
import json, re, sys
from pathlib import Path

NAMES = """globe music book-open brush message-square-code library notebook-pen calculator clock cloud-sun square-terminal palette settings
shopping-bag folder camera image play pause skip-back skip-forward search x columns-2 maximize minimize chevron-right chevron-left arrow-left
wifi wifi-off battery-full battery-medium battery-low battery-charging moon keyboard check bluetooth sun lock timer rotate-cw smartphone power
download trash-2 plus layout-grid pencil refresh-cw star mail calendar volume-2 external-link cloud cloud-rain cloud-snow cloud-fog
cloud-lightning cloudy map-pin memory-stick sparkles package""".split()
folder = Path(sys.argv[1])
shapes = {n: re.sub(r"\s+", " ", re.search(r"<svg.*?>(.*)</svg>", (folder / f"{n}.svg").read_text(encoding="utf-8"), re.S)[1]).strip() for n in NAMES}
out = Path(__file__).resolve().parent.parent / "shell/assets/icons.json"
out.write_text(json.dumps(shapes, indent=0) + "\n", encoding="utf-8", newline="\n")
print(len(shapes), "icons,", out.stat().st_size // 1024, "KB")
