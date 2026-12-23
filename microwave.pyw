"""WARMTRON: a microwave for your desktop that corrupts files.

Originals are only ever read. Everything cooked is a new file in leftovers/.
"""
import base64
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.parse

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import numpy as np
from PySide6.QtCore import (QEasingCurve, QFileInfo, QMimeData, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt,
                            QTimer, QUrl)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QCursor, QDrag, QFont, QGuiApplication, QIcon, QImage, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient, QTransform)
from PySide6.QtWidgets import QApplication, QFileIconProvider, QMenu, QWidget

import cook
import damage

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
LEFTOVERS = os.path.join(HERE, "leftovers")
RAW = os.path.join(LEFTOVERS, "raw")
SETTINGS = os.path.join(HERE, "settings.json")
SIZES = {"Small": .48, "Normal": .64, "Big": .85}
SPRITE = 230
# mode, name, picture, what it says on the card, seconds, what the display says, glow
FAULTS = [
    ("corrupt", "Bit Rot", "🦠", "random bits flip", 20, "rot", (225, 70, 255)),
    ("mosh", "Datamosh", "🌊", "keyframes deleted, motion smears", 20, "SLId", (255, 80, 160)),
    ("bend", "Sound Engineer", "🎛️", "edits a photo like audio, a song like a photo", 20, "LOUd", (80, 200, 255)),
    ("swap", "Identity Crisis", "🎭", "opens as the wrong file type", 20, "Huh?", (255, 160, 60)),
    ("cutoff", "Bad Download", "📶", "stops at 63%", 20, "63", (120, 160, 255)),
    ("sectors", "Bad Sectors", "💽", "a hard drive on its last day", 20, "bAd", (255, 70, 60)),
    ("copy", "1000th Copy", "📠", "saved again and again and again", 20, "COPY", (220, 230, 210)),
    ("leak", "Cross-Contamination", "🧫", "another file gets into it", 20, "LEA-", (120, 255, 90)),
    ("stride", "Off By One", "📐", "read one byte out of line", 20, "0FF-1", (255, 235, 80)),
    ("halflife", "Half-Life", "☢️", "keeps rotting after it comes out", 20, "1-2", (150, 255, 40)),
]
FAULT = {f[0]: f for f in FAULTS}


# ------------------------------------------------------------------ helpers
def to_qimage(a):
    a = np.ascontiguousarray(a)
    return QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format_RGBA8888).copy()


def to_array(im):
    im = im.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine() // 4, 4)[:, :im.width()].copy()


def fit(im, n):
    if max(im.width(), im.height()) > n:
        return im.scaled(n, n, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return im


def canvas(w, h):
    im = QImage(w, h, QImage.Format_RGBA8888)
    im.fill(Qt.transparent)
    p = QPainter(im)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    return im, p


def page_card(text, title=""):
    im, p = canvas(360, 440)
    p.setPen(QPen(QColor(190, 185, 170), 2))
    p.setBrush(QColor(252, 250, 242))
    p.drawRoundedRect(QRectF(2, 2, 356, 436), 8, 8)
    y = 24
    if title:
        p.setPen(QColor(200, 60, 40))
        p.setFont(QFont("Segoe UI", 15, QFont.Bold))
        p.drawText(QRectF(24, 16, 312, 34), Qt.AlignLeft | Qt.AlignVCenter, title)
        y = 56
    p.setPen(QColor(45, 45, 50))
    p.setFont(QFont("Segoe UI", 15 if len(text) < 260 else 11))
    p.drawText(QRectF(24, y, 312, 420 - y), Qt.TextWrapAnywhere | Qt.TextWordWrap, text[:900])
    p.end()
    return im


def icon_card(icon, name):
    im, p = canvas(300, 320)
    if icon is None or icon.isNull():
        p.setPen(QColor(230, 230, 230))
        p.setFont(QFont("Segoe UI", 120, QFont.Bold))
        p.drawText(QRectF(0, 0, 300, 260), Qt.AlignCenter, "?")
    else:
        pm = icon.pixmap(256, 256).toImage()
        pm = pm.scaled(250, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawImage(QPointF((300 - pm.width()) / 2, 8), pm)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(30, 30, 34, 225))
    p.drawRoundedRect(QRectF(6, 272, 288, 44), 10, 10)
    p.setPen(QColor(245, 245, 240))
    f = QFont("Segoe UI", 14, QFont.DemiBold)
    p.setFont(f)
    p.drawText(QRectF(14, 272, 272, 44), Qt.AlignCenter, p.fontMetrics().elidedText(name, Qt.ElideMiddle, 268))
    p.end()
    return im


def tape_card(name):
    im, p = canvas(420, 270)
    p.setPen(QPen(QColor(20, 20, 22), 3))
    p.setBrush(QColor(58, 60, 68))
    p.drawRoundedRect(QRectF(3, 3, 414, 264), 18, 18)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(244, 236, 214))
    p.drawRoundedRect(QRectF(26, 22, 368, 168), 8, 8)
    for i, c in enumerate(("#d9482b", "#e88b2e", "#efc24a")):
        p.setBrush(QColor(c))
        p.drawRect(QRectF(26, 148 + i * 11, 368, 11))
    p.setPen(QColor(40, 40, 44))
    p.setFont(QFont("Segoe Print", 15, QFont.Bold))
    p.drawText(QRectF(38, 26, 344, 38), Qt.AlignCenter, p.fontMetrics().elidedText(name, Qt.ElideMiddle, 335))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(36, 37, 42))
    p.drawRoundedRect(QRectF(96, 72, 228, 66), 33, 33)
    for x in (134, 286):
        p.setBrush(QColor(240, 240, 236))
        p.drawEllipse(QPointF(x, 105), 23, 23)
        p.setBrush(QColor(36, 37, 42))
        for k in range(6):
            a = k * math.pi / 3
            p.drawEllipse(QPointF(x + 15 * math.cos(a), 105 + 15 * math.sin(a)), 4, 4)
    p.setBrush(QColor(42, 43, 49))
    p.drawPolygon(QPolygonF([QPointF(90, 266), QPointF(108, 206), QPointF(312, 206), QPointF(330, 266)]))
    p.end()
    return im


def play_badge(im):
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    c, r = QPointF(im.width() / 2, im.height() / 2), min(im.width(), im.height()) * .17
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 150))
    p.drawEllipse(c, r, r)
    p.setBrush(QColor(255, 255, 255, 230))
    p.drawPolygon(QPolygonF([c + QPointF(-r * .35, -r * .5), c + QPointF(-r * .35, r * .5), c + QPointF(r * .55, 0)]))
    p.end()
    return im


def frame_at(path, at):
    try:
        return cook.video_frame(path, at)
    except Exception:
        if not at:
            raise
        return cook.video_frame(path)


def look_of(path, at=0):
    """How a file looks standing on the plate. GUI thread only."""
    kind, name = cook.kind_of(path), os.path.basename(os.path.normpath(path))
    try:
        if kind == "image":
            from PIL import Image
            with Image.open(path) as im:
                return kind, to_qimage(cook.load_rgba(im, 512))
        if kind == "svg":
            im = QImage(path)
            if not im.isNull():
                return kind, im.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            name += " (won't open)"
        if kind == "video":
            return kind, play_badge(to_qimage(frame_at(path, at)))
        if kind in ("text", "web", "obj"):
            return kind, page_card(cook.read_text(path, 4000) or "", name)
        if kind == "audio":
            return kind, tape_card(os.path.splitext(name)[0])
    except Exception as e:
        print("no preview:", name, e)
        name = "WON'T OPEN"
    return kind, icon_card(QFileIconProvider().icon(QFileInfo(path)), name)


