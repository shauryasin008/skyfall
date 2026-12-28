"""The full-screen dashboard: PC status on the left, opened apps in panels in the middle, Sky Fall and its tasks on the right.
The apps are the real windows, moved into place. Everything else stays as it is, behind the
dashboard. Turning it off puts the windows from the panels back where they were."""
import ctypes
import math
import re
import threading
import time
from ctypes import byref, wintypes as w

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from .pc import Monitor
from .storage import size_text
from .ui import HOT, PAPER, WARM, paint_avatar

u32 = ctypes.WinDLL("user32", use_last_error=True)
u32.GetTopWindow.restype = u32.GetWindow.restype = w.HWND
dwm = ctypes.WinDLL("dwmapi")
CYAN, DIM, NIGHT = QColor("#5CE1FF"), QColor("#7F9BAA"), QColor("#050B12")
MOST = 4                       # app panels at the same time
ASYNC, QUIET = 0x4000, 0x10 | 0x4      # do not wait for the app; do not activate or reorder


class Placement(ctypes.Structure):
    _fields_ = [("size", w.UINT), ("flags", w.UINT), ("show", w.UINT), ("lo", w.POINT), ("hi", w.POINT), ("rect", w.RECT)]


def placement(h):
    p = Placement()
    p.size = ctypes.sizeof(p)
    return p if u32.GetWindowPlacement(w.HWND(h), byref(p)) else None


def put_back(h, p):
    if p and u32.IsWindow(w.HWND(h)):
        p.flags = 4                                 # do not wait for the app
        if p.show == 1:
            p.show = 4                              # normal, without taking the focus
        u32.SetWindowPlacement(w.HWND(h), byref(p))


def move(h, r):
    """Put a window exactly over r (real screen pixels), leaving out its invisible border."""
    h = w.HWND(h)
    if u32.IsZoomed(h) or u32.IsIconic(h):
        u32.ShowWindow(h, 9)
    outer, seen = w.RECT(), w.RECT()
    u32.GetWindowRect(h, byref(outer))
    if dwm.DwmGetWindowAttribute(h, 9, byref(seen), ctypes.sizeof(seen)):
        seen = outer
    x, y = r.x() - (seen.left - outer.left), r.y() - (seen.top - outer.top)
    wide = r.width() + (seen.left - outer.left) + (outer.right - seen.right)
    high = r.height() + (seen.top - outer.top) + (outer.bottom - seen.bottom)
    u32.SetWindowPos(h, None, x, y, wide, high, ASYNC | QUIET)


def raise_(h):
    """In front of the other windows, without taking the focus. Windows allows a background app this only by way of 'always on top'."""
    for after in (-1, -2):
        u32.SetWindowPos(w.HWND(h), w.HWND(after), 0, 0, 0, 0, ASYNC | 0x10 | 0x2 | 0x1)


def behind(h, front):
    u32.SetWindowPos(w.HWND(h), w.HWND(front), 0, 0, 0, 0, ASYNC | 0x10 | 0x2 | 0x1)


def above(windows, h):
    """Which of these windows are in front of h."""
    out, at = [], u32.GetTopWindow(None)
    while at and at != h:
        if at in windows:
            out.append(at)
        at = u32.GetWindow(w.HWND(at), 2)
    return out


def cells(area, n, gap=16, head=30):
    """Where n apps go: one fills the middle, two stand on each other, more make a grid. Each leaves room for its title above."""
    if not n:
        return []
    cols = 1 if n < 3 else 2
    rows = -(-n // cols)
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        span = cols if i == n - 1 and n % cols else 1          # the last one takes the free place beside it
        wide = (area.width() - gap * (cols - 1)) / cols * span + gap * (span - 1)
        high = (area.height() - gap * (rows - 1)) / rows
        out.append(QRectF(area.x() + c * ((area.width() - gap * (cols - 1)) / cols + gap), area.y() + r * (high + gap) + head, wide, high - head))
    return out


def hud(px, bold=False):
    f = QFont("Bahnschrift")
    f.setPixelSize(px)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def panel(p, r, title=""):
    """A dark glass plate with cut corners."""
    c = 16
    path = QPainterPath(QPointF(r.x() + c, r.y()))
    for x, y in ((r.right(), r.y()), (r.right(), r.bottom() - c), (r.right() - c, r.bottom()), (r.x(), r.bottom()), (r.x(), r.y() + c)):
        path.lineTo(x, y)
    path.closeSubpath()
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor(18, 46, 62, 170))
    g.setColorAt(1, QColor(8, 20, 30, 190))
    p.setPen(QPen(QColor(92, 225, 255, 70), 1))
    p.setBrush(g)
    p.drawPath(path)
    p.setPen(QPen(CYAN, 2))
    p.drawPolyline([QPointF(r.x(), r.y() + c + 22), QPointF(r.x(), r.y() + c), QPointF(r.x() + c, r.y()), QPointF(r.x() + c + 46, r.y())])
    p.drawPolyline([QPointF(r.right(), r.bottom() - c - 22), QPointF(r.right(), r.bottom() - c), QPointF(r.right() - c, r.bottom()),
                    QPointF(r.right() - c - 46, r.bottom())])
    if title:
        p.setFont(hud(14, True))
        p.setPen(CYAN)
        p.drawText(QRectF(r.x() + 20, r.y() + 10, r.width() - 40, 22), Qt.AlignVCenter, title)


