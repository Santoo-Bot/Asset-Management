"""Layar awal: buat Admin pertama / pulihkan backup, masuk, dan kunci aplikasi."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.models import AppError, Role
from ..core.users import FIELD_FULL_NAME, FIELD_PASSWORD, FIELD_USERNAME
from . import backup_flow
from .widgets import Banner, Form, button, card, label, primary


def _brand_panel() -> QWidget:
    """Panel kiri bernuansa BCA Life: logo, nama aplikasi, dan keunggulan singkat."""
    from PySide6.QtWidgets import QFrame

    from .widgets import app_logo

    panel = QFrame()
    panel.setObjectName("brandPanel")
    panel.setMinimumWidth(360)
    v = QVBoxLayout(panel)
    v.setContentsMargins(48, 44, 48, 40)
    v.setSpacing(10)
    top = QHBoxLayout()
    top.setSpacing(12)
    logo = app_logo(44)
    top.addWidget(logo)
    name = label("Aset GA", None, wrap=False)
    name.setStyleSheet("font-size: 13pt; font-weight: 700;")
    top.addWidget(name)
    top.addStretch(1)
    v.addLayout(top)
    v.addStretch(2)
    title = label("Kelola aset & inventaris dengan rapi.", "brandTitle")
    v.addWidget(title)
    v.addSpacing(8)
    for text in ("✓  Data tersimpan di laptop ini — tetap jalan tanpa internet",
                 "✓  Label QR, scan, stok, dan servis dalam satu aplikasi",
                 "✓  Backup terenkripsi, bisa dipindah ke/dari HP"):
        v.addWidget(label(text, "brandPoint"))
    v.addStretch(3)
    v.addWidget(label("Sistem Manajemen Aset & Inventaris · General Affair", "brandPoint"))
    return panel


class _Split(QWidget):
    """Layar awal dua panel; di jendela sempit panel merek disembunyikan."""

    brand: QWidget

    def resizeEvent(self, event):  # noqa: N802 - nama dari Qt
        self.brand.setVisible(self.width() >= 980)
        super().resizeEvent(event)


def _centered(inner: QWidget) -> QWidget:
    """Layar awal dua panel: panel merek di kiri, kartu isian di tengah panel kanan."""
    outer = _Split()
    h = QHBoxLayout(outer)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(0)
    brand = _brand_panel()
    outer.brand = brand
    h.addWidget(brand, 5)
    right = QWidget()
    rh = QHBoxLayout(right)
    rh.addStretch(1)
    v = QVBoxLayout()
    v.addStretch(1)
    v.addWidget(inner)
    v.addStretch(2)
    rh.addLayout(v)
    rh.addStretch(1)
    h.addWidget(right, 6)
    return outer


def _brand(v: QVBoxLayout) -> None:
    """Logo GA di atas kartu masuk."""
    from .widgets import app_logo

    v.addWidget(app_logo(52), alignment=Qt.AlignmentFlag.AlignHCenter)
    v.addSpacing(6)


def _password() -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.EchoMode.Password)
    return e


class SetupPage(QWidget):
    """Belum ada pengguna: buat Admin GA pertama, atau pulihkan data dari backup HP."""

    done = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        box = card()
        box.setFixedWidth(500)
        v = QVBoxLayout(box)
        v.setContentsMargins(32, 28, 32, 28)
        v.setSpacing(10)
        _brand(v)
        t = label("Selamat datang di Aset GA", "title")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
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
        box = card()
        box.setFixedWidth(400)
        v = QVBoxLayout(box)
        v.setContentsMargins(32, 30, 32, 30)
        v.setSpacing(10)
        _brand(v)
        t = label("Masuk ke Aset GA", "title")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        st = label("Sistem Manajemen Aset & Inventaris", "subtitle")
        st.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(st)
        v.addSpacing(8)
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
        box = card()
        box.setFixedWidth(400)
        v = QVBoxLayout(box)
        v.setContentsMargins(32, 30, 32, 30)
        v.setSpacing(10)
        _brand(v)
        t = label("Aplikasi terkunci", "title")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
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
