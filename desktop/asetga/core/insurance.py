"""Asuransi: polis dan aset yang ditanggung. Aturan sama dengan InsuranceRepositoryImpl Android:
- Tambah/ubah polis & aset polis: Staf GA ke atas; hapus polis: khusus Admin GA (permanen, aset tidak ikut terhapus).
- Aset Write Off tidak bisa ditambahkan ke polis.
- Aset yang sudah ada di polis tidak digandakan; nilai pertanggungannya diperbarui bila diisi di file.
- Setiap perubahan dicatat di audit log dalam transaksi yang sama."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

from .permissions import Access, Module
from . import fmt
from .audit import AuditLog, ChangeSet
from .db import Database, new_id
from .models import WRITE_OFF_ID, AppError, AuditAction, AuditEntityType
from .session import Session

FIELD_NUMBER = "policyNumber"
FIELD_TYPE = "typeId"
FIELD_INSURER = "insurerId"
FIELD_START = "startDate"
FIELD_END = "endDate"
FIELD_PREMIUM = "premium"

EXPIRING_DAYS = 30
MAX_IMPORT_ROWS = 10_000

TEMPLATE_COL_CODE = "Kode Aset / Kode QR*"
TEMPLATE_COL_SUM = "Nilai Pertanggungan"
TEMPLATE_HEADERS = [TEMPLATE_COL_CODE, TEMPLATE_COL_SUM]

STATUS_NOT_STARTED = "Belum mulai"
STATUS_ACTIVE = "Aktif"
STATUS_EXPIRING = "Segera berakhir"
STATUS_EXPIRED = "Berakhir"


def policy_status(start: _dt.date, end: _dt.date, today: _dt.date) -> str:
    if end < today:
        return STATUS_EXPIRED
    if start > today:
        return STATUS_NOT_STARTED
    if (end - today).days <= EXPIRING_DAYS:
        return STATUS_EXPIRING
    return STATUS_ACTIVE


POLICY_SELECT = """
    SELECT p.id, p.policyNumber, p.typeId, t.name AS typeName, p.insurerId, r.name AS insurerName, p.startDate, p.endDate,
           p.premium, p.sumInsured, p.notes,
           (SELECT COUNT(*) FROM insurance_items i JOIN assets a ON a.id = i.assetId WHERE i.policyId = p.id AND a.deletedAt IS NULL) AS itemCount,
           (SELECT COALESCE(SUM(i.sumInsured), 0) FROM insurance_items i JOIN assets a ON a.id = i.assetId
              WHERE i.policyId = p.id AND a.deletedAt IS NULL) AS itemsSumInsured,
           (SELECT COALESCE(SUM(a.acquisitionCost), 0) FROM insurance_items i JOIN assets a ON a.id = i.assetId
              WHERE i.policyId = p.id AND a.deletedAt IS NULL) AS itemsAcquisitionCost
    FROM insurance_policies p
    JOIN insurance_types t ON t.id = p.typeId
    JOIN insurers r ON r.id = p.insurerId
"""

ITEM_SELECT = """
    SELECT i.id AS itemId, a.id AS assetId, a.code, a.qrCode, a.name, c.name AS categoryName, l.name AS locationName,
           a.status, a.acquisitionCost, i.sumInsured
    FROM insurance_items i
    JOIN assets a ON a.id = i.assetId
    JOIN categories c ON c.id = a.categoryId
    JOIN locations l ON l.id = a.locationId