def pile(images):
    """Several things heaped on one plate."""
    im, p = canvas(480, 400)
    r = random.Random(4)
    for k, one in enumerate(images[:6]):
        one = fit(one, 230)
        p.save()
        p.translate(120 + (k % 3) * 120, 270 - (k // 3) * 130 + r.randint(-14, 14))
        p.rotate(r.uniform(-16, 16))
        p.drawImage(QPointF(-one.width() / 2, -one.height() / 2), one)
        p.restore()
    p.end()
    al = to_array(im)[..., 3] > 12                       # trim, so the heap sits on the plate
    ys, xs = np.flatnonzero(al.any(1)), np.flatnonzero(al.any(0))
    return im.copy(int(xs[0]), int(ys[0]), int(xs[-1] - xs[0] + 1), int(ys[-1] - ys[0] + 1)) if len(ys) else im


class Sounds:
    def __init__(self, mute):
        self.mute, self.s = mute, {}
        try:
            import pygame
            pygame.mixer.init(44100, -16, 2, 512)
            pygame.mixer.set_num_channels(20)
            for n in os.listdir(ASSETS):
                if n.endswith(".wav"):
                    self.s[n[:-4]] = pygame.mixer.Sound(os.path.join(ASSETS, n))
        except Exception as e:
            print("no sound:", e)

    def play(self, name, vol=1.0, loop=False):
        if name in self.s and (loop or not self.mute):
            self.s[name].set_volume(0 if self.mute else vol)
            self.s[name].play(-1 if loop else 0, fade_ms=120 if loop else 0)

    def stop(self, name, fade=150):
        if name in self.s:
            self.s[name].fadeout(fade)

    def set_mute(self, m):
        self.mute = m
        if m:
            for s in self.s.values():
                s.set_volume(0)


# ------------------------------------------------------------------ windows
user32, gdi32, dwm = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.dwmapi
for fn, res, a in ((user32.WindowFromPoint, wt.HWND, [wt.POINT]), (user32.GetAncestor, wt.HWND, [wt.HWND, wt.UINT]),
                   (user32.GetWindowDC, wt.HDC, [wt.HWND]), (user32.ReleaseDC, ctypes.c_int, [wt.HWND, wt.HDC]),
                   (user32.PrintWindow, wt.BOOL, [wt.HWND, wt.HDC, wt.UINT]),
                   (user32.GetClassNameW, ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
                   (user32.GetWindowTextW, ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
                   (user32.GetWindowRect, wt.BOOL, [wt.HWND, ctypes.POINTER(wt.RECT)]),
                   (gdi32.CreateCompatibleDC, wt.HDC, [wt.HDC]), (gdi32.DeleteDC, wt.BOOL, [wt.HDC]),
                   (gdi32.SelectObject, wt.HGDIOBJ, [wt.HDC, wt.HGDIOBJ]), (gdi32.DeleteObject, wt.BOOL, [wt.HGDIOBJ]),
                   (gdi32.CreateDIBSection, wt.HBITMAP, [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p),
                                                         wt.HANDLE, wt.DWORD]),
                   (dwm.DwmGetWindowAttribute, ctypes.c_long, [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD])):
    fn.restype, fn.argtypes = res, a


def window_at_cursor():
    """(hwnd, title, visible rect in real pixels), or hwnd None for the bare desktop."""
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    h = user32.GetAncestor(user32.WindowFromPoint(pt), 2)
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, buf, 256)
    if not h or buf.value in ("Progman", "WorkerW"):
        return None, "bit of desktop", (pt.x - 130, pt.y - 100, pt.x + 130, pt.y + 100)
    cls = buf.value
    user32.GetWindowTextW(h, buf, 256)
    title = buf.value or {"Shell_TrayWnd": "taskbar"}.get(cls, "window")
    r = wt.RECT()
    if dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):
        user32.GetWindowRect(h, ctypes.byref(r))
    return h, title, (r.left, r.top, r.right, r.bottom)


def photograph(hwnd, rect):
    """Picture of a window, even the parts hidden behind others. None if it refuses."""
    full = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(full))
    w, h = full.right - full.left, full.bottom - full.top
    if w <= 0 or h <= 0:
        return None
    hdr = (ctypes.c_byte * 40)()
    ctypes.memmove(hdr, np.array([40, w, -h, 1 | (32 << 16), 0, 0, 0, 0, 0, 0], np.int32).tobytes(), 40)
    wdc = user32.GetWindowDC(hwnd)
    dc = gdi32.CreateCompatibleDC(wdc)
    bits = ctypes.c_void_p()
    bmp = gdi32.CreateDIBSection(dc, hdr, 0, ctypes.byref(bits), None, 0)
    a = None
    if bmp:
        old = gdi32.SelectObject(dc, bmp)
        if user32.PrintWindow(hwnd, dc, 2):
            a = np.frombuffer(ctypes.string_at(bits, w * h * 4), np.uint8).reshape(h, w, 4).copy()
        gdi32.SelectObject(dc, old)
        gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(hwnd, wdc)
    if a is None or a[..., :3].max() == 0:
        return None
    a = a[..., [2, 1, 0, 3]]
    a[..., 3] = 255
    x, y = max(rect[0] - full.left, 0), max(rect[1] - full.top, 0)
    return np.ascontiguousarray(a[y:y + rect[3] - rect[1], x:x + rect[2] - rect[0]])


class Overlay(QWidget):
    """Click-through picture floating over everything: the mitt, an outline, or a flying window."""

    def __init__(self, image=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.image = image

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if self.image is not None:
            p.drawPixmap(self.rect(), self.image)
        else:
            p.setPen(QPen(QColor(255, 120, 30), 5))
            p.setBrush(QColor(255, 120, 30, 38))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(3, 3, -3, -3), 8, 8)


