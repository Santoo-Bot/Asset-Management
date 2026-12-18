"""Informasi pembuat aplikasi (sama dengan Android: util/Copyright.kt)."""

from __future__ import annotations

import datetime as dt

OWNER = "Susanto"


def copyright_text(year: int | None = None) -> str:
    """Teks hak cipta di layar masuk, mis. "© 2026 Susanto". Tahun mengikuti tahun berjalan."""
    return f"© {year or dt.date.today().year} {OWNER}"
