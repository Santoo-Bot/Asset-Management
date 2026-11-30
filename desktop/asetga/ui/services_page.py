"""Servis: jadwal servis berikutnya (dari catatan terakhir tiap aset) dan riwayat semua servis."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from ..core import fmt
from .asset_detail import AssetDetailDialog
from .operation_dialogs import service_cells
from .data_table import Table, TablePanel
from .widgets import Combo, button, card, error, label, notify, page_header, page_layout, search_field

STATUSES = ["Terlambat", "Jatuh tempo", "Terjadwal"]


class ServicesPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        v = page_layout(self)
        export = button("Export", icon_name="export")
        export.setToolTip("Export riwayat servis ke Excel (.xlsx)")
        export.clicked.connect(self._export)
        v.addLayout(page_header("Servis", label("Catat servis baru dari halaman detail aset (tombol Catat servis)", "subtitle", wrap=False),
                                export))
        box = card("v", (18, 10, 18, 4))
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        # Jadwal
        self.status = Combo("Semua status")
        self.status.set_items([(x, x) for x in STATUSES])
        self.status.setMinimumWidth(170)
        self.status.currentIndexChanged.connect(lambda _: self.refresh())
        self.sched = Table(["Kode aset", "Nama aset", "Servis terakhir", "Jatuh tempo", "Status"], chips={4}, filters=True,
                           empty_text="Belum ada jadwal servis", empty_icon="servis",
                           empty_hint="Isi tanggal servis berikutnya saat mencatat servis di halaman detail aset.")
        self.sched.activated_row.connect(self._open_asset)
        self.sched_panel = TablePanel(self.sched, "jadwal", left=[self.status], framed=False,
                                      select_hint="· klik dua kali untuk membuka aset")
        self.tabs.addTab(self.sched_panel, "Jadwal")
        # Riwayat
        self.search = search_field("Cari aset, vendor, deskripsi")
        self.search.setMinimumWidth(280)
        self.search.setMaximumWidth(400)
        self.hist = Table(["Kode aset", "Nama aset", "Tanggal", "Jenis", "Vendor", "Biaya", "Deskripsi", "Berikutnya"], filters=True,
                          empty_text="Belum ada catatan servis", empty_icon="servis",
                          empty_hint="Catat servis dari halaman detail aset (tombol Catat servis).")
        self.hist.activated_row.connect(self._open_asset)
        self.hist_panel = TablePanel(self.hist, "catatan", left=[self.search], framed=False,
                                     select_hint="· klik dua kali untuk membuka aset")
        self.tabs.addTab(self.hist_panel, "Riwayat")
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        box.layout().addWidget(self.tabs, 1)
        v.addWidget(box, 1)
        self._t = QTimer(self, singleShot=True, interval=250)
        self._t.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _: self._t.start())

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        want = self.status.value()
        rows = [(r, st) for r, st in self.ctx.ops.schedules() if want is None or st == want]
        self.sched.set_rows(
            [(r["assetId"], [r["assetCode"], r["assetName"], fmt.date_numeric(fmt.from_epoch_day(r["lastServiceDate"])),
                             fmt.date_numeric(fmt.from_epoch_day(r["nextServiceDate"])), st]) for r, st in rows],
            muted=None,
        )
        self.hist.set_rows([(s["assetId"], [s["assetCode"], s["assetName"], *service_cells(s)]) for s in self.ctx.ops.services(self.search.text())],
                           align_right={5})

    def _export(self) -> None:
        import datetime as _dt
        from pathlib import Path

        from PySide6.QtWidgets import QFileDialog

        from ..core import excel

        stamp = _dt.date.today().strftime("%Y%m%d")
        path, _ = QFileDialog.getSaveFileName(self, "Export servis ke Excel", str(Path(self.ctx.last_dir()) / f"servis-{stamp}.xlsx"),
                                              "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        try:
            n = excel.export_services(self.ctx.ops, path, "xlsx", self.ctx.audit)
        except OSError as e:
            error(self, f"Gagal menyimpan file: {e}. Tutup file di Excel bila sedang terbuka.")
            return
        notify(self, f"{n} catatan servis diexport ke Excel")

    def _open_asset(self, asset_id) -> None:
        opener = getattr(self.ctx, "open_asset", None)
        if asset_id and opener:
            opener(asset_id)
            return
        if asset_id and self.ctx.assets.get_row(asset_id):
            dlg = AssetDetailDialog(self, self.ctx, asset_id)
            dlg.exec()
            if dlg.changed:
                self.refresh()
