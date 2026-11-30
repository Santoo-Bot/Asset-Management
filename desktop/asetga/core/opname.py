"""Stock opname aset. Aturan sama dengan OpnameRepositoryImpl Android:
buat sesi → tambah aset (pilih / upload Excel) → cek fisik (scan / tandai, kondisi fisik + catatan) → selesai & laporan Excel.
- Aset Write Off tidak ikut opname.
- Hasil scan aset di luar daftar dicatat "Di luar daftar"; kode tidak dikenal juga dicatat.
- Sesi selesai tidak bisa diubah. Hapus sesi: khusus Admin GA (permanen). Hasil opname tidak mengubah data aset."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field

from . import fmt
from .audit import AuditLog
from .db import Database, new_id
from .models import WRITE_OFF_ID, AppError, AssetCondition, AuditAction, AuditEntityType
from .session import Session

FIELD_NAME = "name"
MAX_IMPORT_ROWS = 10_000

FOUND = "DITEMUKAN"
NOT_FOUND = "TIDAK_DITEMUKAN"
OUTSIDE = "TAK_TERDAFTAR"

TEMPLATE_COL_CODE = "Kode Aset / Kode QR*"


def result_label(result: str, finished: bool) -> str:
    if result == FOUND:
        return "Ditemukan"
    if result == NOT_FOUND:
        return "Tidak ditemukan" if finished else "Belum dicek"
    return "Di luar daftar"


SESSION_SELECT = """
    SELECT s.id, s.name, s.opnameDate, s.startedAt, s.finishedAt, u.fullName AS startedBy, s.note,
           (SELECT COUNT(*) FROM audit_items i WHERE i.sessionId = s.id AND i.result != 'TAK_TERDAFTAR') AS total,
           (SELECT COUNT(*) FROM audit_items i WHERE i.sessionId = s.id AND i.result = 'DITEMUKAN') AS found,
           (SELECT COUNT(*) FROM audit_items i WHERE i.sessionId = s.id AND i.result = 'DITEMUKAN' AND i.condition = 'RUSAK') AS damaged,
           (SELECT COUNT(*) FROM audit_items i WHERE i.sessionId = s.id AND i.result = 'TAK_TERDAFTAR') AS outside
    FROM audit_sessions s LEFT JOIN users u ON u.id = s.startedByUserId
"""

ITEM_SELECT = """
    SELECT i.id, i.assetId, i.scannedCode, i.result, i.condition, i.note, i.scannedAt,
           a.code AS assetCode, a.name AS assetName, a.qrCode, c.name AS categoryName, l.name AS locationName,
           a.userLocationDetail AS userLocation, a.condition AS systemCondition
    FROM audit_items i
    LEFT JOIN assets a ON a.id = i.assetId
    LEFT JOIN categories c ON c.id = a.categoryId
    LEFT JOIN locations l ON l.id = a.locationId
    WHERE i.sessionId = ?
    ORDER BY CASE i.result WHEN 'TIDAK_DITEMUKAN' THEN 0 WHEN 'TAK_TERDAFTAR' THEN 1 ELSE 2 END, a.code, i.scannedCode
