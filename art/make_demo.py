"""Makes the pictures in docs/: one of every fault, the web page's layers, and the demo GIF.

python make_demo.py faults|web|gif
Run render_microwave.py and render_sample.py first. The victim is docs/img/still.jpg.
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
IMG = os.path.join(HERE, "docs", "img")
STILL = os.path.join(IMG, "still.jpg")
CROP = (10, 225, 1270, 955)             # the part of the render the web page shows

import numpy as np
from PIL import Image

import cook
import damage


def faults():
    with tempfile.TemporaryDirectory() as tmp:
        for i, mode in enumerate(("corrupt",) + damage.MODES):
            damage.donor = os.path.join(HERE, "assets", "microwave.ico")
            best = None
            for seed in range(4):                   # random damage, so keep the liveliest of a few
                p = cook.cook_path(STILL, tmp, cook.doneness(20), mode, 3 + seed * 11 + i)
                if mode == "halflife":
                    rot = damage.HalfLife.__new__(damage.HalfLife)
                    rot.folder, rot.list, rot.items = os.path.realpath(tmp), os.path.join(tmp, "list.json"), {p: 0}
                    for _ in range(9):
                        rot.tick(cook.kind_of)
                if p.endswith(".mp4"):
                    q = p + ".png"
                    cook.ff(["-ss", "2.6", "-i", p, "-frames:v", "1", q])
                    p = q
                if p.endswith(".wav"):
                    q = p + ".png"
                    cook.ff(["-i", p, "-lavfi", "showspectrumpic=s=800x600:legend=0:color=magma:scale=log", q])
                    p = q
                with Image.open(p) as im:
                    a = np.array(im.convert("RGB").resize((800, 600), Image.LANCZOS))
                with Image.open(STILL) as im:
                    b = np.array(im.convert("RGB").resize((800, 600)))
                change = np.abs(a.astype(int) - b).mean()
                score = -abs(change - 45)            # clearly broken, still recognisable
                if best is None or score > best[0]:
                    best = (score, a)
            Image.fromarray(best[1]).save(os.path.join(IMG, f"{mode}.jpg"), quality=84)
            print(mode)


def web():
    A = os.path.join(HERE, "assets")
    w = CROP[2] - CROP[0], CROP[3] - CROP[1]
    names = {"body_off": "off", "body_on": "on", **{f"door_{i:02d}": f"door{i // 2}" for i in range(0, 15, 2)}}
    for src, dst in names.items():
        with Image.open(os.path.join(A, src + ".png")) as im:
            im.convert("RGBA").crop(CROP).resize((1080, round(1080 * w[1] / w[0])), Image.LANCZOS).save(os.path.join(IMG, dst + ".webp"), quality=86, method=6)
    with open(os.path.join(A, "layout.json")) as f:
        lay = json.load(f)

    def box(q):
        x, y = [p[0] for p in q], [p[1] for p in q]
        return [round(v, 2) for v in ((min(x) - CROP[0]) / w[0] * 100, (min(y) - CROP[1]) / w[1] * 100,
                                      (max(x) - min(x)) / w[0] * 100, (max(y) - min(y)) / w[1] * 100)]
    out = {"keys": {k: box(v) for k, v in lay["buttons"].items()}, "screen": box(lay["screen"]), "cavity": box(lay["cavity"]), "door": box(lay["door"])}
    with open(os.path.join(HERE, "docs", "layout.js"), "w", newline="\n") as f:
        f.write("// percentages of the picture, from art/make_demo.py\nconst LAYOUT = " + json.dumps(out) + ";\n")
    snd = os.path.join(HERE, "docs", "snd")
    os.makedirs(snd, exist_ok=True)
    for n in ("hum", "door_open", "door_close", "key", "glitch", "plop", "done"):
        cook.ff(["-i", os.path.join(A, n + ".wav"), "-b:a", "80k", os.path.join(snd, n + ".mp3")])
    print("web", sum(os.path.getsize(os.path.join(IMG, n + ".webp")) for n in names.values()) // 1024, "KB of layers")


def gif():
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    ld = importlib.machinery.SourceFileLoader("mw", os.path.join(HERE, "microwave.pyw"))
    mw = importlib.util.module_from_spec(importlib.util.spec_from_loader("mw", ld))
    ld.exec_module(mw)
    with tempfile.TemporaryDirectory() as tmp:
        mw.LEFTOVERS, mw.RAW, mw.SETTINGS = tmp, os.path.join(tmp, "raw"), os.path.join(tmp, "s.json")
        m = mw.Microwave()
        m.timer.stop()
        m.snd.set_mute(True)
        m.move(200, 200)
        frames = []
        fruit = os.path.join(tmp, "fruit.jpg")          # a copy, because it refuses to cook its own folder
        shutil.copyfile(STILL, fruit)

        def film(sec, keep=True, speed=1):
            for _ in range(int(sec * 12)):
                for _ in range(4 * speed):
                    m.tick(1 / 48)
                if m.slip:
                    m.slip.timer.stop()
                    for _ in range(2):
                        m.slip.step(.04)
                if not keep:
                    continue
                W, H = m.width(), m.height() + 60
                im = QImage(W, H, QImage.Format_RGB888)
                im.fill(QColor(47, 111, 115))
                p = QPainter(im)
                p.drawImage(0, 60, m.grab().toImage())
                if m.slip:
                    at = m.slip.pos() - m.pos()
                    p.drawImage(at.x(), at.y() + 60, m.slip.grab().toImage())
                p.end()
                a = np.frombuffer(im.constBits(), np.uint8).reshape(H, im.bytesPerLine())[:, :W * 3].reshape(H, W, 3)
                frames.append(a[:H // 2 * 2, :W // 2 * 2].copy())

        def cook_one(mode, seed):
            m.open_door()
            film(.55)
            m.receive_paths([fruit])
            m.food.seed = seed
            film(.9)
            m.choose(mode)
            film(2.0)
            film(2.0, speed=5)                     # skip the boring middle
            while m.cooking or m.worker:
                if m.worker:
                    m.worker.join()
                m.tick(.02)
            film(.7)
            m.open_door()
            film(3.2)
            m.food, m.door_to = None, 0
            m.tear()
            film(.3)
            m.recipe = "corrupt"

        film(.4)
        cook_one("corrupt", 14)
        h, w = frames[0].shape[:2]
        out = os.path.join(HERE, "docs", "demo.gif")
        cook.ff(["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "12", "-i", "-", "-filter_complex",
                 "scale=640:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                 out], input=b"".join(f.tobytes() for f in frames))
        print("gif", len(frames), "frames", os.path.getsize(out) // 1024, "KB")
        cook.ff(["-ss", str((len(frames) - 6) / 12), "-i", out, "-frames:v", "1", os.path.join(tempfile.gettempdir(), "warmtron_gif_check.png")])


if __name__ == "__main__":
    os.makedirs(IMG, exist_ok=True)
    {"faults": faults, "web": web, "gif": gif}[sys.argv[1]]()
