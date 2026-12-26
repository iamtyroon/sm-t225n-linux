#!/usr/bin/env python3
"""Make the pictures of the Watch Dogs start-up animation from upstream/watch-dogs (scripts/fetch-upstream.sh).
Needs Pillow. The result, pmos/device-samsung-gta7lite/watchdogs.tar.gz, is not in git: the drawings are not ours."""
import io, tarfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FRAMES = range(36, 223)  # the ones before show a Motorola logo
OUT = ROOT / "pmos/device-samsung-gta7lite/watchdogs.tar.gz"

with tarfile.open(OUT, "w:gz") as tar:
    for name in ("watchdogs.plymouth", "watchdogs.script"):
        data = (OUT.parent / "watchdogs" / name).read_bytes().replace(b"\r\n", b"\n")
        info = tarfile.TarInfo(f"watchdogs/{name}")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    for n, frame in enumerate(FRAMES):
        with Image.open(ROOT / f"upstream/watch-dogs/bootanimation/{frame}.png") as im:
            im = im.convert("L").crop((90, 300, 450, 660)).resize((480, 480), Image.LANCZOS)
            im = im.rotate(90)  # the panel is upright, and the tablet is held sideways
        data = io.BytesIO()
        im.quantize(16).save(data, "PNG", optimize=True)
        info = tarfile.TarInfo(f"watchdogs/{n}.png")
        info.size = data.tell()
        data.seek(0)
        tar.addfile(info, data)
print(OUT, OUT.stat().st_size // 1024, "KB")
