"""Pengguna & hak akses per modul (Lihat/Tambah/Ubah/Hapus)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..core import permissions
from ..core.models import Role
from ..core.permissions import Access, Module, Permissions
from ..core.users import FIELD_FULL_NAME, FIELD_PASSWORD, FIELD_USERNAME
from .data_table import Table, TablePanel
from .widgets import Combo, FormDialog, button, card, confirm, confirm_password, label, notify, page_header, page_layout, primary, run_safely


def _pw() -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.EchoMode.Password)
    return e


class PermissionGrid(QWidget):
    """Tabel checkbox hak akses: baris = modul, kolom = Lihat / Tambah / Ubah / Hapus.
    Kotak di bawah judul kolom = centang kolom itu di semua modul; klik nama modul = centang semua akses modul itu.
    Akses yang tidak berlaku di suatu modul tidak diberi kotak. Aturan centang sama dengan Android."""

    changed = Signal()

    def __init__(self, perms: Permissions):
        super().__init__()
        self.perms = perms.normalized()
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(4)
        head = label("Modul", "small", wrap=False)
        g.addWidget(head, 0, 0)
        self.col_boxes: dict[Access, QCheckBox] = {}
        for c, a in enumerate(Access, start=1):
            box = QWidget()
            bv = QVBoxLayout(box)
            bv.setContentsMargins(0, 0, 0, 0)
            bv.setSpacing(2)
            t = label(a.label, "small", wrap=False)
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bv.addWidget(t)
            cb = QCheckBox()
            cb.setTristate(True)
            cb.setToolTip(f"{a.label} di semua modul")
            cb.clicked.connect(lambda _=False, acc=a: self._set(permissions.toggle_access(self.perms, acc)))
            bv.addWidget(cb, alignment=Qt.AlignmentFlag.AlignHCenter)
            self.col_boxes[a] = cb
            g.addWidget(box, 0, c, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.boxes: dict[tuple[Module, Access], QCheckBox] = {}
        for r, m in enumerate(Module, start=1):
            name = QPushButton(m.label.replace("&", "&&"))  # "&" tampil apa adanya (bukan tanda pintasan)
            name.setFlat(True)
            name.setObjectName("permModule")
            name.setCursor(Qt.CursorShape.PointingHandCursor)
            name.setToolTip("Klik untuk mencentang/membatalkan semua akses modul ini")
            name.setStyleSheet("QPushButton#permModule { text-align: left; border: none; padding: 4px 2px; background: transparent; }")
            name.clicked.connect(lambda _=False, mod=m: self._set(permissions.toggle_module(self.perms, mod)))
            g.addWidget(name, r, 0)
            for c, a in enumerate(Access, start=1):
                if a not in m.accesses:
                    continue
                cb = QCheckBox()
                cb.setToolTip(f"{a.label} {m.label}")
                cb.clicked.connect(lambda _=False, mod=m, acc=a: self._set(permissions.toggle(self.perms, mod, acc)))
                self.boxes[(m, a)] = cb
                g.addWidget(cb, r, c, alignment=Qt.AlignmentFlag.AlignHCenter)
        g.setColumnStretch(0, 1)
        self._sync()

    def set_permissions(self, perms: Permissions) -> None:
        self._set(perms.normalized(), emit=False)

    def _set(self, perms: Permissions, emit: bool = True) -> None:
        self.perms = perms
        self._sync()
        if emit:
            self.changed.emit()

    def _sync(self) -> None:
        for (m, a), cb in self.boxes.items():
            cb.setChecked(self.perms.can(m, a))
        states = {0: Qt.CheckState.Unchecked, 1: Qt.CheckState.PartiallyChecked, 2: Qt.CheckState.Checked}
        for a, cb in self.col_boxes.items():
            cb.setCheckState(states[permissions.access_state(self.perms, a)])


ROLE_HINTS = {
    Role.ADMIN: "Akses penuh ke semua modul. Centang di bawah bisa diubah.",
    Role.STAFF: "Lihat, tambah, dan ubah data operasional; tanpa hapus, master data, pengguna, dan backup.",
    Role.VIEWER: "Hanya dapat melihat data.",
}


class UserDialog(FormDialog):
    def __init__(self, parent, ctx, user=None):
        super().__init__(parent, "Ubah pengguna" if user else "Tambah pengguna")
        self.setMinimumWidth(640)
        self.ctx, self.user = ctx, user
        f = self.form
        self.username = f.add("Username", QLineEdit(user.username if user else ""), FIELD_USERNAME)
        self.username.setEnabled(user is None)
        self.full_name = f.add("Nama lengkap", QLineEdit(user.full_name if user else ""), FIELD_FULL_NAME)
        self.role = Combo()
        self.role.set_items([(r.label, r.name) for r in Role])
        self.role.set_value(user.role.name if user else Role.STAFF.name)
        f.add("Peran (templat)", self.role)
        self.role_hint = label("", "muted")
        f.add("", self.role_hint)
        if user is None:
            self.pw = f.add("Kata sandi awal", _pw(), FIELD_PASSWORD, "Minimal 8 karakter, berisi huruf dan angka")
        else:
            self.active = QCheckBox("Akun aktif (bisa masuk)")
            self.active.setChecked(user.is_active)
            f.add("Status", self.active)
        self.grid = PermissionGrid(user.permissions if user else Permissions.for_role(Role.STAFF))
        f.add("Hak akses", self.grid, hint="Klik nama modul untuk mencentang semua aksesnya. Tambah, Ubah, dan Hapus otomatis "
                                           "ikut mencentang Lihat.")
        # Pilih peran = isi centang dengan templat peran itu; centang yang diubah = "Kustom".
        self.role.currentIndexChanged.connect(self._role_changed)
        self.grid.changed.connect(self._update_hint)
        self._update_hint()

    def _role(self) -> Role:
        return Role[self.role.value()]

    def _role_changed(self) -> None:
        self.grid.set_permissions(Permissions.for_role(self._role()))
        self._update_hint()

    def is_custom(self) -> bool:
        return self.grid.perms.normalized() != Permissions.for_role(self._role()).normalized()

    def _update_hint(self) -> None:
        r = self._role()
        if self.is_custom():
            self.role_hint.setText(f"Kustom — hak akses diubah dari templat {r.label}. Pilih peran lagi untuk kembali ke templat.")
        else:
            self.role_hint.setText(ROLE_HINTS[r])

    def save(self) -> None:
        role = self._role()
        perms = self.grid.perms
        if self.user is None:
            self.ctx.users.create(self.username.text(), self.full_name.text(), role, self.pw.text(), perms)
        else:
            self.ctx.users.update(self.user.id, self.full_name.text(), role, self.active.isChecked(), perms)


class ResetPasswordDialog(FormDialog):
    def __init__(self, parent, ctx, user, title="Atur ulang kata sandi"):
        super().__init__(parent, title)
        self.ctx, self.user = ctx, user
        self.form.add("Pengguna", label(f"{user.full_name} (@{user.username})"))
        self.pw = self.form.add("Kata sandi baru", _pw(), FIELD_PASSWORD, "Minimal 8 karakter, berisi huruf dan angka")
        self.pw2 = self.form.add("Ulangi kata sandi", _pw(), "confirm")

    def save(self) -> None:
        from ..core.models import AppError

        if self.pw.text() != self.pw2.text():
            raise AppError("Periksa kembali isian", {"confirm": "Kata sandi tidak sama"})
        self.ctx.users.change_password(self.user.id, self.pw.text())


class UsersPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        v = page_layout(self)
        self.add_btn = add = primary("Tambah pengguna", "tambah")
        add.clicked.connect(self._add)
        self.edit_btn = edit = button("Ubah", icon_name="ubah")
        edit.clicked.connect(self._edit)
        self.reset_btn = reset = button("Atur ulang kata sandi", icon_name="kunci")
        reset.clicked.connect(self._reset)
        self.del_btn = delete = button("Hapus", danger=True, icon_name="hapus")
        delete.clicked.connect(self._delete)
        self.count = label("", "subtitle", wrap=False)
        v.addLayout(page_header("Pengguna", self.count, add))
        self.table = Table(["Nama", "Username", "Peran / hak akses", "Status"], chips={2, 3}, filters=True, empty_icon="pengguna",
                           empty_text="Belum ada pengguna")
        self.table.activated_row.connect(lambda _: self._edit())
        role_hint = label("Peran = templat hak akses · Kustom = centang diubah per modul", "small", wrap=False)
        self.panel = TablePanel(self.table, "pengguna", left=[role_hint], selection_actions=[edit, reset, delete],
                                select_hint="· klik dua kali untuk mengubah")
        v.addWidget(self.panel, 1)

    def on_show(self) -> None:
        ses = self.ctx.session
        self.add_btn.setVisible(ses.can(Module.USERS, Access.CREATE))
        self.edit_btn.setVisible(ses.can(Module.USERS, Access.UPDATE))
        self.reset_btn.setVisible(ses.can(Module.USERS, Access.UPDATE))
        self.del_btn.setVisible(ses.can(Module.USERS, Access.DELETE))
        self.refresh()

    def refresh(self) -> None:
        self.table.set_rows([(u, [u.full_name, "@" + u.username, u.role_label, "Aktif" if u.is_active else "Nonaktif"])
                             for u in self.ctx.users.all()], muted=lambda u: not u.is_active)
        self.count.setText(f"{self.table.model_.rowCount()} pengguna")

    def _add(self) -> None:
        if UserDialog(self, self.ctx).exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            notify(self, "Pengguna ditambahkan")

    def _edit(self) -> None:
        if not self.ctx.session.can(Module.USERS, Access.UPDATE):
            return
        u = self.table.current_data()
        if u and UserDialog(self, self.ctx, u).exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _reset(self) -> None:
        u = self.table.current_data()
        if u and ResetPasswordDialog(self, self.ctx, u).exec() == QDialog.DialogCode.Accepted:
            notify(self, f"Kata sandi {u.full_name} sudah diubah")

    def _delete(self) -> None:
        u = self.table.current_data()
        if u is None:
            return
        if not confirm(self, f"Hapus pengguna {u.full_name} (@{u.username}) secara permanen?", "Hapus pengguna", yes="Hapus", danger=True):
            return
        if not confirm_password(self, self.ctx, "Menghapus pengguna adalah tindakan berbahaya. Masukkan kata sandi Anda untuk melanjutkan."):
            return
        if run_safely(self, lambda: self.ctx.users.delete(u.id) or True):
            self.refresh()
