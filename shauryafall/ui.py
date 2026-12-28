"""The pill and the arrow."""
import ctypes
import math
import time
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

INK, PAPER, MUTE = QColor(18, 20, 24, 244), QColor("#F4F1EA"), QColor("#9BA1AB")
HOT, WARM = QColor("#FF5A3C"), QColor("#FFB02E")
FLOAT = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
         | Qt.NoDropShadowWindowHint)


def font(px, bold=False):
    f = QFont("Segoe UI Variable Text")
    f.setPixelSize(px)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def hide_from_capture(widget):
    ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(widget.winId())), 0x11)


def arrow_path(s=1.0):
    p = QPainterPath()
    p.moveTo(0, 0)
    p.lineTo(7.4 * s, 20.5 * s)
    p.quadTo(8.6 * s, 22.6 * s, 9.9 * s, 20.4 * s)
    p.lineTo(12.6 * s, 13.6 * s)
    p.quadTo(12.9 * s, 12.9 * s, 13.6 * s, 12.6 * s)
    p.lineTo(20.4 * s, 9.9 * s)
    p.quadTo(22.6 * s, 8.6 * s, 20.5 * s, 7.4 * s)
    p.closeSubpath()
    return p


def paint_logo(p, x, y, size, t=0.0, alive=False):
    """An arrow in free fall, with its speed lines."""
    p.save()
    p.translate(x, y)
    k = size / 28
    for i, (lx, top, ln) in enumerate([(6, 1, 8), (12, -1, 7), (18, 2, 6)]):
        off = math.sin(t * 7 + i * 1.9) * 2.5 if alive else 0
        c = QColor(WARM)
        c.setAlpha(200 - i * 45)
        p.setPen(QPen(c, 2 * k, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(lx * k, (top + off) * k), QPointF(lx * k, (top + ln + off) * k))
    tri = QPainterPath()
    tri.moveTo(2 * k, 13 * k)
    for tx, ty in ((12, 17), (22, 13), (12, 29)):
        tri.lineTo(tx * k, ty * k)
    tri.closeSubpath()
    g = QLinearGradient(0, 12 * k, 0, 29 * k)
    g.setColorAt(0, WARM)
    g.setColorAt(1, HOT)
    p.setPen(QPen(g, 1.5 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(g)
    p.drawPath(tri)
    p.restore()


def star_path(r, puff=0.0):
    """A soft five-pointed star around 0,0."""
    pts = [QPointF(math.sin(i * math.pi / 5) * (r if i % 2 == 0 else r * (0.68 + puff)),
                   -math.cos(i * math.pi / 5) * (r if i % 2 == 0 else r * (0.68 + puff))) for i in range(10)]
    p = QPainterPath((pts[-1] + pts[0]) / 2)
    for i, q in enumerate(pts):
        p.quadTo(q, (q + pts[(i + 1) % 10]) / 2)
    p.closeSubpath()
    return p


def paint_avatar(p, c, r, mood, t, on=False, loud=0.0):
    """The falling star that is Sky Fall. mood is the pill's state; it sleeps while the mic is off."""
    busy = mood in ("thinking", "working")
    asleep = mood == "idle" and not on
    p.save()
    p.translate(c)
    if mood == "listening" or (on and loud > 0.05):            # rings that grow with the voice
        for i in (1, 2):
            ring = QColor(WARM)
            ring.setAlpha(int(110 / i * min(1, 0.35 + loud)))
            p.setPen(QPen(ring, 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(0, 0), r + 1 + i * 3 * (0.4 + loud), r + 1 + i * 3 * (0.4 + loud))
    if busy:                                                   # it is flying: streaks behind it
        for i, (x, ln) in enumerate(((-9, 11), (0, 15), (9, 11))):
            streak = QColor(WARM)
            streak.setAlpha(150 - 35 * abs(i - 1))
            y = -r - 1 + math.sin(t * 9 + i * 2) * 2.5
            p.setPen(QPen(streak, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x + 5, y - ln * 0.55), QPointF(x, y + 3))
        p.rotate(math.sin(t * 5) * 7)
    elif asleep:
        p.rotate(9)
    g = QLinearGradient(-r, -r, r * 0.6, r)
    g.setColorAt(0, QColor("#FFD66B") if not asleep else QColor("#C9A768"))
    g.setColorAt(0.5, WARM if not asleep else QColor("#B07D3A"))
    g.setColorAt(1, HOT if not asleep else QColor("#9C4F3F"))
    p.setPen(QPen(QColor(18, 20, 24, 230), 2))
    p.setBrush(g)
    p.drawPath(star_path(r * 1.12, 0.06))
    ink = QColor("#1B1512")
    blink = mood in ("idle", "listening") and t % 4.2 < 0.13
    look = QPointF(math.sin(t * 2.2) * 2, -1.6) if mood == "thinking" else QPointF(0, 1.2 if mood == "working" else 0)
    for side in (-1, 1):
        eye = QPointF(side * r * 0.30, -r * 0.02)
        p.setPen(QPen(ink, 2.2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        box = QRectF(eye.x() - 3.6, eye.y() - 3.2, 7.2, 7)
        if asleep or blink:
            p.drawArc(box, 200 * 16, 140 * 16)
        elif mood == "done":
            p.drawArc(box, 20 * 16, 140 * 16)
        else:
            tall = 5.6 if mood in ("listening", "confirm") else 4.7
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(eye + look, 3.5, tall)
            p.setBrush(QColor("white"))
            p.drawEllipse(eye + look + QPointF(1.1, -1.8), 1.2, 1.4)
    p.setPen(QPen(ink, 1.9, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    y = r * 0.30
    if mood == "error":
        p.drawArc(QRectF(-3.5, y, 7, 5), 20 * 16, 140 * 16)
    elif mood in ("listening", "confirm") or (on and loud > 0.05):
        p.setBrush(ink)
        p.drawEllipse(QPointF(0, y + 2), 2, 1.4 + 2 * loud)
    elif not asleep:
        p.drawArc(QRectF(-4, y - 3, 8, 6), 200 * 16, 140 * 16)
    p.restore()


class Pill(QWidget):
    """The avatar, with a speech bubble beside it only while there is something to say."""
    clicked = Signal()
    menu = Signal(object)
    answered = Signal(bool)
    mic = Signal()
    A = 76                      # the avatar's square
    H = 48                      # the bubble's height
    LINES = 9

    def __init__(self):
        super().__init__(None, FLOAT)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.levels = deque([0.0] * 26, 26)
        self.on = False         # always listening
        self.w, self.h_ = 0.0, float(self.H)
        self.anchor = None      # bottom centre of the avatar, moved by dragging
        self.left = True        # the bubble opens to the left
        self.grab_at = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.set("idle")
        self._tick()
        self.timer.start()
        self.show()
        hide_from_capture(self)

    def set(self, state, text="", detail=""):
        self.state, self.text, self.detail = state, text, detail
        size = min(640 if state in ("done", "error") else 380, QFontMetrics(font(14)).horizontalAdvance(text) + 6)
        self.want = 0 if state in ("idle", "listening") or not text else 40 + size
        if state == "confirm":
            self.want = max(430, min(520, 48 + size))
        self.want_h = 118 if state == "confirm" else self.H
        self.tall = False
        if state in ("done", "error") and QFontMetrics(font(14)).horizontalAdvance(text) > 600:      # an answer is shown whole, not cut off
            self.want, self.tall = 640, True
            self.want_h = 28 + min(self.LINES * QFontMetrics(font(14)).lineSpacing(),
                                   QFontMetrics(font(14)).boundingRect(0, 0, 600, 9999, Qt.TextWordWrap, text).height())
        self.timer.setInterval(16)
        self.update()

    def level(self, v):
        self.levels.append(min(1.0, (v * 14) ** 0.7))

    def _tick(self):
        self.w += (self.want - self.w) * 0.28
        if abs(self.want - self.w) < 1:
            self.w = float(self.want)
        self.h_ += (self.want_h - self.h_) * 0.28
        scr = QGuiApplication.primaryScreen().availableGeometry()
        if self.anchor is None:
            self.anchor = QPointF(scr.right() - self.A / 2 - 18, scr.bottom() - 14)
        self.left = self.anchor.x() > scr.center().x()
        side = round(self.w) + (6 if self.w > 4 else 0)
        w, h = self.A + side, max(self.A, round(self.h_))
        x = round(self.anchor.x() - self.A / 2) - (side if self.left else 0)
        y = round(self.anchor.y() - h)
        if (x, y, w, h) != (self.x(), self.y(), self.width(), self.height()):
            self.setGeometry(x, y, w, h)
        elif self.state == "idle":
            self.timer.setInterval(40 if self.on else 200)
        self.update()

    def _face(self):
        return QRectF(self.width() - self.A if self.left else 0, self.height() - self.A, self.A, self.A)

    def _bubble(self):
        h = min(round(self.h_), self.height())
        y = self.height() - h - (self.A - self.H) / 2 if h < self.A else 0
        return QRectF(0 if self.left else self.width() - self.w, y, self.w, h)

    def _mic_rect(self):
        """Where the microphone badge is, or None while it is hidden."""
        f = self._face()
        return None if self.state in ("confirm", "listening") else QRectF(f.right() - 28, f.bottom() - 28, 24, 24)

    def _paint_mic(self, p):
        r = self._mic_rect()
        if not r:
            return
        c = r.center()
        p.setPen(QPen(INK, 2))
        p.setBrush(WARM if self.on else QColor("#3A3F48"))
        p.drawEllipse(c, 10.5, 10.5)
        ink = QColor("#181410") if self.on else PAPER
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(c.x() - 2, c.y() - 6, 4, 7), 2, 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, 1.3, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(c.x() - 4, c.y() - 4.4, 8, 8), 180 * 16, 180 * 16)
        p.drawLine(QPointF(c.x(), c.y() + 3.8), QPointF(c.x(), c.y() + 5.8))
        if not self.on:
            p.drawLine(QPointF(c.x() - 5, c.y() - 5.5), QPointF(c.x() + 5, c.y() + 5.5))

    def _buttons(self):
        b = self._bubble()
        return QRectF(b.right() - 206, b.bottom() - 44, 90, 32), QRectF(b.right() - 108, b.bottom() - 44, 92, 32)

    def paintEvent(self, _):
        p, t = QPainter(self), time.time()
        p.setRenderHint(QPainter.Antialiasing)
        f = self._face()
        loud = max(list(self.levels)[-4:]) if self.on or self.state == "listening" else 0.0
        if self.w > 24:
            self._paint_bubble(p, t)
        paint_avatar(p, f.center() + QPointF(0, 3), 24, self.state, t, self.on, loud)
        self._paint_mic(p)

    def _paint_bubble(self, p, t):
        b = self._bubble().adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(255, 255, 255, 38), 1))
        p.setBrush(INK)
        p.drawRoundedRect(b, 20, 20)
        ask = self.state == "confirm"
        p.setFont(font(14, ask))
        p.setPen(WARM if self.state == "error" else PAPER)
        room = b.width() - 34
        if room < 30:
            return
        if self.tall:
            return p.drawText(QRectF(b.x() + 18, b.y() + 13, max(room, 600), b.height() - 24), Qt.TextWordWrap | Qt.AlignTop, self.text)
        s = p.fontMetrics().elidedText(self.text, Qt.ElideRight, int(room))
        if self.state in ("thinking", "working"):
            p.setOpacity(0.78 + 0.22 * math.sin(t * 4))
        p.drawText(QRectF(b.x() + 18, b.y(), room, self.H), Qt.AlignVCenter, s)
        p.setOpacity(1)
        if ask:
            no, yes = self._buttons()
            p.setFont(font(12))
            p.setPen(MUTE)
            left = QRectF(b.x() + 18, b.y() + 38, room, 24)        # what it is about: the whole width
            p.drawText(left, Qt.AlignVCenter, p.fontMetrics().elidedText(self.detail, Qt.ElideRight, int(left.width())))
            for rect, label, bg, fg in ((no, "No", QColor(255, 255, 255, 30), PAPER),
                                        (yes, "Yes", WARM, QColor("#181410"))):
                p.setPen(Qt.NoPen)
                p.setBrush(bg)
                p.drawRoundedRect(rect, 16, 16)
                p.setPen(fg)
                p.setFont(font(13, True))
                p.drawText(rect, Qt.AlignCenter, label)

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.menu.emit(e.globalPosition().toPoint())
        elif (r := self._mic_rect()) and r.contains(e.position()):
            self.mic.emit()
        elif self.state == "confirm" and any(r.contains(e.position()) for r in self._buttons()):
            self.answered.emit(self._buttons()[1].contains(e.position()))
        else:
            self.grab_at = (e.globalPosition(), QPointF(self.anchor), False, self._face().contains(e.position()))

    def mouseMoveEvent(self, e):
        if self.grab_at:
            start, a, moved, face = self.grab_at
            d = e.globalPosition() - start
            if moved or d.manhattanLength() > 6:
                self.grab_at = (start, a, True, face)
                self.anchor = a + d
                self.timer.setInterval(16)

    def mouseReleaseEvent(self, _):
        grab, self.grab_at = self.grab_at, None
        if grab and not grab[2] and self.state != "confirm":
            (self.mic if grab[3] else self.clicked).emit()       # the avatar turns the mic on and off, the bubble opens the chat


class Canvas(QWidget):
    """Marks drawn over the screen to explain something. Clicks pass through."""
    def __init__(self):
        super().__init__(None, FLOAT | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.marks, self.count = [], 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_marks(self, marks, seconds):
        """marks: (shape, points in real screen pixels, label, colour, fill). They appear one after the other, like being drawn."""
        self.marks, self.count = marks, 0
        if not marks:
            return self.hide()
        self.setGeometry(QGuiApplication.primaryScreen().geometry())
        self.show()
        hide_from_capture(self)
        self.raise_()
        self._more()
        self.timer.start(int(seconds * 1000))

    def _more(self):
        self.count += 1
        self.update()
        if self.count < len(self.marks) and self.isVisible():
            QTimer.singleShot(90, self._more)

    @staticmethod
    def smooth(pts):
        """A soft curve through all the points; a closed one when it ends where it began."""
        path = QPainterPath(pts[0])
        if len(pts) == 2:
            path.lineTo(pts[1])
            return path
        shut = math.hypot(pts[0].x() - pts[-1].x(), pts[0].y() - pts[-1].y()) < 3
        for i in range(len(pts) - 1):
            before = pts[i - 1] if i else pts[-2] if shut else pts[0]
            after = pts[i + 2] if i + 2 < len(pts) else pts[1] if shut else pts[-1]
            path.cubicTo(pts[i] + (pts[i + 1] - before) / 6, pts[i + 1] - (after - pts[i]) / 6, pts[i + 1])
        if shut:
            path.closeSubpath()
        return path

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = QGuiApplication.primaryScreen().devicePixelRatio()
        for shape, pts, label, colour, fill in self.marks[:self.count]:
            pts = [QPointF(x / k, y / k) for x, y in pts]
            a, b, ink = pts[0], pts[-1], QColor(colour) if colour else QColor(HOT)
            soft = QColor(ink)
            soft.setAlpha(110)
            for pen in (QPen(QColor(0, 0, 0, 130), 7), QPen(ink, 3.5)):
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(pen)
                p.setBrush(soft if fill and pen.widthF() < 5 else Qt.NoBrush)
                if shape == "box":
                    p.drawRoundedRect(QRectF(a, b).normalized(), 8, 8)
                elif shape == "circle":
                    d = math.hypot(b.x() - a.x(), b.y() - a.y())
                    p.drawEllipse(a, d, d)
                elif shape == "line":
                    p.drawPath(self.smooth(pts))
                else:
                    turn = math.atan2(b.y() - a.y(), b.x() - a.x())
                    p.drawLine(a, b)
                    for s in (2.6, -2.6):
                        p.drawLine(b, b + QPointF(math.cos(turn + s) * 16, math.sin(turn + s) * 16))
            if label:
                p.setFont(font(15, True))
                size = p.fontMetrics().horizontalAdvance(label) + 24
                top = QRectF(a, b).normalized() if shape == "box" else QRectF(a, a)
                r = QRectF(min(max(4, top.x()), self.width() - size - 4), max(4, top.y() - 38), size, 30)
                p.setPen(Qt.NoPen)
                p.setBrush(INK)
                p.drawRoundedRect(r, 15, 15)
                p.setPen(PAPER)
                p.drawText(r, Qt.AlignCenter, label)


class Arrow(QWidget):
    """A small arrow that shows where it is working. Not your mouse; clicks pass through it."""
    PAD = 14                # room around the tip for the click ring
    GLIDE = 0.07            # seconds to get there: quick, but the eye can still follow
    SIZE = 0.7

    def __init__(self, colour="#FF5A3C"):
        super().__init__(None, FLOAT | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.colour, self.label = QColor(colour), ""
        self.resize(self.PAD * 2 + 12, self.PAD * 2 + 12)
        self.ring, self.pos_ = 0.0, None
        self.a = self.b = QPointF()
        self.t0, self.quiet = 0.0, 0.0
        self.glide = self.GLIDE
        self.stay = False       # with the mic on it waits on screen instead of leaving
        self.timer = QTimer(self)
        self.timer.setInterval(12)
        self.timer.timeout.connect(self._tick)

    def fly(self, px, py, label, home):
        """label is accepted and not drawn: the pill already says what is happening. See name()."""
        scr = QGuiApplication.primaryScreen()
        dpr, g = scr.devicePixelRatio(), scr.geometry()
        self.a = self.pos_ if self.isVisible() and self.pos_ else QPointF(home)
        self.b = QPointF(min(max(g.x() + px / dpr, g.x() + 2), g.right() - 20),   # never off the screen
                         min(max(g.y() + py / dpr, g.y() + 2), g.bottom() - 20))
        self.t0, self.ring = time.time(), 0.0
        self.quiet = self.t0 + 90       # stays for the whole task; rest() sends it away
        self._tick()
        if not self.isVisible():
            self.show()
            hide_from_capture(self)
        self.raise_()
        self.timer.start()

    def name(self, label):
        """A line beside the arrow, so team workers can be told apart."""
        self.label = label
        wide = QFontMetrics(font(10, True)).horizontalAdvance(label) + 44 if label else 0
        self.resize(self.PAD * 2 + 12 + wide, self.PAD * 2 + 30)
        self.update()

    def begin(self, home):
        """Step out of the pill when a task starts."""
        if not self.isVisible():
            dpr, g = QGuiApplication.primaryScreen().devicePixelRatio(), QGuiApplication.primaryScreen().geometry()
            y = home.y() - 80 if home.y() - g.y() > 140 else home.y() + 60   # below the pill when it is at the top
            self.fly((home.x() + 70 - g.x()) * dpr, (y - g.y()) * dpr, "", home)

    def rest(self, after=1.2):
        self.quiet = time.time() + after
        if self.isVisible() and not self.timer.isActive():
            self.timer.start()          # a parked arrow must wake up to leave

    def ping(self):
        self.ring = time.time()

    def _tick(self):
        now = time.time()
        e = min(1.0, (now - self.t0) / self.glide)
        self.pos_ = self.a + (self.b - self.a) * e
        self.move(round(self.pos_.x()) - self.PAD, round(self.pos_.y()) - self.PAD)
        self.update()
        if now > self.quiet:
            self.timer.stop()
            if not self.stay:
                self.hide()

    def paintEvent(self, _):
        p, age = QPainter(self), time.time() - self.ring
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.PAD, self.PAD)
        if self.ring and age < 0.25:        # a click
            k = age / 0.25
            c = QColor(self.colour)
            c.setAlpha(int(230 * (1 - k)))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(c, 2))
            p.drawEllipse(QPointF(0, 0), 3 + k * 10, 3 + k * 10)
        p.setPen(QPen(QColor("white"), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(self.colour)
        p.drawPath(arrow_path(self.SIZE))
        if self.label:
            f = font(10, True)
            r = QRectF(14, 14, QFontMetrics(f).horizontalAdvance(self.label) + 18, 21)
            p.setPen(QPen(self.colour, 1.5))
            p.setBrush(INK)
            p.drawRoundedRect(r, 10, 10)
            p.setPen(PAPER)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, self.label)