class Core(QWidget):
    """The moving part: rings around the avatar. A small widget of its own, so the big picture is not redrawn all the time."""
    def __init__(self, parent, pill):
        super().__init__(parent)
        self.pill = pill
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(40)

    def paintEvent(self, _):
        p, t = QPainter(self), time.time()
        p.setRenderHint(QPainter.Antialiasing)
        c, big = QPointF(self.width() / 2, self.height() / 2), min(self.width(), self.height()) / 2 - 4
        busy = self.pill.state in ("thinking", "working")
        loud = max(list(self.pill.levels)[-4:]) if self.pill.on else 0.0
        glow = QRadialGradient(c, big)
        warm = QColor(WARM if busy else CYAN)
        warm.setAlpha(46 + int(90 * loud))
        glow.setColorAt(0, warm)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, big, big)
        p.setBrush(Qt.NoBrush)
        fast = 2.6 if busy else 1
        for k, (size, thick, arcs, long, speed) in enumerate(((0.97, 1.5, 3, 84, 9), (0.86, 5, 2, 62, -16), (0.75, 2, 6, 34, 24), (0.64, 1.2, 1, 300, -38))):
            colour = QColor(WARM if k == 1 else CYAN)
            colour.setAlpha((150, 200, 130, 110)[k])
            p.setPen(QPen(colour, thick, Qt.SolidLine, Qt.FlatCap))
            r = big * size
            for i in range(arcs):
                p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), round((t * speed * fast + i * 360 / arcs) % 360 * 16), long * 16)
        for i in range(48):                                    # the voice, as a ring of bars
            a = i * math.pi / 24
            v = self.pill.levels[i % 24 if i < 24 else 47 - i] if self.pill.on else 0
            r1, r2 = big * 0.5, big * (0.52 + 0.1 * v)
            p.setPen(QPen(HOT if v > 0.05 else QColor(92, 225, 255, 90), 2))
            p.drawLine(c + QPointF(math.cos(a) * r1, math.sin(a) * r1), c + QPointF(math.cos(a) * r2, math.sin(a) * r2))
        paint_avatar(p, c, big * 0.32, self.pill.state, t, self.pill.on, loud)


