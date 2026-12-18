"""Asuransi: daftar polis → halaman polis (info, aset yang ditanggung, tambah aset lewat pilih / scan / upload Excel, export).
Sama dengan modul Asuransi di Android."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QPlainTextEdit,
    QStackedWidget, QVBoxLayout, QWidget,
)

from ..core.permissions import Access, Module
from ..core import fmt
from ..core import insurance as I
from ..core.excel import read_first_sheet
from ..core.models import WRITE_OFF_ID, AppError, MasterType
from .data_table import Table, TablePanel
from .widgets import (
    Combo, DateField, FormDialog, MoneyField, button, card, confirm, error, info, label, notify, page_header, page_layout, primary,
    run_safely,
)


def _rp(v) -> str:
    return fmt.rupiah(v) if v is not None else "-"


class PolicyDialog(FormDialog):
    def __init__(self, parent, ctx, policy_id: str | None = None):
        super().__init__(parent, "Ubah polis" if policy_id else "Tambah polis")
        self.ctx = ctx
        self.saved_id: str | None = None
        self.setMinimumWidth(520)
        base = ctx.insurance.policy_input(policy_id) if policy_id else None
        today = fmt.today()
        self.base = base or I.PolicyInput(start_date=today, end_date=today.replace(year=today.year + 1) - _dt.timedelta(days=1))
        b = self.base
        f = self.form
        self.number = f.add("Nomor polis", QLineEdit(b.policy_number), I.FIELD_NUMBER)
        self.type = Combo()
        self.type.set_items([(x["name"], x["id"]) for x in ctx.masters.list(MasterType.INSURANCE_TYPE)])
        self.type.set_value(b.type_id)
        f.add("Tipe asuransi", self.type, I.FIELD_TYPE, "Tambah tipe baru di Master data → Tipe asuransi")
        self.insurer = Combo()
        self.insurer.set_items([(x["name"], x["id"]) for x in ctx.masters.list(MasterType.INSURER)])
        self.insurer.set_value(b.insurer_id)
        f.add("Perusahaan asuransi", self.insurer, I.FIELD_INSURER, "Tambah di Master data → Perusahaan asuransi")
        self.start = f.add("Tanggal mulai", DateField(), I.FIELD_START)
        self.start.set_value(b.start_date)
        self.end = f.add("Tanggal berakhir", DateField(), I.FIELD_END)
        self.end.set_value(b.end_date)
        self.premium = f.add("Premi (Rp)", MoneyField(), I.FIELD_PREMIUM)
        self.premium.set_value(b.premium)
        self.sum = f.add("Nilai pertanggungan polis (Rp)", MoneyField(), hint="Boleh dikosongkan")
        self.sum.set_value(b.sum_insured)
        self.notes = QPlainTextEdit(b.notes or "")
        self.notes.setFixedHeight(64)
        f.add("Catatan", self.notes)

    def save(self) -> None:
        self.saved_id = self.ctx.insurance.save_policy(I.PolicyInput(
            id=self.base.id, policy_number=self.number.text(), type_id=self.type.value(), insurer_id=self.insurer.value(),
            start_date=self.start.value(), end_date=self.end.value(), premium=self.premium.value(), sum_insured=self.sum.value(),
            notes=self.notes.toPlainText(),
        ))


class PickAssetsDialog(QDialog):
    """Pilih aset (aktif, belum ada di polis) untuk ditambahkan."""

    def __init__(self, parent, ctx, exclude: set[str]):
        super().__init__(parent)
        self.setWindowTitle("Pilih aset")
        self.setMinimumSize(860, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.addWidget(label("Pilih aset", "h2", wrap=False))
        v.addWidget(label("Aset Write Off dan aset yang sudah ada di polis tidak ditampilkan. Pilih beberapa baris dengan Ctrl/Shift.", "muted"))
        rows = [r for r in ctx.assets.list_all() if r["status"] != WRITE_OFF_ID and r["id"] not in exclude]
        self.table = Table(["Kode aset", "Nama aset", "Kategori", "Lokasi", "Harga perolehan"], multi=True, filters=True,
                           empty_text="Tidak ada aset yang bisa ditambahkan", empty_icon="aset")
        self.table.set_rows([(r["id"], [r["code"], r["name"], r["categoryName"] or "", r["locationName"] or "",
                                        fmt.rupiah(r["acquisitionCost"])]) for r in rows], align_right={4})
        self.panel = TablePanel(self.table, "aset", columns=False)
        v.addWidget(self.panel, 1)
        bb = QDialogButtonBox()
        self.ok = primary("Tambahkan")
        bb.addButton(self.ok, QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._update())
        self.table.activated_row.connect(lambda _: self.accept())
        self._update()

    def _update(self) -> None:
        n = len(self.table.selected_data())
        self.ok.setText(f"Tambahkan {n} aset" if n else "Tambahkan")
        self.ok.setEnabled(n > 0)

    def selected(self) -> list[str]:
        return self.table.selected_data()


class InsuranceImportDialog(QDialog):
    def __init__(self, parent, preview: I.ImportPreview):
        super().__init__(parent)
        self.setWindowTitle("Pratinjau upload aset polis")
        self.setMinimumSize(760, 480)
        v = QVBoxLayout(self)
        already = sum(1 for r in preview.valid if r.already_in_policy)
        v.addWidget(label(f"Siap ditambahkan: {len(preview.valid) - already}   ·   Sudah ada di polis: {already}   ·   "
                          f"Bermasalah: {len(preview.invalid)}", "info"))
        v.addWidget(label("Aset yang sudah ada di polis tidak digandakan; nilai pertanggungannya diperbarui bila diisi.", "muted"))
        t = Table(["Baris", "Kode", "Aset", "Nilai pertanggungan", "Keterangan"])
        t.setWordWrap(True)
        t.set_rows([(r, [str(r.row_number), r.code, r.asset_label or "", _rp(r.sum_insured) if r.sum_insured is not None else "",
                         ("Sudah ada di polis" if r.already_in_policy else "Siap ditambahkan") if r.is_valid else "; ".join(r.errors)])
                    for r in sorted(preview.rows, key=lambda x: (x.is_valid, x.row_number))], align_right={3})
        v.addWidget(t, 1)
        bb = QDialogButtonBox()
        ok = primary(f"Simpan {len(preview.valid)} aset")
        ok.setEnabled(bool(preview.valid))
        bb.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)


class PolicyDetailPage(QWidget):
    back = Signal()
    changed = Signal()

    def __init__(self, ctx):
        super().__init__()
        from PySide6.QtGui import QKeySequence, QShortcut

        self.ctx = ctx
        self.policy_id: str | None = None
        v = page_layout(self)
        top = QHBoxLayout()
        top.setSpacing(10)
        back = button("Kembali ke daftar polis", icon_name="kembali")
        back.clicked.connect(self.back.emit)
        top.addWidget(back)
        top.addStretch(1)
        self.export_btn = button("Export", icon_name="export")
        self.export_btn.setToolTip("Export polis & daftar aset ke Excel (.xlsx); bisa diunggah ulang")
        self.export_btn.clicked.connect(self._export)
        self.edit_btn = button("Ubah polis", icon_name="ubah")
        self.edit_btn.clicked.connect(self._edit)
        self.del_btn = button("Hapus polis…", danger=True, icon_name="hapus")
        self.del_btn.clicked.connect(self._delete)
        for b in (self.del_btn, self.edit_btn, self.export_btn):
            top.addWidget(b)
        v.addLayout(top)

        # Ringkasan polis
        head = card("v", (22, 18, 22, 18), 10)
        title_row = QHBoxLayout()
        self.title = label("", "title", wrap=False)
        title_row.addWidget(self.title)
        self.status_chip = label("", None, wrap=False)
        title_row.addWidget(self.status_chip)
        title_row.addStretch(1)
        head.layout().addLayout(title_row)
        self.sub = label("", "subtitle")
        head.layout().addWidget(self.sub)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(28)
        self.grid.setVerticalSpacing(6)
        head.layout().addLayout(self.grid)
        v.addWidget(head)

        # Aset yang ditanggung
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
        self.sum_btn = button("Nilai pertanggungan…", icon_name="ubah")
        self.sum_btn.clicked.connect(self._set_sum)
        self.remove_btn = button("Keluarkan dari polis", danger=True, icon_name="hapus")
        self.remove_btn.clicked.connect(self._remove)
        self.table = Table(["Kode aset", "Nama aset", "Kategori", "Lokasi", "Status", "Harga perolehan", "Nilai pertanggungan"],
                           chips={4}, filters=True, empty_text="Belum ada aset di polis ini", empty_icon="aset",
                           empty_hint="Tambah aset lewat tombol Tambah aset atau scan kodenya di kotak sebelah kiri atas.")
        self.table.activated_row.connect(self._open_asset)
        self.panel = TablePanel(self.table, "aset", left=[self.scan], right=[self.add_btn],
                                selection_actions=[self.sum_btn, self.remove_btn], select_hint="· klik dua kali untuk membuka aset")
        v.addWidget(self.panel, 1)
        QShortcut(QKeySequence("Esc"), self, activated=self.back.emit)

    def show_policy(self, policy_id: str) -> None:
        self.policy_id = policy_id
        self.render()

    def render(self) -> None:
        from . import theme

        p = self.ctx.insurance.policy(self.policy_id) if self.policy_id else None
        if p is None:
            self.back.emit()
            return
        can = self.ctx.session.can(Module.INSURANCE, Access.UPDATE)
        self.edit_btn.setVisible(can)
        self.add_btn.setVisible(can)
        self.scan.setVisible(can)
        self.panel.use_selbar = can
        self.del_btn.setVisible(self.ctx.session.can(Module.INSURANCE, Access.DELETE))
        self.title.setText(p.policy_number)
        bg, fg = theme.chip_colors(p.status)
        self.status_chip.setText(p.status)
        self.status_chip.setStyleSheet(f"background: {bg}; color: {fg}; border-radius: 11px; padding: 3px 12px; font-weight: 600;")
        left = (f"berakhir dalam {p.days_left} hari" if p.days_left >= 0 else f"berakhir {-p.days_left} hari lalu")
        self.sub.setText(f"{p.type_name} · {p.insurer_name} · {fmt.date(p.start_date)} – {fmt.date(p.end_date)} ({left})")
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        pairs = [("Premi", _rp(p.premium)), ("Nilai pertanggungan polis", _rp(p.sum_insured)),
                 ("Jumlah aset", fmt.number(p.asset_count)), ("Total nilai pertanggungan aset", fmt.rupiah(p.items_sum_insured)),
                 ("Total harga perolehan aset", fmt.rupiah(p.items_acquisition_cost)), ("Catatan", p.notes or "-")]
        for i, (k, val) in enumerate(pairs):
            col = (i % 3) * 2
            self.grid.addWidget(label(k, "small", wrap=False), (i // 3) * 2, col // 2)
            vl = label(val, None)
            vl.setStyleSheet("font-weight: 600;")
            self.grid.addWidget(vl, (i // 3) * 2 + 1, col // 2)
        names = self.ctx.masters.status_names()
        self.table.write_off_name = names.get(WRITE_OFF_ID)
        self.table.set_rows([
            (a["assetId"], [a["code"], a["name"], a["categoryName"], a["locationName"], names.get(a["status"], a["status"]),
                            fmt.rupiah(a["acquisitionCost"]), _rp(a["sumInsured"])])
            for a in self.ctx.insurance.items(p.id)
        ], align_right={5, 6})
        self.panel.update_bar()

    def _after_change(self, msg: str | None = None) -> None:
        self.render()
        self.changed.emit()
        if msg:
            notify(self, msg)

    # ------------------------------------------------------------ aksi polis
    def _edit(self) -> None:
        if PolicyDialog(self, self.ctx, self.policy_id).exec() == QDialog.DialogCode.Accepted:
            self._after_change("Polis diperbarui")

    def _delete(self) -> None:
        p = self.ctx.insurance.policy(self.policy_id)
        if p is None or not confirm(self, f"Hapus polis {p.policy_number} secara permanen?\n\nDaftar aset di polis ini ikut dihapus "
                                          "(asetnya sendiri tidak terhapus). Tidak bisa dipulihkan.", "Hapus polis",
                                    yes="Hapus permanen", danger=True):
            return
        if run_safely(self, lambda: self.ctx.insurance.delete_policy(p.id) or True):
            notify(self, f"Polis {p.policy_number} dihapus")
            self.changed.emit()
            self.back.emit()

    def _export(self) -> None:
        p = self.ctx.insurance.policy(self.policy_id)
        safe = "".join(ch if ch.isalnum() else "-" for ch in p.policy_number)
        path, _ = QFileDialog.getSaveFileName(self, "Export polis ke Excel", str(Path(self.ctx.last_dir()) / f"polis-{safe}.xlsx"),
                                              "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        try:
            n = I.export_policy(self.ctx.insurance, p, path)
        except OSError as e:
            error(self, f"Gagal menyimpan file: {e}. Tutup file di Excel bila sedang terbuka.")
            return
        notify(self, f"Polis & {n} aset diexport ke Excel")

    # ------------------------------------------------------------ aset polis
    def _scan(self) -> None:
        code = self.scan.text().strip()
        self.scan.clear()
        if not code:
            return
        try:
            msg = self.ctx.insurance.add_by_code(self.policy_id, code)
        except AppError as e:
            error(self, e.message)
            return
        self._after_change(msg)

    def _pick(self) -> None:
        dlg = PickAssetsDialog(self, self.ctx, self.ctx.insurance.asset_ids(self.policy_id))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        res = run_safely(self, lambda: self.ctx.insurance.add_assets(self.policy_id, dlg.selected()))
        if res:
            added, already = res
            self._after_change(f"{added} aset ditambahkan" + (f" · {already} sudah ada" if already else ""))

    def _template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Simpan template upload aset polis",
                                              str(Path(self.ctx.last_dir()) / "template-aset-asuransi.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        try:
            I.write_template(path)
        except OSError as e:
            error(self, f"Gagal menyimpan file: {e}")
            return
        notify(self, "Template upload aset polis tersimpan")

    def _upload(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Pilih file Excel", self.ctx.last_dir(), "Excel (*.xlsx)")
        if not path:
            return
        self.ctx.remember_dir(path)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            p = self.ctx.insurance.preview_import(self.policy_id, read_first_sheet(path))
        except Exception as e:  # noqa: BLE001 - file rusak / bukan xlsx
            QApplication.restoreOverrideCursor()
            error(self, f"File tidak dapat dibaca: {e}")
            return
        QApplication.restoreOverrideCursor()
        if p.header_error:
            error(self, p.header_error)
            return
        if not p.rows:
            info(self, "Tidak ada baris data di file.")
            return
        if InsuranceImportDialog(self, p).exec() != QDialog.DialogCode.Accepted:
            return
        res = run_safely(self, lambda: self.ctx.insurance.commit_import(self.policy_id, p))
        if res:
            added, already = res
            self._after_change(f"Upload selesai: {added} aset ditambahkan" + (f", {already} sudah ada di polis" if already else ""))

    def _set_sum(self) -> None:
        ids = self.table.selected_data()
        if len(ids) != 1:
            info(self, "Pilih satu aset untuk mengubah nilai pertanggungannya.")
            return
        aid = ids[0]
        cur = next((a["sumInsured"] for a in self.ctx.insurance.items(self.policy_id) if a["assetId"] == aid), None)
        res = _ask_money(self, cur)
        if res is None:
            return
        if run_safely(self, lambda: self.ctx.insurance.set_sum_insured(self.policy_id, aid, res[0]) or True):
            self._after_change("Nilai pertanggungan diperbarui")

    def _remove(self) -> None:
        ids = self.table.selected_data()
        if not ids or not confirm(self, f"Keluarkan {len(ids)} aset dari polis ini? Asetnya tidak terhapus.", "Keluarkan aset",
                                  yes="Keluarkan", danger=True):
            return
        for aid in ids:
            if not run_safely(self, lambda a=aid: self.ctx.insurance.remove_asset(self.policy_id, a) or True):
                break
        self._after_change(f"{len(ids)} aset dikeluarkan dari polis")

    def _open_asset(self, asset_id) -> None:
        opener = getattr(self.ctx, "open_asset", None)
        if asset_id and opener:
            opener(asset_id)


def _ask_money(parent, current: int | None) -> tuple[int | None] | None:
    """Dialog kecil isian Rupiah. Hasil: (nilai,) atau None bila dibatalkan."""
    dlg = QDialog(parent)
    dlg.setWindowTitle("Nilai pertanggungan")
    v = QVBoxLayout(dlg)
    v.setContentsMargins(20, 18, 20, 14)
    v.addWidget(label("Nilai pertanggungan aset ini (Rp). Kosongkan untuk menghapus nilai.", None))
    field = MoneyField()
    field.set_value(current)
    v.addWidget(field)
    bb = QDialogButtonBox()
    bb.addButton(primary("Simpan"), QDialogButtonBox.ButtonRole.AcceptRole)
    bb.addButton("Batal", QDialogButtonBox.ButtonRole.RejectRole)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    field.setFocus()
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    return (field.value(),)


class PolicyListView(QWidget):
    open_policy = Signal(str)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        v = page_layout(self)
        self.subtitle = label("", "subtitle", wrap=False)
        self.add_btn = primary("Tambah polis", "tambah")
        self.add_btn.clicked.connect(self._add)
        v.addLayout(page_header("Asuransi", self.subtitle, self.add_btn))
        self.status = Combo("Semua status")
        self.status.set_items([(s, s) for s in (I.STATUS_ACTIVE, I.STATUS_EXPIRING, I.STATUS_EXPIRED, I.STATUS_NOT_STARTED)])
        self.status.setMinimumWidth(170)
        self.status.currentIndexChanged.connect(lambda _: self.refresh())
        self.edit_btn = button("Ubah", icon_name="ubah")
        self.edit_btn.clicked.connect(self._edit)
        self.del_btn = button("Hapus…", danger=True, icon_name="hapus")
        self.del_btn.clicked.connect(self._delete)
        self.table = Table(["Nomor polis", "Tipe", "Perusahaan", "Mulai", "Berakhir", "Status", "Jumlah aset", "Premi",
                            "Nilai pertanggungan aset"], chips={5}, filters=True, empty_text="Belum ada polis", empty_icon="asuransi",
                           empty_hint="Klik Tambah polis untuk mencatat polis asuransi, lalu tambahkan aset yang ditanggung.")
        self.table.activated_row.connect(self.open_policy.emit)
        self.panel = TablePanel(self.table, "polis", left=[self.status], selection_actions=[self.edit_btn, self.del_btn],
                                select_hint="· klik dua kali untuk membuka")
        v.addWidget(self.panel, 1)

    def on_show(self) -> None:
        ses = self.ctx.session
        self.add_btn.setVisible(ses.can(Module.INSURANCE, Access.CREATE))
        self.edit_btn.setVisible(ses.can(Module.INSURANCE, Access.UPDATE))
        self.del_btn.setVisible(ses.can(Module.INSURANCE, Access.DELETE))
        self.panel.use_selbar = ses.can(Module.INSURANCE, Access.UPDATE) or ses.can(Module.INSURANCE, Access.DELETE)
        self.refresh()

    def refresh(self) -> None:
        pols = self.ctx.insurance.policies()
        want = self.status.value()
        shown = [p for p in pols if want is None or p.status == want]
        self.table.set_rows([
            (p.id, [p.policy_number, p.type_name, p.insurer_name, fmt.date_numeric(p.start_date), fmt.date_numeric(p.end_date),
                    p.status, fmt.number(p.asset_count), _rp(p.premium), fmt.rupiah(p.items_sum_insured)])
            for p in shown
        ], muted=lambda pid: next((p.status == I.STATUS_EXPIRED for p in shown if p.id == pid), False), align_right={6, 7, 8})
        active = sum(1 for p in pols if p.status in (I.STATUS_ACTIVE, I.STATUS_EXPIRING))
        expiring = sum(1 for p in pols if p.status == I.STATUS_EXPIRING)
        self.subtitle.setText(f"{len(pols)} polis · {active} berlaku · {expiring} segera berakhir (≤{I.EXPIRING_DAYS} hari)")
        self.panel.update_bar()

    def _add(self) -> None:
        dlg = PolicyDialog(self, self.ctx)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            notify(self, "Polis ditambahkan — tambahkan aset yang ditanggung")
            self.open_policy.emit(dlg.saved_id)

    def _edit(self) -> None:
        pid = self.table.current_data()
        if pid and PolicyDialog(self, self.ctx, pid).exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            notify(self, "Polis diperbarui")

    def _delete(self) -> None:
        pid = self.table.current_data()
        p = self.ctx.insurance.policy(pid) if pid else None
        if p is None or not confirm(self, f"Hapus polis {p.policy_number} secara permanen?\n\nDaftar aset di polis ini ikut dihapus "
                                          "(asetnya sendiri tidak terhapus). Tidak bisa dipulihkan.", "Hapus polis",
                                    yes="Hapus permanen", danger=True):
            return
        if run_safely(self, lambda: self.ctx.insurance.delete_policy(p.id) or True):
            self.refresh()
            notify(self, f"Polis {p.policy_number} dihapus")


class InsurancePage(QWidget):
    """Daftar polis ↔ halaman polis."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.list = PolicyListView(ctx)
        self.detail = PolicyDetailPage(ctx)
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.detail)
        self.list.open_policy.connect(self.open_policy)
        self.detail.back.connect(self.show_list)
        self.detail.changed.connect(self.list.refresh)

    def on_show(self) -> None:
        if self.stack.currentWidget() is self.detail and self.detail.policy_id:
            self.detail.render()
        else:
            self.list.on_show()

    def open_policy(self, policy_id: str) -> None:
        self.list.on_show()
        self.detail.show_policy(policy_id)
        self.stack.setCurrentWidget(self.detail)

    def show_list(self) -> None:
        self.stack.setCurrentWidget(self.list)
        self.list.on_show()
