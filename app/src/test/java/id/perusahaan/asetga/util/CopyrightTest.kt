package id.perusahaan.asetga.util

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Test

class CopyrightTest {
    @Test fun `teks hak cipta susanto mengikuti tahun`() {
        assertEquals("© 2026 Susanto", Copyright.text(2026))
        assertEquals("© 2027 Susanto", Copyright.text(2027))
        assertEquals("© ${LocalDate.now().year} Susanto", Copyright.text())
    }
}
