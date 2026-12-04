package id.perusahaan.asetga.util

/** Nama file untuk berkas yang diunduh pengguna (aturan sama dengan desktop: `core/photos.download_name`). */
object FileNames {
    private val ILLEGAL = Regex("[\\\\/:*?\"<>|\\x00-\\x1F]+")

    /**
     * Nama file unduhan foto aset = kode aset, mis. "2026-001.jpg".
     * Karakter yang tidak boleh dipakai di nama file Android/Windows diganti "-"; kode kosong → "foto-aset".
     */
    fun assetPhoto(code: String?, extension: String = "jpg"): String {
        var ext = extension.trim().lowercase()
        if (ext.isNotEmpty() && !ext.startsWith(".")) ext = ".$ext"
        if (ext == "" || ext == ".") ext = ".jpg"
        val base = ILLEGAL.replace(code.orEmpty().trim(), "-").trim(' ', '.')
        return base.ifEmpty { "foto-aset" } + ext
    }

}
