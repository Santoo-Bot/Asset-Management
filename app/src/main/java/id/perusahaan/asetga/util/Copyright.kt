package id.perusahaan.asetga.util

import java.time.LocalDate

/** Hak cipta aplikasi di layar masuk (sama dengan desktop: `core/about.py`). */
object Copyright {
    const val OWNER = "Susanto"

    /** Mis. "© 2026 Susanto"; tahun mengikuti tahun berjalan. */
    fun text(year: Int = LocalDate.now().year): String = "© $year $OWNER"
}
