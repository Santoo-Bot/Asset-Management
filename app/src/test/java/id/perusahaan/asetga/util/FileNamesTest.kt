package id.perusahaan.asetga.util

import org.junit.Assert.assertEquals
import org.junit.Test

class FileNamesTest {
    @Test fun `nama file unduhan foto adalah kode aset`() {
        assertEquals("2026-001.jpg", FileNames.assetPhoto("2026-001"))
        assertEquals("IT-2024-001.jpeg", FileNames.assetPhoto("IT-2024-001", ".JPEG"))
        assertEquals("2026-002.png", FileNames.assetPhoto("2026-002", "png"))
        assertEquals("2026-003.jpg", FileNames.assetPhoto("2026-003", ""))
    }

    @Test fun `karakter terlarang diganti dan kode kosong tetap punya nama`() {
        assertEquals("LT-02-A-.jpg", FileNames.assetPhoto("LT/02:A*?\"<>|"))
        assertEquals("2026-004.jpg", FileNames.assetPhoto("  2026-004. "))
        assertEquals("foto-aset.jpg", FileNames.assetPhoto(""))
        assertEquals("foto-aset.jpg", FileNames.assetPhoto(null))
    }

    @Test fun `status kotak pilih semua`() {
        assertEquals(SelectAllState.NONE, selectAllState(0, 10))
        assertEquals(SelectAllState.NONE, selectAllState(0, 0))
        assertEquals(SelectAllState.SOME, selectAllState(3, 10))
        assertEquals(SelectAllState.ALL, selectAllState(10, 10))
    }
}
