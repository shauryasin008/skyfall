"""A test window whose buttons are only painted: Windows reports no controls for them, as in many games and drawing apps."""
import sys
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

SPOTS = {"Export": QRect(520, 60, 130, 44), "Rotate": QRect(40, 60, 130, 44), "Crop": QRect(40, 130, 130, 44),
         "Save": QRect(380, 360, 120, 44), "Cancel": QRect(530, 360, 120, 44)}
HEART = QRect(300, 180, 70, 70)
app, out = QApplication([]), Path(sys.argv[1])


class Win(QWidget):
    last = "nothing yet"

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#EEF1F5"))
        p.setFont(QFont("Segoe UI", 13))
        for name, r in SPOTS.items():
            p.fillRect(r, QColor("#2F5BD8"))
            p.setPen(Qt.white)
            p.drawText(r, Qt.AlignCenter, name)
        p.setBrush(QColor("#E0322B"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(HEART)
        p.setPen(Qt.black)
        p.drawText(40, 460, f"Last pressed: {self.last}")

    def mousePressEvent(self, e):
        at = e.position().toPoint()
        hit = next((n for n, r in {**SPOTS, "ball": HEART}.items() if r.contains(at)), "")
        if hit:
            self.last = hit
            with out.open("a") as f:
                f.write(hit + "\n")
            self.update()


w = Win()
w.setWindowTitle("Painted Fixture")
w.resize(700, 500)
w.setWindowFlag(Qt.WindowStaysOnTopHint)
w.show()
w.raise_()
w.activateWindow()
app.exec()
