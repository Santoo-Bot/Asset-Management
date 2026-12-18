package id.perusahaan.asetga.data.repository

import id.perusahaan.asetga.domain.model.Access
import id.perusahaan.asetga.domain.model.AppModule
import id.perusahaan.asetga.domain.model.AppResult
import id.perusahaan.asetga.domain.session.SessionManager

internal const val MSG_NO_ACCESS = "Anda tidak memiliki akses untuk tindakan ini"

/** Pemeriksaan hak akses modul di lapisan data, sebagai pengaman kedua setelah UI menyembunyikan tombol. */
internal fun SessionManager.denyUnless(module: AppModule, access: Access, message: String = MSG_NO_ACCESS): AppResult.Failure? =
    if (currentUser?.can(module, access) == true) null else AppResult.Failure(message)

/** Wajib semua akses modul dicentang (backup, restore, hapus seluruh data). */
internal fun SessionManager.denyUnlessFull(module: AppModule, message: String = MSG_NO_ACCESS): AppResult.Failure? {
    val u = currentUser
    return if (u != null && u.isActive && u.permissions.hasFull(module)) null else AppResult.Failure(message)
}
