import datetime as dt
import io
import json
import sqlite3

import pytest

from asetga.core import backup, calc, fmt, security
from asetga.core.assets import AssetFilter, AssetInput
from asetga.core.db import Database, file_user_version
from asetga.core.models import WRITE_OFF_ID, AppError, AssetCondition, MasterType, Role, normalize_accessories


# ------------------------------------------------------------------ format & hitungan
def test_format_indonesia():
    assert fmt.rupiah(1_250_000) == "Rp 1.250.000"
    assert fmt.rupiah(-5000) == "-Rp 5.000"
    assert fmt.date(dt.date(2025, 1, 5)) == "05 Jan 2025"
    assert fmt.date_numeric(dt.date(2025, 1, 5)) == "05/01/2025"
    assert fmt.parse_rupiah("Rp 1.250.000") == 1_250_000
    assert fmt.percent(12.5) == "12,5%"
    assert fmt.to_epoch_day(dt.date(1970, 1, 2)) == 1
    assert fmt.from_epoch_day(19_723) == dt.date(2024, 1, 1)


def test_penyusutan_garis_lurus_sama_dengan_android():
    d = calc.depreciation(15_000_000, dt.date(2024, 1, 15), 4, 0.0, dt.date(2026, 11, 27))
    assert d.months_elapsed == 34
    assert d.annual_depreciation == 3_750_000
    assert d.accumulated == 10_625_000
    assert d.book_value == 4_375_000
    # Melewati umur ekonomis: tidak melebihi nilai yang dapat disusutkan.
    full = calc.depreciation(1_000_000, dt.date(2010, 1, 1), 4, 10.0, dt.date(2026, 1, 1))
    assert full.accumulated == 900_000 and full.book_value == 100_000 and full.fully_depreciated
    # Bulan penuh: 31 Jan → 28 Feb belum genap satu bulan.
    assert calc.depreciation(1200, dt.date(2025, 1, 31), 1, 0, dt.date(2025, 2, 28)).months_elapsed == 0


def test_kode_aset_berikutnya():
    assert calc.next_sequence("IT", 2024, ["IT-2024-001", "it-2024-007", "IT-2023-099", "FUR-2024-050"]) == 8
    assert calc.format_asset_code("it", 2024, 8) == "IT-2024-008"


def test_kelengkapan_dinormalisasi():
    assert normalize_accessories(" Charger ;casing, charger\nTas ") == "Charger, casing, Tas"
    assert normalize_accessories("  ") is None


# ------------------------------------------------------------------ keamanan
def test_hash_kata_sandi_format_android():
    h = security.hash_password("Rahasia123", iterations=10_000)
    assert h.startswith("pbkdf2-sha256$10000$")
    assert security.verify_password("Rahasia123", h)
    assert not security.verify_password("salah", h)
    assert not security.verify_password("x", "rusak")
    # Hash buatan Java (PBKDF2WithHmacSHA256, aplikasi Android) untuk "Rahasia123".
    java = "pbkdf2-sha256$120000$f5BRIwhiYPvM21dXwR3LKQ==$YUTOlIdApJEqMm01yju7SyYmt/URqtxmb+QA2pHwtok="
    assert security.verify_password("Rahasia123", java)


def test_enkripsi_backup_bolak_balik_dan_passphrase_salah(tmp_path):
    data = bytes(range(256)) * 5000
    enc = tmp_path / "x.gabak"
    with open(enc, "wb") as out:
        security.encrypt_file(io.BytesIO(data), out, "passphrase-uji", iterations=10_000)
    raw = enc.read_bytes()
    assert raw[:8] == b"ASETGABK" and raw[8] == 1 and int.from_bytes(raw[9:13], "big") == 10_000
    buf = io.BytesIO()
    security.decrypt_file(str(enc), buf, "passphrase-uji")
    assert buf.getvalue() == data
    with pytest.raises(security.WrongPassphraseError):
        security.decrypt_file(str(enc), io.BytesIO(), "passphrase-salah")
    other = tmp_path / "bukan.gabak"
    other.write_bytes(b"bukan backup sama sekali, cukup panjang untuk header")
    with pytest.raises(security.NotABackupError):
        security.decrypt_file(str(other), io.BytesIO(), "passphrase-uji")