# ------------------------------------------------------------------ food
class Food:
    def __init__(self, kind, name, image, paths=(), link=None, looks=None):
        self.kind, self.name, self.paths, self.link = kind, name, list(paths), link
        self.seed = random.randrange(1, 9999)
        self.seconds, self.mode, self.results = 0.0, "corrupt", []
        self.fetched = None
        self.dress(image, looks)

    def dress(self, image, looks=None):
        """What it looks like before anything happened to it."""
        self.raw = image
        self.looks = looks or [image]
        self.wear(image)

    def wear(self, image, as_is=False):
        self.as_is = as_is                              # already ruined: show it exactly like this
        self.full = to_array(image)
        small = fit(image, SPRITE)
        a = to_array(small)
        self.small = a
        self.unit = min(2.05 / a.shape[1], 1.42 / a.shape[0])
        self.redraw(0)

    def redraw(self, t):
        a = self.small
        if self.seconds and not self.as_is:
            a = cook.ruin_pixels(a, cook.doneness(self.seconds), self.mode, self.seed, t)
        self.front = QPixmap.fromImage(to_qimage(a))
        dark = a.copy()
        dark[..., :3] = dark[..., :3] // 3 + 18
        self.side = QPixmap.fromImage(to_qimage(dark))

    @property
    def metal(self):
        return self.kind == "metal" or any(os.path.splitext(p)[1].lower() in cook.METAL for p in self.paths)

    def picture(self, path):
        if path in self.paths[:len(self.looks)]:
            return to_array(self.looks[self.paths.index(path)])
        return to_array(icon_card(None, os.path.basename(path)))

    def pick_donor(self, path=None):
        """Whose data gets into it: something else on the plate, or an old leftover."""
        others = [p for p in self.paths if p != path and os.path.isfile(p)]
        if (path or len(self.paths) > 1) and others:
            return others[(self.paths.index(path) if path in self.paths else 0) % len(others)]
        if self.mode != "leak":
            return None
        old = [os.path.join(f, n) for f in (LEFTOVERS, RAW) for n in os.listdir(f)]
        old = [p for p in old if os.path.isfile(p) and p not in self.paths and not p.endswith((".json", ".tmp.wav"))]
        return random.choice(old) if old else (self.paths[0] if self.paths else None)

    def inspect(self, src, dst):
        """The numbers for the receipt."""
        errors, ok = None, "yes, sadly"
        kind = "folder" if os.path.isdir(dst) else cook.kind_of(dst)
        if kind == "folder":
            return [("item", os.path.basename(src)), ("fault", FAULT[self.mode][1]), ("files ruined", str(len(os.listdir(dst)))), ("still opens", "who knows")]
        if kind in ("audio", "video"):
            r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-t", "30", "-i", dst, "-f", "null", "-"], capture_output=True,
                               creationflags=cook.NO_WINDOW)
            errors = r.stderr.count(b"\n")
            ok = "no. nice" if r.returncode else "barely" if errors else ok
        elif kind == "image":
            from PIL import Image
            try:
                with Image.open(dst) as im:
                    im.convert("RGB")
            except Exception:
                ok = "no. nice"
        elif kind in ("metal", "mystery", "font", "office", "pdf") or dst.endswith(".corrupted"):
            ok = "try it"
        return damage.report(src, dst, self.mode, FAULT[self.mode][1], errors, ok)

    def finish(self):
        """Slow part, runs on a worker thread. Writes the cooked copies."""
        out = self.cook_all()
        self.receipt = None
        if out and self.paths:
            try:
                self.receipt = self.inspect(self.paths[0], out[0])
                if len(out) > 1:
                    self.receipt.insert(1, ("and", f"{len(out) - 1} more"))
            except Exception as e:
                print("receipt:", e)
        return out

    def cook_all(self):
        d, out = cook.doneness(self.seconds), []
        if self.link and self.fetched is None:
            self.fetch()
        if self.link and not self.paths:
            kind, data, charset, url = self.fetched or ("", b"", "utf-8", self.link)
            name = cook.free_name(LEFTOVERS, f"{self.name} ({damage.SUFFIX[self.mode]})")
            if "html" in kind:
                out.append(cook.cook_web(data.decode(charset, "replace"), url, name, d, self.mode, self.seed))
            else:
                to_qimage(cook.ruin_pixels(self.full, d, self.mode, self.seed)).save(name + ".png")
                out.append(name + ".png")
        for i, p in enumerate(self.paths):
            try:
                damage.donor = self.pick_donor(p)
                out.append(cook.cook_path(p, LEFTOVERS, d, self.mode, self.seed + i, self.picture))
            except Exception as e:
                print("did not survive:", p, e)
        return out

    def fetch(self):
        """Gets what a dragged link points at. Pictures become real pictures."""
        try:
            if self.link.startswith("data:"):
                head, body = self.link.split(",", 1)
                kind = head[5:].split(";")[0]
                data = base64.b64decode(body) if ";base64" in head else urllib.parse.unquote_to_bytes(body)
                got = (kind, data, "utf-8", "")
            else:
                got = cook.web_source(self.link)
            if got[0].startswith("image/"):
                ext = {"image/jpeg": ".jpg", "image/svg+xml": ".svg"}.get(got[0], "." + got[0][6:].split("+")[0])
                p = cook.free_name(RAW, self.name) + ext
                with open(p, "wb") as f:
                    f.write(got[1])
                self.paths = [p]
            self.fetched = got
        except Exception as e:
            print("link:", e)
            self.fetched = ("", b"", "utf-8", self.link)


# ------------------------------------------------------------------ the card of faults
class FaultCard(QWidget):
    ROW, TOP, WIDE = 37, 64, 342

    def __init__(self, oven):
        super().__init__(oven, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.oven, self.over = oven, -1
        self.resize(self.WIDE, self.TOP + self.ROW * len(FAULTS) + 20)

    def row(self, pos):
        i = int((pos.y() - self.TOP) // self.ROW)
        return i if 0 <= i < len(FAULTS) and pos.y() >= self.TOP else -1

    def mouseMoveEvent(self, e):
        self.over = self.row(e.position())
        self.update()

    def mouseReleaseEvent(self, e):
        i = self.row(e.position())
        if i >= 0 and self.rect().contains(e.position().toPoint()):
            self.close()
            self.oven.choose(FAULTS[i][0])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, h = self.width(), self.height()
        for i in range(6):                              # soft edge
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 12))
            p.drawRoundedRect(QRectF(i, i + 1, w - 2 * i, h - 2 * i), 9, 9)
        p.setBrush(QColor(253, 247, 226))
        p.drawRoundedRect(QRectF(6, 5, w - 12, h - 12), 5, 5)
        p.setPen(QPen(QColor(150, 185, 210, 120), 1))
        for i in range(len(FAULTS) + 1):
            y = self.TOP + i * self.ROW - .5
            p.drawLine(QPointF(14, y), QPointF(w - 14, y))
        p.setPen(QPen(QColor(214, 80, 60), 2))
        p.drawLine(QPointF(14, self.TOP - 5), QPointF(w - 14, self.TOP - 5))
        p.setPen(QColor(150, 40, 25))
        p.setFont(QFont("Segoe Print", 14, QFont.Bold))
        p.drawText(QRectF(20, 12, w - 40, 44), Qt.AlignVCenter, "Pick a disaster")
        for i, (mode, name, pic, quip, *_r) in enumerate(FAULTS):
            r = QRectF(12, self.TOP + i * self.ROW, w - 24, self.ROW)
            if i == self.over or mode == self.oven.recipe:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 196, 70, 150 if i == self.over else 70))
                p.drawRect(r.adjusted(0, 0, 0, -1))
            p.setPen(QColor(40, 36, 32))
            p.setFont(QFont("Segoe UI Emoji", 15))
            p.drawText(QRectF(r.x() + 6, r.y(), 34, self.ROW), Qt.AlignCenter, pic)
            p.setFont(QFont("Segoe UI", 10, QFont.Bold))
            p.drawText(QRectF(r.x() + 46, r.y() + 3, 266, 17), Qt.AlignVCenter, name)
            p.setPen(QColor(120, 108, 92))
            p.setFont(QFont("Segoe UI", 8))
            p.drawText(QRectF(r.x() + 46, r.y() + 18, 266, 15), Qt.AlignVCenter, quip)


