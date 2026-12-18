package id.perusahaan.asetga.domain.model

/** Aturan centang di form hak akses (dipakai HP; sama dengan desktop `core/permissions.py`). */
object PermissionEdits {
    /**
     * Centang/batal satu kotak. Tambah/Ubah/Hapus otomatis ikut mencentang Lihat;
     * membatalkan Lihat membatalkan seluruh baris (tanpa Lihat modul tidak bisa dibuka).
     */
    fun toggle(p: Permissions, module: AppModule, access: Access): Permissions {
        if (access !in module.accesses) return p
        val cur = p.grants[module].orEmpty()
        val next = when {
            access in cur && access == Access.READ -> emptySet()
            access in cur -> cur - access
            else -> cur + access + Access.READ
        }
        return Permissions(p.grants + (module to next)).normalized()
    }

    /** Centang semua akses di satu modul; bila sudah semua → kosongkan. */
    fun toggleModule(p: Permissions, module: AppModule): Permissions {
        val next = if (p.hasFull(module)) emptySet() else module.accesses
        return Permissions(p.grants + (module to next)).normalized()
    }

    /** Centang satu jenis akses di semua modul yang memilikinya; bila sudah semua → batalkan di semua modul. */
    fun toggleAccess(p: Permissions, access: Access): Permissions {
        val modules = AppModule.entries.filter { access in it.accesses }
        val all = modules.all { p.can(it, access) }
        var r = p
        modules.forEach { m ->
            val on = r.can(m, access)
            if (all == on) r = toggle(r, m, access)
        }
        return r
    }

    /** Status kotak "semua" per kolom: 0 = tidak ada, 1 = sebagian, 2 = semua. */
    fun accessState(p: Permissions, access: Access): Int {
        val modules = AppModule.entries.filter { access in it.accesses }
        val n = modules.count { p.can(it, access) }
        return when (n) { 0 -> 0; modules.size -> 2; else -> 1 }
    }
}