"""


@dataclass
class OpnameSession:
    id: str
    name: str
    date: _dt.date
    started_at: int
    finished_at: int | None
    started_by: str | None
    note: str | None
    total: int
    found: int
    damaged: int
    outside: int

    @property
    def not_found(self) -> int:
        return self.total - self.found

    @property
    def is_finished(self) -> bool:
        return self.finished_at is not None

    @property
    def found_percent(self) -> int:
        return 0 if self.total == 0 else self.found * 100 // self.total


@dataclass
class ImportRow:
    row_number: int
    code: str
    asset_id: str | None = None
    asset_label: str | None = None
    errors: list[str] = field(default_factory=list)
    already_in_session: bool = False

    @property
    def is_valid(self) -> bool:
        return not self.errors and self.asset_id is not None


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


@dataclass
class AddResult:
    added: int
    already: int
    skipped_write_off: int = 0

    def message(self) -> str:
        m = f"{self.added} aset ditambahkan"
        if self.already:
            m += f", {self.already} sudah ada di sesi"
        if self.skipped_write_off:
            m += f", {self.skipped_write_off} Write Off dilewati"
        return m


@dataclass
class ScanOutcome:
    """kind: found / already / outside / unknown / error."""
    kind: str
    code: str
    name: str = ""

    def message(self) -> str:
        return {
            "found": f"Ditemukan: {self.code} · {self.name}",
            "already": f"Sudah dicek: {self.code} · {self.name}",
            "outside": f"Di luar daftar: {self.code} · {self.name} (dicatat)",
            "unknown": f"Kode \"{self.code}\" tidak dikenal (dicatat di luar daftar)",
        }.get(self.kind, self.code)


def parse_import(sheet: list[list[str]]) -> tuple[list[ImportRow], str | None]:
    """Kolom kode dikenali dari judul yang mengandung "kode"; file export aset pun bisa langsung diunggah."""
    from .excel import normalize_header

    if not sheet:
        return [], "File kosong"
    header = [normalize_header(h) for h in sheet[0]]
    code_idx = next((i for i, h in enumerate(header) if "kode" in h), 0)
    seen: set[str] = set()
    rows: list[ImportRow] = []
    for n, cells in enumerate(sheet[1:], start=2):
        if all(not (c or "").strip() for c in cells):
            continue
        code = (cells[code_idx] if code_idx < len(cells) else "").strip()
        errors = []
        if not code:
            errors.append("Kode kosong")
        elif code.upper() in seen:
            errors.append(f"Kode {code} ganda di file")
        else:
            seen.add(code.upper())
        rows.append(ImportRow(n, code, errors=errors))
    if not rows:
        return rows, "Tidak ada baris data"
    return rows, None


class OpnameService:
    def __init__(self, db: Database, session: Session, audit: AuditLog):
        self.db = db
        self.session = session
        self.audit = audit

    # ------------------------------------------------------------ baca
    @staticmethod
    def _session(r) -> OpnameSession:
        return OpnameSession(r["id"], r["name"], fmt.from_epoch_day(r["opnameDate"]), r["startedAt"], r["finishedAt"], r["startedBy"],
                             r["note"], r["total"], r["found"], r["damaged"], r["outside"])

    def sessions(self) -> list[OpnameSession]:
        return [self._session(r) for r in self.db.q(SESSION_SELECT + " ORDER BY s.opnameDate DESC, s.startedAt DESC")]

    def get(self, session_id: str) -> OpnameSession | None:
        r = self.db.one(SESSION_SELECT + " WHERE s.id = ?", (session_id,))
        return self._session(r) if r else None

    def items(self, session_id: str):
        return self.db.q(ITEM_SELECT, (session_id,))

    def asset_ids(self, session_id: str) -> set[str]:
        return {r[0] for r in self.db.q("SELECT assetId FROM audit_items WHERE sessionId = ? AND assetId IS NOT NULL", (session_id,))}

    def _open(self, session_id: str) -> OpnameSession:
        s = self.get(session_id)
        if s is None:
            raise AppError("Sesi tidak ditemukan")
        if s.is_finished:
            raise AppError("Sesi sudah selesai dan tidak bisa diubah")
        return s

    # ------------------------------------------------------------ langkah 1: buat sesi
    def create(self, name: str, date: _dt.date, note: str | None = None) -> str:
        self.session.require(lambda r: r.can_edit_data)
        clean = (name or "").strip()
        if not clean:
            raise AppError("Nama sesi wajib diisi", {FIELD_NAME: "Wajib diisi"})
        now = fmt.now_ms()
        sid = new_id()
        u = self.session.user
        with self.db.tx():
            self.db.exec(
                "INSERT INTO audit_sessions (id, name, opnameDate, startedAt, finishedAt, startedByUserId, note, createdAt, updatedAt, "
                "deletedAt, syncState) VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, 'PENDING')",
                (sid, clean, fmt.to_epoch_day(date), now, u.id if u else None, (note or "").strip() or None, now, now),
            )
            self.audit.log(AuditEntityType.ASSET, sid, AuditAction.CREATE, f"Sesi stock opname \"{clean}\" ({fmt.date(date)}) dibuat")
        return sid

    # ------------------------------------------------------------ langkah 2: daftar aset
    def _add(self, session_id: str, asset_ids: list[str], source: str) -> AddResult:
        self.session.require(lambda r: r.can_edit_data)
        s = self._open(session_id)
        requested = list(dict.fromkeys(asset_ids))
        if not requested:
            return AddResult(0, 0)
        now = fmt.now_ms()
        added = already = eligible_count = 0
        with self.db.tx():
            existing = self.asset_ids(session_id)
            for aid in requested:
                a = self.db.one("SELECT id, code FROM assets WHERE id = ? AND status != ?", (aid, WRITE_OFF_ID))
                if a is None:
                    continue
                eligible_count += 1
                if a["id"] in existing:
                    already += 1
                    continue
                self.db.exec(
                    "INSERT INTO audit_items (id, sessionId, assetId, scannedCode, result, scannedAt, createdAt, updatedAt, syncState, "
                    "condition, note) VALUES (?, ?, ?, ?, 'TIDAK_DITEMUKAN', NULL, ?, ?, 'PENDING', NULL, NULL)",
                    (new_id(), session_id, a["id"], a["code"], now, now),
                )
                existing.add(a["id"])
                added += 1
            if added:
                self.audit.log(AuditEntityType.ASSET, session_id, AuditAction.UPDATE,
                               f"{added} aset ditambahkan ke sesi opname \"{s.name}\" ({source})")
        return AddResult(added, already, len(requested) - eligible_count)

    def add_assets(self, session_id: str, asset_ids: list[str]) -> AddResult:
        return self._add(session_id, asset_ids, "dipilih manual")

    def preview_import(self, session_id: str, sheet: list[list[str]]) -> ImportPreview:
        rows, error = parse_import(sheet)
        if error:
            return ImportPreview([], error)
        if len(rows) > MAX_IMPORT_ROWS:
            return ImportPreview([], f"Maksimal {fmt.number(MAX_IMPORT_ROWS)} baris per upload")
        existing = self.asset_ids(session_id)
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
                r.already_in_session = a["id"] in existing
        return ImportPreview(rows)

    def commit_import(self, session_id: str, preview: ImportPreview) -> AddResult:
        return self._add(session_id, [r.asset_id for r in preview.valid], "upload Excel")

    def remove_item(self, session_id: str, item_id: str) -> None:
        self.session.require(lambda r: r.can_edit_data)
        self._open(session_id)
        if not self.db.exec("DELETE FROM audit_items WHERE sessionId = ? AND id = ?", (session_id, item_id)):
            raise AppError("Aset tidak ada di sesi ini")

    # ------------------------------------------------------------ langkah 3: cek fisik
    def scan(self, session_id: str, code: str) -> ScanOutcome:
        self.session.require(lambda r: r.can_edit_data, "Anda tidak memiliki akses")
        self._open(session_id)
        clean = (code or "").strip()
        if not clean:
            raise AppError("Kode kosong")
        a = self.db.one("SELECT * FROM assets WHERE code = ? COLLATE NOCASE OR qrCode = ? COLLATE NOCASE LIMIT 1", (clean, clean))
        if a is not None and a["status"] == WRITE_OFF_ID:
            raise AppError(f"{a['code']} berstatus Write Off dan tidak ikut opname")
        now = fmt.now_ms()
        with self.db.tx():
            if a is not None:
                item = self.db.one("SELECT * FROM audit_items WHERE sessionId = ? AND assetId = ? LIMIT 1", (session_id, a["id"]))
                if item is None:
                    self.db.exec(
                        "INSERT INTO audit_items (id, sessionId, assetId, scannedCode, result, scannedAt, createdAt, updatedAt, syncState, "
                        "condition, note) VALUES (?, ?, ?, ?, 'TAK_TERDAFTAR', ?, ?, ?, 'PENDING', ?, NULL)",
                        (new_id(), session_id, a["id"], a["code"], now, now, now, a["condition"]),
                    )
                    return ScanOutcome("outside", a["code"], a["name"])
                if item["result"] == NOT_FOUND:
                    self.db.exec("UPDATE audit_items SET result = 'DITEMUKAN', condition = ?, scannedAt = ?, updatedAt = ?, "
                                 "syncState = 'PENDING' WHERE id = ?", (a["condition"], now, now, item["id"]))
                    return ScanOutcome("found", a["code"], a["name"])
                return ScanOutcome("already", a["code"], a["name"])
            if self.db.one("SELECT id FROM audit_items WHERE sessionId = ? AND assetId IS NULL AND scannedCode = ? COLLATE NOCASE LIMIT 1",
                           (session_id, clean)):
                return ScanOutcome("already", clean, "Kode tidak dikenal")
            self.db.exec(
                "INSERT INTO audit_items (id, sessionId, assetId, scannedCode, result, scannedAt, createdAt, updatedAt, syncState, "
                "condition, note) VALUES (?, ?, NULL, ?, 'TAK_TERDAFTAR', ?, ?, ?, 'PENDING', NULL, NULL)",
                (new_id(), session_id, clean, now, now, now),
            )
            return ScanOutcome("unknown", clean)

    def update_item(self, session_id: str, item_id: str, found: bool, condition: AssetCondition | None, note: str | None) -> None:
        self.session.require(lambda r: r.can_edit_data)
        self._open(session_id)
        item = self.db.one("SELECT * FROM audit_items WHERE id = ? AND sessionId = ?", (item_id, session_id))
        if item is None:
            raise AppError("Aset tidak ada di sesi ini")
        now = fmt.now_ms()
        clean_note = (note or "").strip() or None
        cond = condition.name if condition else None
        with self.db.tx():
            if item["result"] == OUTSIDE:  # hasil scan di luar daftar: hasil tetap, hanya kondisi & catatan
                self.db.exec("UPDATE audit_items SET condition = ?, note = ?, updatedAt = ?, syncState = 'PENDING' WHERE id = ?",
                             (cond or item["condition"], clean_note, now, item_id))
            elif found:
                if cond is None and item["assetId"]:
                    cond = self.db.scalar("SELECT condition FROM assets WHERE id = ?", (item["assetId"],))
                self.db.exec("UPDATE audit_items SET result = 'DITEMUKAN', condition = ?, note = ?, scannedAt = ?, updatedAt = ?, "
                             "syncState = 'PENDING' WHERE id = ?", (cond, clean_note, item["scannedAt"] or now, now, item_id))
            else:
                self.db.exec("UPDATE audit_items SET result = 'TIDAK_DITEMUKAN', condition = NULL, note = ?, scannedAt = NULL, "
                             "updatedAt = ?, syncState = 'PENDING' WHERE id = ?", (clean_note, now, item_id))

    # ------------------------------------------------------------ langkah 4: selesai
    def finish(self, session_id: str, note: str = "") -> None:
        self.session.require(lambda r: r.can_edit_data)
        s = self._open(session_id)
        if s.total == 0:
            raise AppError("Tambahkan aset ke sesi terlebih dahulu")
        now = fmt.now_ms()
        with self.db.tx():
            self.db.exec("UPDATE audit_sessions SET finishedAt = ?, note = ?, updatedAt = ?, syncState = 'PENDING' WHERE id = ?",
                         (now, (note or "").strip() or s.note, now, session_id))
            self.audit.log(AuditEntityType.ASSET, session_id, AuditAction.UPDATE,
                           f"Stock opname \"{s.name}\" selesai: {s.found}/{s.total} ditemukan, {s.total - s.found} tidak ditemukan, "
                           f"{s.outside} di luar daftar")

    def delete(self, session_id: str) -> None:
        self.session.require(lambda r: r.can_manage_master)
        s = self.get(session_id)
        if s is None:
            raise AppError("Sesi tidak ditemukan")
        with self.db.tx():
            self.db.exec("DELETE FROM audit_items WHERE sessionId = ?", (session_id,))
            self.db.exec("DELETE FROM audit_sessions WHERE id = ?", (session_id,))
            self.audit.log(AuditEntityType.ASSET, session_id, AuditAction.DELETE, f"Sesi stock opname \"{s.name}\" dihapus ({s.total} aset)")


# ---------------------------------------------------------------- file Excel
def write_template(path) -> None:
    from openpyxl import Workbook

    from .excel import _write_sheet

    wb = Workbook()
    _write_sheet(wb, "Aset Opname", [TEMPLATE_COL_CODE], [["2026-001"], ["QR-STIKER-0007"]], [28], first=True)
    _write_sheet(wb, "Petunjuk", ["Petunjuk"], [[t] for t in (
        "Isi satu kode per baris: kode aset ATAU kode QR (keduanya dikenali).",
        "File export aset juga bisa langsung diunggah; kolom Kode Aset dipakai, kolom lain diabaikan.",
        "Aset yang sudah ada di sesi tidak digandakan.",
        "Aset berstatus Write Off atau kode yang tidak dikenal ditampilkan sebagai baris bermasalah.",
        "Hapus baris contoh sebelum mengunggah.",
    )], [100])
    wb.save(path)


REPORT_HEADERS = ["No", "Kode Aset", "Kode QR", "Nama Aset", "Kategori", "Lokasi Tercatat", "Pengguna / Detail Lokasi",
                  "Hasil", "Kondisi Fisik", "Kondisi di Sistem", "Catatan", "Waktu Cek"]
REPORT_WIDTHS = [6, 18, 18, 30, 16, 20, 24, 16, 14, 16, 30, 18]


def write_report(svc: OpnameService, s: OpnameSession, path) -> None:
    """Laporan hasil opname: ringkasan + seluruh hasil + tindak lanjut (sama dengan laporan Android)."""
    from openpyxl import Workbook

    from .excel import _write_sheet

    items = list(svc.items(s.id))
    cond = lambda c: AssetCondition[c].label if c else ""  # noqa: E731

    def rows(lst):
        return [[i + 1, it["assetCode"] if it["assetId"] else "", it["qrCode"] or ("" if it["assetId"] else it["scannedCode"]),
                 it["assetName"] or "Kode tidak dikenal", it["categoryName"] or "", it["locationName"] or "", it["userLocation"] or "",
                 result_label(it["result"], s.is_finished), cond(it["condition"]), cond(it["systemCondition"]), it["note"] or "",
                 fmt.date_time(it["scannedAt"]) if it["scannedAt"] else ""] for i, it in enumerate(lst)]

    not_found = [it for it in items if it["result"] == NOT_FOUND]
    damaged = [it for it in items if it["result"] == FOUND and it["condition"] == "RUSAK"]
    outside = [it for it in items if it["result"] == OUTSIDE]
    wb = Workbook()
    _write_sheet(wb, "Ringkasan", ["Keterangan", "Nilai"], [
        ["Nama sesi", s.name], ["Tanggal opname", fmt.date(s.date)], ["Dibuat oleh", s.started_by or "-"],
        ["Status", f"Selesai {fmt.date_time(s.finished_at)}" if s.is_finished else "Berjalan (laporan sementara)"],
        ["Jumlah aset diperiksa", str(s.total)], ["Ditemukan", f"{s.found} ({s.found_percent}%)"],
        ["  · kondisi Baik", str(s.found - s.damaged)], ["  · kondisi Rusak", str(s.damaged)],
        ["Tidak ditemukan" if s.is_finished else "Belum dicek", str(s.not_found)], ["Di luar daftar (hasil scan)", str(s.outside)],
        ["Catatan", s.note or "-"], ["Dibuat", fmt.date_time(fmt.now_ms())],
    ], [32, 48], first=True)
    _write_sheet(wb, "Hasil Opname", REPORT_HEADERS, rows(items), REPORT_WIDTHS)
    _write_sheet(wb, "Tidak Ditemukan" if s.is_finished else "Belum Dicek", REPORT_HEADERS, rows(not_found), REPORT_WIDTHS)
    _write_sheet(wb, "Kondisi Rusak", REPORT_HEADERS, rows(damaged), REPORT_WIDTHS)
    _write_sheet(wb, "Di Luar Daftar", REPORT_HEADERS, rows(outside), REPORT_WIDTHS)
    wb.save(path)
