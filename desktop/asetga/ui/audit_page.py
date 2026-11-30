"""Audit log: siapa mengubah apa dan kapan."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ..core import fmt
from ..core.audit import changes_text
from ..core.models import AuditAction, AuditEntityType
from .data_table import Table, TablePanel
from .widgets import Combo, button, card, label, page_header, page_layout, search_field

PAGE = 500


class AuditPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.limit = PAGE
        v = page_layout(self)
        self.search = search_field("Cari ringkasan atau nama pengguna…")
        self.search.setMinimumWidth(320)
        self.type = Combo("Semua jenis")
        self.type.set_items([(t.label, t.name) for t in AuditEntityType])
        self.search.setMaximumWidth(420)
        self.type.setMinimumWidth(170)
        v.addLayout(page_header("Audit log", label("Siapa mengubah apa dan kapan", "subtitle", wrap=False)))
        self.table = Table(["Waktu", "Oleh", "Jenis", "Aksi", "Ringkasan", "Perubahan (lama → baru)"], bold_first=False, filters=True,
                           empty_text="Belum ada catatan", empty_icon="audit")
        self.table.setWordWrap(True)
        self.table.max_col_width = 460
        self.panel = TablePanel(self.table, "catatan", left=[self.search, self.type])
        self.info = label("", "small", wrap=False)
        self.more = button("Muat lebih banyak")
        self.more.setObjectName("ghost")
        self.more.clicked.connect(self._more)
        self.panel.footer.setContentsMargins(16, 8, 16, 10)
        self.panel.footer.addWidget(self.info)
        self.panel.footer.addStretch(1)
        self.panel.footer.addWidget(self.more)
        v.addWidget(self.panel, 1)
        self._t = QTimer(self, singleShot=True, interval=250)
        self._t.timeout.connect(self._reset)
        self.search.textChanged.connect(lambda _: self._t.start())
        self.type.currentIndexChanged.connect(lambda _: self._reset())

    def on_show(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self.limit = PAGE
        self.refresh()

    def _more(self) -> None:
        self.limit += PAGE
        self.refresh()

    def refresh(self) -> None:
        t = AuditEntityType[self.type.value()] if self.type.value() else None
        rows = self.ctx.audit.search(t, self.search.text(), limit=self.limit)
        self.table.set_rows([
            (r["id"], [fmt.date_time(r["timestamp"]), r["userName"], AuditEntityType[r["entityType"]].label,
                       AuditAction[r["action"]].label, r["summary"], changes_text(r["changesJson"])])
            for r in rows
        ])
        self.info.setText(f"Menampilkan {len(rows)} catatan terbaru" + (" · masih ada catatan lama" if len(rows) >= self.limit else ""))
        self.more.setVisible(len(rows) >= self.limit)
