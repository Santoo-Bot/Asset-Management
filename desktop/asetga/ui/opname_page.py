"""Stock opname: daftar sesi → halaman sesi (tambah aset, cek fisik lewat scan/tandai, selesai, laporan Excel).
Alur sama dengan Stock opname di Android."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLineEdit, QMenu, QPlainTextEdit,
    QProgressBar, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from ..core.permissions import Access, Module
from ..core import fmt
from ..core import opname as O
from ..core.excel import read_first_sheet
from ..core.models import AppError, AssetCondition
from .data_table import Table, TablePanel
from .insurance_page import PickAssetsDialog
from .widgets import (
    Banner, Combo, DateField, FormDialog, button, card, confirm, error, info, label, notify, page_header, page_layout, primary,
    run_safely,
)


class SessionDialog(FormDialog):
    def __init__(self, parent, ctx):
        super().__init__(parent, "Buat sesi stock opname", "Buat sesi")
        self.ctx = ctx
        self.saved_id: str | None = None
        f = self.form
        self.name = f.add("Nama sesi", QLineEdit(), O.FIELD_NAME, "Mis. Opname Kantor Pusat Q4 2026")
        self.date = f.add("Tanggal opname", DateField())
        self.date.set_value(fmt.today())
        self.note = QPlainTextEdit()
        self.note.setFixedHeight(60)
        f.add("Catatan", self.note)

    def save(self) -> None:
        self.saved_id = self.ctx.opname.create(self.name.text(), self.date.value(), self.note.toPlainText())


class CheckDialog(QDialog):
    """Tandai hasil cek fisik: ditemukan / tidak ditemukan, kondisi fisik, catatan."""

    def __init__(self, parent, item, outside: bool):
        super().__init__(parent)
        self.setWindowTitle("Cek fisik")
        self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 16)
        v.setSpacing(10)
        v.addWidget(label("Cek fisik", "h2", wrap=False))
        v.addWidget(label(f"{item['assetCode'] or item['scannedCode']} · {item['assetName'] or 'Kode tidak dikenal'}", "info"))
        self.banner = Banner()
        v.addWidget(self.banner)
        self.found = QRadioButton("Ditemukan")
        self.missing = QRadioButton("Tidak ditemukan")
        g = QButtonGroup(self)
        g.addButton(self.found)
        g.addButton(self.missing)
        row = QHBoxLayout()
        row.addWidget(self.found)
        row.addWidget(self.missing)
        row.addStretch(1)
        if outside:
            v.addWidget(label("Hasil scan di luar daftar: hanya kondisi & catatan yang bisa diubah.", "muted"))
        else:
            v.addLayout(row)
        (self.missing if item["result"] == O.NOT_FOUND and not outside else self.found).setChecked(True)
        v.addWidget(label("Kondisi fisik", "small", wrap=False))
        self.cond = Combo()
        self.cond.set_items([(c.label, c.name) for c in AssetCondition])
        self.cond.set_value(item["condition"] or item["systemCondition"] or "BAIK")
        v.addWidget(self.cond)
        self.found.toggled.connect(lambda on: self.cond.setEnabled(on or outside))
        self.cond.setEnabled(self.found.isChecked() or outside)
        v.addWidget(label("Catatan", "small", wrap=False))
        self.note = QPlainTextEdit(item["note"] or "")
        self.note.setFixedHeight(60)
        v.addWidget(self.note)
        bb = QDialogButtonBox()
        bb.addButton(primary("Simpan"), QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def values(self) -> tuple[bool, AssetCondition | None, str]:
        found = self.found.isChecked()
        return found, AssetCondition[self.cond.value()] if self.cond.isEnabled() and self.cond.value() else None, self.note.toPlainText()


class OpnameImportDialog(QDialog):
    def __init__(self, parent, preview: O.ImportPreview):
        super().__init__(parent)
        self.setWindowTitle("Pratinjau upload daftar aset opname")
        self.setMinimumSize(720, 460)
        v = QVBoxLayout(self)
        already = sum(1 for r in preview.valid if r.already_in_session)
        v.addWidget(label(f"Siap ditambahkan: {len(preview.valid) - already}   ·   Sudah ada di sesi: {already}   ·   "
                          f"Bermasalah: {len(preview.invalid)}", "info"))
        t = Table(["Baris", "Kode", "Aset", "Keterangan"])
        t.setWordWrap(True)
        t.set_rows([(r, [str(r.row_number), r.code, r.asset_label or "",
                         ("Sudah ada di sesi" if r.already_in_session else "Siap ditambahkan") if r.is_valid else "; ".join(r.errors)])
                    for r in sorted(preview.rows, key=lambda x: (x.is_valid, x.row_number))])
        v.addWidget(t, 1)
        bb = QDialogButtonBox()
        ok = primary(f"Tambahkan {len(preview.valid)} aset")
        ok.setEnabled(bool(preview.valid))
        bb.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)


class SessionPage(QWidget):
    back = Signal()
    changed = Signal()

    def __init__(self, ctx):
        super().__init__()
        from PySide6.QtGui import QKeySequence, QShortcut

        self.ctx = ctx
        self.session_id: str | None = None
        v = page_layout(self)
        top = QHBoxLayout()
        top.setSpacing(10)
        back = button("Kembali ke daftar sesi", icon_name="kembali")
        back.clicked.connect(self.back.emit)
        top.addWidget(back)
        top.addStretch(1)
        self.del_btn = button("Hapus sesi…", danger=True, icon_name="hapus")
        self.del_btn.clicked.connect(self._delete)
        self.report_btn = button("Laporan Excel", icon_name="export")
        self.report_btn.setToolTip("Ringkasan, hasil, tidak ditemukan, kondisi rusak, dan di luar daftar (.xlsx)")
        self.report_btn.clicked.connect(self._report)
        self.finish_btn = primary("Selesai && kunci", "cek")
        self.finish_btn.setToolTip("Sesi yang selesai tidak bisa diubah lagi")
        self.finish_btn.clicked.connect(self._finish)
        for b in (self.del_btn, self.report_btn, self.finish_btn):
            top.addWidget(b)
        v.addLayout(top)

        head = card("v", (22, 18, 22, 18), 8)
        tr = QHBoxLayout()
        self.title = label("", "title", wrap=False)
        tr.addWidget(self.title)
        self.status_chip = label("", None, wrap=False)
        tr.addWidget(self.status_chip)
        tr.addStretch(1)
        head.layout().addLayout(tr)
        self.sub = label("", "subtitle")
        head.layout().addWidget(self.sub)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        head.layout().addWidget(self.progress)
        self.stats = label("", None)
        self.stats.setStyleSheet("font-weight: 600;")
        head.layout().addWidget(self.stats)
        v.addWidget(head)

        self.scan = QLineEdit()
        self.scan.setPlaceholderText("Scan / ketik kode aset atau kode QR, lalu Enter")
        self.scan.setMinimumWidth(240)
        self.scan.setMaximumWidth(380)
        self.scan.returnPressed.connect(self._scan)
        self.add_btn = primary("Tambah aset", "tambah")
        menu = QMenu(self.add_btn)
        menu.addAction("Pilih dari daftar aset…", self._pick)
        menu.addAction("Upload Excel…", self._upload)
        menu.addSeparator()
        menu.addAction("Unduh template upload", self._template)
        self.add_btn.setMenu(menu)
        self.check_btn = button("Cek fisik…", icon_name="cek")
        self.check_btn.clicked.connect(self._check)
        self.remove_btn = button("Keluarkan dari daftar", danger=True, icon_name="hapus")
        self.remove_btn.clicked.connect(self._remove)
        self.result = Combo("Semua hasil")
        self.result.set_items([("Belum dicek / tidak ditemukan", O.NOT_FOUND), ("Ditemukan", O.FOUND), ("Di luar daftar", O.OUTSIDE)])
        self.result.setMinimumWidth(190)
        self.result.setMaximumWidth(240)
        self.result.currentIndexChanged.connect(lambda _: self.render())
        self.table = Table(["Kode aset", "Nama aset", "Kategori", "Lokasi tercatat", "Pengguna / detail lokasi", "Hasil",
                            "Kondisi fisik", "Kondisi di sistem", "Catatan", "Waktu cek"], chips={5, 6}, filters=True,
                           empty_text="Belum ada aset di sesi ini", empty_icon="aset",
                           empty_hint="Tambah aset lewat tombol Tambah aset (pilih dari daftar atau upload Excel).")
        self.table.activated_row.connect(lambda _: self._check())
        self.panel = TablePanel(self.table, "aset", left=[self.scan, self.result], right=[self.add_btn],
                                selection_actions=[self.check_btn, self.remove_btn], select_hint="· klik dua kali untuk cek fisik")
        v.addWidget(self.panel, 1)
        self.feedback = Banner()
        v.addWidget(self.feedback)
        QShortcut(QKeySequence("Esc"), self, activated=self.back.emit)

    def show_session(self, session_id: str) -> None:
        self.session_id = session_id
        self.feedback.show_text(None)
        self.result.set_value(None)
        self.render()
        if self.scan.isVisible():
            self.scan.setFocus()

    def render(self) -> None:
        from . import theme

        s = self.ctx.opname.get(self.session_id) if self.session_id else None
        if s is None:
            self.back.emit()
            return
        can = self.ctx.session.can(Module.OPNAME, Access.UPDATE) and not s.is_finished
        for w in (self.scan, self.add_btn, self.finish_btn):
            w.setVisible(can)
        self.panel.use_selbar = can
        self.del_btn.setVisible(self.ctx.session.can(Module.OPNAME, Access.DELETE))
        self.title.setText(s.name)
        st = "Selesai" if s.is_finished else "Berjalan"
        bg, fg = theme.chip_colors(st)
        self.status_chip.setText(st)
        self.status_chip.setStyleSheet(f"background: {bg}; color: {fg}; border-radius: 11px; padding: 3px 12px; font-weight: 600;")
        when = f"selesai {fmt.date_time(s.finished_at)}" if s.is_finished else "sedang berjalan"
        self.sub.setText(f"Tanggal opname {fmt.date(s.date)} · dibuat oleh {s.started_by or '-'} · {when}"
                         + (f"\nCatatan: {s.note}" if s.note else ""))
        self.progress.setMaximum(max(1, s.total))
        self.progress.setValue(s.found)
        left = "tidak ditemukan" if s.is_finished else "belum dicek"
        self.stats.setText(f"{s.found} dari {s.total} ditemukan ({s.found_percent}%)  ·  {s.damaged} rusak  ·  "
                           f"{s.not_found} {left}  ·  {s.outside} di luar daftar")
        want = self.result.value()
        cond = lambda c: AssetCondition[c].label if c else ""  # noqa: E731
        rows = [it for it in self.ctx.opname.items(s.id) if want is None or it["result"] == want]
        self.table.set_rows([
            (it["id"], [it["assetCode"] or it["scannedCode"], it["assetName"] or "Kode tidak dikenal", it["categoryName"] or "",
                        it["locationName"] or "", it["userLocation"] or "", O.result_label(it["result"], s.is_finished),
                        cond(it["condition"]), cond(it["systemCondition"]), it["note"] or "",
                        fmt.date_time(it["scannedAt"]) if it["scannedAt"] else ""])
            for it in rows
        ])
        self.panel.update_bar()

    def _after(self, msg: str | None = None) -> None:
        self.render()
        self.changed.emit()
        if msg:
            notify(self, msg)

    # ------------------------------------------------------------ cek fisik
    def _scan(self) -> None:
        code = self.scan.text().strip()
        self.scan.clear()
        if not code:
            return
        try:
            out = self.ctx.opname.scan(self.session_id, code)
        except AppError as e:
            self.feedback.show_text(e.message)
            return
        if out.kind in ("found", "already"):
            self.feedback.show_text(None)
            self._after(out.message())
        else:
            self.feedback.show_text(out.message())
            self._after()

    def _item(self, item_id):
        return next((it for it in self.ctx.opname.items(self.session_id) if it["id"] == item_id), None)

    def _check(self) -> None:
        s = self.ctx.opname.get(self.session_id)
        if s is None or s.is_finished or not self.ctx.session.can(Module.OPNAME, Access.UPDATE):
            return
        ids = self.table.selected_data()
        if len(ids) != 1:
            info(self, "Pilih satu aset untuk dicek.")
            return
        it = self._item(ids[0])
        if it is None:
            return
        dlg = CheckDialog(self, it, it["result"] == O.OUTSIDE)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        found, cond, note = dlg.values()
        if run_safely(self, lambda: self.ctx.opname.update_item(self.session_id, it["id"], found, cond, note) or True):
            self._after("Hasil cek fisik tersimpan")

    def _remove(self) -> None:
        ids = self.table.selected_data()
        if not ids or not confirm(self, f"Keluarkan {len(ids)} baris dari daftar sesi ini?", "Keluarkan dari daftar",
                                  yes="Keluarkan", danger=True):
            return
        for iid in ids:
            if not run_safely(self, lambda i=iid: self.ctx.opname.remove_item(self.session_id, i) or True):
                break
        self._after(f"{len(ids)} baris dikeluarkan dari daftar")

    # ------------------------------------------------------------ tambah aset
    def _pick(self) -> None:
        dlg = PickAssetsDialog(self, self.ctx, self.ctx.opname.asset_ids(self.session_id))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        r = run_safely(self, lambda: self.ctx.opname.add_assets(self.session_id, dlg.selected()))
        if r:
            self._after(r.message())

    def _template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Simpan template upload aset opname",
                                              str(Path(self.ctx.last_dir()) / "template-aset-opname.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        try:
            O.write_template(path)
        except OSError as e:
            error(self, f"Gagal menyimpan file: {e}")
            return
        notify(self, "Template upload aset opname tersimpan")

    def _upload(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Pilih file Excel (template opname atau export aset)", self.ctx.last_dir(),
                                              "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            p = self.ctx.opname.preview_import(self.session_id, read_first_sheet(path))
        except Exception as e:  # noqa: BLE001 - file rusak / bukan xlsx
            QApplication.restoreOverrideCursor()
            error(self, f"File tidak dapat dibaca: {e}")
            return
        QApplication.restoreOverrideCursor()
        if p.header_error:
            error(self, p.header_error)
            return
        if OpnameImportDialog(self, p).exec() != QDialog.DialogCode.Accepted:
            return
        r = run_safely(self, lambda: self.ctx.opname.commit_import(self.session_id, p))
        if r:
            self._after(r.message())

    # ------------------------------------------------------------ selesai / laporan / hapus
    def _finish(self) -> None:
        s = self.ctx.opname.get(self.session_id)
        left = s.not_found
        msg = (f"Selesaikan sesi \"{s.name}\"?\n\n{s.found} dari {s.total} aset ditemukan"
               + (f"; {left} aset yang belum dicek akan tercatat TIDAK DITEMUKAN" if left else "")
               + ".\nSesi yang selesai tidak bisa diubah lagi.")
        if not confirm(self, msg, "Selesaikan sesi", yes="Selesai & kunci"):
            return
        if run_safely(self, lambda: self.ctx.opname.finish(self.session_id) or True):
            self._after("Sesi opname selesai — laporan Excel siap dibuat")

    def _report(self) -> None:
        s = self.ctx.opname.get(self.session_id)
        safe = "".join(ch if ch.isalnum() else "-" for ch in s.name).strip("-") or "opname"
        path, _ = QFileDialog.getSaveFileName(self, "Simpan laporan opname",
                                              str(Path(self.ctx.last_dir()) / f"laporan-opname-{safe}-{s.date.isoformat()}.xlsx"),
                                              "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        try:
            O.write_report(self.ctx.opname, s, path)
        except OSError as e:
            error(self, f"Gagal menyimpan file: {e}. Tutup file di Excel bila sedang terbuka.")
            return
        notify(self, "Laporan opname tersimpan" + ("" if s.is_finished else " (sementara, sesi masih berjalan)"))

    def _delete(self) -> None:
        s = self.ctx.opname.get(self.session_id)
        if s is None or not confirm(self, f"Hapus sesi \"{s.name}\" beserta daftar & hasilnya secara permanen?\n\nData aset tidak "
                                          "berubah. Tidak bisa dipulihkan.", "Hapus sesi", yes="Hapus permanen", danger=True):
            return
        if run_safely(self, lambda: self.ctx.opname.delete(s.id) or True):
            notify(self, f"Sesi \"{s.name}\" dihapus")
            self.changed.emit()
            self.back.emit()


class SessionListView(QWidget):
    open_session = Signal(str)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        v = page_layout(self)
        self.subtitle = label("Buat sesi → tambah aset → cek fisik → selesai & laporan Excel", "subtitle", wrap=False)
        self.add_btn = primary("Buat sesi", "tambah")
        self.add_btn.clicked.connect(self._add)
        v.addLayout(page_header("Stock opname", self.subtitle, self.add_btn))
        self.del_btn = button("Hapus…", danger=True, icon_name="hapus")
        self.del_btn.clicked.connect(self._delete)
        self.table = Table(["Nama sesi", "Tanggal", "Status", "Jumlah aset", "Ditemukan", "%", "Rusak", "Belum dicek / tidak ditemukan",
                            "Di luar daftar", "Dibuat oleh"], chips={2}, filters=True, empty_text="Belum ada sesi stock opname",
                           empty_icon="cek", empty_hint="Klik Buat sesi untuk memulai pemeriksaan fisik aset.")
        self.table.activated_row.connect(self.open_session.emit)
        self.panel = TablePanel(self.table, "sesi", selection_actions=[self.del_btn], select_hint="· klik dua kali untuk membuka")
        v.addWidget(self.panel, 1)

    def on_show(self) -> None:
        self.add_btn.setVisible(self.ctx.session.can(Module.OPNAME, Access.CREATE))
        self.del_btn.setVisible(self.ctx.session.can(Module.OPNAME, Access.DELETE))
        self.panel.use_selbar = self.ctx.session.can(Module.OPNAME, Access.DELETE)
        self.refresh()

    def refresh(self) -> None:
        rows = self.ctx.opname.sessions()
        self.table.set_rows([
            (s.id, [s.name, fmt.date_numeric(s.date), "Selesai" if s.is_finished else "Berjalan", fmt.number(s.total),
                    fmt.number(s.found), f"{s.found_percent}%", fmt.number(s.damaged), fmt.number(s.not_found), fmt.number(s.outside),
                    s.started_by or "-"])
            for s in rows
        ], align_right={3, 4, 5, 6, 7, 8})
        running = sum(1 for s in rows if not s.is_finished)
        self.subtitle.setText(f"{len(rows)} sesi · {running} berjalan · buat sesi → tambah aset → cek fisik → selesai & laporan Excel")
        self.panel.update_bar()

    def _add(self) -> None:
        dlg = SessionDialog(self, self.ctx)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            notify(self, "Sesi dibuat — tambahkan aset yang akan dicek")
            self.open_session.emit(dlg.saved_id)

    def _delete(self) -> None:
        sid = self.table.current_data()
        s = self.ctx.opname.get(sid) if sid else None
        if s is None or not confirm(self, f"Hapus sesi \"{s.name}\" beserta daftar & hasilnya secara permanen?\n\nData aset tidak "
                                          "berubah. Tidak bisa dipulihkan.", "Hapus sesi", yes="Hapus permanen", danger=True):
            return
        if run_safely(self, lambda: self.ctx.opname.delete(s.id) or True):
            self.refresh()
            notify(self, f"Sesi \"{s.name}\" dihapus")


class OpnamePage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.list = SessionListView(ctx)
        self.detail = SessionPage(ctx)
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.detail)
        self.list.open_session.connect(self.open_session)
        self.detail.back.connect(self.show_list)
        self.detail.changed.connect(self.list.refresh)

    def on_show(self) -> None:
        if self.stack.currentWidget() is self.detail and self.detail.session_id:
            self.detail.render()
        else:
            self.list.on_show()

    def open_session(self, session_id: str) -> None:
        self.list.on_show()
        self.stack.setCurrentWidget(self.detail)
        self.detail.show_session(session_id)

    def show_list(self) -> None:
        self.stack.setCurrentWidget(self.list)
        self.list.on_show()
