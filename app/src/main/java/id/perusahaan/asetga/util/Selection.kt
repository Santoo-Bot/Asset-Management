package id.perusahaan.asetga.util

/** Status kotak centang "Pilih semua". */
enum class SelectAllState { NONE, SOME, ALL }

/** Status "Pilih semua" menurut jumlah terpilih dan jumlah data yang cocok dengan pencarian/filter (sama dengan desktop). */
fun selectAllState(selected: Int, total: Int): SelectAllState = when {
    selected <= 0 || total <= 0 -> SelectAllState.NONE
    selected >= total -> SelectAllState.ALL
    else -> SelectAllState.SOME
}