# ------------------------------------------------------------------ the receipt
class Receipt(QWidget):
    """Prints out of the top of the microwave. Click to tear it off."""
    LINE = 19

    def __init__(self, lines, foot):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.lines, self.out, self.age = lines, 0.0, 0.0
        self.resize(268, 86 + self.LINE * len(lines))
        self.move(foot.x() - self.width() // 2, foot.y() - self.height())
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.step(.04))
        self.timer.start(40)

    def step(self, dt):
        self.age += dt
        full = self.height()
        if self.out < full:                             # a line at a time, like a till
            if int(self.age / .09) != int((self.age - dt) / .09):
                self.out = min(self.out + self.LINE * .8, full)
                self.update()
        elif self.age > 22:
            self.tear()

    def tear(self):
        self.timer.stop()
        self.close()
        self.deleteLater()

    def mousePressEvent(self, _):
        self.tear()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, h = self.width(), self.height()
        p.translate(0, h - self.out)
        paper = [QPointF(4, 6)]
        for i in range(27):                             # torn edge
            paper.append(QPointF(4 + (w - 8) * (i + .5) / 27, 1 if i % 2 else 7))
        paper += [QPointF(w - 4, 6), QPointF(w - 4, h + 4), QPointF(4, h + 4)]
        p.setPen(QPen(QColor(0, 0, 0, 45), 1))
        p.setBrush(QColor(250, 249, 244))
        p.drawPolygon(QPolygonF(paper))
        ink = QColor(52, 50, 60)
        p.setPen(ink)
        p.setFont(QFont("Consolas", 13, QFont.Bold))
        p.drawText(QRectF(0, 14, w, 20), Qt.AlignCenter, "WARMTRON")
        p.setFont(QFont("Consolas", 8))
        p.drawText(QRectF(0, 34, w, 14), Qt.AlignCenter, "damage report")
        p.setPen(QPen(ink, 1, Qt.DashLine))
        p.drawLine(QPointF(14, 54), QPointF(w - 14, 54))
        p.setPen(ink)
        p.setFont(QFont("Consolas", 9))
        fm = p.fontMetrics()
        for i, (a, b) in enumerate(self.lines):
            r = QRectF(14, 60 + i * self.LINE, w - 28, self.LINE)
            p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, a)
            p.drawText(r, Qt.AlignRight | Qt.AlignVCenter, fm.elidedText(b, Qt.ElideMiddle, int(r.width() - fm.horizontalAdvance(a) - 12)))


# ------------------------------------------------------------------ display
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
       "8": "abcdefg", "9": "abcdfg", "-": "g", " ": "", "A": "abcefg", "C": "adef", "d": "bcdeg", "E": "adefg",
       "F": "aefg", "H": "bcefg", "I": "bc", "J": "bcde", "L": "def", "n": "ceg", "o": "cdeg", "O": "abcdef", "P": "abefg", "r": "eg", "S": "afgcd",
       "t": "defg", "U": "bcdef", "y": "bcdfg", "Y": "bcdfg", "b": "cdefg", "?": "abge"}


def draw_segments(p, rect, text, color):
    n = sum(.42 if c == ":" else 1 for c in text)
    dh = rect.height() * .66
    dw = min(dh * .56, rect.width() * .92 / max(n, 1) * .76)
    step = dw * 1.32
    x = rect.center().x() - (n * step - (step - dw)) / 2
    y0 = rect.center().y() - dh / 2
    th = max(dh * .115, 1.6)
    for width, alpha in ((th * 2.6, 45), (th, 255)):
        c = QColor(color)
        c.setAlpha(alpha)
        p.setPen(QPen(c, width, Qt.SolidLine, Qt.RoundCap))
        cx = x
        for ch in text:
            if ch == ":":
                for k in (.3, .7):
                    p.drawPoint(QPointF(cx + step * .1, y0 + dh * k))
                cx += step * .42
                continue
            g, m, h = th * .55, dh / 2, dh
            seg = {"a": (g, 0, dw - g, 0), "b": (dw, g, dw, m - g), "c": (dw, m + g, dw, h - g), "d": (g, h, dw - g, h),
                   "e": (0, m + g, 0, h - g), "f": (0, g, 0, m - g), "g": (g, m, dw - g, m)}
            for s in SEG.get(ch, ""):
                a = seg[s]
                p.drawLine(QPointF(cx + a[0], y0 + a[1]), QPointF(cx + a[2], y0 + a[3]))
            cx += step


