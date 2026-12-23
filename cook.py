"""Works out what a file is and hands it to the right kind of damage.

Everything here reads the original and writes a new file somewhere else.
`d` is doneness: 0 raw, about 0.4 at 20 seconds, past 1.25 beyond saving.
corrupt.py flips bits in place, damage.py holds the other nine faults.
"""
import html
import math
import os
import random
import re
import subprocess
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageSequence

import corrupt
import damage

IMAGE = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff", ".ico", ".tga", ".jfif", ".avif"}
AUDIO = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus"}
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".wmv"}
OFFICE = {".docx", ".pptx", ".xlsx"}
FONT = {".ttf"}
METAL = corrupt.RUNNABLE
WEB = {".html", ".htm"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
VIDEO_SECONDS = 20
FOLDER_FILES = 15


def doneness(seconds):
    return 1.5 * (1 - math.exp(-seconds / 58))


def kind_of(path):
    if os.path.isdir(path):
        return "folder"
    e = os.path.splitext(path)[1].lower()
    for name, group in (("image", IMAGE), ("audio", AUDIO), ("video", VIDEO), ("office", OFFICE),
                        ("font", FONT), ("metal", METAL), ("web", WEB)):
        if e in group:
            return name
    if e in (".pdf", ".svg", ".obj"):
        return e[1:]
    return "text" if read_text(path) is not None else "mystery"


def read_text(path, limit=400_000):
    try:
        with open(path, "rb") as f:
            raw = f.read(limit)
    except OSError:
        return None
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        if e.start >= len(raw) - 4:                # the limit split a character
            return raw[:e.start].decode("utf-8-sig")
        return raw.decode("cp1252", "replace")


# ------------------------------------------------------------------ pictures
def ruin_pixels(a, d, mode, seed, t=0.0):
    """RGBA in, RGBA out, same size. `t` moves the damage along for videos and the plate."""
    if mode in ("corrupt", "halflife"):
        return corrupt.preview(a, d, seed + int(t * 7))
    return np.dstack([damage.pixels(mode, a[..., :3], d, seed, t), a[..., 3]])


def load_rgba(img, cap=3000):
    img = ImageOps.exif_transpose(img)
    img.thumbnail((cap, cap))
    return np.array(img.convert("RGBA"))


def cook_picture(path, out, d, mode, seed):
    with Image.open(path) as im:
        if getattr(im, "n_frames", 1) > 1 and path.lower().endswith((".gif", ".webp", ".png")):
            frames, times = [], []
            total = min(im.n_frames, 120)
            for i, fr in enumerate(ImageSequence.Iterator(im)):
                if i >= total:
                    break
                k = .35 + .65 * i / max(total - 1, 1)          # it gets worse as it plays
                frames.append(Image.fromarray(ruin_pixels(load_rgba(fr.copy(), 640), d * k, mode, seed, i * .12)))
                times.append(fr.info.get("duration", 80) or 80)
            frames[0].save(out + ".gif", save_all=True, append_images=frames[1:], duration=times, loop=0, disposal=2)
            return out + ".gif"
        a = load_rgba(im)
    Image.fromarray(ruin_pixels(a, d, mode, seed)).save(out + ".png")
    return out + ".png"


# ------------------------------------------------------------------ words
def cook_text(s, d, mode, seed=1):
    r = random.Random(seed)
    if mode in ("corrupt", "halflife"):
        return corrupt.string(s, d, np.random.default_rng(r.randrange(1 << 30)))
    return damage.words(mode, s, d, r)


def cook_office(path, out, d, mode, seed):
    """Swaps the words inside the document and leaves its layout alone."""
    ext = os.path.splitext(path)[1].lower()
    parts = re.compile(r"(word/(document|header\d*|footer\d*)|ppt/slides/slide\d+|xl/sharedStrings)\.xml$")
    n = [seed]

    def swap(m):
        n[0] += 1
        return m.group(1) + html.escape(cook_text(html.unescape(m.group(2)), d, mode, n[0]), quote=False) + m.group(3)

    with zipfile.ZipFile(path) as zi, zipfile.ZipFile(out + ext, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            data = zi.read(it)
            if parts.match(it.filename):
                data = re.sub(r"(<(?:w:|a:)?t(?: [^>]*)?>)([^<]*)(</(?:w:|a:)?t>)", swap,
                              data.decode("utf-8")).encode("utf-8")
            zo.writestr(it, data)
    return out + ext


# ------------------------------------------------------------------ web pages
def web_source(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as f:
        kind = f.headers.get_content_type()
        return kind, f.read(12_000_000), f.headers.get_content_charset() or "utf-8", f.url


def cook_web(src, base, out, d, mode, seed):
    src = re.sub(r"(?is)<script\b.*?</script\s*>|<noscript\b.*?</noscript\s*>|<base\b[^>]*>", "", src)
    src = re.sub(r"(?i)<meta[^>]+http-equiv[^>]*>", "", src)
    n = [seed]
    keep = []

    def stash(m):
        keep.append(m.group())
        return f"\0{len(keep) - 1}\0"

    src = re.sub(r"(?is)<style\b.*?</style\s*>|<!--.*?-->|<head\b.*?</head\s*>|<svg\b.*?</svg\s*>", stash, src)

    def words(m):
        n[0] += 1
        return ">" + html.escape(cook_text(html.unescape(m.group(1)), d, mode, n[0]), quote=False) + "<"

    src = re.sub(r">([^<>\0]*[^\W\d_][^<>\0]*)<", words, src)
    for _ in range(3):
        src = re.sub(r"\0(\d+)\0", lambda m: keep[int(m.group(1))], src)
    head = '<!doctype html><meta charset="utf-8">'
    if base:
        head += f'<base href="{html.escape(base, quote=True)}">'
    with open(out + ".html", "w", encoding="utf-8") as f:
        f.write(head + re.sub(r"(?i)<!doctype[^>]*>", "", src))
    return out + ".html"


# ------------------------------------------------------------------ sound
SR = 44100


def ff(args, **kw):
    p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], capture_output=True,
                       creationflags=NO_WINDOW, **kw)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-400:])
    return p.stdout


