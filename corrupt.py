"""Actual data corruption. Copies a file, then damages bytes inside the copy.

There are no filters here: every glitch is a decoder choking on bad data. It
knows just enough about each format to hit the payload and spare the header, so
the file usually still opens. Past WRECK the header goes too, and it won't.
"""
import os
import re
import shutil
import struct
import zipfile
import zlib

import cv2
import numpy as np

WRECK = 1.25
RUNNABLE = {".exe", ".lnk", ".msi", ".dll", ".sys", ".bat", ".cmd", ".com", ".scr", ".url", ".ps1", ".vbs", ".reg"}
TEXTY = {"text", "web", "svg", "obj"}


def poke(b, lo, hi, n, r, markers=False):
    """Damages n bytes of b[lo:hi] in place. markers=True leaves 0xFF codes and the byte after them alone."""
    if hi - lo < 4:
        return
    for i in r.integers(lo + 1, hi, int(n)):
        i = int(i)
        if markers and (b[i] == 0xFF or b[i - 1] == 0xFF):
            continue
        v = b[i] ^ (1 << int(r.integers(0, 8))) if r.random() < .5 else int(r.integers(0, 255))
        b[i] = 0xFE if markers and v == 0xFF else v


def jpeg(b, d, r):
    i = 2
    while i + 4 < len(b) and b[i] == 0xFF and b[i + 1] != 0xDA:         # walk the segments to the picture data
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    span = len(b) - i
    poke(b, i + span // 25, len(b) - 2, 2 + d * 14, r, markers=True)


def png(b, d, r):
    """Damages the filtered scanlines, then packs them again so the checksums pass."""
    out, data, i, head, after = bytearray(b[:8]), bytearray(), 8, None, bytearray()
    while i + 8 <= len(b):
        n, tag = struct.unpack(">I4s", b[i:i + 8])
        chunk = b[i:i + 12 + n]
        if tag == b"IHDR":
            head = struct.unpack(">IIBBBBB", b[i + 8:i + 21])
        if tag == b"IDAT":
            data += b[i + 8:i + 8 + n]
        elif data:
            after += chunk
        else:
            out += chunk
        i += 12 + n
    raw = bytearray(zlib.decompress(bytes(data)))
    w, h, depth, color, _, _, lace = head
    row = 1 + (w * depth * {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color] + 7) // 8
    if lace:
        poke(raw, 0, len(raw), 4 + 30 * d, r)
    else:
        for y in r.integers(1, max(h, 2), int(2 + 12 * d)):             # wrong filter: the rest of the picture inherits it
            if y < h:
                raw[int(y) * row] = int(r.integers(1, 5))
        for y in r.integers(0, h, int(4 + 40 * d)):
            s = int(y) * row
            poke(raw, s + 1, s + row, 1 + 3 * d, r)
        for _ in range(int(1 + 4 * d)):                                 # a run of data written to the wrong address
            n = int(r.integers(row // 2 + 1, row * max(h // 12, 1) + 2))
            a, c = (int(v) for v in r.integers(0, max(len(raw) - n, 1), 2))
            part = raw[a:a + n]
            for k in range((-c) % row, len(part), row):                 # keep filter codes legal
                part[k] = part[k] % 5
            raw[c:c + len(part)] = part
    for y in range(h if not lace else 0):
        raw[y * row] %= 5
    z = zlib.compress(bytes(raw), 6)
    out += struct.pack(">I", len(z)) + b"IDAT" + z + struct.pack(">I", zlib.crc32(b"IDAT" + z)) + after
    b[:] = out


def words(b, d, r):
    """Flips bits, loses bytes and writes blocks to the wrong place."""
    n = len(b)
    if n < 2:
        return
    poke(b, 0, n, 1 + n * .035 * d, r)
    for _ in range(int(1 + 5 * d)):
        k = int(r.integers(1, max(min(n // 8, 400), 2)))
        a, c = (int(v) for v in r.integers(0, max(n - k, 1), 2))
        pick = r.random()
        if pick < .4:
            b[c:c + k] = b[a:a + k]
        elif pick < .65:
            b[c:c + k // 2] = bytes(k // 2)
        elif pick < .85:
            b[c:c + k] = bytes(b[c:c + k][::-1])
        else:
            del b[c:c + k // 2]
            n = len(b)
            if n < 4:
                return


def string(s, d, r):
    b = bytearray(s.encode("utf-8"))
    poke(b, -1, len(b), len(b) * .09 * d + (r.random() < d), r)
    return re.sub(r"[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]", "\ufffd", b.decode("utf-8", "replace"))


def pdf(b, d, r):
    """Only inside the packed streams, so the page index survives."""
    spans = [(m.start(1), m.end(1)) for m in re.finditer(rb"stream\r?\n(.*?)endstream", bytes(b), re.S)]
    biggest = max(spans, key=lambda s: s[1] - s[0], default=None)
    for lo, hi in spans:
        if (lo, hi) == biggest or (r.random() < .35 + d * .6 and hi - lo > 40):
            poke(b, lo + min((hi - lo) // 4, 600), hi, 1 + 6 * d, r, markers=True)


def office(path, out, d, r):
    """Damages the words and pictures inside, then zips it so it can still be opened."""
    with zipfile.ZipFile(path) as zi, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            data = zi.read(it)
            if re.search(r"(document|slide\d+|sharedStrings|header\d*|footer\d*)\.xml$", it.filename):
                def f(m):
                    t = string(m.group(2), d, r)
                    return m.group(1) + re.sub(r"[<>&]", "?", t) + m.group(3)
                data = re.sub(r"(<(?:w:|a:)?t(?: [^>]*)?>)([^<]*)(</(?:w:|a:)?t>)", f, data.decode("utf-8")).encode("utf-8")
            elif it.filename.lower().endswith((".jpg", ".jpeg", ".png")):
                b = bytearray(data)
                try:
                    (png if b[:4] == b"\x89PNG" else jpeg)(b, d, r)
                    data = bytes(b)
                except Exception:
                    pass
            zo.writestr(it, data)


def boxes(f, size):
    """Top level boxes of an mp4 style file: (name, start of contents, end)."""
    at = 0
    while at + 8 <= size:
        f.seek(at)
        n, tag = struct.unpack(">I4s", f.read(8))
        head = 8
        if n == 1:
            n, head = struct.unpack(">Q", f.read(8))[0], 16
        n = n or size - at
        if n < head:
            return
        yield tag, at + head, min(at + n, size)
        at += n


def media(path, kind, d, r):
    """Pokes holes in a long file in place, without reading it all."""
    size = os.path.getsize(path)
    ext = os.path.splitext(path)[1].lower()
    with open(path, "r+b") as f:
        spans = [(max(size // 40, 4096 if size > 40000 else 200), size - size // 50)]
        if ext in (".mp4", ".mov", ".m4v", ".m4a"):
            spans = [(a, b) for tag, a, b in boxes(f, size) if tag == b"mdat"] or spans
        elif ext == ".wav":
            f.seek(0)
            k = f.read(4096).find(b"data")
            spans = [(k + 8 if k > 0 else 44, size)]
        gap = {"video": 26000, "audio": 2600}[kind] / max(d, .1)
        for lo, hi in spans:
            if kind == "video":
                lo += (hi - lo) // 50                                   # let the first picture through
            n = int(min(max((hi - lo) / gap, 6), 60000))
            for i in sorted(int(v) for v in r.integers(lo + 2, max(hi - 64, lo + 3), n)):
                f.seek(i - 1)
                two = f.read(2)
                if len(two) == 2 and 0xFF not in two:                   # spare sync codes
                    f.seek(i)
                    f.write(bytes([int(r.integers(0, 255))]))
            if ext == ".wav" or (ext == ".mp3" and hi - lo > 60000):    # whole blocks land in the wrong place
                for _ in range(int(2 + 14 * d)):
                    k = int(r.integers(2000, 30000)) & ~3
                    if hi - lo <= k + 8:
                        break
                    a, c = (lo + (int(v) & ~3) for v in r.integers(0, hi - lo - k, 2))
                    f.seek(a)
                    part = f.read(k)
                    f.seek(c)
                    f.write(part)


def preview(rgba, d, seed):
    """The same trick on a small JPEG held in memory, for the plate."""
    r = np.random.default_rng(seed)
    ok, enc = cv2.imencode(".jpg", cv2.cvtColor(np.ascontiguousarray(rgba[..., :3]), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
    for _ in range(4):
        b = bytearray(enc.tobytes())
        jpeg(b, d, r)
        im = cv2.imdecode(np.frombuffer(bytes(b), np.uint8), cv2.IMREAD_COLOR)
        if im is not None and im.shape[:2] == rgba.shape[:2]:
            return np.dstack([cv2.cvtColor(im, cv2.COLOR_BGR2RGB), rgba[..., 3]])
    return rgba


def harm(dst, kind, d, r):
    """Damages a file we own, in place."""
    if kind in ("video", "audio"):
        media(dst, kind, d, r)
        return
    with open(dst, "rb") as f:
        b = bytearray(f.read())
    try:
        if b[:2] == b"\xff\xd8":
            jpeg(b, d, r)
        elif b[:4] == b"\x89PNG":
            png(b, d, r)
        elif b[:2] == b"BM":
            poke(b, struct.unpack("<I", b[10:14])[0], len(b), len(b) * .01 * d, r)
        elif kind == "pdf":
            pdf(b, d, r)
        elif kind in TEXTY:
            words(b, d, r)
        else:
            poke(b, min(len(b) // 6, 4096), len(b), 2 + len(b) * .0006 * d + 5 * d, r)
    except (struct.error, zlib.error, KeyError, IndexError, TypeError):
        poke(b, min(len(b) // 6, 4096), len(b), 4 + 20 * d, r)
    with open(dst, "wb") as f:
        f.write(b)


def corrupt_file(path, out, kind, d, seed):
    """Writes a damaged copy next to `out` (no extension) and returns its path."""
    r = np.random.default_rng(seed)
    ext = os.path.splitext(path)[1].lower()
    # a half-broken program is not something to double-click, so it loses its extension
    dst = out + (ext + ".corrupted" if ext in RUNNABLE else ext)
    if kind == "office" and d < .8:
        office(path, dst, d, r)
    else:
        shutil.copyfile(path, dst)
        harm(dst, kind, d, r)
    if d > WRECK and kind not in TEXTY and os.path.getsize(dst) > 64:
        with open(dst, "r+b") as f:                                     # cooked to death
            f.write(r.integers(0, 256, 48, dtype=np.uint8).tobytes())
    return dst