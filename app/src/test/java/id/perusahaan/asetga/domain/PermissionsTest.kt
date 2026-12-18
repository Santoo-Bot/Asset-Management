package id.perusahaan.asetga.domain

import id.perusahaan.asetga.domain.model.Access
import id.perusahaan.asetga.domain.model.AppModule
import id.perusahaan.asetga.domain.model.PermissionEdits
import id.perusahaan.asetga.domain.model.Permissions
import id.perusahaan.asetga.domain.model.Role
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PermissionsTest {
    @Test fun `templat peran sama dengan aturan lama`() {
        val admin = Permissions.forRole(Role.ADMIN)
        AppModule.entries.forEach { m -> assertTrue(admin.hasFull(m)) }
        val staf = Permissions.forRole(Role.STAFF)
        assertTrue(staf.can(AppModule.ASSET, Access.UPDATE))
        assertFalse(staf.can(AppModule.ASSET, Access.DELETE))
        assertFalse(staf.can(AppModule.MASTER, Access.CREATE))
        assertFalse(staf.can(AppModule.USERS, Access.READ))
        assertFalse(staf.can(AppModule.BACKUP, Access.READ))
        val viewer = Permissions.forRole(Role.VIEWER)
        assertTrue(viewer.can(AppModule.ASSET, Access.READ))
        assertFalse(viewer.can(AppModule.ASSET, Access.CREATE))
    }

    @Test fun `simpan dan baca kembali`() {
        val p = Permissions(mapOf(AppModule.ASSET to setOf(Access.READ, Access.DELETE), AppModule.STOCK to setOf(Access.READ)))
        assertEquals("ASSET=RD;STOCK=R", p.encode())
        assertEquals(p, Permissions.decode(p.encode()))
        assertNull(Permissions.decode(null))
        assertNull(Permissions.decode(""))
        // Modul/kode tak dikenal diabaikan; akses yang tidak berlaku di modul dibuang; Lihat ikut tercentang.
        assertEquals("DASHBOARD=R;ASSET=RC", Permissions.decode("DASHBOARD=RCUD;ASSET=C;LAINNYA=R")!!.encode())
    }

    @Test fun `aturan centang`() {
        var p = Permissions.NONE
        p = PermissionEdits.toggle(p, AppModule.ASSET, Access.DELETE)
        assertEquals(setOf(Access.READ, Access.DELETE), p.grants[AppModule.ASSET]) // Hapus ikut mencentang Lihat
        p = PermissionEdits.toggle(p, AppModule.ASSET, Access.READ)
        assertFalse(p.can(AppModule.ASSET, Access.DELETE)) // batal Lihat = batal semua di baris
        p = PermissionEdits.toggleModule(p, AppModule.STOCK)
        assertTrue(p.hasFull(AppModule.STOCK))
        p = PermissionEdits.toggleModule(p, AppModule.STOCK)
        assertFalse(p.can(AppModule.STOCK, Access.READ))
        // Kolom: semua modul yang punya Hapus tercentang, lalu batal semua.
        p = PermissionEdits.toggleAccess(Permissions.NONE, Access.DELETE)
        assertEquals(2, PermissionEdits.accessState(p, Access.DELETE))
        assertFalse(p.can(AppModule.DASHBOARD, Access.DELETE)) // Dashboard tidak punya Hapus
        assertEquals(1, PermissionEdits.accessState(p, Access.READ))
        p = PermissionEdits.toggleAccess(p, Access.DELETE)
        assertEquals(0, PermissionEdits.accessState(p, Access.DELETE))
    }

    @Test fun `perbedaan untuk audit log`() {
        val a = Permissions.forRole(Role.VIEWER)
        val b = PermissionEdits.toggle(a, AppModule.ASSET, Access.CREATE)
        assertEquals(listOf(Triple("Aset", "Lihat", "Lihat, Tambah")), a.diff(b))
    }
}