def read_audio(path, seconds):
    raw = ff(["-t", str(seconds), "-i", path, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"])
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def cook_wave(x, d, mode, seed, keep_length=False):
    if len(x) < SR // 10:
        return x
    y = damage.wave(mode, x, d, np.random.default_rng(seed))
    if keep_length and len(y) < len(x):
        y = np.vstack([y, np.zeros((len(x) - len(y), 2), np.float32)])
    peak = np.abs(y).max()
    return (y * (.92 / peak) if peak > .92 else y).astype(np.float32)


def cook_sound(path, out, d, mode, seed):
    y = cook_wave(read_audio(path, 600), d, mode, seed)
    ff(["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-b:a", "192k", out + ".mp3"], input=y.tobytes())
    return out + ".mp3"


def video_frame(path, at=0):
    raw = ff(["-ss", str(at), "-i", path, "-frames:v", "1", "-vf", "scale='min(640,iw)':-2", "-f", "image2pipe", "-c:v", "png", "-"])
    return cv2.cvtColor(cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGBA)


def cook_video(path, out, d, mode, seed):
    """Damages the raw frames of the first 20 seconds, worse and worse as it plays."""
    # ask ffmpeg for one frame, so rotated phone video reports the size it plays at
    f0 = video_frame(path)
    k = min(512 / max(f0.shape[:2]), 1)
    w, h = int(f0.shape[1] * k) // 2 * 2, int(f0.shape[0] * k) // 2 * 2
    fps = 24
    wav = out + ".tmp.wav"
    try:
        x = cook_wave(read_audio(path, VIDEO_SECONDS), d, mode, seed, keep_length=True)
        ff(["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", wav], input=x.tobytes())
        sound = ["-i", wav, "-c:a", "aac", "-b:a", "160k", "-shortest"] if len(x) else []
    except RuntimeError:                                   # silent video
        sound = []
    rd = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-t", str(VIDEO_SECONDS), "-i", path, "-vf",
                           f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    wr = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                           "-r", str(fps), "-i", "-", *sound, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                           "-pix_fmt", "yuv420p", out + ".mp4"],
                          stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    i, size = 0, w * h * 4

    def frame(job):
        raw, t = job
        a = np.frombuffer(raw, np.uint8).reshape(h, w, 4)
        return np.ascontiguousarray(ruin_pixels(a, d * (.3 + .7 * min(t / 12, 1)), mode, seed, t)[..., :3]).tobytes()

    try:
        with ThreadPoolExecutor(min(max((os.cpu_count() or 2) - 2, 1), 6)) as pool:
            more = True
            while more:
                batch = []
                while len(batch) < 24:
                    raw = rd.stdout.read(size)
                    if len(raw) < size:
                        more = False
                        break
                    batch.append((raw, (i + len(batch)) / fps))
                for f in pool.map(frame, batch):
                    wr.stdin.write(f)
                i += len(batch)
    finally:
        rd.kill()
        wr.stdin.close()
        wr.wait()
        if os.path.exists(wav):
            os.remove(wav)
    if not i or wr.returncode:
        raise RuntimeError("no frames")
    return out + ".mp4"


# ------------------------------------------------------------------ pdf
PDF_PS = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$m=[System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1}
$op=$m|?{$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|select -First 1
$ac=$m|?{$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'}|select -First 1
function Wait-Op($x,$t){$k=$op.MakeGenericMethod($t).Invoke($null,@($x));[void]$k.Wait(-1);$k.Result}
$f=Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:MW_PDF)) ([Windows.Storage.StorageFile])
$d=Wait-Op ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($f)) ([Windows.Data.Pdf.PdfDocument])
for($i=0;$i -lt [Math]::Min($d.PageCount,[int]$env:MW_MAX);$i++){
 $p=$d.GetPage($i);$s=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
 [void]$ac.Invoke($null,@($p.RenderToStreamAsync($s))).Wait(-1)
 $o=[IO.File]::Create((Join-Path $env:MW_OUT ('{0:d3}.png' -f $i)))
 [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($s.GetInputStreamAt(0)).CopyTo($o);$o.Close()}
"""


def pdf_pages(path, limit):
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, MW_PDF=os.path.abspath(path), MW_OUT=tmp, MW_MAX=str(limit))
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PDF_PS], env=env,
                           capture_output=True, creationflags=NO_WINDOW, timeout=90)
        pages = []
        for n in sorted(os.listdir(tmp)):
            with Image.open(os.path.join(tmp, n)) as im:
                pages.append(np.array(im.convert("RGBA")))
    if not pages:
        raise RuntimeError(p.stderr.decode(errors="replace")[-300:])
    return pages


def cook_pdf(path, out, d, mode, seed):
    done = [Image.fromarray(ruin_pixels(a, d, mode, seed + i)).convert("RGB") for i, a in enumerate(pdf_pages(path, 20))]
    done[0].save(out + ".pdf", save_all=True, append_images=done[1:])
    return out + ".pdf"


# ------------------------------------------------------------------ the oven
def free_name(folder, stem):
    """A name with nothing there yet, whatever extension it ends up with."""
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(" .")[:80] or "something"
    taken = {os.path.splitext(n)[0].lower() for n in os.listdir(folder)} | {n.lower() for n in os.listdir(folder)}
    name, i = stem, 2
    while name.lower() in taken:
        name, i = f"{stem} {i}", i + 1
    return os.path.join(folder, name)


def cook_path(path, folder, d, mode, seed, picture=None):
    """Ruins a copy of one file or folder inside `folder` and returns the new path.

    `picture(path)` gives an RGBA array of how the thing looks, for when a file
    can't be damaged directly.
    """
    kind = kind_of(path)
    base = os.path.basename(os.path.normpath(path))
    stem = base if kind == "folder" else os.path.splitext(base)[0]
    out = free_name(folder, f"{stem} ({damage.SUFFIX[mode]})")
    if kind == "folder":
        os.makedirs(out)
        n = 0
        for name in sorted(os.listdir(path)):
            p = os.path.join(path, name)
            if n >= FOLDER_FILES or os.path.isdir(p):
                continue
            try:
                if os.path.getsize(p) < 300_000_000:
                    cook_path(p, out, d, mode, seed + n, picture)
                    n += 1
            except Exception as e:
                print("folder:", name, e)
        return out

    def load(p):
        with Image.open(p) as im:
            return load_rgba(im)

    try:
        if mode == "corrupt":
            return corrupt.corrupt_file(path, out, kind, d, seed)
        done = damage.cook(path, out, kind, d, mode, seed, ff, load, video_frame)
        if done:
            return done
    except Exception as e:
        print(mode, "fell back:", base, e)
    fn = {"image": cook_picture, "audio": cook_sound, "video": cook_video, "office": cook_office, "pdf": cook_pdf}.get(kind)
    try:
        if fn:
            return fn(path, out, d, mode, seed)
        if kind == "web":
            return cook_web(read_text(path, 12_000_000) or "", "", out, d, mode, seed)
        text = None if kind == "metal" else read_text(path, 12_000_000)
        if text is not None:
            ext = os.path.splitext(path)[1] or ".txt"
            with open(out + ext, "w", encoding="utf-8") as f:
                f.write(cook_text(text, d, mode, seed))
            return out + ext
    except Exception as e:
        print("damaged as a picture instead:", base, e)
        for n in os.listdir(folder):                       # drop the half-written attempt
            if os.path.splitext(n)[0] == os.path.basename(out):
                os.remove(os.path.join(folder, n))
    a = picture(path) if picture else np.full((256, 256, 4), 200, np.uint8)
    Image.fromarray(ruin_pixels(a, d, mode, seed)).save(out + ".png")
    return out + ".png"