# ------------------------------------------------------------------ the microwave
class Microwave(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint)
        os.makedirs(RAW, exist_ok=True)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setWindowTitle("WARMTRON")
        self.cfg = {"size": "Normal", "top": True, "mute": False, "pos": None}
        try:
            with open(SETTINGS) as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        with open(os.path.join(ASSETS, "layout.json")) as f:
            self.lay = json.load(f)
        self.P = np.array(self.lay["matrix"])
        self.snd = Sounds(self.cfg["mute"])
        self.food = None
        self.recipe = self.cfg["recipe"] if self.cfg.get("recipe") in FAULT else "corrupt"
        self.rot = damage.HalfLife(LEFTOVERS)
        self.rotting, self.next_rot = None, 20.0
        self.slip = None
        self.door = self.door_to = 0.0
        self.light = 0.0
        self.cooking, self.left, self.entry, self.high = False, 0.0, "", False
        self.worker = None
        self.open_when_ready = False
        self.ready = False              # finished and nobody has opened the door yet
        self.msg, self.msg_until = "", 0
        self.now = 0.0
        self.spin = 0.0
        self.shake = 0.0
        self.bits = []                  # steam, smoke and sparks
        self.arc = 0.0
        self.close_at = None
        self.next_nag = self.next_glitch = self.next_zap = self.next_beat = 0.0
        self.pressed, self.pressed_until = None, 0
        self.grip = None
        self.mitt_on = False
        self.hot = 0.0
        self.last_drawn = None
        self.load_art()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.cfg["top"])
        self.setWindowIcon(self.icon())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.beat)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.clock = time.perf_counter()
        self.timer.start(25)

    # -------------------------------------------------------------- art
    def load_art(self):
        self.k = SIZES.get(self.cfg["size"], .64)
        dpr = QGuiApplication.primaryScreen().devicePixelRatio()
        w, h = self.lay["size"]
        self.setFixedSize(round(w * self.k), round(h * self.k))

        def art(name, trim=False):
            im = QImage(os.path.join(ASSETS, name))
            if trim:                    # faint shadow would swallow clicks meant for the desktop
                a = to_array(im)
                al = a[..., 3].astype(np.int32)
                a[..., 3] = np.where(al < 225, np.clip((al - 14) * 225 // 211, 0, 255), al)
                im = to_qimage(a)
            im = im.scaled(round(self.width() * dpr), round(self.height() * dpr), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            pm = QPixmap.fromImage(im)
            pm.setDevicePixelRatio(dpr)
            return pm

        self.body_off, self.body_on = art("body_off.png", True), art("body_on.png", True)
        self.doors = [art(f"door_{i:02d}.png") for i in range(self.lay["door_frames"])]
        self.mitt = QPixmap(os.path.join(ASSETS, "mitt.png"))
        self.btn = {n: self.poly(q) for n, q in self.lay["buttons"].items()}
        self.screen_poly = self.poly(self.lay["screen"])
        self.cavity = self.poly(self.lay["cavity"])
        self.door_poly = self.poly(self.lay["door"])
        self.cav_path = QPainterPath()
        self.cav_path.addPolygon(self.cavity)
        at = self.project(1.45, -.1, 2.95)
        s = self.k * 158
        self.mitt_rect = QRectF(at.x() - s * .55, at.y() - s * .90, s, s)
        self.puff = {}
        for n, c in (("steam", (255, 255, 255)), ("smoke", (38, 34, 32))):
            pm = QPixmap(64, 64)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            g = QRadialGradient(32, 32, 32)
            for st, al in ((0, 150), (.45, 70), (1, 0)):
                g.setColorAt(st, QColor(*c, al))
            p.setBrush(g)
            p.setPen(Qt.NoPen)
            p.drawEllipse(0, 0, 64, 64)
            p.end()
            self.puff[n] = pm

    def icon(self):
        pm = QPixmap(self.body_off.size())
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        for a in (self.body_on, self.doors[0]):
            p.drawPixmap(pm.rect(), a)
        p.end()
        r = self.door_poly.boundingRect().united(self.btn["open"].boundingRect()).adjusted(-20, -40, 20, 20)
        s = pm.width() / self.width()
        return QIcon(pm.copy(QRectF(r.x() * s, r.y() * s, r.width() * s, r.height() * s).toRect()))

    def poly(self, q):
        return QPolygonF([QPointF(x * self.k, y * self.k) for x, y in q])

    def project(self, x, y, z):
        c = self.P @ np.array([x, y, z, 1.0])
        w, h = self.lay["size"]
        return QPointF((c[0] / c[3] + 1) / 2 * w * self.k, (1 - c[1] / c[3]) / 2 * h * self.k)

    # -------------------------------------------------------------- time
    def beat(self):
        t = time.perf_counter()
        dt, self.clock = min(t - self.clock, .1), t
        self.tick(dt)

    def tick(self, dt):
        self.now += dt
        now = self.now
        if self.close_at and now >= self.close_at:
            self.close_at = None
            self.door_to = 0
        if self.door != self.door_to:
            was = self.door
            step = dt / (.34 if self.door_to else .22)
            self.door = min(self.door + step, 1) if self.door_to > self.door else max(self.door - step, 0)
            if self.door == 0 and was > 0:
                self.snd.play("door_close")
                self.shake = 3
        want = 1.0 if self.cooking or self.door > .03 else 0.0
        self.light += (want - self.light) * min(dt * 14, 1)
        if abs(want - self.light) < .01:
            self.light = want
        self.shake = max(self.shake - dt * 14, 0)
        self.arc = max(self.arc - dt * 7, 0)
        self.hot = max(self.hot - dt * .03, 0)
        f = self.food
        if f and f.link and f.fetched and f.paths and f.kind == "link":      # a dragged web picture arrived
            f.kind, image = look_of(f.paths[0])
            f.dress(image)
        if self.cooking:
            self.cook_tick(dt)
        elif f and self.spin % math.tau:                                    # come to rest facing out
            gap = math.tau - self.spin % math.tau
            self.spin = 0.0 if gap < .02 else self.spin + min(max(gap * 3.5, .4) * dt, gap)
        if self.worker and not self.worker.is_alive():
            self.worker = None
            self.cooked()
        if self.rot.items and now >= self.next_rot and not self.rotting and not self.worker:
            self.next_rot = now + 20
            self.rotting = threading.Thread(target=self.rot.tick, args=(cook.kind_of,), daemon=True)
            self.rotting.start()
        if self.rotting and not self.rotting.is_alive():
            self.rotting = None
            if f and f.mode == "halflife" and f.results and not self.cooking and not self.worker:
                self.show_ruin(f)
        if self.ready and now >= self.next_nag:
            self.next_nag = now + 45
            self.snd.play("nag", .6)
        if self.door > .6 and f and self.hot > .15 and random.random() < dt * 16 * self.hot:
            self.add("smoke" if f.seconds > 90 and random.random() < .6 else "steam", *self.food_top())
        for b in self.bits:
            b[1] += b[3] * dt
            b[2] += b[4] * dt
            b[5] += dt
            if b[0] == "spark":
                b[4] += 900 * dt
            else:
                b[1] += math.sin(b[5] * 3 + b[7]) * 9 * dt
        self.bits = [b for b in self.bits if b[5] < b[6]]
        key = (self.door, self.light, self.food, self.spin, self.display(), self.pressed if now < self.pressed_until else 0)
        if self.cooking or self.bits or self.shake or self.arc or key != self.last_drawn:
            self.last_drawn = key
            self.update()

    def cook_tick(self, dt):
        f, now = self.food, self.now
        self.left -= dt
        self.spin += dt * .95
        if f:
            f.seconds += dt * (3 if self.high else 1)
            self.hot = min(self.hot + dt * .09, 1)
            if now >= self.next_beat:
                self.next_beat = now + .07
                f.redraw(now)
            d = cook.doneness(f.seconds)
            if now >= self.next_glitch:
                self.next_glitch = now + random.uniform(.25, 1.5)
                self.snd.play("glitch", random.uniform(.2, .6))
                self.say("".join(random.choice("0123456789EFHLPUbdr-") for _ in range(4)), .16)
                self.arc = .5
            if f.metal and now >= self.next_zap:
                self.next_zap = now + random.uniform(.12, 1.1)
                self.zap()
            if d > .85 and random.random() < dt * (d - .7) * 26:
                p = self.project(random.uniform(-2, 2), random.uniform(-.5, 1.2), 2.95)
                self.add("smoke", p.x(), p.y())
        if self.left <= 0:
            self.cooking, self.left = False, 0
            self.hush()
            if f:
                if cook.doneness(f.seconds) > 1.25:
                    self.boom()
                self.serve()
            else:
                self.ding()

    def zap(self):
        self.arc = 1
        self.shake = max(self.shake, 2.5)
        self.snd.play(f"zap{random.randrange(3)}", random.uniform(.5, 1))
        x, y = self.food_top()
        y += random.uniform(0, 90) * self.k
        for _ in range(random.randint(8, 18)):
            a, v = random.uniform(0, math.tau), random.uniform(80, 380) * self.k * 1.5
            self.bits.append(["spark", x + random.uniform(-50, 50) * self.k, y, math.cos(a) * v, math.sin(a) * v - 90, 0,
                              random.uniform(.15, .5), 0])

    def boom(self):
        self.snd.play("boom")
        self.shake, self.arc = 9, 1.6
        for _ in range(34):
            p = self.project(random.uniform(-2.4, 2.4), random.uniform(-1.8, 1.4), random.uniform(.6, 2.95))
            self.add("smoke", p.x(), p.y())

    def add(self, kind, x, y):
        self.bits.append([kind, x, y, random.uniform(-7, 7), random.uniform(-52, -26) * self.k * 1.5, 0,
                          random.uniform(1.6, 3.0), random.uniform(0, 6)])

    def food_top(self):
        x, y, z = self.lay["table"]
        h = self.food.front.height() * self.food.unit if self.food else 1
        p = self.project(x + random.uniform(-.7, .7), y, z + h * random.uniform(.6, 1))
        return p.x(), p.y()

    def hush(self):
        self.snd.stop("hum")

    def say(self, text, sec=1.4):
        self.msg, self.msg_until = text, self.now + sec

    # -------------------------------------------------------------- cooking
    def start(self, seconds=None):
        if self.worker:
            return
        if self.door_to > 0:
            self.door_to, self.close_at = 0, None
        if self.cooking:
            self.left += 30
            return
        if seconds is None:
            if self.left > 0:
                seconds = self.left
            elif self.entry:
                e = self.entry.zfill(4)
                seconds = int(e[:-2]) * 60 + int(e[-2:])
            else:
                seconds = 30
        if seconds <= 0:
            return self.snd.play("nope")
        self.entry, self.ready = "", False
        self.left, self.cooking = float(seconds), True
        if self.slip:
            self.tear()
        if self.food:
            damage.donor = self.food.pick_donor()
            self.food.results = []
            if self.food.as_is:
                self.food.wear(self.food.raw)
        self.snd.play("hum", .75, loop=True)

    def serve(self):
        f = self.food

        def work():
            f.results = f.finish()

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def cooked(self):
        f = self.food
        if f.results:
            self.show_ruin(f)
            if f.mode == "halflife":
                for p in f.results:
                    self.rot.add(p)
            if f.receipt:
                self.print_receipt(f.receipt)
        f.redraw(self.now)
        if self.open_when_ready:
            self.open_when_ready = False
            self.open_door()
        else:
            self.ding()

    def show_ruin(self, f):
        """Opens the broken file and shows whatever comes up."""
        looks = [look_of(p, 2.5)[1] for p in f.results[:6]]
        f.wear(looks[0] if len(looks) == 1 else pile(looks), as_is=True)

    def print_receipt(self, lines):
        self.tear()
        at = self.mapToGlobal(self.project(-1.0, .2, 2.95).toPoint())
        self.slip = Receipt(lines, at)
        self.slip.destroyed.connect(self.slip_gone)
        self.slip.show()
        self.snd.play("print", .6)

    def slip_gone(self, *_):
        self.slip = None

    def tear(self):
        if self.slip:
            slip, self.slip = self.slip, None
            slip.destroyed.disconnect(self.slip_gone)
            slip.tear()

    def ding(self):
        self.ready = self.food is not None
        self.next_nag = self.now + 45
        self.snd.play("done")
        self.say(FAULT[self.food.mode][5] if self.food else "End", 6)

    def open_door(self):
        if self.worker:
            self.open_when_ready = True
            return
        if self.cooking:                                # impatient: take it out as it is
            self.cooking = False
            self.hush()
            if self.food and self.food.seconds > .5:
                self.open_when_ready, self.left = True, 0
                self.serve()
                return
        self.ready = False
        self.snd.stop("done", 60)
        if self.door_to == 0:
            self.snd.play("door_open")
        self.door_to, self.close_at = 1, None
        self.msg = ""

    def toggle_door(self):
        if self.door_to > 0:
            self.door_to = 0
        else:
            self.open_door()

    def put_in(self, food, close=.35):
        old = self.food
        if old and not old.seconds and old.paths and food.paths:       # nothing cooked yet, so pile it on
            looks = (old.looks + food.looks)[:6]
            both = (old.paths + food.paths)[:40]
            food = Food("many", f"{len(both)} things", pile(looks), both, looks=looks)
        food.mode = self.recipe
        self.food, self.spin, self.entry, self.left, self.hot, self.ready = food, 0.0, "", 0, 0, False
        self.snd.play("plop", .7)
        self.close_at = self.now + close
        if food.link:
            threading.Thread(target=food.fetch, daemon=True).start()

    def refuse(self, text="no"):
        self.say(text)
        self.snd.play("nope")
        if not self.food:
            self.close_at = self.now + .3

    def press(self, k):
        self.pressed, self.pressed_until = k, self.now + .13
        if k != "open":
            self.snd.play("key", .7)
        if k.isdigit() and k != "30":
            if not self.cooking:
                if self.left > 0:
                    self.left = 0
                self.entry = (self.entry + k).lstrip("0")[-4:]
        elif k == "30":
            self.start(30) if not self.cooking and not self.left else self.start()
        elif k == "metal":
            self.high = not self.high
            self.say("HI" if self.high else "Lo")
        elif k == "recipe":
            self.show_card()
        elif k == "surprise":
            self.choose(random.choice([r[0] for r in FAULTS if r[0] != self.recipe]), secret=True)
        elif k == "start":
            self.start()
        elif k == "stop":
            if self.cooking:                            # once pauses, twice clears
                self.cooking = False
                self.hush()
                if self.food:
                    self.left = max(self.left, .01)
            elif self.left or self.entry:
                if self.left and self.food and self.food.seconds > .5 and not self.worker:
                    self.open_when_ready = True
                    self.serve()
                self.left, self.entry = 0, ""
        elif k == "open":
            self.toggle_door()

    def show_card(self):
        if self.cooking or self.worker:
            return self.say("Hot")
        c = FaultCard(self)
        area = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        at = self.mapToGlobal(self.btn["recipe"].boundingRect().topLeft().toPoint()) - QPoint(c.width() + 6, 60)
        c.move(max(at.x(), area.left()), max(min(at.y(), area.bottom() - c.height()), area.top()))
        c.show()

    def choose(self, mode, secret=False):
        """Picks a fault. With food inside it starts straight away."""
        if self.cooking or self.worker:
            return
        self.recipe = mode
        self.cfg["recipe"] = mode
        _, _, _, _, seconds, word, _ = FAULT[mode]
        f = self.food
        if f:
            if f.mode != mode and f.seconds:            # a new fault starts from raw
                f.seconds = 0
                f.wear(f.raw)
            f.mode, self.left = mode, 0
            self.start(seconds)
        self.say("????" if secret else word, 1.6)
    def display(self):
        if self.now < self.msg_until and self.msg:
            return self.msg
        if self.worker:
            return "HoLd" if self.now % 1 < .7 else ""
        if self.cooking or self.left > 0:
            s = math.ceil(self.left)
            return f"{s // 60}:{s % 60:02d}" if self.cooking or self.now % 1 < .6 else ""
        if self.entry:
            e = self.entry.zfill(3)
            return f"{e[:-2]}:{e[-2:]}"
        if self.ready:
            return "End"
        if self.food and self.food.seconds and self.door_to:
            return "Hot" if self.hot > .15 else "EAt"
        if self.food and not self.food.seconds and not self.door_to:
            return "StArt" if self.now % 1.2 < .85 else ""
        t = time.localtime()
        return f"{t.tm_hour % 12 or 12}:{t.tm_min:02d}"

    # -------------------------------------------------------------- drawing
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        j = self.shake + (.55 if self.cooking else 0)
        if j:
            p.translate(random.uniform(-j, j) * .7, random.uniform(-j, j) * .5)
        if self.light < 1:
            p.drawPixmap(0, 0, self.body_off)
        if self.light > 0:
            p.setOpacity(self.light)
            p.drawPixmap(0, 0, self.body_on)
            p.setOpacity(1)
        if self.food:
            p.save()
            if self.door < .5:
                p.setClipPath(self.cav_path)
            self.draw_food(p)
            p.restore()
        cr = self.cavity.boundingRect()
        if self.cooking or self.arc:
            g = QRadialGradient(cr.center(), cr.width() * .62)
            fl = .8 + .2 * math.sin(self.now * 21)
            glow = FAULT[self.food.mode][6] if self.food else (255, 190, 90)
            g.setColorAt(0, QColor(*glow, int((120 if self.food else 46) * fl) if self.cooking else 0))
            g.setColorAt(1, QColor(*glow, 40 if self.cooking and self.food else 0))
            p.fillPath(self.cav_path, g)
        if self.arc:
            p.fillPath(self.cav_path, QColor(190, 215, 255, int(min(self.arc, 1) * 120)))
            self.draw_bolts(p, cr)
        p.save()
        p.setClipPath(self.cav_path)
        self.draw_bits(p, True)
        p.restore()
        e = self.door * self.door * (3 - 2 * self.door)
        p.drawPixmap(0, 0, self.doors[round(e * (len(self.doors) - 1))])
        r = self.screen_poly.boundingRect()
        hot = self.high and not (self.now < self.msg_until)
        draw_segments(p, r, self.display(), QColor(255, 96, 60) if hot else QColor(90, 255, 205))
        if self.now < self.pressed_until and self.pressed:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 90))
            p.drawPolygon(self.btn[self.pressed])
        if not self.mitt_on:
            hop = abs(math.sin(self.now * 17)) * 1.6 if self.cooking else 0
            p.drawPixmap(self.mitt_rect.translated(0, -hop), self.mitt, QRectF(self.mitt.rect()))
        self.draw_bits(p, False)

    def draw_food(self, p):
        f = self.food
        x, y, z = self.lay["table"]
        w, h = f.front.width(), f.front.height()
        k = f.unit * min(1, 1.86 / (h * f.unit))
        half, tall = w * k / 2, h * k
        z -= tall * min(f.seconds, 60) * .0009          # drips sink into the plate a little
        c, s = math.cos(self.spin), math.sin(self.spin)
        # soft shadow on the plate
        a, b = self.project(x - half, y, z), self.project(x + half, y, z)
        ww = abs(b.x() - a.x()) * (.35 + .65 * abs(c))
        g = QRadialGradient(0, 0, 1)
        g.setColorAt(0, QColor(40, 25, 10, 130))
        g.setColorAt(1, QColor(40, 25, 10, 0))
        p.save()
        p.translate((a.x() + b.x()) / 2, a.y())
        p.scale(ww * .62, ww * .15 + 5)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(0, 0), 1, 1)
        p.restore()
        src = QPolygonF([QPointF(0, 0), QPointF(w, 0), QPointF(w, h), QPointF(0, h)])
        n, thick = 7, .075
        order = range(n) if c > 0 else range(n - 1, -1, -1)     # far slices first, so it has thickness
        for i in order:
            o = (.5 - i / (n - 1)) * thick
            ox, oy = x - o * s, y + o * c
            quad = [self.project(ox + u * half * c, oy + u * half * s, z + v * tall)
                    for u, v in ((-1, 1), (1, 1), (1, 0), (-1, 0))]
            face = i == (n - 1 if c > 0 else 0)
            tr = QTransform()
            if not QTransform.quadToQuad(src, QPolygonF(quad), tr):
                continue
            p.save()
            p.setTransform(tr, True)
            p.drawPixmap(0, 0, f.front if face else f.side)
            if face and self.light < 1:
                p.setOpacity((1 - self.light) * .6)
                p.drawPixmap(0, 0, f.side)
            p.restore()

    def draw_bolts(self, p, cr):
        for _ in range(3):
            a = QPointF(*self.food_top())
            b = QPointF(random.uniform(cr.left(), cr.right()), random.choice((cr.top() + 4, random.uniform(cr.top(), cr.bottom()))))
            pts = [a + (b - a) * (i / 7) + QPointF(random.uniform(-9, 9), random.uniform(-9, 9)) * (0 < i < 7) for i in range(8)]
            for w, col in ((5, QColor(120, 170, 255, 90)), (1.6, QColor(240, 248, 255, 240))):
                p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPolyline(QPolygonF(pts))

    def draw_bits(self, p, sparks):
        for b in self.bits:
            q = b[5] / b[6]
            if (b[0] == "spark") != sparks:
                continue
            if sparks:
                p.setPen(QPen(QColor(255, int(235 - 120 * q), int(170 - 150 * q), int(255 * (1 - q))), 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(b[1], b[2]), QPointF(b[1] - b[3] * .022, b[2] - b[4] * .022))
            else:
                r = (13 + 40 * q) * self.k * 1.5
                p.setOpacity(min(q * 5, 1) * (1 - q) * .75)
                p.drawPixmap(QRectF(b[1] - r, b[2] - r, 2 * r, 2 * r), self.puff[b[0]], QRectF(0, 0, 64, 64))
                p.setOpacity(1)

    # -------------------------------------------------------------- mouse
    def what(self, pos):
        if self.mitt_rect.adjusted(8, 4, -8, -4).contains(pos):
            return "mitt"
        for n, q in self.btn.items():
            if q.containsPoint(pos, Qt.OddEvenFill):
                return n
        if self.door < .5:
            return "door" if self.door_poly.containsPoint(pos, Qt.OddEvenFill) else "body"
        if self.cavity.containsPoint(pos, Qt.OddEvenFill):
            return "food" if self.food else "cavity"
        return "door" if pos.x() < self.cavity.boundingRect().left() - 14 * self.k else "body"

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            what = self.what(e.position())
            self.grip = [what, e.globalPosition().toPoint(), self.pos(), False]
            if what in self.btn:
                self.press(what)
            elif what == "mitt":
                self.mitt_start()

    def mouseMoveEvent(self, e):
        if not self.grip:
            what = self.what(e.position())
            self.setCursor(Qt.OpenHandCursor if what in ("mitt", "food") else
                           Qt.PointingHandCursor if what in self.btn or what == "door" else Qt.ArrowCursor)
            return
        what, start, origin, moved = self.grip
        at = e.globalPosition().toPoint()
        if what == "mitt":
            return self.mitt_move()
        if not moved and (at - start).manhattanLength() < 8:
            return
        self.grip[3] = True
        if what == "food":
            self.grip = None
            self.take_out()
        elif what not in self.btn:
            self.move(origin + at - start)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.grip:
            return
        what, _, _, moved = self.grip
        self.grip = None
        if what == "mitt":
            self.mitt_drop()
        elif moved:
            self.save()
        elif what == "door":
            self.toggle_door()
        elif what == "food" and self.food.results:      # never a program: those lose their extension
            os.startfile(self.food.results[0])

    def take_out(self):
        f = self.food
        paths = f.results or f.paths
        if not paths:
            return
        m = QMimeData()
        m.setUrls([QUrl.fromLocalFile(p) for p in paths])
        if f.kind == "text" and len(paths) == 1:
            m.setText(cook.read_text(paths[0]) or "")
        d = QDrag(self)
        d.setMimeData(m)
        pm = f.front.scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        d.setPixmap(pm)
        d.setHotSpot(QPoint(pm.width() // 2, pm.height() // 2))
        if d.exec(Qt.CopyAction) != Qt.IgnoreAction and self.food is f:
            self.food = None
            self.hot = 0
            self.close_at = self.now + .8

    # -------------------------------------------------------------- things arriving
    def dragEnterEvent(self, e):
        if e.source() is self:
            return e.ignore()
        if self.cooking or self.worker:
            self.say("Hot")
            return e.ignore()
        e.setDropAction(Qt.CopyAction)                  # never "move": the original stays put
        e.accept()
        self.open_door()

    def dragMoveEvent(self, e):
        e.setDropAction(Qt.CopyAction)
        e.accept()

    def dragLeaveEvent(self, _):
        self.close_at = self.now + .5

    def dropEvent(self, e):
        e.setDropAction(Qt.CopyAction)
        e.accept()
        self.receive(e.mimeData())

    def receive(self, m):
        paths = [os.path.normpath(u.toLocalFile()) for u in m.urls() if u.isLocalFile()] if m.hasUrls() else []
        paths = [p for p in paths if os.path.exists(p)]
        if paths:
            return self.receive_paths(paths)
        web = [u.toString() for u in m.urls() if u.scheme() in ("http", "https", "data")] if m.hasUrls() else []
        page = m.html() if m.hasHtml() else ""
        img = re.search(r"""<img\b[^>]*?\bsrc\s*=\s*["']([^"']+)""", page, re.I)
        words = re.sub(r"(?s)<[^>]+>|&nbsp;|\s", "", page)
        if m.hasImage():
            im = m.imageData()
            im = im.toImage() if isinstance(im, QPixmap) else QImage(im)
            if not im.isNull():
                return self.receive_image(im, "picture")
        if img and not words:
            src = img.group(1).replace("&amp;", "&")
            if src.startswith(("http:", "https:", "data:")):
                return self.receive_link(src)
        if web:
            return self.receive_link(web[0])
        text = m.text() if m.hasText() else ""
        if text.strip():
            if re.fullmatch(r"https?://\S+", text.strip()):
                return self.receive_link(text.strip())
            name = " ".join(re.findall(r"\w+", text)[:4]) or "words"
            p = cook.free_name(RAW, name) + ".txt"
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            return self.put_in(Food("text", name, page_card(text), [p]))
        im = icon_card(None, "mystery meat")
        self.receive_image(im, "mystery meat")

    def receive_paths(self, paths):
        me, mine = os.path.normcase(HERE), os.path.normcase(LEFTOVERS)
        for p in paths:
            q = os.path.normcase(os.path.abspath(p))
            inside = q == me or q.startswith(me + os.sep) or me.startswith(q.rstrip(os.sep) + os.sep)
            if q == mine or (inside and not q.startswith(mine + os.sep)):
                return self.refuse("no")                # it will not microwave itself
        looks = [look_of(p) for p in paths[:6]]
        if len(paths) == 1:
            self.put_in(Food(looks[0][0], os.path.basename(paths[0]), looks[0][1], paths))
        else:
            ims = [im for _, im in looks]
            self.put_in(Food("many", f"{len(paths)} things", pile(ims), paths[:40], looks=ims))

    def receive_image(self, im, name, close=.35):
        p = cook.free_name(RAW, name) + ".png"
        im.save(p)
        self.put_in(Food("image", name, fit(im, 512), [p]), close)

    def receive_link(self, url):
        host = urllib.parse.urlparse(url).netloc.replace("www.", "") or "web picture"
        self.put_in(Food("link", host, page_card(url[:300], host), link=url))

    # -------------------------------------------------------------- the mitt
    def mitt_start(self):
        self.mitt_on = True
        self.setCursor(Qt.BlankCursor)
        self.hand, self.outline = Overlay(self.mitt), Overlay()
        s = int(self.mitt_rect.width() * 1.15)
        self.hand.resize(s, s)
        self.mitt_move()
        self.hand.show()
        self.update()

    def mitt_target(self):
        h, title, r = window_at_cursor()
        if h == int(self.winId()):
            return h, title, None
        if QGuiApplication.keyboardModifiers() & Qt.ShiftModifier:      # shift: just a chunk
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            return None, "chunk of " + title, (pt.x - 130, pt.y - 100, pt.x + 130, pt.y + 100)
        return h, title, r

    def mitt_move(self):
        c = QCursor.pos()
        self.hand.move(c.x() - self.hand.width() // 2, c.y() - self.hand.height() // 3)
        _, _, r = self.mitt_target()
        if r is None:
            return self.outline.hide()
        k = self.devicePixelRatioF()
        self.outline.setGeometry(QRect(int(r[0] / k), int(r[1] / k), int((r[2] - r[0]) / k), int((r[3] - r[1]) / k)))
        if not self.outline.isVisible():
            self.outline.show()
            self.hand.raise_()

    def mitt_drop(self):
        h, title, r = self.mitt_target()
        for o in (self.hand, self.outline):
            o.hide()
            o.deleteLater()
        self.mitt_on = False
        self.setCursor(Qt.ArrowCursor)
        self.update()
        if r is None:
            return
        if self.cooking or self.worker:
            return self.refuse("Hot")
        QApplication.processEvents()
        a = photograph(h, r) if h else None
        k = self.devicePixelRatioF()
        spot = QRect(int(r[0] / k), int(r[1] / k), int((r[2] - r[0]) / k), int((r[3] - r[1]) / k))
        if a is None:
            time.sleep(.05)                             # let the outline leave the screen first
            sc = QGuiApplication.screenAt(spot.center()) or QGuiApplication.primaryScreen()
            g = spot.intersected(sc.geometry())
            im = sc.grabWindow(0, g.x() - sc.geometry().x(), g.y() - sc.geometry().y(), g.width(), g.height()).toImage()
        else:
            im = to_qimage(a)
        if im.isNull() or im.width() < 4 or im.height() < 4:
            return self.refuse("no")
        self.fly(im, spot, title)

    def fly(self, im, spot, title):
        """The snapshot shrinks across the screen into the open door."""
        self.open_door()
        o = Overlay(QPixmap.fromImage(fit(im, 1200)))
        o.setGeometry(spot)
        o.show()
        c = self.cavity.boundingRect()
        w = c.width() * .55
        h = min(w * im.height() / im.width(), c.height() * .7)
        at = self.mapToGlobal(QPoint(int(c.center().x() - w / 2), int(c.bottom() - h - 14)))
        an = QPropertyAnimation(o, b"geometry", self)
        an.setDuration(520)
        an.setStartValue(spot)
        an.setEndValue(QRect(at.x(), at.y(), int(w), int(h)))
        an.setEasingCurve(QEasingCurve.InOutCubic)

        def land():
            o.hide()
            o.deleteLater()
            self.receive_image(im, title[:50], .45)

        an.finished.connect(land)
        an.start(QPropertyAnimation.DeleteWhenStopped)

    # -------------------------------------------------------------- menu
    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.addAction("Open the fridge (leftovers)", lambda: os.startfile(LEFTOVERS))
        m.addSeparator()
        g = QActionGroup(m)
        for n in SIZES:
            a = QAction(n, m, checkable=True, checked=n == self.cfg["size"])
            a.triggered.connect(lambda _, n=n: self.resize_to(n))
            g.addAction(a)
            m.addAction(a)
        m.addSeparator()
        for key, label in (("top", "Stay on top"), ("mute", "Mute")):
            a = QAction(label, m, checkable=True, checked=self.cfg[key])
            a.triggered.connect(lambda on, key=key: self.switch(key, on))
            m.addAction(a)
        m.addSeparator()
        m.addAction("Unplug it", self.close)
        m.exec(e.globalPos())

    def resize_to(self, n):
        foot = self.geometry().center().x(), self.geometry().bottom()
        self.cfg["size"] = n
        self.load_art()
        self.move(foot[0] - self.width() // 2, foot[1] - self.height())
        self.bits = []
        self.save()
        self.update()

    def switch(self, key, on):
        self.cfg[key] = on
        if key == "mute":
            self.snd.set_mute(on)
            if not on and self.cooking:
                self.hush()
                self.snd.play("hum", .75, loop=True)
        else:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
            self.show()
        self.save()

    def save(self):
        self.cfg["pos"] = [self.x(), self.y()]
        with open(SETTINGS, "w") as f:
            json.dump(self.cfg, f)

    def place(self):
        area = QGuiApplication.primaryScreen().availableGeometry()
        at = QPoint(*self.cfg["pos"]) if self.cfg["pos"] else None
        if at is None or QGuiApplication.screenAt(at + QPoint(self.width() // 2, self.height() // 2)) is None:
            at = QPoint(area.right() - self.width() - 10, area.bottom() - self.height() + 20)
        self.move(at)

    def closeEvent(self, e):
        self.save()
        self.tear()
        self.hush()
        e.accept()
        QApplication.quit()


def main():
    if sys.stdout is None:                              # pythonw has no console to print to
        sys.stdout = sys.stderr = open(os.path.join(HERE, "log.txt"), "w", encoding="utf-8", buffering=1)
    ctypes.windll.kernel32.CreateMutexW(None, False, "warmtron-microwave")
    if ctypes.windll.kernel32.GetLastError() == 183:    # one is already plugged in
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("warmtron.microwave")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    m = Microwave()
    m.place()
    m.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
