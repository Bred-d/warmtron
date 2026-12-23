"""Ruins one of everything in every way, and proves the originals survive.

    python tests/check.py

Makes its own sample files in a temporary folder. Needs ffmpeg.
"""
import hashlib
import os
import sys
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PIL import Image

import cook
import damage

MODES = ("corrupt",) + damage.MODES
WORDS = "Dear landlord, the kitchen is fine. Please do not come and check the kitchen. Everything is completely normal here.\n"


def samples(folder):
    p = lambda n: os.path.join(folder, n)
    y, x = np.mgrid[0:360, 0:640]
    px = np.dstack([x * 255 // 640, y * 255 // 360, (x // 40 + y // 40) % 2 * 200]).astype(np.uint8)
    im = Image.fromarray(px)
    im.save(p("photo.jpg"))
    im.save(p("shot.png"))
    im.save(p("bitmap.bmp"))
    im.save(p("page.pdf"))
    fr = [Image.fromarray(np.roll(px, i * 30, 1)[::3, ::3]) for i in range(6)]
    fr[0].save(p("anim.gif"), save_all=True, append_images=fr[1:], duration=100)
    with open(p("note.txt"), "w") as f:
        f.write(WORDS * 4)
    with open(p("site.html"), "w") as f:
        f.write(f"<html><head><title>x</title></head><body><h1>Hello</h1><p>{WORDS}</p></body></html>")
    with open(p("cube.obj"), "w") as f:
        f.write("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 1\nf 1 2 3 4\n" * 4)
    with open(p("program.exe"), "wb") as f:
        f.write(b"MZ\0\0" + bytes(range(256)) * 20)
    with zipfile.ZipFile(p("memo.docx"), "w") as z:
        z.writestr("word/document.xml", f'<w:document><w:t xml:space="preserve">{WORDS}</w:t></w:document>')
    cook.ff(["-f", "lavfi", "-i", "sine=440:d=6", p("song.mp3")])
    cook.ff(["-f", "lavfi", "-i", "sine=330:d=4", p("tone.wav")])
    cook.ff(["-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=5", "-f", "lavfi", "-i", "sine=500:d=5", "-shortest",
             "-pix_fmt", "yuv420p", p("clip.mp4")])


def digest(folder):
    out = {}
    for n in os.listdir(folder):
        with open(os.path.join(folder, n), "rb") as f:
            out[n] = hashlib.md5(f.read()).hexdigest()
    return out


def job(src, out, mode, seconds):
    os.makedirs(out, exist_ok=True)
    damage.donor = os.path.join(os.path.dirname(src), "shot.png")
    try:
        p = cook.cook_path(src, out, cook.doneness(seconds), mode, 7)
        name = os.path.basename(p)
        if not os.path.getsize(p):
            return "empty file: " + name
        if any(".tmp" in n for n in os.listdir(out)):
            return "left a temporary file behind"
        if os.path.splitext(p)[1].lower() in cook.METAL:
            return "made something runnable: " + name
        with open(src, "rb") as a, open(p, "rb") as b:
            if a.read() == b.read():
                return "nothing happened to it"
    except Exception as e:
        return repr(e)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in")
        os.makedirs(src)
        samples(src)
        before = digest(src)
        jobs = [(os.path.join(src, n), os.path.join(tmp, f"{m}{s}", n), m, s) for m in MODES for n in sorted(before) for s in (20, 150)]
        with ProcessPoolExecutor(min(os.cpu_count() or 2, 4)) as pool:
            results = list(pool.map(job, *zip(*jobs)))
        bad = [(j[2], os.path.basename(j[0]), j[3], r) for j, r in zip(jobs, results) if r]
        for b in bad:
            print("FAIL", *b)
        same = digest(src) == before
        print(f"{len(jobs) - len(bad)} of {len(jobs)} passed, originals {'untouched' if same else 'CHANGED'}")
        return bool(bad) or not same


if __name__ == "__main__":
    sys.exit(main())
