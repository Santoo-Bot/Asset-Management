"""Pengaturan aplikasi yang disimpan di database (tabel app_settings, kunci sama dengan Android SettingKeys).
Ikut ter-backup sehingga sama di HP dan laptop."""

from __future__ import annotations

from .permissions import Access, Module
from . import fmt
from .models import AppError
from .session import Session

KEY_DEFAULT_RESIDUAL = "default_residual_percent"
KEY_COMPANY_NAME = "company_name"
FIELD_RESIDUAL = "residualPercent"


class SettingsService:
    def __init__(self, db, session: Session):
        self.db = db
        self.session = session

    def company_name(self) -> str:
        return self.db.setting(KEY_COMPANY_NAME, "") or ""

    def default_residual_percent(self) -> float:
        return self.db.default_residual_percent()

    def set_company_name(self, name: str) -> None:
        self.session.require(Module.MASTER, Access.UPDATE)
        self.db.put_setting(KEY_COMPANY_NAME, (name or "").strip()[:60])

    def set_default_residual_percent(self, text_or_value) -> float:
        """Sama dengan Android: 0–99,99%, disimpan sebagai angka desimal (mis. "10.0")."""
        self.session.require(Module.MASTER, Access.UPDATE)
        v = text_or_value if isinstance(text_or_value, (int, float)) else fmt.parse_decimal(str(text_or_value))
        if v is None:
            raise AppError("Periksa kembali isian", {FIELD_RESIDUAL: "Isi angka, mis. 10 atau 12,5"})
        v = float(v)
        if not 0.0 <= v < 100.0:
            raise AppError("Periksa kembali isian", {FIELD_RESIDUAL: "Nilai residu 0–99,99%"})
        self.db.put_setting(KEY_DEFAULT_RESIDUAL, repr(v))
        return v