class Dashboard(QWidget):
    s_stats = Signal(object)
    closed = Signal()

    def __init__(self, pill, control, tasks):
        """tasks() gives [(state, words)], state being now, next, team, done or failed."""
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setWindowTitle("Sky Fall dashboard")
        self.pill, self.control, self.tasks = pill, control, tasks
        self.core = Core(self, pill)
        self.stats, self.past, self.back, self.running = None, [], None, False
        self.slots = []                 # [window, name] in the order they were opened
        self.before = {}                # window -> where it was
        self.waiting = None             # (name, windows there before, until)
        self.shown = ()
        self.s_stats.connect(self._stats)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self._tick)

    # ---- on and off ------------------------------------------------------
    def start(self):
        scr = QGuiApplication.primaryScreen()
        self.k, self.origin = scr.devicePixelRatio(), scr.geometry().topLeft()
        self.setGeometry(scr.availableGeometry())
        self.back, self.slots, self.past, self.waiting, self.running = None, [], [], None, True
        self.before = {}
        self.front()
        self.tick.start(500)
        threading.Thread(target=self._watch, daemon=True).start()

    def front(self):
        """Show it in front of everything, with the apps of its panels in front of it."""
        self.show()
        raise_(int(self.winId()))
        for h, _ in self.slots:
            raise_(h)

    def stop(self):
        if not self.running:
            return
        self.running = False
        self.tick.stop()
        self.hide()
        for h, was in self.before.items():
            put_back(h, was)
        self.before, self.slots = {}, []
        self.closed.emit()

    def _watch(self):
        pc = Monitor()
        while self.running:
            try:
                self.s_stats.emit(pc.read())
            except Exception as e:
                print("dashboard:", type(e).__name__, flush=True)
            time.sleep(1)

    def _stats(self, stats):
        self.stats = stats
        self.past = [*self.past, (stats["cpu"], (stats["gpu"] or {}).get("load", 0))][-60:]
        self.update()

    # ---- apps in panels ---------------------------------------------------
    def expect(self, name):
        """Sky Fall is about to open this app or site: its window goes into a panel."""
        host = re.sub(r"^https?://(?:www\.|web\.|mail\.)?", "", name.lower()).split("/")[0]
        words = [x for x in re.split(r"[^\w]+", host) if len(x) > 2 and x not in ("com", "www", "the", "app", "microsoft", "adobe", "google")]
        self.waiting = (words or [host], {h for h, _ in self.control.windows()}, time.time() + 25, time.time())

    def _find(self):
        words, there, until, since = self.waiting
        front = u32.GetForegroundWindow()
        for h, title in self.control.windows():
            said = f"{title} {self.control.exe(h)}".lower()
            if u32.IsIconic(w.HWND(h)) or not u32.GetWindowLongW(w.HWND(h), -16) & 0x10000:       # a splash screen cannot be resized
                continue
            if any(x in said for x in words) and (h == front or h not in there):
                return h, title
            if h == front and h not in there and time.time() - since > 6:       # its title does not say its name
                return h, title
        if time.time() > until:
            self.waiting = None
        return None

    def _tick(self):
        kept = [s for s in self.slots if u32.IsWindow(w.HWND(s[0])) and u32.IsWindowVisible(w.HWND(s[0])) and not u32.IsIconic(w.HWND(s[0]))]
        changed = len(kept) != len(self.slots)
        self.slots = kept
        if self.waiting and (got := self._find()):
            h, title = got
            name = self.waiting[0][0].title()
            self.waiting = None
            if h not in [s[0] for s in self.slots]:
                self.before.setdefault(h, placement(h))
                if len(self.slots) == MOST:                    # the oldest makes room
                    old = self.slots.pop(0)[0]
                    put_back(old, self.before.pop(old, None))
                    behind(old, int(self.winId()))
                self.slots.append([h, name])
                changed = True
                if h not in above({h}, int(self.winId())):
                    raise_(h)
        if changed:
            self._place()
        now = tuple(self.tasks())
        if changed or now != self.shown:
            self.shown = now
            self.update()

    def _place(self):
        for (h, _), r in zip(self.slots, cells(self._middle(), len(self.slots))):
            r = r.adjusted(2, 2, -2, -2)
            at = QRect(round((self.x() - self.origin.x() + r.x()) * self.k) + self.origin.x(), round((self.y() - self.origin.y() + r.y()) * self.k) + self.origin.y(),
                       round(r.width() * self.k), round(r.height() * self.k))
            threading.Thread(target=move, args=(h, at), daemon=True).start()       # a frozen app must not freeze this

    # ---- drawing -----------------------------------------------------------
    def _side(self):
        return max(270.0, min(370.0, self.width() * 0.215))

    def _middle(self):
        s = self._side() + 44
        return QRectF(s, 84, self.width() - 2 * s, self.height() - 84 - 24)

    def _close_rect(self):
        return QRectF(self.width() - 62, 22, 38, 34)

    def resizeEvent(self, _):
        self.back = None
        s = self._side()
        size = int(min(s, self.height() * 0.3))
        self.core.setGeometry(int(self.width() - 24 - s + (s - size) / 2), 84, size, size)

    def _backdrop(self):
        """Everything that never moves, drawn once."""
        k = self.devicePixelRatioF()
        pm = QPixmap(round(self.width() * k), round(self.height() * k))
        pm.setDevicePixelRatio(k)
        pm.fill(NIGHT)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        g = QRadialGradient(QPointF(self.width() / 2, self.height() * 0.45), self.width() * 0.62)
        g.setColorAt(0, QColor(16, 52, 72))
        g.setColorAt(1, NIGHT)
        p.fillRect(self.rect(), g)
        p.setPen(QPen(QColor(92, 225, 255, 13), 1))
        for x in range(0, self.width(), 48):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 48):
            p.drawLine(0, y, self.width(), y)
        p.setPen(QPen(QColor(92, 225, 255, 90), 1))
        mid = self.width() / 2
        p.drawPolyline([QPointF(24, 66), QPointF(mid - 210, 66), QPointF(mid - 180, 40), QPointF(mid + 180, 40), QPointF(mid + 210, 66), QPointF(self.width() - 24, 66)])
        p.setFont(hud(26, True))
        p.setPen(PAPER)
        p.drawText(QRectF(24, 18, 300, 40), Qt.AlignVCenter, "Sky Fall")
        p.end()
        return pm

    def paintEvent(self, _):
        if self.back is None:
            self.back = self._backdrop()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(0, 0, self.back)
        p.setFont(hud(24, True))
        p.setPen(PAPER)
        p.drawText(QRectF(self.width() / 2 - 170, 44, 340, 32), Qt.AlignCenter, time.strftime("%H:%M"))
        p.setFont(hud(15))
        p.setPen(DIM)
        p.drawText(QRectF(self.width() - 390, 20, 310, 38), Qt.AlignVCenter | Qt.AlignRight, time.strftime("%A, %d %B"))
        r = self._close_rect()
        p.setPen(QPen(QColor(92, 225, 255, 120), 1))
        p.setBrush(QColor(92, 225, 255, 24))
        p.drawRoundedRect(r, 6, 6)
        p.setPen(QPen(PAPER, 2, Qt.SolidLine, Qt.RoundCap))
        c = r.center()
        p.drawLine(c + QPointF(-6, -6), c + QPointF(6, 6))
        p.drawLine(c + QPointF(-6, 6), c + QPointF(6, -6))
        self._paint_pc(p)
        self._paint_apps(p)
        self._paint_tasks(p)

    def _bar(self, p, r, share, colour):
        p.setPen(Qt.NoPen)
        n = 28
        for i in range(n):
            on = i < share * n
            c = QColor(colour if on else CYAN)
            c.setAlpha(230 if on else 28)
            p.setBrush(c)
            p.drawRect(QRectF(r.x() + i * r.width() / n, r.y(), r.width() / n - 2.5, r.height()))

    def _dial(self, p, c, r, share, label, colour):
        p.setBrush(Qt.NoBrush)
        box = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        p.setPen(QPen(QColor(92, 225, 255, 36), 9, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(box, -45 * 16, 270 * 16)
        p.setPen(QPen(colour, 9, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(box, 225 * 16, -round(270 * 16 * min(1, share)))
        p.setFont(hud(int(r * 0.52), True))
        p.setPen(PAPER)
        p.drawText(box, Qt.AlignCenter, f"{share * 100:.0f}%")
        p.setFont(hud(14))
        p.setPen(DIM)
        p.drawText(QRectF(c.x() - r, c.y() + r * 0.62, 2 * r, 22), Qt.AlignCenter, label)

    def _paint_pc(self, p):
        s, x, d = self._side(), 24, self.stats
        top = QRectF(x, 84, s, 300)
        panel(p, top, "This PC")
        if not d:
            return
        gpu, hot = d["gpu"], lambda v: HOT if v > 0.85 else CYAN
        r = min(62.0, (s - 70) / 4)
        cpu = d["cpu"] / 100
        if gpu:
            self._dial(p, QPointF(x + s * 0.27, 84 + 48 + r), r, cpu, "CPU", hot(cpu))
            self._dial(p, QPointF(x + s * 0.73, 84 + 48 + r), r, gpu["load"] / 100, f"GPU {gpu['heat']}°C", hot(gpu["load"] / 100))
        else:
            self._dial(p, QPointF(x + s / 2, 84 + 48 + r), r, cpu, "CPU", hot(cpu))
        y = 84 + 48 + 2 * r + 22
        rows = [("Memory", d["used"], d["total"])]
        if gpu:
            rows.append(("GPU memory", gpu["used"], gpu["total"]))
        rows.append(("Disk C", d["disk_used"], d["disk"]))
        for name, used, total in rows:
            p.setFont(hud(14))
            p.setPen(PAPER)
            p.drawText(QRectF(x + 20, y, s - 40, 18), Qt.AlignVCenter, name)
            p.setPen(DIM)
            p.drawText(QRectF(x + 20, y, s - 40, 18), Qt.AlignVCenter | Qt.AlignRight, f"{used / 1024 ** 3:.0f} of {total / 1024 ** 3:.0f} GB")
            self._bar(p, QRectF(x + 20, y + 20, s - 40, 6), used / total, WARM if used / total > 0.85 else CYAN)
            y += 34
        line = QRectF(x, top.bottom() + 16, s, 130)
        panel(p, line, "Last minute")
        for k, (name, colour) in enumerate((("CPU", CYAN), ("GPU", WARM)) if gpu else (("CPU", CYAN),)):
            g = line.adjusted(20, 42, -20, -14)
            pts = [QPointF(g.right() - (len(self.past) - 1 - i) * g.width() / 59, g.bottom() - v[k] / 100 * g.height()) for i, v in enumerate(self.past)]
            p.setPen(QPen(colour, 2))
            p.drawPolyline(pts)
            p.setFont(hud(13))
            p.drawText(QRectF(line.right() - 110 + k * 48, line.y() + 10, 44, 22), Qt.AlignVCenter, name)
        apps = QRectF(x, line.bottom() + 16, s, self.height() - 24 - line.bottom() - 16)
        panel(p, apps, "Busiest apps")
        y = apps.y() + 42
        for name, share, size in d["apps"]:
            if y + 26 > apps.bottom() - 8:
                break
            p.setFont(hud(15))
            p.setPen(PAPER)
            p.drawText(QRectF(x + 20, y, s - 170, 24), Qt.AlignVCenter, QFontMetrics(p.font()).elidedText(name, Qt.ElideRight, int(s - 175)))
            p.setPen(CYAN if share >= 1 else DIM)
            p.drawText(QRectF(x + s - 150, y, 54, 24), Qt.AlignVCenter | Qt.AlignRight, f"{share:.0f}%")
            p.setPen(DIM)
            p.drawText(QRectF(x + s - 96, y, 76, 24), Qt.AlignVCenter | Qt.AlignRight, size_text(size))
            y += 28

    def _paint_apps(self, p):
        mid = self._middle()
        if not self.slots:
            p.setPen(QPen(QColor(92, 225, 255, 50), 1, Qt.DashLine))
            p.setBrush(QColor(92, 225, 255, 8))
            p.drawRoundedRect(mid, 14, 14)
            p.setFont(hud(26, True))
            p.setPen(PAPER)
            p.drawText(mid.adjusted(0, -24, 0, -24), Qt.AlignCenter, "Opening…" if self.waiting else "Your apps open here")
            p.setFont(hud(17))
            p.setPen(DIM)
            if not self.waiting:
                p.drawText(mid.adjusted(0, 24, 0, 24), Qt.AlignCenter, 'Say "open Claude" or "WhatsApp खोलो"')
            return
        for (_, name), r in zip(self.slots, cells(mid, len(self.slots))):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(92, 225, 255, 30))
            p.drawRect(QRectF(r.x(), r.y() - 30, r.width(), 30))
            p.setBrush(WARM)
            p.drawRect(QRectF(r.x(), r.y() - 30, 5, 30))
            p.setFont(hud(15, True))
            p.setPen(PAPER)
            p.drawText(QRectF(r.x() + 18, r.y() - 30, r.width() - 30, 30), Qt.AlignVCenter, name)
            p.setPen(QPen(QColor(92, 225, 255, 130), 1.5))
            p.setBrush(NIGHT)
            p.drawRect(r)

    def _paint_tasks(self, p):
        s = self._side()
        x, y = self.width() - 24 - s, self.core.y() + self.core.height() + 12
        words = {"thinking": "Thinking", "working": "Working", "confirm": "Waiting for your answer", "error": "Something went wrong"}
        p.setFont(hud(20, True))
        p.setPen(PAPER)
        p.drawText(QRectF(x, y, s, 26), Qt.AlignCenter, words.get(self.pill.state) or ("Listening" if self.pill.on else "Mic is off"))
        box = QRectF(x, y + 40, s, self.height() - 24 - y - 40)
        panel(p, box, "Tasks")
        y = box.y() + 44
        colours = {"now": WARM, "team": WARM, "next": CYAN, "done": DIM, "failed": HOT}
        if not self.shown:
            p.setFont(hud(15))
            p.setPen(DIM)
            p.drawText(QRectF(x + 20, y, s - 40, 24), Qt.AlignVCenter, "Nothing yet. Tell me what to do.")
        for state, said in self.shown:
            p.setFont(hud(15))
            need = p.fontMetrics().boundingRect(QRect(0, 0, int(s - 62), 400), Qt.TextWordWrap, said).height()
            need = min(need, 2 * p.fontMetrics().lineSpacing())
            if y + need > box.bottom() - 12:
                break
            p.setPen(Qt.NoPen)
            p.setBrush(colours[state])
            p.drawEllipse(QPointF(x + 26, y + 10), 4.5, 4.5)
            p.setPen(DIM if state == "done" else PAPER)
            p.drawText(QRectF(x + 42, y, s - 62, need), Qt.TextWordWrap, said)
            y += need + 12

    def mousePressEvent(self, e):
        if self._close_rect().contains(e.position()):
            self.stop()
