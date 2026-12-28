"""The clean-up window: every file that was found, why, and a tick for the ones to remove."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from .storage import size_text
from .ui import font

MOST = 3000


class Cleanup(QDialog):
    approved = Signal(list)

    def __init__(self, found):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Clean up storage - Sky Fall")
        self.resize(1040, 620)
        self.setStyleSheet(
            "QDialog{background:#15171C} QLabel{color:#F4F1EA} QLabel#soft{color:#9BA1AB}"
            "QTreeWidget{background:#24272E;color:#F4F1EA;border:1px solid #4A505A;border-radius:8px}"
            "QTreeWidget::item{padding:3px} QTreeWidget::item:selected{background:#4A4334}"
            "QHeaderView::section{background:#15171C;color:#9BA1AB;border:0;padding:6px}"
            "QPushButton{border-radius:10px;padding:0 18px;min-height:38px;background:#2A2E36;color:#F4F1EA}"
            "QPushButton:hover{background:#363B45} QPushButton#go{background:#FFB02E;color:#181410} QPushButton#go:hover{background:#FFC04D}"
            "QPushButton#go:disabled{background:#4A4334;color:#9BA1AB}")
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 20)
        box.setSpacing(10)
        head = QLabel("Files you may not need")
        head.setFont(font(20, True))
        tip = QLabel("Tick what can go. Only temporary files are ticked at first. Ticked files move to the Recycle Bin, so you can still "
                     "bring them back; the space is free once you empty the bin. Files in OneDrive folders also go from your other devices.")
        tip.setObjectName("soft")
        tip.setWordWrap(True)
        tip.setFont(font(13))
        box.addWidget(head)
        box.addWidget(tip)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["File", "Size", "Why", "Folder"])
        self.tree.setFont(font(13))
        self.tree.setRootIsDecorated(True)
        groups = {}
        for f in found[:MOST]:
            kind = "Copies of the same file" if f.why.startswith("Same as") else "Big files you have not changed" if f.why.startswith("Big") else f.why + "s"
            if kind not in groups:
                groups[kind] = g = QTreeWidgetItem(self.tree, [kind])
                g.setFlags(g.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
            item = QTreeWidgetItem(groups[kind], [f.path.name, size_text(f.size), f.why, str(f.path.parent)])
            item.setToolTip(0, str(f.path))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if f.tick else Qt.Unchecked)
            item.setData(0, Qt.UserRole, f)
        for kind, g in groups.items():
            g.setText(1, size_text(sum(g.child(i).data(0, Qt.UserRole).size for i in range(g.childCount()))))
            g.setExpanded(not kind.startswith("Temporary"))
        self.tree.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.tree.setColumnWidth(0, 380)
        self.tree.setColumnWidth(2, 240)
        box.addWidget(self.tree, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel, self.go = QPushButton("Keep everything"), QPushButton()
        self.go.setObjectName("go")
        cancel.setAutoDefault(False)
        self.go.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self.go.clicked.connect(self.approve)
        row.addWidget(cancel)
        row.addWidget(self.go)
        box.addLayout(row)
        self.tree.itemChanged.connect(lambda *_: self._count())
        self._count()

    def ticked(self):
        out = []
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            out += [g.child(k).data(0, Qt.UserRole) for k in range(g.childCount()) if g.child(k).checkState(0) == Qt.Checked]
        return out

    def _count(self):
        got = self.ticked()
        self.go.setEnabled(bool(got))
        self.go.setText(f"Move {len(got)} files ({size_text(sum(f.size for f in got))}) to the Recycle Bin" if got else "Nothing is ticked")

    def approve(self):
        if got := self.ticked():
            self.approved.emit(got)
        self.accept()
