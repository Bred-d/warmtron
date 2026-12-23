"""Nine more ways for data to go wrong. corrupt.py has the first one, bit rot.

Each is a real mistake made on real bytes: the wrong stride, lost keyframes,
swapped sectors, another file's memory. Pictures are damaged as raw RGB, sounds
as raw samples, words as UTF-8, and everything else as the file itself.
"""
import json
import math
import os
import re
import shutil
import subprocess

import cv2
import numpy as np
from PIL import Image

import corrupt

SR = 44100
MODES = ("mosh", "bend", "swap", "cutoff", "sectors", "copy", "leak", "stride", "halflife")
SUFFIX = {"corrupt": "corrupted", "mosh": "datamoshed", "bend": "bent", "swap": "identity crisis", "cutoff": "63 percent", "sectors": "bad sectors",
          "copy": "1000th copy", "leak": "contaminated", "stride": "off by one", "halflife": "decaying"}
donor = None                    # path of the file whose data leaks into this one
_cache = {}


def donor_bytes():
    if ("b", donor) not in _cache:
        data = b""
        if donor and os.path.isfile(donor):
            with open(donor, "rb") as f:
                data = f.read(4_000_000)
        if len(data) < 64:
            data = bytes(range(256)) * 16
        _cache.clear()
        _cache["b", donor] = np.frombuffer(data, np.uint8)
    return _cache["b", donor]


def donor_pixels(w, h):
    """The donor as RGB at this size, or None if it isn't a picture."""
    if ("p", donor) not in _cache:
        px = None
        try:
            with Image.open(donor) as im:
                im.thumbnail((1000, 1000))
                px = np.array(im.convert("RGB"))
        except Exception:
            pass
        donor_bytes()
        _cache["p", donor] = px
    px = _cache["p", donor]
    return None if px is None else cv2.resize(px, (w, h))


