"""Layar awal: buat Admin pertama / pulihkan backup, masuk, dan kunci aplikasi."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.models import AppError, Role
from ..core.users import FIELD_FULL_NAME, FIELD_PASSWORD, FIELD_USERNAME
from . import backup_flow
from .widgets import Banner, Form, button, label, primary


def _brand_panel() -> QWidget:
    """Panel kiri bernuansa BCA Life yang ringkas: logo, nama aplikasi, dan subjudul di tengah."""
    from PySide6.QtWidgets import QFrame

    from .widgets import app_logo

    panel = QFrame()
    panel.setObjectName("brandPanel")
    panel.setMinimumWidth(340)
    v = QVBoxLayout(panel)
    v.setContentsMargins(40, 40, 40, 40)
    v.setSpacing(0)
    v.addStretch(1)
    v.addWidget(app_logo(76), alignment=Qt.AlignmentFlag.AlignHCenter)
    v.addSpacing(18)
    name = label("Aset GA", "brandTitle", wrap=False)
    name.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.addWidget(name)
    v.addSpacing(6)
    sub = label("Sistem Manajemen Aset & Inventaris", "brandPoint")
    sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.addWidget(sub)
    v.addStretch(1)
    return panel


class _Split(QWidget):
    """Layar masuk dua panel; di jendela sempit panel merek disembunyikan dan logo kecil tampil di atas isian."""

    brand: QWidget
    compact_logo: QWidget

    def resizeEvent(self, event):  # noqa: N802 - nama dari Qt
        wide = self.width() >= 900
        self.brand.setVisible(wide)
        self.compact_logo.setVisible(not wide)
        super().resizeEvent(event)


def _centered(inner: QWidget) -> QWidget:
    """Layar masuk dua panel ringkas: panel merek di kiri; di kanan isian tanpa kartu di tengah dan hak cipta di bawah."""
    from ..core.about import copyright_text
    from .widgets import app_logo

    outer = _Split()
    h = QHBoxLayout(outer)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(0)
    brand = _brand_panel()
    outer.brand = brand
    h.addWidget(brand, 2)
    right = QWidget()
    rv = QVBoxLayout(right)
    rv.setContentsMargins(24, 24, 24, 20)
    rv.setSpacing(0)
    rv.addStretch(1)
    logo = app_logo(52)
    outer.compact_logo = logo
    logo.hide()
    rv.addWidget(logo, alignment=Qt.AlignmentFlag.AlignHCenter)
    rv.addSpacing(12)
    # Ditengahkan lewat peregang (bukan alignment) agar tinggi teks yang terlipat dihitung benar
    # dan petunjuk di bawah isian tidak menimpa isian.
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(inner)
    row.addStretch(1)
    rv.addLayout(row)
    rv.addStretch(1)
    foot = label(copyright_text(), "small", wrap=False)
    foot.setObjectName("copyright")
    foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
    rv.addWidget(foot)
    outer.copyright = foot
    h.addWidget(right, 3)
    return outer


def _heading(v: QVBoxLayout, text: str) -> QWidget:
    t = label(text, "title", wrap=False)
    t.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.addWidget(t)
    return t


def _form_box(width: int) -> tuple[QWidget, QVBoxLayout]:
    """Kolom isian tanpa kartu (latar polos), lebar tetap."""
    box = QWidget()
    box.setFixedWidth(width)
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(12)
    return box, v


def _password() -> QLineEdit:
    """Isian kata sandi dengan ikon mata di dalamnya untuk menampilkan/menyembunyikan kata sandi."""
    from PySide6.QtGui import QAction

    from . import icons, theme

    e = QLineEdit()
    e.setEchoMode(QLineEdit.EchoMode.Password)
    muted = theme.c()["muted"]
    act = QAction(icons.icon("mata", muted, 18), "Tampilkan kata sandi", e)
    act.setCheckable(True)

    def toggle(on: bool) -> None:
        e.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
        act.setIcon(icons.icon("mata_tutup" if on else "mata", muted, 18))
        act.setText("Sembunyikan kata sandi" if on else "Tampilkan kata sandi")

    act.toggled.connect(toggle)
    e.addAction(act, QLineEdit.ActionPosition.TrailingPosition)
    e.show_action = act
    return e


class SetupPage(QWidget):
    """Belum ada pengguna: buat Admin GA pertama, atau pulihkan data dari backup HP."""

    done = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        box, v = _form_box(440)
        _heading(v, "Selamat datang di Aset GA")
        v.addWidget(label("Data tersimpan di laptop ini saja (folder data di samping aplikasi). "
                          "Pilih salah satu untuk memulai.", "subtitle"))
        v.addSpacing(8)
        v.addWidget(label("Sudah memakai aplikasi di HP?", None))
        restore = button("Pulihkan dari file backup HP (.gabak)", icon_name="backup")
        restore.clicked.connect(self._restore)
        v.addWidget(restore)
        v.addSpacing(12)
        v.addWidget(label("Atau mulai baru dengan membuat akun Admin GA:"))
        self.banner = Banner()
        v.addWidget(self.banner)
        self.form = Form()
        self.username = self.form.add("Username", QLineEdit(), FIELD_USERNAME)
        self.full_name = self.form.add("Nama lengkap", QLineEdit(), FIELD_FULL_NAME)
        self.pw = self.form.add("Kata sandi", _password(), FIELD_PASSWORD, "Minimal 8 karakter, berisi huruf dan angka")
        self.pw2 = self.form.add("Ulangi kata sandi", _password(), "confirm")
        v.addWidget(self.form)
        create = primary("Buat akun Admin")
        create.setMinimumHeight(40)
        create.clicked.connect(self._create)
        v.addWidget(create)
        _lay = QVBoxLayout(self)
        _lay.setContentsMargins(0, 0, 0, 0)
        _lay.addWidget(_centered(box))

    def _create(self) -> None:
        if self.pw.text() != self.pw2.text():
            self.form.set_errors({"confirm": "Kata sandi tidak sama"})
            return
        try:
            self.ctx.users.create(self.username.text(), self.full_name.text(), Role.ADMIN, self.pw.text())
        except AppError as e:
            self.form.set_errors(e.fields)
            self.banner.show_text(e.message)
            return
        self.done.emit()

    def _restore(self) -> None:
        if backup_flow.restore(self, self.ctx, first_run=True):
            self.done.emit()


class LoginPage(QWidget):
    done = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        box, v = _form_box(360)
        _heading(v, "Masuk ke Aset GA")
        v.addSpacing(6)
        self.banner = Banner()
        v.addWidget(self.banner)
        self.username = QLineEdit()
        self.username.setPlaceholderText("Username")
        self.pw = _password()
        self.pw.setPlaceholderText("Kata sandi")
        self.pw.returnPressed.connect(self._login)
        self.username.returnPressed.connect(self.pw.setFocus)
        v.addWidget(self.username)
        v.addWidget(self.pw)
        self.username.setMinimumHeight(40)
        self.pw.setMinimumHeight(40)
        b = primary("Masuk")
        b.setMinimumHeight(42)
        b.clicked.connect(self._login)
        v.addWidget(b)
        _lay = QVBoxLayout(self)
        _lay.setContentsMargins(0, 0, 0, 0)
        _lay.addWidget(_centered(box))

    def reset(self) -> None:
        self.banner.show_text(None)
        self.pw.clear()
        last = self.ctx.pref("last_username")
        self.username.setText(last)
        (self.pw if last else self.username).setFocus()

    def _login(self) -> None:
        try:
            user = self.ctx.users.authenticate(self.username.text(), self.pw.text())
        except AppError as e:
            self.pw.clear()
            self.banner.show_text(e.message)
            return
        self.ctx.session.login(user)
        self.ctx.set_pref("last_username", user.username)
        self.done.emit()


class LockPage(QWidget):
    """Aplikasi terkunci setelah tidak dipakai; buka dengan kata sandi."""

    unlocked = Signal()
    switch_user = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        box, v = _form_box(360)
        _heading(v, "Aplikasi terkunci")
        self.who = label("", "subtitle")
        self.who.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.who)
        self.banner = Banner()
        v.addWidget(self.banner)
        self.pw = _password()
        self.pw.setPlaceholderText("Kata sandi")
        self.pw.returnPressed.connect(self._unlock)
        self.pw.setMinimumHeight(40)
        v.addWidget(self.pw)
        row = QHBoxLayout()
        other = button("Ganti pengguna")
        other.clicked.connect(self.switch_user.emit)
        ok = primary("Buka kunci")
        ok.clicked.connect(self._unlock)
        row.addWidget(other)
        row.addStretch(1)
        row.addWidget(ok)
        v.addLayout(row)
        _lay = QVBoxLayout(self)
        _lay.setContentsMargins(0, 0, 0, 0)
        _lay.addWidget(_centered(box))

    def reset(self) -> None:
        u = self.ctx.session.user
        self.who.setText(f"{u.full_name} (@{u.username})" if u else "")
        self.banner.show_text(None)
        self.pw.clear()
        self.pw.setFocus()

    def _unlock(self) -> None:
        u = self.ctx.session.user
        try:
            user = self.ctx.users.authenticate(u.username, self.pw.text())
        except AppError as e:
            self.pw.clear()
            self.banner.show_text(e.message)
            return
        self.ctx.session.login(user)
        self.unlocked.emit()