"""


@dataclass
class Policy:
    id: str
    policy_number: str
    type_id: str
    type_name: str
    insurer_id: str
    insurer_name: str
    start_date: _dt.date
    end_date: _dt.date
    premium: int | None
    sum_insured: int | None
    notes: str | None
    asset_count: int
    items_sum_insured: int
    items_acquisition_cost: int
    status: str
    days_left: int


@dataclass
class PolicyInput:
    id: str | None = None
    policy_number: str = ""
    type_id: str | None = None
    insurer_id: str | None = None
    start_date: _dt.date | None = None
    end_date: _dt.date | None = None
    premium: int | None = None
    sum_insured: int | None = None
    notes: str = ""


@dataclass
class ImportRow:
    row_number: int
    code: str
    sum_insured: int | None
    asset_id: str | None = None
    asset_label: str | None = None
    errors: list[str] = field(default_factory=list)
    already_in_policy: bool = False

    @property
    def is_valid(self) -> bool:
        return self.asset_id is not None and not self.errors


@dataclass
class ImportPreview:
    rows: list[ImportRow]
    header_error: str | None = None

    @property
    def valid(self) -> list[ImportRow]:
        return [r for r in self.rows if r.is_valid]

    @property
    def invalid(self) -> list[ImportRow]:
        return [r for r in self.rows if not r.is_valid]


def validate_policy(inp: PolicyInput) -> dict[str, str]:
    e: dict[str, str] = {}
    number = inp.policy_number.strip()
    if not number:
        e[FIELD_NUMBER] = "Nomor polis wajib diisi"
    elif len(number) > 60:
        e[FIELD_NUMBER] = "Maksimal 60 karakter"
    if inp.type_id is None:
        e[FIELD_TYPE] = "Pilih tipe asuransi"
    if inp.insurer_id is None:
        e[FIELD_INSURER] = "Pilih perusahaan asuransi"
    if inp.start_date is None:
        e[FIELD_START] = "Tanggal mulai wajib diisi"
    if inp.end_date is None:
        e[FIELD_END] = "Tanggal berakhir wajib diisi"
    elif inp.start_date is not None and inp.end_date < inp.start_date:
        e[FIELD_END] = "Tanggal berakhir sebelum tanggal mulai"
    if inp.premium is not None and inp.premium < 0:
        e[FIELD_PREMIUM] = "Premi tidak valid"
    return e


def parse_import(sheet: list[list[str]]) -> tuple[list[ImportRow], str | None]:
    """Kolom kode dikenali dari judul yang mengandung "kode"; bila tidak ada, kolom pertama. Sama dengan Android."""
    from .excel import normalize_header, parse_money

    if not sheet:
        return [], "File kosong"
    header = [normalize_header(h) for h in sheet[0]]
    code_idx = next((i for i, h in enumerate(header) if "kode" in h), 0)
    sum_idx = next((i for i, h in enumerate(header) if "pertanggungan" in h or "nilai" in h), -1)
    seen: set[str] = set()
    rows: list[ImportRow] = []
    for n, cells in enumerate(sheet[1:], start=2):
        if all(not (c or "").strip() for c in cells):
            continue
        code = (cells[code_idx] if code_idx < len(cells) else "").strip()
        raw = (cells[sum_idx] if 0 <= sum_idx < len(cells) else "").strip()
        value = parse_money(raw) if raw else None
        errors = []
        if not code:
            errors.append("Kode kosong")
        elif code.upper() in seen:
            errors.append(f"Kode {code} ganda di file")
        else:
            seen.add(code.upper())
        if raw and (value is None or value < 0):
            errors.append(f"Nilai pertanggungan \"{raw}\" tidak valid")
        rows.append(ImportRow(n, code, value, errors=errors))
    return rows, None


class InsuranceService:
    def __init__(self, db: Database, session: Session, audit: AuditLog):
        self.db = db
        self.session = session
        self.audit = audit

    # ------------------------------------------------------------ baca
    def _policy(self, r, today: _dt.date | None = None) -> Policy:
        today = today or fmt.today()
        start, end = fmt.from_epoch_day(r["startDate"]), fmt.from_epoch_day(r["endDate"])
        return Policy(r["id"], r["policyNumber"], r["typeId"], r["typeName"], r["insurerId"], r["insurerName"], start, end,
                      r["premium"], r["sumInsured"], r["notes"], r["itemCount"], r["itemsSumInsured"], r["itemsAcquisitionCost"],
                      policy_status(start, end, today), (end - today).days)

    def policies(self) -> list[Policy]:
        return [self._policy(r) for r in self.db.q(POLICY_SELECT + " WHERE p.deletedAt IS NULL ORDER BY p.endDate ASC, p.policyNumber")]

    def policy(self, policy_id: str) -> Policy | None:
        r = self.db.one(POLICY_SELECT + " WHERE p.id = ? AND p.deletedAt IS NULL", (policy_id,))
        return self._policy(r) if r else None

    def policies_for_asset(self, asset_id: str) -> list[Policy]:
        return [self._policy(r) for r in self.db.q(
            POLICY_SELECT + " WHERE p.deletedAt IS NULL AND p.id IN (SELECT i.policyId FROM insurance_items i WHERE i.assetId = ?) "
            "ORDER BY p.endDate DESC", (asset_id,))]

    def items(self, policy_id: str):
        return self.db.q(ITEM_SELECT + " WHERE i.policyId = ? AND a.deletedAt IS NULL ORDER BY a.code", (policy_id,))

    def asset_ids(self, policy_id: str) -> set[str]:
        return {r[0] for r in self.db.q("SELECT assetId FROM insurance_items WHERE policyId = ?", (policy_id,))}

    def count_ending_within(self, days: int = EXPIRING_DAYS) -> int:
        today = fmt.today()
        return self.db.scalar(
            "SELECT COUNT(*) FROM insurance_policies WHERE deletedAt IS NULL AND endDate BETWEEN ? AND ?",
            (fmt.to_epoch_day(today), fmt.to_epoch_day(today + _dt.timedelta(days=days))),
        ) or 0

    def policy_input(self, policy_id: str) -> PolicyInput | None:
        r = self.db.one("SELECT * FROM insurance_policies WHERE id = ? AND deletedAt IS NULL", (policy_id,))
        if r is None:
            return None
        return PolicyInput(r["id"], r["policyNumber"], r["typeId"], r["insurerId"], fmt.from_epoch_day(r["startDate"]),
                           fmt.from_epoch_day(r["endDate"]), r["premium"], r["sumInsured"], r["notes"] or "")

    # ------------------------------------------------------------ polis
    def save_policy(self, inp: PolicyInput) -> str:
        self.session.require(Module.INSURANCE, Access.UPDATE if inp.id else Access.CREATE)
        errors = validate_policy(inp)
        number = inp.policy_number.strip()
        if FIELD_NUMBER not in errors and self.db.scalar(
            "SELECT COUNT(*) FROM insurance_policies WHERE policyNumber = ? COLLATE NOCASE AND id != ? AND deletedAt IS NULL",
            (number, inp.id or ""),
        ):
            errors[FIELD_NUMBER] = "Nomor polis sudah dipakai"
        if errors:
            raise AppError("Periksa kembali isian", errors)
        type_name = self.db.scalar("SELECT name FROM insurance_types WHERE id = ?", (inp.type_id,))
        if type_name is None:
            raise AppError("Tipe asuransi tidak ditemukan")
        insurer_name = self.db.scalar("SELECT name FROM insurers WHERE id = ?", (inp.insurer_id,))
        if insurer_name is None:
            raise AppError("Perusahaan asuransi tidak ditemukan")
        now = fmt.now_ms()
        notes = (inp.notes or "").strip() or None
        old = self.db.one("SELECT * FROM insurance_policies WHERE id = ?", (inp.id,)) if inp.id else None
        pid = old["id"] if old else new_id()
        with self.db.tx():
            if old is None:
                self.db.exec(
                    "INSERT INTO insurance_policies (id, policyNumber, typeId, insurerId, startDate, endDate, premium, sumInsured, notes, "
                    "createdAt, updatedAt, deletedAt, syncState) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 'PENDING')",
                    (pid, number, inp.type_id, inp.insurer_id, fmt.to_epoch_day(inp.start_date), fmt.to_epoch_day(inp.end_date),
                     inp.premium, inp.sum_insured, notes, now, now),
                )
                self.audit.log(AuditEntityType.INSURANCE, pid, AuditAction.CREATE, f"Polis {number} ({type_name}, {insurer_name}) dibuat")
            else:
                self.db.exec(
                    "UPDATE insurance_policies SET policyNumber = ?, typeId = ?, insurerId = ?, startDate = ?, endDate = ?, premium = ?, "
                    "sumInsured = ?, notes = ?, updatedAt = ?, syncState = 'PENDING' WHERE id = ?",
                    (number, inp.type_id, inp.insurer_id, fmt.to_epoch_day(inp.start_date), fmt.to_epoch_day(inp.end_date),
                     inp.premium, inp.sum_insured, notes, now, pid),
                )
                rp = lambda v: fmt.rupiah(v) if v is not None else None  # noqa: E731
                ch = (ChangeSet()
                      .field("Nomor polis", old["policyNumber"], number)
                      .field("Tipe", self.db.scalar("SELECT name FROM insurance_types WHERE id = ?", (old["typeId"],)), type_name)
                      .field("Perusahaan", self.db.scalar("SELECT name FROM insurers WHERE id = ?", (old["insurerId"],)), insurer_name)
                      .field("Mulai", fmt.date(fmt.from_epoch_day(old["startDate"])), fmt.date(inp.start_date))
                      .field("Berakhir", fmt.date(fmt.from_epoch_day(old["endDate"])), fmt.date(inp.end_date))
                      .field("Premi", rp(old["premium"]), rp(inp.premium))
                      .field("Nilai pertanggungan", rp(old["sumInsured"]), rp(inp.sum_insured))
                      .field("Catatan", old["notes"], notes))
                if ch:
                    self.audit.log(AuditEntityType.INSURANCE, pid, AuditAction.UPDATE, f"Polis {number} diubah", ch)
        return pid

    def delete_policy(self, policy_id: str) -> None:
        self.session.require(Module.INSURANCE, Access.DELETE, "Anda tidak memiliki akses untuk menghapus polis")
        p = self.db.one("SELECT * FROM insurance_policies WHERE id = ?", (policy_id,))
        if p is None:
            raise AppError("Polis tidak ditemukan")
        with self.db.tx():
            self.db.exec("DELETE FROM insurance_items WHERE policyId = ?", (policy_id,))
            self.db.exec("DELETE FROM insurance_policies WHERE id = ?", (policy_id,))
            self.audit.log(AuditEntityType.INSURANCE, policy_id, AuditAction.DELETE, f"Polis {p['policyNumber']} dihapus permanen")

    # ------------------------------------------------------------ aset polis
    def _add(self, policy_id: str, items: dict[str, int | None], source: str) -> tuple[int, int]:
        self.session.require(Module.INSURANCE, Access.UPDATE)
        policy = self.db.one("SELECT * FROM insurance_policies WHERE id = ? AND deletedAt IS NULL", (policy_id,))
        if policy is None:
            raise AppError("Polis tidak ditemukan")
        if not items:
            return 0, 0
        now = fmt.now_ms()
        added = 0
        with self.db.tx():
            for asset_id, value in items.items():
                n = self.db.exec(
                    "INSERT OR IGNORE INTO insurance_items (id, policyId, assetId, sumInsured, createdAt, updatedAt, syncState) "
                    "VALUES (?, ?, ?, ?, ?, ?, 'PENDING')",
                    (new_id(), policy_id, asset_id, value, now, now),
                )
                if n:
                    added += 1
                elif value is not None:
                    # Sudah ada di polis: perbarui nilai pertanggungan bila diisi.
                    self.db.exec("UPDATE insurance_items SET sumInsured = ?, updatedAt = ?, syncState = 'PENDING' "
                                 "WHERE policyId = ? AND assetId = ?", (value, now, policy_id, asset_id))
            if added:
                self.audit.log(AuditEntityType.INSURANCE, policy_id, AuditAction.UPDATE,
                               f"{added} aset ditambahkan ke polis {policy['policyNumber']} ({source})")
        return added, len(items) - added

    def add_assets(self, policy_id: str, asset_ids: list[str]) -> tuple[int, int]:
        """Tambah aset pilihan (Write Off diabaikan). Hasil: (ditambahkan, sudah ada)."""
        eligible = []
        for aid in dict.fromkeys(asset_ids):
            st = self.db.scalar("SELECT status FROM assets WHERE id = ?", (aid,))
            if st is not None and st != WRITE_OFF_ID:
                eligible.append(aid)
        return self._add(policy_id, {a: None for a in eligible}, "manual")

    def add_by_code(self, policy_id: str, code: str) -> str:
        """Tambah dari hasil scan (kode aset atau kode QR). Hasil: pesan singkat."""
        a = self.db.one("SELECT * FROM assets WHERE code = ? COLLATE NOCASE OR qrCode = ? COLLATE NOCASE LIMIT 1",
                        (code.strip(), code.strip()))
        if a is None:
            raise AppError(f"Kode \"{code.strip()}\" tidak terdaftar sebagai aset")
        if a["status"] == WRITE_OFF_ID:
            raise AppError(f"{a['code']} berstatus Write Off")
        added, _ = self._add(policy_id, {a["id"]: None}, "scan")
        return f"{a['code']} {a['name']} ditambahkan" if added else f"{a['code']} sudah ada di polis ini"

    def remove_asset(self, policy_id: str, asset_id: str) -> None:
        self.session.require(Module.INSURANCE, Access.UPDATE)
        policy = self.db.one("SELECT * FROM insurance_policies WHERE id = ?", (policy_id,))
        if policy is None:
            raise AppError("Polis tidak ditemukan")
        code = self.db.scalar("SELECT code FROM assets WHERE id = ?", (asset_id,)) or asset_id
        with self.db.tx():
            n = self.db.exec("DELETE FROM insurance_items WHERE policyId = ? AND assetId = ?", (policy_id, asset_id))
            if n:
                self.audit.log(AuditEntityType.INSURANCE, policy_id, AuditAction.UPDATE,
                               f"{code} dikeluarkan dari polis {policy['policyNumber']}")
        if not n:
            raise AppError("Aset tidak ada di polis")

    def set_sum_insured(self, policy_id: str, asset_id: str, value: int | None) -> None:
        self.session.require(Module.INSURANCE, Access.UPDATE)
        if value is not None and value < 0:
            raise AppError("Nilai tidak valid")
        old = self.db.one(ITEM_SELECT + " WHERE i.policyId = ? AND i.assetId = ?", (policy_id, asset_id))
        if old is None:
            raise AppError("Aset tidak ada di polis")
        number = self.db.scalar("SELECT policyNumber FROM insurance_policies WHERE id = ?", (policy_id,))
        rp = lambda v: fmt.rupiah(v) if v is not None else None  # noqa: E731
        with self.db.tx():
            self.db.exec("UPDATE insurance_items SET sumInsured = ?, updatedAt = ?, syncState = 'PENDING' WHERE policyId = ? AND assetId = ?",
                         (value, fmt.now_ms(), policy_id, asset_id))
            self.audit.log(AuditEntityType.INSURANCE, policy_id, AuditAction.UPDATE,
                           f"Nilai pertanggungan {old['code']} di polis {number}",
                           ChangeSet().field(f"Nilai pertanggungan {old['code']}", rp(old["sumInsured"]), rp(value)))

    # ------------------------------------------------------------ upload Excel
    def preview_import(self, policy_id: str, sheet: list[list[str]]) -> ImportPreview:
        rows, error = parse_import(sheet)
        if error:
            return ImportPreview([], error)
        if len(rows) > MAX_IMPORT_ROWS:
            return ImportPreview([], f"Maksimal {fmt.number(MAX_IMPORT_ROWS)} baris per upload")
        existing = self.asset_ids(policy_id)
        seen: set[str] = set()
        for r in rows:
            if r.errors:
                continue
            a = self.db.one("SELECT * FROM assets WHERE code = ? COLLATE NOCASE OR qrCode = ? COLLATE NOCASE LIMIT 1", (r.code, r.code))
            if a is None:
                r.errors.append(f"Kode \"{r.code}\" tidak terdaftar sebagai aset atau kode QR")
            elif a["status"] == WRITE_OFF_ID:
                r.errors.append(f"{a['code']} berstatus Write Off")
            elif a["id"] in seen:
                r.errors.append(f"{a['code']} muncul lebih dari sekali (kode aset & kode QR)")
            if a is not None:
                seen.add(a["id"])
                r.asset_id = a["id"]
                r.asset_label = f"{a['code']} · {a['name']}"
                r.already_in_policy = a["id"] in existing
        return ImportPreview(rows)

    def commit_import(self, policy_id: str, preview: ImportPreview) -> tuple[int, int]:
        return self._add(policy_id, {r.asset_id: r.sum_insured for r in preview.valid}, "upload Excel")


# ---------------------------------------------------------------- file Excel
def write_template(path) -> None:
    from openpyxl import Workbook

    from .excel import _write_sheet

    wb = Workbook()
    _write_sheet(wb, "Aset Diasuransikan", TEMPLATE_HEADERS, [["2026-001", 15_000_000], ["QR-STIKER-0007", ""]], [28, 22], first=True)
    _write_sheet(wb, "Petunjuk", ["Petunjuk"], [[t] for t in (
        "Isi satu kode per baris: kode aset ATAU kode QR (keduanya dikenali).",
        "Nilai Pertanggungan boleh dikosongkan; isi angka tanpa titik atau dengan format 15.000.000.",
        "Aset yang sudah ada di polis tidak digandakan; nilai pertanggungannya diperbarui bila diisi.",
        "Aset berstatus Write Off atau kode yang tidak dikenal akan ditampilkan sebagai baris bermasalah.",
        "Hapus baris contoh sebelum mengunggah.",
    )], [100])
    wb.save(path)


def export_policy(svc: InsuranceService, policy: Policy, path) -> int:
    """Lembar pertama memakai format template sehingga bisa diunggah ulang (sama dengan Android)."""
    from openpyxl import Workbook

    from .excel import _write_sheet

    names = {r["id"]: r["name"] for r in svc.db.q("SELECT id, name FROM asset_statuses")}
    items = svc.items(policy.id)
    wb = Workbook()
    _write_sheet(wb, "Aset Diasuransikan",
                 TEMPLATE_HEADERS + ["Nama Aset", "Kode Aset", "Kode QR", "Kategori", "Lokasi", "Status", "Harga Perolehan"],
                 [[a["code"], a["sumInsured"] if a["sumInsured"] is not None else "", a["name"], a["code"], a["qrCode"] or a["code"],
                   a["categoryName"], a["locationName"], names.get(a["status"], a["status"]), a["acquisitionCost"]] for a in items],
                 first=True)
    rp = lambda v: fmt.rupiah(v) if v is not None else "-"  # noqa: E731
    _write_sheet(wb, "Polis", ["Keterangan", "Nilai"], [
        ["Nomor polis", policy.policy_number], ["Tipe", policy.type_name], ["Perusahaan", policy.insurer_name],
        ["Mulai", fmt.date(policy.start_date)], ["Berakhir", fmt.date(policy.end_date)], ["Status", policy.status],
        ["Premi", rp(policy.premium)], ["Nilai pertanggungan polis", rp(policy.sum_insured)],
        ["Jumlah aset", str(policy.asset_count)], ["Total nilai pertanggungan aset", fmt.rupiah(policy.items_sum_insured)],
        ["Total harga perolehan aset", fmt.rupiah(policy.items_acquisition_cost)], ["Catatan", policy.notes or "-"],
    ], [32, 40])
    wb.save(path)
    return len(items)