# ------------------------------------------------------------------ raw buffers
def sectors(b, size, d, r):
    """Blocks read from the wrong place, read twice, or not read at all."""
    n = len(b) // size
    if n < 3:
        return b
    src = b.copy()
    for _ in range(max(int(n * .42 * min(d, 1.3)), 2)):
        i, j = (int(v) for v in r.integers(0, n, 2))
        run = int(r.integers(1, max(n // 18, 2)))
        A, C, L = i * size, j * size, min(run, n - max(i, j)) * size
        k = r.random()
        if k < .5:
            b[A:A + L] = src[C:C + L]
        elif k < .68:
            b[A:A + L] = 0
        elif k < .85:
            b[A:A + L] = np.tile(src[C:C + size], L // size)
        else:
            b[A:A + L] = src[A:A + L] ^ int(r.integers(1, 255))
    return b


def pixels(mode, rgb, d, seed, t=0.0):
    """Damages an (h, w, 3) uint8 picture through its flat buffer."""
    h, w = rgb.shape[:2]
    row = w * 3
    b = np.ascontiguousarray(rgb).ravel().copy()
    n = len(b)
    r = np.random.default_rng(seed)
    m = min(d * 1.3, 1.4)
    if mode == "bend":                                      # echo, tremolo and a hum, applied to pixels
        x0 = b.astype(np.float32) - 128
        x = x0 * (1 - .18 * m)
        i = np.arange(n, dtype=np.float32)
        for _ in range(3):
            dl = int(row * r.uniform(.04, .16) * h * (1 + .1 * math.sin(t))) + int(r.integers(1, row))
            if dl < n:
                x[dl:] += (.28 + .3 * m) * r.uniform(.6, 1) * x0[:-dl]
        x *= 1 + .55 * m * np.sin(i * (math.tau / (row * h * r.uniform(.05, .2))) + t * 3)
        hum = np.clip(np.sin(i * (math.tau / (row * h * r.uniform(.3, .8))) + t), 0, 1)
        x += 62 * m * hum * np.sin(i * (math.tau / (row / r.uniform(3, 9) + .37)))
        x += 128
        b = (np.mod(x, 256) if m > .75 else np.clip(x, 0, 255)).astype(np.uint8)
    elif mode == "sectors":
        r = np.random.default_rng(seed + int(t * 5) * 77)
        b = sectors(b, max(int(row * h / 260), 48) + 1, d, r)
    elif mode == "stride":                                  # rows are read a little too long, so it leans and changes colour
        off = int(r.choice([-1, 1])) * (1 + int(m * w * .018)) * 3 + int(r.integers(1, 3))
        start = int(h * max(.42 - .5 * m, 0))
        y = np.arange(h)
        lean = np.where(y > start, (y - start) * off, 0) + int(t * 40) * 3
        b = b[(np.arange(n) + np.repeat(lean, row)) % n]
    elif mode == "leak":
        other, junk = donor_pixels(w, h), donor_bytes()
        flat = None if other is None else other.ravel()
        for _ in range(int(3 + 11 * m)):
            L = int(row * h * r.uniform(.008, .085))
            at = int(r.integers(0, max(n - L, 1)))
            if flat is not None and r.random() < .72:
                b[at:at + L] = flat[at:at + L]
            else:
                s = int(r.integers(0, max(len(junk) - L, 1))) + int(t * 9) * 3
                b[at:at + L] = np.resize(junk[s % len(junk):], L)
    elif mode == "cutoff":
        stop = int(n * max(.85 - .5 * d, .2)) + int(r.integers(0, row))
        keep = stop // row * row
        if keep >= row:                                     # the last line that arrived gets stuck for a moment
            smear = min(int(row * h * .05) // row * row, n - keep)
            b[stop:keep + row] = 128
            b[keep:keep + smear] = np.tile(b[keep - row:keep], smear // row)
            b[keep + smear:] = 128
    elif mode == "swap":                                    # how the file looks when read as pixels
        junk = np.resize(np.frombuffer(cv2.imencode(".jpg", rgb)[1].tobytes(), np.uint8), n)
        k = r.random(h) < m * 1.5
        b = np.where(np.repeat(k, row), junk, b)
    elif mode == "copy":
        return xerox(rgb, int(4 + 26 * d), r)
    elif mode == "mosh":                                    # blocks keep moving after the picture changed
        s = max(w // 26, 4)
        gy, gx = np.mgrid[0:h, 0:w] // s
        ph = r.random(4) * 6
        vx = np.sin(gx * .33 + ph[0]) + np.sin(gy * .5 + ph[1] + t)
        vy = np.cos(gx * .41 + ph[2]) + np.sin(gy * .29 + ph[3])
        k = np.round(m * s * 1.5)
        X = (np.arange(w)[None] + np.round(vx * k).astype(int)).clip(0, w - 1)
        Y = (np.arange(h)[:, None] + np.round(vy * k).astype(int)).clip(0, h - 1)
        return rgb[Y, X]
    return b.reshape(h, w, 3)


def xerox(rgb, times, r):
    """Saved, opened, saved, opened. Each copy is slightly off the glass."""
    h, w = rgb.shape[:2]
    im = np.ascontiguousarray(rgb[..., ::-1])
    for i in range(times):
        q = int(r.integers(7, 34))
        im = cv2.imdecode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, q])[1], cv2.IMREAD_COLOR)
        if i % 3 == 0:
            M = np.float32([[1, 0, r.uniform(-1.3, 1.3)], [0, 1, r.uniform(-1.3, 1.3)]])
            im = cv2.warpAffine(im, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
            im = cv2.addWeighted(im, 1.65, cv2.GaussianBlur(im, (0, 0), 1.4), -.65, 0)
        im = np.clip((im.astype(np.float32) - 128) * 1.018 + 128 + np.array([-.5, .3, .9], np.float32), 0, 255).astype(np.uint8)
    return im[..., ::-1]


# ------------------------------------------------------------------ words
def clean(b):
    return re.sub(r"[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]", "\ufffd", bytes(b).decode("utf-8", "replace"))


def words(mode, s, d, r):
    if not s.strip():
        return s
    r = np.random.default_rng(r.randrange(1 << 30))
    n = len(s)

    def spans(share, lo, hi):
        out, i = [], 0
        while i < n:
            k = int(r.integers(lo, hi))
            out.append((s[i:i + k], r.random() < share))
            i += k
        return out
    if mode == "copy":                                      # saved as one alphabet, opened as another, again and again
        for ch, k in (("'", "’"), ('"', "“"), ("...", "…"), (" - ", " – "), ("e", "é"), ("a", "à"), ("c", "ç"), ("u", "ü")):
            s = "".join(k if p == ch and r.random() < .1 + d * .3 else p for p in re.split("(" + re.escape(ch) + ")", s))
        for _ in range(1 + int(d * 2.2)):
            if len(s) < 600_000:
                s = s.encode("utf-8").decode("cp1252", "replace")
        return s
    if mode == "stride":
        def shift(c):
            return chr((ord(c) - 32 + 1) % 95 + 32) if 32 < ord(c) < 127 else c
        return "".join("".join(map(shift, p)) if hit else p for p, hit in spans(.25 + d * .6, 6, 40))
    if mode == "cutoff":
        return s[:max(int(n * max(.85 - .5 * d, .2)), 1)]
    if mode == "mosh":
        out = []
        for p, hit in spans(.2 + d * .5, 3, 13):
            k = max(len(p) * 2 // 3, 1)
            out.append(p[:k] * int(r.integers(2, 4 + int(5 * d))) + p[k:] if hit else p)
        return "".join(out)
    if mode == "bend":                                      # an echo, letter by letter
        b = np.frombuffer(s.encode("utf-8"), np.uint8).astype(int)
        lag = int(r.integers(3, 12))
        e = b.copy()
        if len(b) > lag:
            e[lag:] = (b[lag:] * 2 + b[:-lag]) // 3
        out, i = b.copy(), 0
        while i < len(b):
            k = int(r.integers(5, 45))
            if r.random() < .2 + d * .6:
                out[i:i + k] = e[i:i + k]
            i += k
        return clean(out.astype(np.uint8).tobytes())
    if mode == "leak":
        junk = donor_bytes()
        text = clean(junk[:200_000].tobytes())
        if text.count("\ufffd") > len(text) * .05:
            text = junk[:200_000].tobytes().decode("cp437")
            text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
        out = []
        for p, hit in spans(.18 + d * .5, 12, 70):
            out.append(p)
            if hit:
                a = int(r.integers(0, max(len(text) - 60, 1)))
                out.append(text[a:a + int(r.integers(8, 55))])
        return "".join(out)
    if mode == "swap":
        return " ".join(f"{c:02x}" for c in s.encode("utf-8")[:200_000])
    b = np.frombuffer(s.encode("utf-8"), np.uint8).copy()
    return clean(sectors(b, max(min(len(b) // 26, 64), 3), d, r).tobytes())


# ------------------------------------------------------------------ sounds
def wave(mode, x, d, r):
    n = len(x)
    m = min(d * 1.3, 1.4)
    if mode == "sectors":
        i = (np.clip(x, -1, 1) * 32767).astype("<i2")
        b = np.frombuffer(i.tobytes(), np.uint8).copy()
        return np.frombuffer(sectors(b, int(SR * .11) * 4, d, r).tobytes(), "<i2").reshape(-1, 2).astype(np.float32) / 32767
    y = x.copy()
    if mode == "bend":                                      # opened in a picture editor: rows of a quarter second each
        w = SR // 4
        h = n // w
        if h < 3:
            return y[::-1].copy()
        g = y[:h * w].reshape(h, w, 2)
        for _ in range(int(4 + h * .7 * m)):
            a, c = (int(v) for v in r.integers(0, h, 2))
            x0, x1 = sorted(int(v) for v in r.integers(0, w, 2))
            k = r.integers(0, 5)
            if k == 0:
                g[a, x0:x1] = g[a, x0:x1][::-1].copy()      # flip horizontal
            elif k == 1:
                g[a, x0:x1] = g[c, x0:x1]                   # clone stamp
            elif k == 2:
                g[a, x0:x1] = np.round(g[a, x0:x1] * 5) / 5  # posterise
            elif k == 3:
                s = max(int(r.integers(6, 30)), 2)          # mosaic
                g[a] = np.repeat(g[a, ::s], s, 0)[:w]
            else:
                hi = min(a + 4, h)
                g[a:hi] = g[a:hi].mean(0)                   # vertical smudge
        return y
    size = int(SR * .35)
    for i in range(0, n, size):
        if r.random() > .16 + .5 * m:
            continue
        seg = y[i:i + int(size * r.uniform(.3, 1))]
        if mode == "stride":                                # samples read one byte late
            b = np.frombuffer((np.clip(seg, -1, 1) * 32767).astype("<i2").tobytes(), np.uint8)
            z = np.frombuffer(np.roll(b, -1).tobytes(), "<i2").reshape(-1, 2) / 32767
            seg[:] = seg * .35 + z * .13                    # this is loud static, so keep it down
        elif mode == "leak":
            junk = donor_bytes()
            k = len(seg)
            a = int(r.integers(0, max(len(junk) - k, 1)))
            z = (np.resize(junk[a:a + k], k).astype(np.float32) - 128) / 128
            seg[:] = seg * .4 + z[:, None] * .16
        elif mode == "mosh":                                # the same moment, over and over
            c = int(r.integers(SR // 40, SR // 9))
            if len(seg) > c * 2:
                seg[:] = np.resize(seg[:c].copy(), seg.shape)
    if mode == "cutoff":
        y = y[:int(n * max(.85 - .5 * d, .2))]
    return y


# ------------------------------------------------------------------ whole files
def picture_of_bytes(path, out):
    """Any file at all, read as if it were pixels."""
    with open(path, "rb") as f:
        b = np.frombuffer(f.read(12_000_000), np.uint8)
    w = max(int(math.sqrt(len(b) / 3)), 1)
    h = max(math.ceil(len(b) / 3 / w), 1)
    px = np.zeros(w * h * 3, np.uint8)
    px[:len(b)] = b[:len(px)]
    im = Image.fromarray(px.reshape(h, w, 3))
    if w < 480:
        k = 480 // w + 1
        im = im.resize((w * k, h * k), Image.NEAREST)
    im.save(out + ".png")
    return out + ".png"


def sound_of_picture(rgb, out, ff):
    """Pixels played as samples, top to bottom. Every row is one buzz."""
    g = cv2.resize(rgb, (147, 1200), interpolation=cv2.INTER_AREA).astype(np.float32)     # 147 px = 150 notes a second
    x = g.reshape(-1, 3)
    st = np.stack([x[:, 0] * .5 + x[:, 1] * .5, x[:, 1] * .5 + x[:, 2] * .5], 1) / 127.5 - 1
    st = np.repeat(st, 2, 0)
    st -= cv2.blur(st, (1, 801))
    st *= .5 / max(np.abs(st).max(), .01)
    ff(["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", out + ".wav"], input=st.astype(np.float32).tobytes())
    return out + ".wav"


def _vops(raw):
    """Splits an MPEG-4 stream into (header, [(is_keyframe, bytes)])."""
    at = [m.start() for m in re.finditer(b"\0\0\1\xb6", raw)]
    return raw[:at[0]], [(raw[a + 4] >> 6 == 0, raw[a:b]) for a, b in zip(at, at[1:] + [len(raw)])]


def _seconds(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, creationflags=0x08000000)
    try:
        return float(p.stdout.strip())
    except ValueError:
        return 8.0


def swirl(rgb, n, r):
    """A moving version of a still, only used for the way it moves."""
    h, w = rgb.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * r.uniform(.3, .7), h * r.uniform(.3, .7)
    ph = r.random(3) * 6
    for i in range(n):
        q = i / n
        a = .8 * math.sin(q * 5 + ph[0]) * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (.16 * w * w))
        z = 1 - .28 * math.sin(q * 6.3)
        X = cx + ((x - cx) * np.cos(a) - (y - cy) * np.sin(a)) * z + 11 * np.sin(y / h * 7 + q * 14 + ph[1])
        Y = cy + ((x - cx) * np.sin(a) + (y - cy) * np.cos(a)) * z + 9 * np.sin(x / w * 8 + q * 11 + ph[2])
        yield cv2.remap(rgb, X.astype(np.float32), Y.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def datamosh(path, look, out, kind, d, seed, ff):
    """Glues clips together, then throws away every keyframe but the first."""
    r = np.random.default_rng(seed)
    rgb = look[..., :3]
    k = min(640 / max(rgb.shape[:2]), 1.0)
    w, h = max(int(rgb.shape[1] * k) // 16 * 16, 64), max(int(rgb.shape[0] * k) // 16 * 16, 64)
    enc = ["-an", "-c:v", "mpeg4", "-q:v", "4", "-g", "600", "-bf", "0", "-sc_threshold", "1000000000", "-f", "m4v", "-"]
    fit = f"fps=24,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"

    def film(p, start, sec):
        return ff(["-ss", f"{start:.2f}", "-t", f"{sec:.2f}", "-i", p, "-vf", fit, "-pix_fmt", "yuv420p", *enc])

    def still(img, moving, frames):
        img = cv2.resize(np.ascontiguousarray(img[..., :3]), (w, h), interpolation=cv2.INTER_AREA)
        data = b"".join(f.tobytes() for f in (swirl(img, frames, r) if moving else [img] * frames))
        return ff(["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "-", "-pix_fmt", "yuv420p", *enc], input=data)

    parts, sound = [], []
    if kind == "video":
        length = _seconds(path)
        parts.append(film(path, 0, min(length, 2.5)))
        for _ in range(4):
            parts.append(film(path, r.uniform(0, max(length - 2.5, .1)), min(2.5, max(length * .6, .5))))
        sound = ["-t", "14", "-i", path, "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-shortest"]
    else:
        parts += [still(look, False, 14), still(look, True, 70)]
    other = donor if donor and os.path.isfile(donor) and donor != path else None
    if other:                                               # the second thing on the plate supplies the movement
        px = donor_pixels(w, h)
        try:
            parts.append(film(other, 0, 4) if px is None else still(px, True, 80))
        except RuntimeError:
            pass
    head, frames = _vops(parts[0])
    stream, dropped = [head], 0
    for i, part in enumerate(parts):
        for j, (key, data) in enumerate(_vops(part)[1] if i else frames):
            if key and (i or j):
                dropped += 1
                continue
            stream.append(data)
            if not key and i and r.random() < .05 + .10 * d:  # one frame of movement, applied again and again
                stream += [data] * int(r.integers(3, 8 + int(22 * d)))
    tmp = out + ".tmp.m4v"
    try:
        with open(tmp, "wb") as f:
            f.write(b"".join(stream))
        ff(["-err_detect", "ignore_err", "-f", "m4v", "-framerate", "24", "-i", tmp, *sound, "-t", "20", "-r", "24", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", out + ".mp4"])
    finally:
        os.remove(tmp)
    return out + ".mp4"


def blank_pieces(path, dst, d, r):
    """Like a torrent that stopped: 16 KB pieces that never came are zeros."""
    shutil.copyfile(path, dst)
    size = os.path.getsize(dst)
    with open(dst, "r+b") as f:
        spans = [(size // 40, size - size // 50)]
        if os.path.splitext(dst)[1].lower() in (".mp4", ".mov", ".m4v", ".m4a"):
            spans = [(a, b) for tag, a, b in corrupt.boxes(f, size) if tag == b"mdat"] or spans
        for lo, hi in spans:
            lo += (hi - lo) // 30
            piece = 16384 if hi - lo > 800_000 else max((hi - lo) // 60, 64)
            for i in range(lo, hi - piece, piece):
                if r.random() < .05 + .16 * min(d, 1.3):
                    f.seek(i)
                    f.write(bytes(piece))


def cook(path, out, kind, d, mode, seed, ff, load, look):
    """Handles what needs the whole file. Returns None to let the usual cook do it with pixels(), words() or wave()."""
    r = np.random.default_rng(seed)
    ext = os.path.splitext(path)[1].lower()
    if mode == "halflife":
        return corrupt.corrupt_file(path, out, kind, d * .25, seed)
    if mode == "swap":
        if kind == "image":
            return sound_of_picture(load(path)[..., :3], out, ff)
        return picture_of_bytes(path, out)
    if mode == "mosh" and kind in ("image", "video"):
        return datamosh(path, load(path) if kind == "image" else look(path), out, kind, d, seed, ff)
    if mode == "cutoff":
        with open(path, "rb") as f:
            magic = f.read(2)
        if kind == "image" and magic == b"\xff\xd8":        # really cut the file short
            with open(path, "rb") as f:
                b = f.read()
            with open(out + ext, "wb") as f:
                f.write(b[:int(len(b) * max(.85 - .5 * d, .2))] + b"\xff\xd9")
            return out + ext
        if kind == "video" or ext in (".m4a", ".ogg", ".opus", ".flac"):
            blank_pieces(path, out + ext, d, r)
            return out + ext
    if mode == "copy" and kind == "audio":
        cur, n = path, 3 + int(5 * d)
        for i in range(n):                                  # each pass keeps a little less
            nxt = f"{out}.tmp{i}.mp3"
            ff(["-t", "240", "-i", cur, "-vn", "-ac", "1", "-ar", "22050" if i < n - 1 else "11025", "-b:a", "16k" if i < n - 1 else "8k", nxt])
            if cur != path:
                os.remove(cur)
            cur = nxt
        os.replace(cur, out + ".mp3")
        return out + ".mp3"
    if mode == "copy" and kind == "video":
        cur, n = path, 3 + int(3 * d)
        for i in range(n):
            nxt = f"{out}.tmp{i}.mp4"
            q = 24 + int(7 * i / n)
            ff(["-t", "30", "-i", cur, "-vf", "scale='min(480,iw)':-2,unsharp=5:5:1.1,eq=contrast=1.05:saturation=1.12,fps=15", "-c:v", "mpeg4",
                "-q:v", str(q), "-g", "40", "-c:a", "aac", "-ac", "1", "-b:a", "20k", nxt])
            if cur != path:
                os.remove(cur)
            cur = nxt
        ff(["-i", cur, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", out + ".mp4"])
        os.remove(cur)
        return out + ".mp4"
    if kind in ("font", "obj", "metal", "mystery"):         # no pixels or samples in here, so damage the file itself
        if mode in ("copy", "bend", "mosh"):
            return corrupt.corrupt_file(path, out, kind, d, seed)
        with open(path, "rb") as f:
            b = np.frombuffer(f.read(), np.uint8).copy()
        lo = min(len(b) // 6, 4096)
        part = b[lo:]
        if mode == "sectors":
            part = sectors(part, 512 if len(part) > 16384 else max(len(part) // 20, 4), d * .5, r)
        elif mode == "cutoff":
            part = part[:int(len(part) * max(.85 - .5 * d, .2))]
        elif mode == "stride":
            cut = int(len(part) * r.uniform(.3, .8))
            part = np.concatenate([part[:cut], part[cut + 1:]])
        elif mode == "leak":
            junk = donor_bytes()
            for _ in range(int(2 + 8 * d)):
                n = min(int(r.integers(16, 2048)), len(part) // 4, len(junk))
                a, c = int(r.integers(0, max(len(part) - n, 1))), int(r.integers(0, max(len(junk) - n, 1)))
                part[a:a + n] = junk[c:c + n]
        dst = out + ext + (".corrupted" if ext in corrupt.RUNNABLE else "")
        with open(dst, "wb") as f:
            f.write(b[:lo].tobytes() + part.tobytes())
        return dst
    return None


# ------------------------------------------------------------------ half-life
class HalfLife:
    """Remembers which leftovers are decaying and takes a little more off each time."""
    LAST = 40

    def __init__(self, folder):
        self.folder, self.list = os.path.realpath(folder), os.path.join(folder, "raw", "half-life.json")
        self.items = {}
        try:
            with open(self.list) as f:
                self.items = {str(k): int(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, AttributeError):
            pass

    def mine(self, path):
        """Only ever files we made ourselves, by name and by place."""
        p = os.path.realpath(path)
        return os.path.dirname(p) == self.folder and "(decaying)" in os.path.basename(p) and os.path.isfile(p)

    def add(self, path):
        if self.mine(path):
            self.items[path] = 0
            self.save()

    def save(self):
        with open(self.list, "w") as f:
            json.dump(self.items, f)

    def tick(self, kind_of):
        for path, n in list(self.items.items()):
            if n >= self.LAST or not self.mine(path):
                del self.items[path]
                continue
            try:
                corrupt.harm(path, kind_of(path), .04 + n * .006, np.random.default_rng())
                self.items[path] = n + 1
            except Exception as e:                          # open in another program, try next time
                print("half-life:", os.path.basename(path), e)
        self.save()


# ------------------------------------------------------------------ the receipt
def report(src, dst, mode, name, ff_errors, opens):
    """What went wrong, in numbers."""
    a, b = os.path.getsize(src), os.path.getsize(dst)
    out = [("item", os.path.basename(src)), ("fault", name), ("was", f"{a:,} bytes"), ("now", f"{b:,} bytes")]
    share = None
    try:
        with Image.open(src) as p, Image.open(dst) as q:
            if p.size == q.size:
                x, y = (np.array(i.convert("RGB")).astype(int) for i in (p, q))
                share = (np.abs(x - y).max(2) > 10).mean()
    except Exception:
        pass
    if share is not None:
        out.append(("picture wrecked", f"{share:.0%}"))
    # only where the file itself was damaged; a re-saved file differs everywhere
    raw = mode in ("corrupt", "halflife", "cutoff") and not dst.lower().endswith(".png")
    if raw and os.path.splitext(src)[1].lower() == os.path.splitext(dst)[1].lower():
        with open(src, "rb") as f, open(dst, "rb") as g:
            x, y = (np.frombuffer(h.read(60_000_000), np.uint8) for h in (f, g))
        k = min(len(x), len(y))
        bad = np.flatnonzero(x[:k] != y[:k])
        out.append(("bytes wrecked", f"{len(bad) + max(len(x) - len(y), 0):,}"))
        if len(bad):
            i = int(bad[0])
            out.append(("first hit", f"0x{i:X}  {x[i]:02X} > {y[i]:02X}"))
    if ff_errors is not None:
        out.append(("decoder errors", f"{ff_errors:,}"))
    out.append(("still opens", opens))
    return out
