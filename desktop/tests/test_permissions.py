"""Hak akses per modul (sama dengan Android PermissionsTest & RepositoryTest)."""

from pathlib import Path

import pytest

from asetga.core import permissions
from asetga.core.db import Database, RoomSchema
from asetga.core.models import AppError
from asetga.core.models import MasterType, Role
from asetga.core.permissions import Access, Module, Permissions
from asetga.core.users import MSG_LAST_MANAGER

OLD_SCHEMA = Path(__file__).with_name("room_schema_13.json")


def test_templat_peran_sama_dengan_aturan_lama():
    admin = Permissions.for_role(Role.ADMIN)
    assert all(admin.has_full(m) for m in Module)
    staf = Permissions.for_role(Role.STAFF)
    assert staf.can(Module.ASSET, Access.UPDATE) and not staf.can(Module.ASSET, Access.DELETE)
    assert not staf.can(Module.MASTER, Access.CREATE) and not staf.can(Module.USERS, Access.READ)
    assert not staf.can(Module.BACKUP, Access.READ)
    viewer = Permissions.for_role(Role.VIEWER)
    assert viewer.can(Module.ASSET, Access.READ) and not viewer.can(Module.ASSET, Access.CREATE)


def test_simpan_dan_baca_kembali_sama_dengan_android():
    p = Permissions({Module.ASSET: {Access.READ, Access.DELETE}, Module.STOCK: {Access.READ}})
    assert p.encode() == "ASSET=RD;STOCK=R"
    assert Permissions.decode(p.encode()) == p
    assert Permissions.decode(None) is None and Permissions.decode("") is None
    assert Permissions.decode("DASHBOARD=RCUD;ASSET=C;LAINNYA=R").encode() == "DASHBOARD=R;ASSET=RC"


def test_aturan_centang():
    p = permissions.toggle(permissions.NONE, Module.ASSET, Access.DELETE)
    assert p.grants[Module.ASSET] == {Access.READ, Access.DELETE}
    p = permissions.toggle(p, Module.ASSET, Access.READ)
    assert not p.can(Module.ASSET, Access.DELETE)
    p = permissions.toggle_module(p, Module.STOCK)
    assert p.has_full(Module.STOCK)
    p = permissions.toggle_module(p, Module.STOCK)
    assert not p.can(Module.STOCK, Access.READ)
    p = permissions.toggle_access(permissions.NONE, Access.DELETE)
    assert permissions.access_state(p, Access.DELETE) == 2
    assert not p.can(Module.DASHBOARD, Access.DELETE)
    assert permissions.access_state(p, Access.READ) == 1
    p = permissions.toggle_access(p, Access.DELETE)
    assert permissions.access_state(p, Access.DELETE) == 0
    a = Permissions.for_role(Role.VIEWER)
    assert a.diff(permissions.toggle(a, Module.ASSET, Access.CREATE)) == [("Aset", "Lihat", "Lihat, Tambah")]


def test_hak_akses_kustom_disimpan_berlaku_dan_tercatat(env):
    custom = permissions.toggle(Permissions.for_role(Role.STAFF), Module.MASTER, Access.CREATE)
    staf = env.users.create("staf", "Staf", Role.STAFF, "Rahasia123", custom)
    assert staf.custom_permissions and staf.role_label == "Kustom"
    admin = env.session.user
    env.session.login(env.users.authenticate("staf", "Rahasia123"))
    loc = env.masters.save_location("", "Gudang Baru", None)
    with pytest.raises(AppError, match="tidak memiliki akses"):
        env.masters.save_location(loc, "Gudang Lama", None)  # tanpa Ubah
    with pytest.raises(AppError, match="tidak memiliki akses"):
        env.masters.delete(MasterType.LOCATION, loc)  # tanpa Hapus
    env.session.login(admin)
    back = env.users.update(staf.id, "Staf", Role.STAFF, True, Permissions.for_role(Role.STAFF))
    assert back.role_label == "Staf GA"
    assert env.db.scalar("SELECT permissions FROM users WHERE id = ?", (staf.id,)) is None
    row = env.db.one("SELECT changesJson FROM audit_logs WHERE entityId = ? AND action = 'UPDATE' ORDER BY timestamp DESC", (staf.id,))
    import json
    changes = json.loads(row["changesJson"])
    # Hanya modul yang centangnya berubah (+ label peran Kustom → Staf GA).
    assert changes == {"Peran": ["Kustom", "Staf GA"], "Akses Master data": ["Lihat, Tambah", "Lihat"]}


def test_harus_tetap_ada_pengelola_pengguna(env):
    admin = env.session.user
    no_delete = permissions.toggle(admin.permissions, Module.USERS, Access.DELETE)
    with pytest.raises(AppError, match="akses penuh modul Pengguna"):
        env.users.update(admin.id, admin.full_name, Role.ADMIN, True, no_delete)
    assert MSG_LAST_MANAGER.startswith("Harus ada")
    manager = permissions.toggle_module(Permissions.for_role(Role.VIEWER), Module.USERS)
    v = env.users.create("pengelola", "Pengelola", Role.VIEWER, "Rahasia123", manager)
    env.users.update(admin.id, admin.full_name, Role.ADMIN, True, no_delete)
    env.session.login(env.users.authenticate("pengelola", "Rahasia123"))
    env.users.delete(admin.id)
    assert env.users.get(v.id).permissions.has_full(Module.USERS)


def test_database_laptop_versi_13_dimutakhirkan_ke_14(tmp_path):
    old = RoomSchema.load(OLD_SCHEMA)
    assert old.version == 13
    db = Database(tmp_path / "aset_ga.db", old)
    db.close()
    # Versi baru membuka database lama: kolom hak akses ditambahkan, identitas skema & versi diperbarui.
    db = Database(tmp_path / "aset_ga.db")
    assert db.schema.version == 14
    assert db.conn.execute("PRAGMA user_version").fetchone()[0] == 14
    cols = [r[1] for r in db.conn.execute("PRAGMA table_info(users)")]
    assert "permissions" in cols
    db.close()
    # Dibuka ulang tetap aman (migrasi tidak dijalankan dua kali).
    Database(tmp_path / "aset_ga.db").close()
