"""Pengguna yang sedang masuk dan pemeriksaan hak akses modul (pengaman kedua setelah UI menyembunyikan tombol)."""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import MSG_NO_ACCESS, AppError, Role
from .permissions import Access, Module, Permissions


@dataclass(frozen=True)
class User:
    id: str
    username: str
    full_name: str
    role: Role
    is_active: bool = True
    permissions: Permissions | None = field(default=None, compare=False)
    custom_permissions: bool = False

    def __post_init__(self):
        if self.permissions is None:
            object.__setattr__(self, "permissions", Permissions.for_role(self.role))

    def can(self, module: Module, access: Access) -> bool:
        return self.is_active and self.permissions.can(module, access)

    @property
    def role_label(self) -> str:
        return "Kustom" if self.custom_permissions else self.role.label

    @staticmethod
    def from_row(r) -> "User":
        role = Role[r["role"]]
        keys = r.keys() if hasattr(r, "keys") else []
        custom = Permissions.decode(r["permissions"]) if "permissions" in keys else None
        template = Permissions.for_role(role)
        return User(r["id"], r["username"], r["fullName"], role, bool(r["isActive"]),
                    custom or template, custom is not None and custom != template.normalized())


class Session:
    def __init__(self):
        self.user: User | None = None
        self.locked = False

    @property
    def role(self) -> Role | None:
        return self.user.role if self.user else None

    def login(self, user: User) -> None:
        self.user = user
        self.locked = False

    def logout(self) -> None:
        self.user = None
        self.locked = False

    def can(self, module: Module, access: Access) -> bool:
        return self.user is not None and self.user.can(module, access)

    def require(self, module: Module, access: Access, message: str = MSG_NO_ACCESS) -> None:
        """Tolak bila pengguna tidak punya centang [access] di [module]."""
        if not self.can(module, access):
            raise AppError(message)
