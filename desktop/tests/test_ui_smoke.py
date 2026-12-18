"""Uji asap antarmuka (tanpa layar, QT_QPA_PLATFORM=offscreen): semua layar & dialog bisa dibuat dan dipakai.
Dilewati bila PySide6 belum terpasang."""

import datetime as dt
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from asetga.ui import theme
    from asetga.ui.context import AppContext
    from asetga.ui.main_window import MainWindow

    shown = []
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, _n=name, **k: shown.append((_n, a[2] if len(a) > 2 else "")))
    ctx = AppContext(tmp_path)
    theme.apply(app, "LIGHT")
    w = MainWindow(ctx, app)
    w.shown = shown
    yield w
    w.close()


def test_alur_lengkap_tahap_1(win, app):
    from PySide6.QtWidgets import QDialog

    from asetga.core.models import MasterType, Role
    from asetga.ui import theme
    from asetga.ui.asset_detail import AssetDetailDialog, WriteOffDialog
    from asetga.ui.asset_form import AssetFormDialog
    from asetga.ui.import_dialogs import ImportPreviewDialog
    from asetga.ui.masters_page import MasterDialog
    from asetga.ui.users_page import ResetPasswordDialog, UserDialog

    ctx = win.ctx
    # Layar awal: buat Admin pertama.
    assert win.stack.currentWidget() is win.setup
    win.setup.username.setText("admin")
    win.setup.full_name.setText("Admin GA")
    win.setup.pw.setText("Rahasia123")
    win.setup.pw2.setText("Rahasia123")
    win.setup._create()
    assert win.stack.currentWidget() is win.shell
    assert ctx.session.user.role is Role.ADMIN
    assert win.shell.stack.currentWidget() is win.shell.dashboard  # halaman pertama setelah masuk

    # Semua menu bisa dibuka.
    for row in range(win.shell.nav.count()):
        win.shell.nav.setCurrentRow(row)
    assert win.shell.nav.count() == 12

    # Master data: setiap dialog bisa dibuat; simpan lokasi & divisi/departemen.
    for t in MasterType:
        MasterDialog(win, ctx, t).close()
    d = MasterDialog(win, ctx, MasterType.LOCATION)
    d.name.setText("Kantor Pusat")
    d._submit()
    assert d.result() == QDialog.DialogCode.Accepted
    div = ctx.masters.save_simple(MasterType.DIVISION, "", "Operasional")
    ctx.masters.save_department("", "General Affair", div)
    bad = MasterDialog(win, ctx, MasterType.CATEGORY)
    bad._submit()  # nama kosong → tetap terbuka dengan pesan galat
    assert bad.result() != QDialog.DialogCode.Accepted and not bad.banner.isHidden()
    win.shell.masters.on_show()

    # Form aset: galat per isian, lalu simpan.
    f = AssetFormDialog(win, ctx)
    f._submit()
    assert "name" in {k for k, lb in f.form._errors.items() if not lb.isHidden()}
    f.name.setText("Laptop Dell")
    f.category.set_value(next(c["id"] for c in ctx.masters.list(MasterType.CATEGORY) if c["codePrefix"] == "IT"))
    f.location.set_value(ctx.masters.list(MasterType.LOCATION)[0]["id"])
    f.department.setCurrentIndex(1)
    assert f.division.value() == div
    f.acq_date.set_value(dt.date(2024, 1, 15))
    f.cost.setText("15.000.000")
    f.accessories.setText("Charger, Tas")
    f.warranty.set_value(dt.date(2027, 1, 15))
    f._submit()
    assert f.result() == QDialog.DialogCode.Accepted, f.banner.text()
    aid = f.saved_id
    assert ctx.assets.get_row(aid)["code"] == "2024-001"

    # Ubah aset lewat form yang sama.
    e = AssetFormDialog(win, ctx, aid)
    assert e.cost.text() == "15.000.000" and e.qr_same.isChecked()
    e.name.setText("Laptop Dell Latitude")
    e._submit()
    assert ctx.assets.get_row(aid)["name"] == "Laptop Dell Latitude"

    det = AssetDetailDialog(win, ctx, aid)
    wo = WriteOffDialog(det, ctx, aid)
    wo.date.set_value(dt.date(2025, 1, 1))
    wo._submit()
    assert ctx.assets.get_row(aid)["status"] == "WRITE_OFF"
    det._render()
    det.close()

    names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    win.shell.nav.setCurrentRow(names.index("Aset"))
    t = win.shell.assets.table
    assert t.proxy.rowCount() == 1
    # Kolom Foto: gambar kecil (lebar tetap), teks hanya untuk cari/urut.
    from asetga.ui.data_table import IMAGE_COL_WIDTH, IMAGE_ROLE, DataTable as _DT
    from asetga.ui.assets_page import asset_columns
    photo_col = [c.key for c in t.columns].index("photo")
    assert not t.isColumnHidden(photo_col)
    assert t.columnWidth(photo_col) == IMAGE_COL_WIDTH
    assert t.proxy.index(0, photo_col).data(IMAGE_ROLE) is not None
    assert t.proxy.index(0, photo_col).data() in ("Ada foto", "Tanpa foto")
    t.viewport().grab()  # menggambar sel foto tanpa galat
    # Urutan tersimpan dari versi lama (tanpa kolom foto): kolom baru masuk di posisi bawaannya, bukan di akhir.
    old_keys = [c.key for c in t.columns if c.key != "photo"]
    old_keys.remove("name")
    old_keys.insert(1, "name")  # pengguna pernah memindah "Nama aset" ke posisi 2
    ctx.set_pref("assets/old/order", ",".join(old_keys))
    ctx.set_pref("assets/old/hidden", "")
    old = _DT(asset_columns(ctx), ctx, "assets/old")
    assert [k for k, _ in old.layout_state()][:3] == ["code", "photo", "name"]
    # Cari per kolom: kotak cari di bawah judul kolom "Nama aset".
    name_col = [c.key for c in t.columns].index("name")
    t.editors[name_col].setText("tidak-ada")
    assert t.proxy.rowCount() == 0
    t.clear_filters()
    assert t.proxy.rowCount() == 1
    # Kolom bisa disembunyikan/ditampilkan dan urutannya digeser; disimpan per laptop.
    vendor_col = [c.key for c in t.columns].index("vendor")
    assert t.isColumnHidden(vendor_col)
    t.set_column_visible(vendor_col, True)
    t.header_.moveSection(t.header_.visualIndex(vendor_col), 1)
    assert "vendor" in ctx.pref("assets/table/order").split(",")[:2]
    assert "vendor" not in ctx.pref("assets/table/hidden")
    # Panel Kolom: seret untuk urutan, sakelar untuk tampil; langsung diterapkan.
    from PySide6.QtCore import QModelIndex, Qt

    pop = t.edit_columns(win.shell.assets.list.cols_btn)
    keys = [k for k, _ in pop.state()]
    moved = keys[5]
    assert pop.list.model().moveRow(QModelIndex(), 5, QModelIndex(), 2)  # seperti menyeret baris ke atas
    assert [k for k, _ in t.layout_state()].index(moved) == 2
    assert ctx.pref("assets/table/order").split(",")[2] == moved
    row = [k for k, _ in pop.state()].index("vendor")
    pop.toggle(row)
    assert t.isColumnHidden([c.key for c in t.columns].index("vendor"))
    pop.toggle(0) if pop.state()[0][0] == t.columns[0].key else None
    assert not t.isColumnHidden(0)  # kolom utama tidak bisa disembunyikan
    pop.grab()
    pop.reset()
    assert [k for k, _ in t.layout_state()] == [c.key for c in t.columns]
    pop.close()
    # Tidak ada teks terpotong: lebar kolom >= lebar isi.
    from PySide6.QtGui import QFontMetrics
    fm = QFontMetrics(t.font())
    name_text = t.proxy.index(0, name_col).data()
    assert t.columnWidth(name_col) >= fm.horizontalAdvance(name_text)
    # Klik dua kali baris → halaman detail sendiri, tombol kembali ke daftar.
    win.shell.assets.open_detail(aid)
    assert win.shell.assets.stack.currentWidget() is win.shell.assets.detail
    assert win.shell.assets.detail.asset_id == aid
    win.grab()  # gambar seluruh jendela (delegate chip, tabel, ikon)
    win.shell.assets.detail.back.emit()
    assert win.shell.assets.stack.currentWidget() is win.shell.assets.list
    # Dashboard
    win.shell.nav.setCurrentRow(names.index("Dashboard"))
    assert win.shell.dashboard.k_wo.value.text() == "1"
    win.grab()

    # Pengguna.
    u = UserDialog(win, ctx)
    u.username.setText("staf.satu")
    u.full_name.setText("Staf Satu")
    u.pw.setText("Rahasia123")
    u._submit()
    assert u.result() == QDialog.DialogCode.Accepted
    staff = next(x for x in ctx.users.all() if x.username == "staf.satu")
    ResetPasswordDialog(win, ctx, staff).close()
    UserDialog(win, ctx, staff).close()

    # Import: pratinjau dari template.
    import tempfile
    from pathlib import Path

    tpl = Path(tempfile.mkdtemp()) / "t.xlsx"
    ctx.excel.write_template(tpl)
    ImportPreviewDialog(win, ctx.excel.preview(tpl)).close()

    # Audit log & akun.
    win.shell.audit.on_show()
    assert win.shell.audit.table.model_.rowCount() > 0
    win.shell.account.on_show()
    theme.apply(app, "DARK")

    # Kunci & buka kunci.
    win.lock_now()
    assert win.stack.currentWidget() is win.lock
    win.lock.pw.setText("Rahasia123")
    win.lock._unlock()
    assert win.stack.currentWidget() is win.shell

    # Peran Viewer: menu Pengguna tidak tampil, tombol tambah aset tersembunyi.
    ctx.users.create("lihat", "Viewer Satu", Role.VIEWER, "Rahasia123")
    win.logout()
    assert win.stack.currentWidget() is win.login
    win.login.username.setText("lihat")
    win.login.pw.setText("Rahasia123")
    win.login._login()
    assert win.stack.currentWidget() is win.shell
    assert "Pengguna" not in [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    viewer_names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    assert "Backup & restore" not in viewer_names
    win.shell.nav.setCurrentRow(viewer_names.index("Aset"))
    assert win.shell.assets.list.add_btn.isHidden()


def test_tahap_2_mutasi_servis_stok_label_scan(win, app, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from asetga.core.assets import AssetInput
    from asetga.core.models import MasterType, Role, StockTxnType
    from asetga.ui.asset_detail import AssetDetailDialog
    from asetga.ui.label_dialog import LabelDialog, labels_for_assets
    from asetga.ui.operation_dialogs import MutationDialog, ServiceDialog
    from asetga.ui.stock_page import ItemDetailDialog, ItemDialog, TxnDialog

    # Dialog modal tidak ditunggu di test.
    opened = []
    monkeypatch.setattr(QDialog, "exec", lambda self: opened.append(type(self).__name__) or 0)
    ctx = win.ctx
    ctx.users.create("admin", "Admin GA", Role.ADMIN, "Rahasia123")
    win.login.username.setText("admin")
    win.login.pw.setText("Rahasia123")
    win.login._login()
    loc = ctx.masters.save_location("", "Kantor Pusat", None)
    gudang = ctx.masters.save_location("", "Gudang", None)
    cat = next(c["id"] for c in ctx.masters.list(MasterType.CATEGORY) if c["codePrefix"] == "IT")
    aid = ctx.assets.save(AssetInput(name="Laptop", category_id=cat, acquisition_date=dt.date(2024, 1, 15), acquisition_cost=10,
                                     location_id=loc), qr_same_as_code=True)

    m = MutationDialog(win, ctx, aid)
    m.location.set_value(gudang)
    m.user_loc.setText("Sari")
    m._submit()
    assert m.result() == QDialog.DialogCode.Accepted, m.banner.text()
    assert ctx.assets.get_row(aid)["locationId"] == gudang

    s = ServiceDialog(win, ctx, aid)
    s._submit()
    assert "description" in {k for k, lb in s.form._errors.items() if not lb.isHidden()}
    s.desc.setPlainText("Bersihkan kipas")
    s.cost.setText("150.000")
    s.next.set_value(dt.date.today() + dt.timedelta(days=10))
    s._submit()
    assert s.result() == QDialog.DialogCode.Accepted, s.banner.text()
    sid = ctx.ops.services_for_asset(aid)[0]["id"]
    ServiceDialog(win, ctx, aid, sid).close()

    det = AssetDetailDialog(win, ctx, aid)
    det._render()
    det.close()

    labels = labels_for_assets(ctx, [aid])
    assert labels[0].qr.startswith("2024-")
    ld = LabelDialog(win, ctx, labels)
    assert not ld.preview.pixmap().isNull()
    ld.close()

    # Stok
    unit = ctx.masters.list(MasterType.UNIT)[0]["id"]
    d = ItemDialog(win, ctx, barcode="899000")
    d.code.setText("atk-9")
    d.name.setText("Map plastik")
    d.unit.set_value(unit)
    d.initial.setText("3")
    d.minimum.setText("5")
    d._submit()
    assert d.result() == QDialog.DialogCode.Accepted, d.banner.text()
    iid = d.saved_id
    t = TxnDialog(win, ctx, iid, StockTxnType.OUT)
    t.qty.setText("9")
    t._submit()
    assert t.result() != QDialog.DialogCode.Accepted and "Stok tersedia" in t.form._errors["qty"].text()
    ItemDetailDialog(win, ctx, iid).close()

    # Halaman baru: scan (aset, barang, tidak ditemukan), stok, servis.
    names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    win.shell.nav.setCurrentRow(names.index("Scan"))
    win.shell.scan.input.setText(labels[0].qr.lower())
    win.shell.scan._lookup()
    win.shell.scan.input.setText("899000")
    win.shell.scan._lookup()
    win.shell.scan.input.setText("tidak-ada")
    win.shell.scan._lookup()
    assert opened[-1:] == ["ItemDetailDialog"]
    # Aset hasil scan dibuka di halaman detail modul Aset.
    assert win.shell.assets.stack.currentWidget() is win.shell.assets.detail
    assert not win.shell.scan.banner.isHidden() and win.shell.scan.history.model_.rowCount() == 3
    win.shell.nav.setCurrentRow(names.index("Stok"))
    assert win.shell.stock.table.model_.rowCount() == 1 and "1 perlu reorder" in win.shell.stock.count.text()
    win.shell.nav.setCurrentRow(names.index("Servis"))
    assert win.shell.services.sched.model_.rowCount() == 1
    win.shell.services.tabs.setCurrentIndex(1)
    assert win.shell.services.hist.model_.rowCount() == 1


def test_menu_samping_ciutkan_tidak_ikut_ukuran_jendela(win, app):
    shell = win.shell
    assert shell.compact is False
    # Ukuran jendela tidak lagi mengubah menu (tampilan sama saat penuh / kecil).
    win.resize(1000, 700)
    app.processEvents()
    assert shell.compact is False and shell.side.width() == 236
    # Tombol ciutkan: hanya ikon, pilihan diingat.
    shell.toggle.click()
    assert shell.compact is True and shell.side.width() == 72
    assert shell.ctx.pref("sidebar/compact") == "true"
    win.resize(1600, 900)
    app.processEvents()
    assert shell.compact is True
    shell.toggle.click()
    assert shell.compact is False and shell.ctx.pref("sidebar/compact") == "false"


def test_tabel_seragam_bilah_pilihan_dan_urut(win, app):
    from PySide6 import QtCore

    from asetga.ui.data_table import Table, TablePanel, sort_key

    # Kunci urut: tanggal, Rupiah, dan angka diurutkan sesuai nilainya.
    assert sorted(["Rp 15.000.000", "Rp 300", "Rp 2.100.000"], key=sort_key) == ["Rp 300", "Rp 2.100.000", "Rp 15.000.000"]
    assert sorted(["29/04/2027", "01/12/2025", "30/11/2026"], key=sort_key) == ["01/12/2025", "30/11/2026", "29/04/2027"]

    t = Table(["Kode", "Harga"], multi=True, filters=True)
    del_btn = QtWidgets.QPushButton("Hapus")
    panel = TablePanel(t, "barang", selection_actions=[del_btn])
    t.set_rows([("b", ["B-02", "Rp 300"]), ("a", ["A-01", "Rp 15.000.000"])], align_right={1})
    assert t.visible_data() == ["b", "a"]  # urutan asli dipertahankan sampai judul diklik
    assert panel.count.text() == "2 barang" and panel.bars.currentIndex() == 0
    t.selectRow(0)
    assert panel.bars.currentIndex() == 1 and panel.sel_count.text() == "1 dipilih"
    t.clearSelection()
    assert panel.bars.currentIndex() == 0
    t.editors[0].setText("a-0")
    assert t.visible_data() == ["a"] and panel.count.text() == "1 dari 2 barang" and not panel.clear_btn.isHidden()
    panel.clear_btn.click()
    assert t.proxy.rowCount() == 2
    t.sortByColumn(1, QtCore.Qt.SortOrder.AscendingOrder)
    assert t.visible_data() == ["b", "a"]
    panel.grab()

    # Halaman memakai panel yang sama.
    for page in (win.shell.stock, win.shell.audit, win.shell.users):
        assert isinstance(page.panel, TablePanel)


def test_form_aset_per_bagian(win, app):
    from asetga.ui.asset_form import AssetFormDialog
    from asetga.ui.widgets import GridForm

    f = AssetFormDialog(win, win.ctx)
    assert isinstance(f.form, GridForm)
    f._submit()  # isian wajib kosong → galat tampil, dialog tetap terbuka
    assert f.banner.isVisible() or not f.banner.isHidden()
    f.grab()
    f.close()


def test_asuransi_desktop(win, app, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from asetga.core.assets import AssetInput
    from asetga.core.models import MasterType, Role
    from asetga.ui.asset_detail import AssetDetailDialog
    from asetga.ui.insurance_page import InsuranceImportDialog, PickAssetsDialog, PolicyDialog

    monkeypatch.setattr(QDialog, "exec", lambda self: 0)
    ctx = win.ctx
    ctx.users.create("admin", "Admin GA", Role.ADMIN, "Rahasia123")
    win.login.username.setText("admin")
    win.login.pw.setText("Rahasia123")
    win.login._login()
    loc = ctx.masters.save_location("", "Kantor Pusat", None)
    cat = next(c["id"] for c in ctx.masters.list(MasterType.CATEGORY) if c["codePrefix"] == "IT")
    aid = ctx.assets.save(AssetInput(code="A-1", name="Laptop", category_id=cat, acquisition_date=dt.date(2024, 1, 15),
                                     acquisition_cost=10_000_000, location_id=loc), qr_same_as_code=True)
    t = ctx.masters.save_simple(MasterType.INSURANCE_TYPE, "", "All Risk")
    r = ctx.masters.save_contact(MasterType.INSURER, "", "PT Asuransi", None, None, None)

    names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    win.shell.nav.setCurrentRow(names.index("Asuransi"))
    page = win.shell.insurance
    assert page.list.table.model_.rowCount() == 0
    d = PolicyDialog(win, ctx)
    d.number.setText("POL-1")
    d.type.set_value(t)
    d.insurer.set_value(r)
    d.premium.setText("1.500.000")
    d._submit()
    assert d.result() == QDialog.DialogCode.Accepted, d.banner.text()
    page.list.refresh()
    assert page.list.table.model_.rowCount() == 1
    page.open_policy(d.saved_id)
    det = page.detail
    det.scan.setText("a-1")
    det._scan()
    assert det.table.model_.rowCount() == 1
    PickAssetsDialog(win, ctx, ctx.insurance.asset_ids(d.saved_id)).close()
    p = ctx.insurance.preview_import(d.saved_id, [["Kode Aset / Kode QR*", "Nilai Pertanggungan"], ["A-1", "9.000.000"]])
    InsuranceImportDialog(win, p).close()
    ctx.insurance.commit_import(d.saved_id, p)
    det.render()
    assert "Rp 9.000.000" in [det.table.model_.item(0, c).text() for c in range(7)]
    det.grab()
    # Tab Asuransi di detail aset & panel dashboard.
    dd = AssetDetailDialog(win, ctx, aid)
    dd._render()
    dd.close()
    win.shell.open_policy(d.saved_id)
    assert win.shell.stack.currentWidget() is page and page.stack.currentWidget() is det
    win.shell.nav.setCurrentRow(names.index("Dashboard"))
    win.shell.dashboard.refresh()


def test_stock_opname_desktop(win, app, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from asetga.core.assets import AssetInput
    from asetga.core.models import MasterType, Role
    from asetga.ui.opname_page import CheckDialog, OpnameImportDialog, SessionDialog

    monkeypatch.setattr(QDialog, "exec", lambda self: 0)
    ctx = win.ctx
    ctx.users.create("admin", "Admin GA", Role.ADMIN, "Rahasia123")
    win.login.username.setText("admin")
    win.login.pw.setText("Rahasia123")
    win.login._login()
    loc = ctx.masters.save_location("", "Kantor Pusat", None)
    cat = next(c["id"] for c in ctx.masters.list(MasterType.CATEGORY) if c["codePrefix"] == "IT")
    a1 = ctx.assets.save(AssetInput(code="A-1", name="Laptop", category_id=cat, acquisition_date=dt.date(2024, 1, 15),
                                    acquisition_cost=1, location_id=loc), qr_same_as_code=True)
    names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    win.shell.nav.setCurrentRow(names.index("Stock opname"))
    page = win.shell.opname
    d = SessionDialog(win, ctx)
    d.name.setText("Opname Uji")
    d._submit()
    assert d.result() == QDialog.DialogCode.Accepted, d.banner.text()
    page.open_session(d.saved_id)
    det = page.detail
    ctx.opname.add_assets(d.saved_id, [a1])
    p = ctx.opname.preview_import(d.saved_id, [["Kode Aset"], ["A-1"], ["X"]])
    OpnameImportDialog(win, p).close()
    det.render()
    assert det.table.model_.rowCount() == 1
    det.scan.setText("a-1")
    det._scan()
    assert ctx.opname.get(d.saved_id).found == 1
    det.scan.setText("TIDAK-ADA")
    det._scan()
    assert not det.feedback.isHidden()
    it = ctx.opname.items(d.saved_id)[0]
    CheckDialog(win, it, False).close()
    det.grab()
    ctx.opname.finish(d.saved_id)
    det.render()
    assert det.scan.isHidden() and det.finish_btn.isHidden()
    page.show_list()
    assert page.list.table.model_.rowCount() == 1


def test_aset_kotak_centang_dan_foto_zoom_unduh(win, app, monkeypatch, tmp_path):
    from PIL import Image
    from PySide6 import QtCore
    from PySide6.QtWidgets import QDialog

    from asetga.core.assets import AssetInput
    from asetga.core.models import MasterType, Role
    from asetga.ui import photo_viewer
    from asetga.ui.photo_viewer import PhotoViewerDialog, download_photo

    opened = []
    monkeypatch.setattr(QDialog, "exec", lambda self: opened.append(self) or 0)
    ctx = win.ctx
    ctx.users.create("admin", "Admin GA", Role.ADMIN, "Rahasia123")
    win.login.username.setText("admin")
    win.login.pw.setText("Rahasia123")
    win.login._login()
    loc = ctx.masters.save_location("", "Kantor Pusat", None)
    cat = next(c["id"] for c in ctx.masters.list(MasterType.CATEGORY) if c["codePrefix"] == "IT")
    src = tmp_path / "asli.png"
    Image.new("RGB", (800, 600), (0, 96, 175)).save(src)
    photo = ctx.photos.import_compressed(src)
    ids = [ctx.assets.save(AssetInput(code=f"A-{i}", name=f"Laptop {i}", category_id=cat, acquisition_date=dt.date(2024, 1, 15),
                                      acquisition_cost=1, location_id=loc, photo_path=photo if i == 1 else None),
                           qr_same_as_code=True) for i in (1, 2, 3)]

    names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    win.shell.nav.setCurrentRow(names.index("Aset"))
    t = win.shell.assets.list.table
    panel = win.shell.assets.list.panel
    # Kolom kotak centang di kiri + kotak "Pilih semua" di pojok kiri atas.
    assert not t.verticalHeader().isHidden() and t.verticalHeader().width() == photo_viewer_check_width()
    assert t.corner is not None
    win.grab()
    # Centang satu per satu: pilihan baris lain tidak hilang.
    t.toggle_row(0)
    t.toggle_row(2)
    assert len(t.selected_data()) == 2 and t.is_row_checked(0) and not t.is_row_checked(1)
    assert t.select_all_state() == QtCore.Qt.CheckState.PartiallyChecked
    assert panel.bars.currentIndex() == 1 and panel.sel_count.text() == "2 dipilih"
    t.toggle_row(2)
    assert len(t.selected_data()) == 1
    # Klik kotak di header kiri (baris kedua) ikut mencentang.
    vh = t.verticalHeader()
    from PySide6.QtTest import QTest
    QTest.mouseClick(vh.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(vh.width() // 2, vh.sectionViewportPosition(1) + 10))
    assert t.is_row_checked(1) and len(t.selected_data()) == 2
    # Kotak pojok: pilih semua → semua tercentang; klik lagi → batal semua.
    QTest.mouseClick(t.corner, QtCore.Qt.MouseButton.LeftButton)
    assert sorted(t.selected_data()) == sorted(ids) and t.select_all_state() == QtCore.Qt.CheckState.Checked
    t.corner.grab()
    QTest.mouseClick(t.corner, QtCore.Qt.MouseButton.LeftButton)
    assert t.selected_data() == [] and t.select_all_state() == QtCore.Qt.CheckState.Unchecked
    # Pilih semua mengikuti hasil pencarian per kolom.
    t.editors[0].setText("A-2")
    t.toggle_all()
    assert t.selected_data() == [ids[1]]
    t.clear_filters()

    # Detail: klik foto → jendela foto besar (zoom) + unduh dengan nama kode aset.
    win.shell.assets.open_detail(ids[0])
    pnl = win.shell.assets.detail.panel
    assert pnl.photo_label is not None
    QTest.mouseClick(pnl.photo_label, QtCore.Qt.MouseButton.LeftButton)
    dlg = opened[-1]
    assert isinstance(dlg, PhotoViewerDialog) and dlg.code == "A-1"
    dlg.resize(900, 700)
    dlg.show()
    app.processEvents()
    fit = dlg.view.scale_now()
    dlg.view.zoom_in()
    assert dlg.view.scale_now() > fit and not dlg.view.fitted
    dlg.view.fit()
    assert abs(dlg.view.scale_now() - fit) < 1e-6 and dlg.view.fitted
    dlg.grab()
    # Tombol Unduh harus tampil biru (bukan tertimpa latar putih bilah atas).
    from PySide6.QtGui import QColor
    from asetga.ui import theme
    img = dlg.download_btn.grab().toImage()
    blue = QColor(theme.PRIMARY)
    near = sum(1 for x in range(img.width()) for y in range(img.height())
               if abs(img.pixelColor(x, y).red() - blue.red()) < 40 and abs(img.pixelColor(x, y).green() - blue.green()) < 40
               and abs(img.pixelColor(x, y).blue() - blue.blue()) < 40)
    assert near > img.width() * img.height() * 0.3, "Tombol Unduh tidak berwarna biru"
    # Unduh: nama yang disarankan = kode aset.
    suggested = []
    monkeypatch.setattr(photo_viewer.QFileDialog, "getSaveFileName",
                        lambda parent, title, path, flt: (suggested.append(path) or str(tmp_path / "unduh" / "A-1.jpg"), ""))
    (tmp_path / "unduh").mkdir()
    out = dlg.download()
    assert suggested[0].endswith("A-1.jpg") and out == tmp_path / "unduh" / "A-1.jpg" and out.stat().st_size > 0
    assert download_photo(win, ctx.photos.resolve(photo), "B/1", tmp_path / "x").name == "x.jpg"
    dlg.close()
    # Aset tanpa foto: tidak ada foto yang bisa diklik.
    win.shell.assets.open_detail(ids[1])
    assert win.shell.assets.detail.panel.photo_label is None


def photo_viewer_check_width():
    from asetga.ui.data_table import CHECK_COL_WIDTH

    return CHECK_COL_WIDTH


def test_layar_masuk_ringkas_dengan_hak_cipta(win, app):
    import datetime as dt

    from PySide6.QtWidgets import QLabel, QLineEdit

    from asetga.ui.auth import _Split

    teks = f"© {dt.date.today().year} Susanto"
    # Layar buat Admin pertama: petunjuk kata sandi tidak boleh menimpa isian kata sandi.
    win.resize(1100, 760)
    win.show()
    app.processEvents()
    hint = next(lb for lb in win.setup.findChildren(QLabel) if lb.text().startswith("Minimal 8 karakter"))
    pw_bottom = win.setup.pw.mapTo(win.setup, win.setup.pw.rect().bottomLeft()).y()
    assert hint.mapTo(win.setup, hint.rect().topLeft()).y() >= pw_bottom, "Petunjuk menimpa isian kata sandi"
    for page in (win.setup, win.login, win.lock):
        foot = page.findChild(QLabel, "copyright")
        assert foot is not None and foot.text() == teks
        labels = [lb.text() for lb in page.findChildren(QLabel)]
        # Panel merek ringkas: logo, nama, subjudul — tanpa daftar fitur.
        assert "Aset GA" in labels and "Sistem Manajemen Aset & Inventaris" in labels
        assert not any(t.startswith("✓") for t in labels)
        assert not any("Lupa kata sandi" in t for t in labels)
    # Jendela sempit: panel merek disembunyikan, logo kecil tampil di atas isian.
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QResizeEvent

    split = win.login.findChild(_Split)

    def ukuran(w):
        split.resize(w, 760)
        app.sendEvent(split, QResizeEvent(QSize(w, 760), QSize(0, 0)))

    ukuran(1200)
    assert not split.brand.isHidden() and split.compact_logo.isHidden() and split.compact_copyright.isHidden()
    # Hak cipta di pojok kiri bawah panel biru; panel kanan (isian) lebih sempit dari panel kiri.
    assert split.brand.copyright.text() == teks
    assert split.layout().stretch(0) > split.layout().stretch(1)
    ukuran(700)
    assert split.brand.isHidden() and not split.compact_logo.isHidden() and not split.compact_copyright.isHidden()
    assert split.compact_copyright.text() == teks
    ukuran(1200)
    # Ikon mata di isian kata sandi menampilkan/menyembunyikan kata sandi.
    pw = win.login.pw
    assert pw.echoMode() == QLineEdit.EchoMode.Password
    pw.show_action.trigger()
    assert pw.echoMode() == QLineEdit.EchoMode.Normal
    pw.show_action.trigger()
    assert pw.echoMode() == QLineEdit.EchoMode.Password
    win.login.grab()


def test_pengguna_hak_akses_checkbox_dan_menu(win, app, monkeypatch):
    from asetga.core import permissions
    from asetga.core.models import Role
    from asetga.core.permissions import Access, Module, Permissions
    from asetga.ui.users_page import UserDialog

    ctx = win.ctx
    ctx.users.create("admin", "Admin GA", Role.ADMIN, "Rahasia123")
    win.login.username.setText("admin")
    win.login.pw.setText("Rahasia123")
    win.login._login()
    dlg = UserDialog(win, ctx)
    g = dlg.grid
    # Templat Staf GA terisi; Dashboard hanya punya kotak Lihat.
    assert g.boxes[(Module.ASSET, Access.UPDATE)].isChecked() and not g.boxes[(Module.ASSET, Access.DELETE)].isChecked()
    assert (Module.DASHBOARD, Access.DELETE) not in g.boxes
    from PySide6.QtWidgets import QPushButton
    assert "Label && Scan" in [b.text() for b in g.findChildren(QPushButton)]  # tampil "Label & Scan"
    assert not dlg.is_custom()
    # Centang Hapus aset → Kustom; pilih peran Viewer → kembali ke templat Viewer.
    g.boxes[(Module.ASSET, Access.DELETE)].click()
    assert dlg.is_custom() and dlg.role_hint.text().startswith("Kustom")
    dlg.role.set_value(Role.VIEWER.name)
    assert not dlg.is_custom() and not g.boxes[(Module.ASSET, Access.CREATE)].isChecked()
    # Kotak kolom "Hapus" = centang Hapus di semua modul (Lihat ikut tercentang).
    g.col_boxes[Access.DELETE].click()
    assert g.perms.can(Module.BACKUP, Access.DELETE) and g.perms.can(Module.BACKUP, Access.READ)
    g.col_boxes[Access.DELETE].click()
    assert not g.perms.can(Module.BACKUP, Access.DELETE)
    dlg.grid.grab()
    # Simpan pengguna Viewer + akses Lihat Pengguna dimatikan... Viewer tanpa Asuransi & Stok.
    dlg.username.setText("tamu")
    dlg.full_name.setText("Tamu")
    dlg.pw.setText("Rahasia123")
    perms = Permissions.for_role(Role.VIEWER)
    perms = permissions.toggle(perms, Module.STOCK, Access.READ)
    perms = permissions.toggle(perms, Module.INSURANCE, Access.READ)
    dlg.grid.set_permissions(perms)
    dlg.save()
    tamu = ctx.users.authenticate("tamu", "Rahasia123")
    assert tamu.role_label == "Kustom" and not tamu.can(Module.STOCK, Access.READ)
    # Masuk sebagai tamu: menu Stok, Asuransi, Pengguna, dan Backup tidak tampil.
    ctx.session.login(tamu)
    win.shell.rebuild()
    names = [win.shell.nav.item(i).toolTip() for i in range(win.shell.nav.count())]
    for hidden in ("Stok", "Asuransi", "Pengguna", "Backup & restore"):
        assert hidden not in names
    assert "Aset" in names and "Akun & pengaturan" in names
