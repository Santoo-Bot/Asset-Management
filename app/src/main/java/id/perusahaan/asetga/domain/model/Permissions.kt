package id.perusahaan.asetga.domain.model

/** Jenis akses per modul (kolom checkbox di form pengguna). Kode 1 huruf dipakai saat disimpan. */
enum class Access(val code: Char, val label: String) {
    READ('R', "Lihat"),
    CREATE('C', "Tambah"),
    UPDATE('U', "Ubah"),
    DELETE('D', "Hapus"),
}

/**
 * Modul aplikasi (baris checkbox di form pengguna), sesuai menu. [accesses] = jenis akses yang berlaku di modul itu;
 * checkbox lain tidak ditampilkan. Kode [name] disimpan di database — jangan diganti.
 *
 * Pemetaan aksi khusus (disetujui pengguna 18/12/2026): import = Tambah, export & cetak label = Lihat,
 * Write Off = Ubah aset. Backup & restore: Tambah = buat backup, Ubah = restore, Hapus = hapus seluruh data.
 */
enum class AppModule(val label: String, val accesses: Set<Access>) {
    DASHBOARD("Dashboard", setOf(Access.READ)),
    ASSET("Aset", Access.entries.toSet()),
    MUTATION("Mutasi", setOf(Access.READ, Access.CREATE)),
    SERVICE("Servis", setOf(Access.READ, Access.CREATE, Access.UPDATE)),
    STOCK("Stok", Access.entries.toSet()),
    OPNAME("Stock opname", Access.entries.toSet()),
    INSURANCE("Asuransi", Access.entries.toSet()),
    LABEL("Label & Scan", setOf(Access.READ)),
    MASTER("Master data", Access.entries.toSet()),
    USERS("Pengguna", Access.entries.toSet()),
    AUDIT("Audit log", setOf(Access.READ)),
    BACKUP("Backup & restore", Access.entries.toSet()),
}

/** Hak akses satu pengguna: modul → jenis akses yang dicentang. */
data class Permissions(val grants: Map<AppModule, Set<Access>>) {

    fun can(module: AppModule, access: Access): Boolean = grants[module]?.contains(access) == true

    /** Semua akses yang berlaku di modul dicentang (mis. syarat backup/restore, pengguna pengelola). */
    fun hasFull(module: AppModule): Boolean = grants[module].orEmpty().containsAll(module.accesses)

    /** Bentuk tersimpan, mis. "ASSET=RCUD;STOCK=R". Modul tanpa centang tidak ditulis. */
    fun encode(): String = AppModule.entries.mapNotNull { m ->
        val set = grants[m].orEmpty().intersect(m.accesses)
        if (set.isEmpty()) null else m.name + "=" + Access.entries.filter { it in set }.joinToString("") { it.code.toString() }
    }.joinToString(";")

    /** Akses tanpa Lihat tidak masuk akal (tidak bisa membuka modulnya) → Lihat ikut dicentang. */
    fun normalized(): Permissions = Permissions(
        AppModule.entries.associateWith { m ->
            val set = grants[m].orEmpty().intersect(m.accesses)
            if (set.isNotEmpty()) set + Access.READ else emptySet()
        }.filterValues { it.isNotEmpty() },
    )

    /** Perbedaan per modul untuk audit log: "Aset" → ("Lihat, Tambah", "Lihat"). */
    fun diff(other: Permissions): List<Triple<String, String, String>> = AppModule.entries.mapNotNull { m ->
        val a = grants[m].orEmpty()
        val b = other.grants[m].orEmpty()
        if (a == b) null else Triple(m.label, describe(a), describe(b))
    }

    companion object {
        val NONE = Permissions(emptyMap())

        private fun describe(set: Set<Access>) =
            if (set.isEmpty()) "-" else Access.entries.filter { it in set }.joinToString(", ") { it.label }

        fun decode(text: String?): Permissions? {
            if (text.isNullOrBlank()) return null
            val map = text.split(';').mapNotNull { part ->
                val module = AppModule.entries.firstOrNull { it.name == part.substringBefore('=').trim() } ?: return@mapNotNull null
                val set = part.substringAfter('=', "").mapNotNull { c -> Access.entries.firstOrNull { it.code == c } }.toSet()
                module to set.intersect(module.accesses)
            }.toMap()
            return Permissions(map).normalized()
        }

        /** Templat peran: dipakai saat peran dipilih dan untuk pengguna yang belum punya centang kustom. */
        fun forRole(role: Role): Permissions = when (role) {
            Role.ADMIN -> Permissions(AppModule.entries.associateWith { it.accesses })
            Role.STAFF -> Permissions(
                mapOf(
                    AppModule.DASHBOARD to setOf(Access.READ),
                    AppModule.ASSET to setOf(Access.READ, Access.CREATE, Access.UPDATE),
                    AppModule.MUTATION to setOf(Access.READ, Access.CREATE),
                    AppModule.SERVICE to setOf(Access.READ, Access.CREATE, Access.UPDATE),
                    AppModule.STOCK to setOf(Access.READ, Access.CREATE, Access.UPDATE),
                    AppModule.OPNAME to setOf(Access.READ, Access.CREATE, Access.UPDATE),
                    AppModule.INSURANCE to setOf(Access.READ, Access.CREATE, Access.UPDATE),
                    AppModule.LABEL to setOf(Access.READ),
                    AppModule.MASTER to setOf(Access.READ),
                    AppModule.AUDIT to setOf(Access.READ),
                ),
            )
            Role.VIEWER -> Permissions(
                listOf(
                    AppModule.DASHBOARD, AppModule.ASSET, AppModule.MUTATION, AppModule.SERVICE, AppModule.STOCK, AppModule.OPNAME,
                    AppModule.INSURANCE, AppModule.LABEL, AppModule.MASTER, AppModule.AUDIT,
                ).associateWith { setOf(Access.READ) },
            )
        }
    }
}
