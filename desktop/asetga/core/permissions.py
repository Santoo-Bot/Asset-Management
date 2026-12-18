"""Hak akses per modul (Lihat/Tambah/Ubah/Hapus) per pengguna — sama persis dengan Android
(`domain/model/Permissions.kt`, `PermissionEdits.kt`). Disimpan di kolom `users.permissions`, mis. "ASSET=RCUD;STOCK=R";
NULL = templat peran.

Pemetaan aksi khusus (disetujui pengguna 18/12/2026): import = Tambah (perbarui = Ubah), export & cetak label = Lihat,
Write Off = Ubah aset, transaksi stok = Ubah stok. Backup & restore: Tambah = buat backup, Ubah = restore,
Hapus = hapus seluruh data. Pengaturan residu & nama perusahaan = Ubah master data."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .models import Role


class Access(Enum):
    READ = ("R", "Lihat")
    CREATE = ("C", "Tambah")
    UPDATE = ("U", "Ubah")
    DELETE = ("D", "Hapus")

    @property
    def code(self) -> str:
        return self.value[0]

    @property
    def label(self) -> str:
        return self.value[1]


ALL = frozenset(Access)
_RCU = frozenset({Access.READ, Access.CREATE, Access.UPDATE})


class Module(Enum):
    """Modul aplikasi (baris checkbox). Nama enum disimpan di database — jangan diganti."""

    DASHBOARD = ("Dashboard", frozenset({Access.READ}))
    ASSET = ("Aset", ALL)
    MUTATION = ("Mutasi", frozenset({Access.READ, Access.CREATE}))
    SERVICE = ("Servis", _RCU)
    STOCK = ("Stok", ALL)
    OPNAME = ("Stock opname", ALL)
    INSURANCE = ("Asuransi", ALL)
    LABEL = ("Label & Scan", frozenset({Access.READ}))
    MASTER = ("Master data", ALL)
    USERS = ("Pengguna", ALL)
    AUDIT = ("Audit log", frozenset({Access.READ}))
    BACKUP = ("Backup & restore", ALL)

    @property
    def label(self) -> str:
        return self.value[0]

    @property
    def accesses(self) -> frozenset:
        return self.value[1]


def _ordered(s) -> list[Access]:
    return [a for a in Access if a in s]


@dataclass(frozen=True)
class Permissions:
    grants: dict = field(default_factory=dict)  # Module -> frozenset[Access]

    def can(self, module: Module, access: Access) -> bool:
        return access in self.grants.get(module, frozenset())

    def has_full(self, module: Module) -> bool:
        return module.accesses <= self.grants.get(module, frozenset())

    def normalized(self) -> "Permissions":
        """Hanya akses yang berlaku; Tambah/Ubah/Hapus tanpa Lihat → Lihat ikut tercentang."""
        out = {}
        for m in Module:
            s = frozenset(self.grants.get(m, frozenset())) & m.accesses
            if s:
                out[m] = s | {Access.READ}
        return Permissions(out)

    def encode(self) -> str:
        parts = []
        for m in Module:
            s = frozenset(self.grants.get(m, frozenset())) & m.accesses
            if s:
                parts.append(m.name + "=" + "".join(a.code for a in _ordered(s)))
        return ";".join(parts)

    def __eq__(self, other) -> bool:
        if not isinstance(other, Permissions):
            return NotImplemented
        a = {m: frozenset(s) for m, s in self.grants.items() if s}
        b = {m: frozenset(s) for m, s in other.grants.items() if s}
        return a == b

    def __hash__(self) -> int:
        return hash(self.encode())

    def diff(self, other: "Permissions") -> list[tuple[str, str, str]]:
        """Perbedaan per modul untuk audit log: ("Aset", "Lihat", "Lihat, Tambah")."""
        out = []
        for m in Module:
            a = frozenset(self.grants.get(m, frozenset()))
            b = frozenset(other.grants.get(m, frozenset()))
            if a != b:
                out.append((m.label, _describe(a), _describe(b)))
        return out

    @staticmethod
    def decode(text: str | None) -> "Permissions | None":
        if not text or not text.strip():
            return None
        grants = {}
        by_name = {m.name: m for m in Module}
        by_code = {a.code: a for a in Access}
        for part in text.split(";"):
            name, _, codes = part.partition("=")
            m = by_name.get(name.strip())
            if m is None:
                continue
            grants[m] = frozenset(by_code[c] for c in codes if c in by_code) & m.accesses
        return Permissions(grants).normalized()

    @staticmethod
    def for_role(role: Role) -> "Permissions":
        """Templat peran (aturan lama): dipakai saat peran dipilih dan untuk pengguna tanpa centang kustom."""
        r = frozenset({Access.READ})
        if role is Role.ADMIN:
            return Permissions({m: m.accesses for m in Module})
        if role is Role.STAFF:
            return Permissions({
                Module.DASHBOARD: r, Module.ASSET: _RCU, Module.MUTATION: frozenset({Access.READ, Access.CREATE}),
                Module.SERVICE: _RCU, Module.STOCK: _RCU, Module.OPNAME: _RCU, Module.INSURANCE: _RCU,
                Module.LABEL: r, Module.MASTER: r, Module.AUDIT: r,
            })
        return Permissions({m: r for m in (Module.DASHBOARD, Module.ASSET, Module.MUTATION, Module.SERVICE, Module.STOCK,
                                           Module.OPNAME, Module.INSURANCE, Module.LABEL, Module.MASTER, Module.AUDIT)})


NONE = Permissions({})


def _describe(s) -> str:
    return ", ".join(a.label for a in _ordered(s)) if s else "-"


# ------------------------------------------------------------ aturan centang (form pengguna)
def toggle(p: Permissions, module: Module, access: Access) -> Permissions:
    """Tambah/Ubah/Hapus ikut mencentang Lihat; batal Lihat = batal seluruh baris."""
    if access not in module.accesses:
        return p
    cur = frozenset(p.grants.get(module, frozenset()))
    if access in cur and access is Access.READ:
        nxt = frozenset()
    elif access in cur:
        nxt = cur - {access}
    else:
        nxt = cur | {access, Access.READ}
    g = dict(p.grants)
    g[module] = nxt
    return Permissions(g).normalized()


def toggle_module(p: Permissions, module: Module) -> Permissions:
    g = dict(p.grants)
    g[module] = frozenset() if p.has_full(module) else module.accesses
    return Permissions(g).normalized()


def toggle_access(p: Permissions, access: Access) -> Permissions:
    modules = [m for m in Module if access in m.accesses]
    all_on = all(p.can(m, access) for m in modules)
    r = p
    for m in modules:
        if r.can(m, access) == all_on:
            r = toggle(r, m, access)
    return r


def access_state(p: Permissions, access: Access) -> int:
    """0 = tidak ada, 1 = sebagian, 2 = semua modul yang punya akses ini."""
    modules = [m for m in Module if access in m.accesses]
    n = sum(1 for m in modules if p.can(m, access))
    return 0 if n == 0 else (2 if n == len(modules) else 1)