# ------------------------------------------------------------------ database
def test_database_baru_identik_dengan_skema_room(tmp_path):
    db = Database(tmp_path / "aset_ga.db")
    schema = json.loads(db.schema.__class__.load.__defaults__[0].read_text(encoding="utf-8"))["database"]
    assert db.scalar("PRAGMA user_version") == schema["version"]
    assert db.scalar("SELECT identity_hash FROM room_master_table WHERE id = 42") == schema["identityHash"]
    tables = {r[0] for r in db.q("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {e["tableName"] for e in schema["entities"]} <= tables
    # Kolom tiap tabel sama persis (nama & urutan) dengan Room.
    for e in schema["entities"]:
        cols = [r["name"] for r in db.q(f"PRAGMA table_info(`{e['tableName']}`)")]
        assert cols == [f["columnName"] for f in e["fields"]], e["tableName"]
    assert [r["id"] for r in db.q("SELECT id FROM asset_statuses ORDER BY sortOrder")] == \
        ["DIGUNAKAN", "TERSEDIA", "DALAM_PERBAIKAN", "PROPOSE_WRITE_OFF", WRITE_OFF_ID]
    assert db.scalar("SELECT COUNT(*) FROM categories") == 7
    db.close()
    # Dibuka ulang tanpa galat & tanpa seed ganda.
    db2 = Database(tmp_path / "aset_ga.db")
    assert db2.scalar("SELECT COUNT(*) FROM categories") == 7
    db2.close()


def test_database_versi_lain_ditolak(tmp_path):
    from asetga.core.db import SchemaMismatchError

    p = tmp_path / "aset_ga.db"
    Database(p).close()
    c = sqlite3.connect(p)
    c.execute("PRAGMA user_version = 12")
    c.close()
    with pytest.raises(SchemaMismatchError):
        Database(p)


# ------------------------------------------------------------------ pengguna & peran
def test_login_dan_pembatasan_percobaan(env):
    env.session.logout()
    assert env.users.authenticate("ADMIN ", "Rahasia123").role is Role.ADMIN
    for _ in range(5):
        with pytest.raises(AppError, match="salah"):
            env.users.authenticate("admin", "keliru")
    with pytest.raises(AppError, match="Terlalu banyak percobaan"):
        env.users.authenticate("admin", "Rahasia123")


def test_peran_diperiksa_di_service(env):
    env.users.create("viewer", "Vira", Role.VIEWER, "Rahasia123")
    env.session.login(env.users.authenticate("viewer", "Rahasia123"))
    with pytest.raises(AppError, match="tidak memiliki akses"):
        env.masters.save_location("", "Gudang", None)
    with pytest.raises(AppError, match="tidak memiliki akses"):
        env.assets.save(AssetInput(name="X"))


def test_admin_terakhir_tidak_bisa_dihapus_atau_diturunkan(env):
    me = env.session.user
    with pytest.raises(AppError):
        env.users.update(me.id, me.full_name, Role.STAFF, True)
    staf = env.users.create("staf", "Staf Satu", Role.STAFF, "Rahasia123")
    env.users.delete(staf.id)
    assert env.users.get(staf.id) is None
    assert env.db.scalar("SELECT COUNT(*) FROM audit_logs WHERE entityType = 'USER' AND action = 'DELETE'") == 1


# ------------------------------------------------------------------ master data
def test_master_hapus_hanya_bila_tidak_dipakai_dan_write_off_dilindungi(env):
    loc = env.masters.save_location("", "Kantor Pusat", None)
    env.assets.save(AssetInput(name="Meja", category_id=env.category("FUR"), acquisition_date=dt.date(2024, 1, 1),
                               acquisition_cost=1_000_000, location_id=loc), qr_same_as_code=True)
    with pytest.raises(AppError, match="dipakai 1 aset"):
        env.masters.delete(MasterType.LOCATION, loc)
    with pytest.raises(AppError, match="status sistem"):
        env.masters.delete(MasterType.STATUS, WRITE_OFF_ID)
    env.masters.save_status(WRITE_OFF_ID, "Dihapusbukukan")  # nama boleh diubah
    assert env.masters.status_names()[WRITE_OFF_ID] == "Dihapusbukukan"
    unit = env.masters.list(MasterType.UNIT)[0]
    env.masters.delete(MasterType.UNIT, unit["id"])
    assert env.masters.get(MasterType.UNIT, unit["id"]) is None


def test_departemen_pindah_divisi_ikut_memindahkan_aset(env):
    d1 = env.masters.save_simple(MasterType.DIVISION, "", "Operasional")
    d2 = env.masters.save_simple(MasterType.DIVISION, "", "Keuangan")
    dep = env.masters.save_department("", "GA", d1)
    loc = env.masters.save_location("", "Kantor", None)
    aid = env.assets.save(AssetInput(name="Kursi", category_id=env.category("FUR"), acquisition_date=dt.date(2024, 1, 1),
                                     acquisition_cost=500_000, location_id=loc, department_id=dep), qr_same_as_code=True)
    assert env.assets.get(aid).division_id == d1
    env.masters.save_department(dep, "GA", d2)
    assert env.assets.get(aid).division_id == d2
    with pytest.raises(AppError) as e:
        env.masters.save_department("", "Tanpa Divisi", None)
    assert e.value.fields == {"division": "Pilih divisi induk"}


def test_kategori_validasi(env):
    with pytest.raises(AppError) as e:
        env.masters.save_category("", "Elektronik & IT", 0, 120.0)
    assert set(e.value.fields) == {"name", "usefulLifeYears", "residualPercent"}
    # Kode prefix tidak diisi lagi: kolom codePrefix diisi id kategori (tetap unik).
    a = env.masters.save_category("", "Peralatan Medis", 5, None)
    b = env.masters.save_category("", "Peralatan Dapur", 4, 10.0)
    rows = {c["id"]: c for c in env.masters.list(MasterType.CATEGORY)}
    assert rows[a]["codePrefix"] == a and rows[b]["codePrefix"] == b


# ------------------------------------------------------------------ aset
@pytest.fixture
def loc(env):
    return env.masters.save_location("", "Kantor Pusat", None)


def test_simpan_aset_kode_otomatis_dan_riwayat_hanya_field_berubah(env, loc):
    aid = env.assets.save(AssetInput(name="Laptop", category_id=env.category(), acquisition_date=dt.date(2024, 1, 15),
                                     acquisition_cost=15_000_000, location_id=loc, accessories="Charger, charger , Tas"),
                          qr_same_as_code=True)
    row = env.assets.get_row(aid)
    assert row["code"] == "2024-001" and row["qrCode"] is None and row["accessories"] == "Charger, Tas"
    from dataclasses import replace

    env.assets.save(replace(env.assets.get(aid), name="Laptop Dell", acquisition_cost=16_000_000))
    log = env.db.one("SELECT * FROM audit_logs WHERE entityId = ? AND action = 'UPDATE'", (aid,))
    assert json.loads(log["changesJson"]) == {"Nama": ["Laptop", "Laptop Dell"], "Harga perolehan": ["Rp 15.000.000", "Rp 16.000.000"]}
    # Kode berikutnya untuk tahun yang sama (tanpa prefix kategori).
    a2 = env.assets.save(AssetInput(name="Laptop 2", category_id=env.category(), acquisition_date=dt.date(2024, 5, 1),
                                    acquisition_cost=1, location_id=loc), qr_same_as_code=True)
    assert env.assets.get_row(a2)["code"] == "2024-002"


def test_kode_qr_bentrok_ditolak(env, loc):
    base = dict(category_id=env.category(), acquisition_date=dt.date(2024, 1, 1), acquisition_cost=1, location_id=loc)
    env.assets.save(AssetInput(code="IT-2024-010", qr_code="QR-1", name="A", **base))
    with pytest.raises(AppError) as e:
        env.assets.save(AssetInput(code="IT-2024-011", qr_code="it-2024-010", name="B", **base))
    assert "qrCode" in e.value.fields
    with pytest.raises(AppError) as e:
        env.assets.save(AssetInput(code="QR-1", qr_code="X", name="C", **base))
    assert "code" in e.value.fields
    assert env.assets.find_by_code("qr-1")["code"] == "IT-2024-010"


def test_validasi_aset(env, loc):
    with pytest.raises(AppError) as e:
        env.assets.save(AssetInput(code="!!", name="", acquisition_date=dt.date(2030, 1, 1), acquisition_cost=-1, qr_code=""))
    assert {"code", "name", "category", "location", "acquisitionDate", "acquisitionCost", "qrCode"} <= set(e.value.fields)


def test_write_off_menghentikan_penyusutan(env, loc):
    aid = env.assets.save(AssetInput(name="Printer", category_id=env.category(), acquisition_date=dt.date(2023, 1, 1),
                                     acquisition_cost=4_800_000, location_id=loc), qr_same_as_code=True)
    env.assets.write_off(aid, dt.date(2024, 1, 1), 100_000, "Rusak")
    d = env.assets.detail(aid)
    assert d.row["status"] == WRITE_OFF_ID
    assert d.dep.months_elapsed == 12 and d.dep.accumulated == 1_200_000
    with pytest.raises(AppError, match="sudah berstatus Write Off"):
        env.assets.write_off(aid, dt.date(2024, 1, 2), None)
    # Write Off tetap tampil di daftar; bisa disaring.
    assert len(env.assets.list(AssetFilter())) == 1
    assert len(env.assets.list(AssetFilter(exclude_write_off=True))) == 0


def test_hapus_aset_permanen_dengan_alasan(env, loc):
    aid = env.assets.save(AssetInput(name="Meja", category_id=env.category("FUR"), acquisition_date=dt.date(2024, 1, 1),
                                     acquisition_cost=1, location_id=loc), qr_same_as_code=True)
    with pytest.raises(AppError, match="Alasan"):
        env.assets.delete([aid], " ")
    assert env.assets.delete([aid, aid], "Salah input") == (1, [])
    assert env.assets.get_row(aid) is None
    assert "Salah input" in env.db.scalar("SELECT summary FROM audit_logs WHERE entityId = ? AND action = 'DELETE'", (aid,))


def test_filter_dan_cari(env, loc):
    base = dict(acquisition_date=dt.date(2024, 1, 1), location_id=loc)
    env.assets.save(AssetInput(name="Laptop Dell", category_id=env.category(), acquisition_cost=10, serial_number="SN-77", **base), True)
    env.assets.save(AssetInput(name="Meja Kayu", category_id=env.category("FUR"), acquisition_cost=20,
                               condition=AssetCondition.RUSAK, **base), True)
    assert [r["name"] for r in env.assets.list(AssetFilter(query="sn-77"))] == ["Laptop Dell"]
    assert [r["name"] for r in env.assets.list(AssetFilter(condition="RUSAK"))] == ["Meja Kayu"]
    assert [r["name"] for r in env.assets.list(AssetFilter(sort="COST_DESC"))] == ["Meja Kayu", "Laptop Dell"]


# ------------------------------------------------------------------ Excel
def test_template_import_export_bolak_balik(env, loc, tmp_path):
    from asetga.core.excel import COLS, read_first_sheet

    t = tmp_path / "template.xlsx"
    env.excel.write_template(t)
    sheet = read_first_sheet(t)
    assert sheet[0] == [c.template_header for c in COLS]
    # Urutan template sesuai permintaan 30/11 (Android membaca kolom lewat nama judul, bukan posisi).
    assert sheet[0][:3] == ["Kode Aset*", "Kode QR*", "Nama Aset*"]
    assert sheet[0][7:13] == ["Garansi s/d (dd/mm/yyyy)", "Kelengkapan (pisahkan dengan koma)", "Kondisi* (Baik,Rusak)",
                              "Catatan", "Status* (pilih dari master Status)", "Lokasi*"]
    assert sheet[0][-1] == "Berita Acara Serah Terima"
    p = env.excel.preview(t)
    assert [r.errors for r in p.rows] == [[]]
    res = env.excel.commit(p, env.audit)
    assert res["created"] == 1
    a = env.assets.find_by_code(sheet[1][0])
    assert a["acquisitionCost"] == 15_000_000 and a["accessories"] == "Charger, Tas laptop"

    out = tmp_path / "export.xlsx"
    assert env.excel.export_xlsx(out) == 1
    again = env.excel.preview(out)
    assert len(again.unchanged) == 1 and not again.invalid


def test_import_perbarui_sel_kosong_berarti_nilai_lama(env, loc, tmp_path):
    from openpyxl import Workbook

    env.assets.save(AssetInput(code="IT-2024-001", qr_code="IT-2024-001", name="Laptop", category_id=env.category(),
                               acquisition_date=dt.date(2024, 1, 1), acquisition_cost=5_000_000, location_id=loc, notes="awal"))
    wb = Workbook()
    ws = wb.active
    ws.append(["Kode Aset*", "Nama Aset*", "Catatan", "Harga Perolehan*"])
    ws.append(["it-2024-001", "Laptop Baru", None, "Rp 6.500.000"])
    ws.append(["IT-2024-002", "Aset baru tanpa kolom wajib", None, None])
    f = tmp_path / "upd.xlsx"
    wb.save(f)
    p = env.excel.preview(f)
    upd = next(r for r in p.rows if r.row_number == 2)
    assert upd.is_valid and upd.input.name == "Laptop Baru" and upd.input.notes == "awal" and upd.input.acquisition_cost == 6_500_000
    new = next(r for r in p.rows if r.row_number == 3)
    assert not new.is_valid and "memerlukan kolom" in new.errors[0]


def test_import_baris_bermasalah_dilaporkan(env, loc, tmp_path):
    from openpyxl import Workbook

    from asetga.core.excel import COLS

    wb = Workbook()
    ws = wb.active
    ws.append([c.template_header for c in COLS])
    row = {c.name: "" for c in COLS}
    row.update(CODE="IT-2024-050", QR="IT-2024-050", NAME="Proyektor", CATEGORY="tidak ada", ACQ_DATE="31/02/2024", COST="abc",
               LOCATION="Kantor Pusat", CONDITION="Cukup", STATUS="Aktif")
    ws.append([row[c.name] for c in COLS])
    ws.append([row[c.name] for c in COLS])
    f = tmp_path / "salah.xlsx"
    wb.save(f)
    p = env.excel.preview(f)
    errs = p.rows[0].errors
    assert any("Kategori" in e for e in errs) and any("Tgl perolehan" in e for e in errs) and any("Harga" in e for e in errs)
    assert any("ganda di file" in e for e in p.rows[1].errors)


# ------------------------------------------------------------------ backup
def test_backup_restore_bolak_balik(env, loc, tmp_path):
    aid = env.assets.save(AssetInput(name="Laptop", category_id=env.category(), acquisition_date=dt.date(2024, 1, 1),
                                     acquisition_cost=1, location_id=loc), qr_same_as_code=True)
    photos = env.dir / "photos"
    photos.mkdir(exist_ok=True)
    (photos / "a.jpg").write_bytes(b"foto")
    env.db.exec("UPDATE assets SET photoPath = 'photos/a.jpg' WHERE id = ?", (aid,))
    target = tmp_path / "out" / "b.gabak"
    target.parent.mkdir()
    with pytest.raises(AppError, match="minimal"):
        backup.create_backup(env.db, env.dir, target, "pendek")
    backup.create_backup(env.db, env.dir, target, "passphrase-uji", env.audit)

    with pytest.raises(AppError, match="Passphrase salah"):
        backup.prepare_restore(target, "salah-salah", env.db.schema)

    # Restore ke folder lain yang sudah berisi data berbeda.
    other = tmp_path / "laptop2"
    other.mkdir()
    db2 = Database(other / "aset_ga.db")
    prepared = backup.prepare_restore(target, "passphrase-uji", env.db.schema)
    assert prepared.user_count() == 1
    backup.apply_restore(prepared, other, db2)
    db3 = Database(other / "aset_ga.db")
    assert db3.scalar("SELECT COUNT(*) FROM assets") == 1
    assert (other / "photos" / "a.jpg").read_bytes() == b"foto"
    assert db3.scalar("SELECT COUNT(*) FROM audit_logs WHERE summary = 'Backup data dibuat'") == 1
    db3.close()


def test_restore_versi_skema_berbeda_ditolak(env, tmp_path):
    import zipfile

    raw = tmp_path / "old.db"
    c = sqlite3.connect(raw)
    c.execute("CREATE TABLE t(a)")
    c.execute("PRAGMA user_version = 12")
    c.commit()
    c.close()
    assert file_user_version(raw) == 12
    z = tmp_path / "z.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(raw, backup.DB_ENTRY)
        zf.writestr("../jahat.txt", "x")
    enc = tmp_path / "old.gabak"
    with open(z, "rb") as src, open(enc, "wb") as out:
        security.encrypt_file(src, out, "passphrase-uji", iterations=10_000)
    with pytest.raises(AppError, match="versi lama"):
        backup.prepare_restore(enc, "passphrase-uji", env.db.schema)
    assert not (tmp_path / "jahat.txt").exists()


def test_backup_buatan_desktop_untuk_test_android_masih_cocok():
    """File uji di app/src/test/resources harus dibuat dari skema yang sama (jalankan tools/make_android_fixture.py)."""
    from pathlib import Path

    from asetga.core.db import RoomSchema

    fixture = Path(__file__).resolve().parents[2] / "app" / "src" / "test" / "resources" / "desktop-compat" / "desktop-backup.gabak"
    if not fixture.exists():
        pytest.skip("repo Android tidak tersedia")
    prepared = backup.prepare_restore(fixture, "passphrase-uji", RoomSchema.load())
    prepared.cleanup()


def test_kode_aset_otomatis_tanpa_prefix():
    assert calc.format_asset_code("", 2026, 1) == "2026-001"
    assert calc.format_asset_code("it", 2024, 7) == "IT-2024-007"  # kode lama tetap bisa dibaca
    assert calc.next_sequence("", 2026, ["2026-001", "2026-004", "IT-2026-009", "2025-010"]) == 5


def test_pengaturan_residu_default_dan_nama_perusahaan(env, loc):
    from asetga.core.settings import SettingsService

    s = SettingsService(env.db, env.session)
    s.set_company_name("  PT BCA Life  ")
    assert s.company_name() == "PT BCA Life"
    assert s.set_default_residual_percent("12,5") == 12.5
    assert env.db.setting("default_residual_percent") == "12.5"  # format sama dengan Android (Double.toString)
    with pytest.raises(AppError) as e:
        s.set_default_residual_percent("100")
    assert "residualPercent" in e.value.fields
    with pytest.raises(AppError):
        s.set_default_residual_percent("abc")
    # Residu default dipakai penyusutan kategori yang tidak mengatur residu sendiri.
    aid = env.assets.save(AssetInput(name="Laptop", category_id=env.category(), acquisition_date=dt.date(2024, 1, 15),
                                     acquisition_cost=10_000_000, location_id=loc), qr_same_as_code=True)
    assert env.assets.detail(aid).residual_percent == 12.5


def test_asuransi_polis_aset_upload_dan_hapus(env, loc, tmp_path):
    from asetga.core.excel import read_first_sheet
    from asetga.core.insurance import STATUS_ACTIVE, STATUS_EXPIRING, InsuranceService, PolicyInput, export_policy, write_template

    ins = InsuranceService(env.db, env.session, env.audit)
    t = env.masters.save_simple(MasterType.INSURANCE_TYPE, "", "All Risk")
    r = env.masters.save_contact(MasterType.INSURER, "", "PT Asuransi", None, None, None)
    with pytest.raises(AppError) as e:
        ins.save_policy(PolicyInput(policy_number=" ", start_date=dt.date(2026, 1, 1), end_date=dt.date(2025, 1, 1)))
    assert set(e.value.fields) == {"policyNumber", "typeId", "insurerId", "endDate"}
    pid = ins.save_policy(PolicyInput(policy_number="P-001", type_id=t, insurer_id=r, start_date=dt.date(2026, 1, 1),
                                      end_date=dt.date(2026, 12, 20), premium=1_000_000))
    assert ins.policy(pid).status == STATUS_EXPIRING  # 27/11/2026 → berakhir ≤30 hari
    assert ins.count_ending_within() == 1
    with pytest.raises(AppError):
        ins.save_policy(PolicyInput(policy_number="p-001", type_id=t, insurer_id=r, start_date=dt.date(2026, 1, 1), end_date=dt.date(2027, 1, 1)))
    base = dict(category_id=env.category(), acquisition_date=dt.date(2024, 1, 1), acquisition_cost=5_000_000, location_id=loc)
    a1 = env.assets.save(AssetInput(code="A-1", name="Laptop", **base), qr_same_as_code=True)
    a2 = env.assets.save(AssetInput(code="A-2", qr_code="QR-2", name="Printer", **base))
    wo = env.assets.save(AssetInput(code="A-3", name="Lama", status=WRITE_OFF_ID, disposal_date=dt.date(2025, 1, 1), **base),
                         qr_same_as_code=True)
    assert ins.add_assets(pid, [a1, wo]) == (1, 0)  # Write Off diabaikan
    assert "sudah ada" in ins.add_by_code(pid, "a-1")
    with pytest.raises(AppError):
        ins.add_by_code(pid, "A-3")
    # Upload: kode aset atau kode QR; nilai pertanggungan; baris bermasalah.
    p = ins.preview_import(pid, [["Kode Aset / Kode QR*", "Nilai Pertanggungan"], ["QR-2", "2.000.000"], ["A-1", "1.500.000"],
                                 ["A-3", ""], ["X-9", ""], ["qr-2", ""]])
    assert [x.code for x in p.valid] == ["QR-2", "A-1"] and len(p.invalid) == 3
    assert ins.commit_import(pid, p) == (1, 1)
    items = {i["assetId"]: i["sumInsured"] for i in ins.items(pid)}
    assert items == {a1: 1_500_000, a2: 2_000_000}
    pol = ins.policy(pid)
    assert pol.asset_count == 2 and pol.items_sum_insured == 3_500_000
    assert [x.policy_number for x in ins.policies_for_asset(a2)] == ["P-001"]
    ins.set_sum_insured(pid, a2, None)
    ins.remove_asset(pid, a1)
    out = tmp_path / "polis.xlsx"
    assert export_policy(ins, ins.policy(pid), out) == 1
    assert read_first_sheet(out)[0][:2] == ["Kode Aset / Kode QR*", "Nilai Pertanggungan"]
    write_template(tmp_path / "t.xlsx")
    # Hapus polis: khusus Admin; aset tetap ada.
    ins.delete_policy(pid)
    assert ins.policy(pid) is None and env.assets.get_row(a2) is not None
    assert ins.save_policy(PolicyInput(policy_number="P-002", type_id=t, insurer_id=r, start_date=dt.date(2026, 1, 1),
                                       end_date=dt.date(2027, 6, 30)))
    assert [x.status for x in ins.policies()] == [STATUS_ACTIVE]


def test_stock_opname_alur_lengkap(env, loc, tmp_path):
    from asetga.core.excel import read_first_sheet
    from asetga.core.models import AssetCondition
    from asetga.core.opname import OpnameService, write_report, write_template

    op = OpnameService(env.db, env.session, env.audit)
    with pytest.raises(AppError):
        op.create(" ", dt.date(2026, 11, 27))
    sid = op.create("Opname Q4", dt.date(2026, 11, 27))
    base = dict(category_id=env.category(), acquisition_date=dt.date(2024, 1, 1), acquisition_cost=1, location_id=loc)
    a1 = env.assets.save(AssetInput(code="A-1", name="Laptop", **base), qr_same_as_code=True)
    a2 = env.assets.save(AssetInput(code="A-2", qr_code="QR-2", name="Printer", **base))
    a3 = env.assets.save(AssetInput(code="A-3", name="Meja", **base), qr_same_as_code=True)
    wo = env.assets.save(AssetInput(code="A-9", name="Lama", status=WRITE_OFF_ID, disposal_date=dt.date(2025, 1, 1), **base),
                         qr_same_as_code=True)
    with pytest.raises(AppError):
        op.finish(sid)  # belum ada aset
    r = op.add_assets(sid, [a1, wo])
    assert (r.added, r.already, r.skipped_write_off) == (1, 0, 1)
    p = op.preview_import(sid, [["Kode Aset", "Nama"], ["QR-2", "x"], ["A-1", ""], ["A-9", ""], ["X", ""]])
    assert [x.code for x in p.valid] == ["QR-2", "A-1"] and len(p.invalid) == 2
    r = op.commit_import(sid, p)
    assert (r.added, r.already) == (1, 1)
    # Cek fisik: scan kode QR, ulang, di luar daftar, kode tak dikenal, Write Off.
    assert op.scan(sid, "qr-2").kind == "found"
    assert op.scan(sid, "A-2").kind == "already"
    assert op.scan(sid, "A-3").kind == "outside"
    assert op.scan(sid, "ZZZ").kind == "unknown"
    assert op.scan(sid, "zzz").kind == "unknown"  # tetap ditolak
    assert all(i["assetId"] for i in op.items(sid))  # kode bukan aset tidak masuk daftar
    with pytest.raises(AppError):
        op.scan(sid, "A-9")
    item1 = next(i for i in op.items(sid) if i["assetId"] == a1)
    op.update_item(sid, item1["id"], True, AssetCondition.RUSAK, "Layar retak")
    s = op.get(sid)
    assert (s.total, s.found, s.damaged, s.outside, s.found_percent) == (2, 2, 1, 1, 100)
    op.update_item(sid, item1["id"], False, None, "")
    assert op.get(sid).found == 1
    write_template(tmp_path / "t.xlsx")
    op.finish(sid, "Selesai tepat waktu")
    s = op.get(sid)
    assert s.is_finished and s.note == "Selesai tepat waktu"
    with pytest.raises(AppError):
        op.scan(sid, "A-1")  # sesi selesai tidak bisa diubah
    out = tmp_path / "lap.xlsx"
    write_report(op, s, out)
    assert read_first_sheet(out)[1] == ["Nama sesi", "Opname Q4"]
    # Hasil opname tidak mengubah data aset.
    assert env.assets.get_row(a1)["condition"] == "BAIK"
    op.delete(sid)
    assert op.get(sid) is None and op.sessions() == []


def test_nama_file_unduhan_foto_aset_adalah_kode_aset():
    from asetga.core.photos import download_name

    assert download_name("2026-001", ".jpg") == "2026-001.jpg"
    assert download_name("IT-2024-001", ".JPEG") == "IT-2024-001.jpeg"
    assert download_name("2026-002", "png") == "2026-002.png"
    assert download_name("2026-003", "") == "2026-003.jpg"
    # Karakter terlarang di nama file Windows/Android diganti "-".
    assert download_name('LT/02:A*?"<>|', ".jpg") == "LT-02-A-.jpg"
    assert download_name("  2026-004. ", ".jpg") == "2026-004.jpg"
    assert download_name("", ".jpg") == "foto-aset.jpg"
    assert download_name(None) == "foto-aset.jpg"


def test_teks_hak_cipta_susanto_mengikuti_tahun():
    import datetime as dt

    from asetga.core.about import copyright_text

    assert copyright_text(2026) == "© 2026 Susanto"
    assert copyright_text(2027) == "© 2027 Susanto"
    assert copyright_text() == f"© {dt.date.today().year} Susanto"
