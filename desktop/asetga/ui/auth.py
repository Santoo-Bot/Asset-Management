"""Layar awal: buat Admin pertama / pulihkan backup, masuk, dan kunci aplikasi."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.models import AppError, Role
from ..core.users import FIELD_FULL_NAME, FIELD_PASSWORD, FIELD_USERNAME
from . import backup_flow
from .widgets import Banner, Form, button, label, primary


def _paint_illustration(p, w: int, h: int) -> None:
    """Ilustrasi garis aset & inventaris (rak berisi kardus, laptop, monitor, kursi, papan cek, label QR)
    berwarna putih transparan di atas gradasi biru. Digambar dengan QPainter agar tajam di semua skala."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QPainterPath, QPen

    # Pola ikon kecil samar di seluruh panel.
    from . import icons

    pattern = ["aset", "stok", "qr", "scan", "opname", "servis", "cetak", "asuransi", "kunci", "dashboard"]
    step = 92
    i = 0
    p.setOpacity(0.07)
    for row, y in enumerate(range(18, h, step)):
        for x in range(18 + (row % 2) * step // 2, w, step):
            pm = icons.icon(pattern[i % len(pattern)], "#FFFFFF", 28, 1.6).pixmap(28, 28)
            p.drawPixmap(x, y, pm)
            i += 1
    p.setOpacity(1.0)

    # Adegan utama di sepertiga bawah panel (koordinat 400 x 230, diskalakan ke lebar panel).
    scale = min(w * 0.86 / 400, h * 0.36 / 230)
    ox = (w - 400 * scale) / 2
    oy = h - 230 * scale - 64
    p.save()
    p.translate(ox, oy)
    p.scale(scale, scale)
    line = QPen(QColor(255, 255, 255, 150), 2.2)
    line.setCapStyle(Qt.PenCapStyle.RoundCap)
    line.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    fill = QColor(255, 255, 255, 28)
    p.setPen(line)

    def box(x, y, bw, bh, r=3):
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(x, y, bw, bh), r, r)

    # Lantai
    p.drawLine(QPointF(0, 222), QPointF(400, 222))
    # Rak dengan kardus
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(14, 222), QPointF(14, 60))
    p.drawLine(QPointF(150, 222), QPointF(150, 60))
    for y in (60, 114, 168):
        p.drawLine(QPointF(14, y), QPointF(150, y))
    for x, y, bw, bh in ((22, 76, 48, 38), (76, 88, 40, 26), (22, 136, 34, 32), (62, 128, 56, 40),
                         (22, 186, 60, 36), (90, 194, 52, 28), (122, 92, 22, 22)):
        box(x, y, bw, bh)
        p.drawLine(QPointF(x + bw / 2, y), QPointF(x + bw / 2, y + bh * 0.35))  # selotip
    # Monitor di meja
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(172, 160), QPointF(330, 160))  # meja
    p.drawLine(QPointF(182, 160), QPointF(182, 222))
    p.drawLine(QPointF(320, 160), QPointF(320, 222))
    box(196, 92, 74, 50, 4)
    p.drawLine(QPointF(233, 142), QPointF(233, 154))
    p.drawLine(QPointF(220, 156), QPointF(246, 156))
    # Grafik kecil di layar
    path = QPainterPath(QPointF(206, 132))
    for pt in ((222, 120), (236, 126), (258, 104)):
        path.lineTo(*pt)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    # Laptop
    box(280, 128, 40, 26, 3)
    p.drawLine(QPointF(274, 157), QPointF(326, 157))
    # Kursi
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(342, 150, 34, 40), 6, 6)
    p.drawLine(QPointF(336, 196), QPointF(382, 196))
    p.drawLine(QPointF(359, 196), QPointF(359, 212))
    p.drawLine(QPointF(346, 222), QPointF(359, 212))
    p.drawLine(QPointF(372, 222), QPointF(359, 212))
    # Papan cek (clipboard)
    box(300, 20, 52, 66, 5)
    p.drawRoundedRect(QRectF(316, 14, 20, 10), 3, 3)
    for k, y in enumerate((38, 54, 70)):
        p.drawLine(QPointF(310, y), QPointF(314, y + 4))
        p.drawLine(QPointF(314, y + 4), QPointF(320, y - 3))
        p.drawLine(QPointF(326, y + 1), QPointF(344, y + 1))
    # Label QR menggantung
    box(196, 20, 46, 46, 4)
    p.setBrush(QColor(255, 255, 255, 120))
    p.setPen(Qt.PenStyle.NoPen)
    for cx, cy in ((202, 26), (226, 26), (202, 50)):
        p.drawRect(QRectF(cx, cy, 10, 10))
    for cx, cy in ((216, 40), (226, 50), (232, 42), (216, 54)):
        p.drawRect(QRectF(cx, cy, 5, 5))
    p.restore()


def _brand_panel() -> QWidget:
    """Panel kiri bernuansa BCA Life: ilustrasi aset & inventaris di latar, logo + nama + subjudul,
    dan hak cipta di pojok kiri bawah."""
    from PySide6.QtGui import QPainter
    from PySide6.QtWidgets import QFrame

    from ..core.about import copyright_text
    from .widgets import app_logo

    class BrandPanel(QFrame):
        def paintEvent(self, event):  # noqa: N802 - nama dari Qt
            super().paintEvent(event)  # gradasi biru dari tema
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            _paint_illustration(p, self.width(), self.height())
            p.end()

    panel = BrandPanel()
    panel.setObjectName("brandPanel")
    panel.setMinimumWidth(380)
    v = QVBoxLayout(panel)
    v.setContentsMargins(36, 40, 36, 24)
    v.setSpacing(0)
    v.addStretch(2)
    v.addWidget(app_logo(76), alignment=Qt.AlignmentFlag.AlignHCenter)
    v.addSpacing(18)
    name = label("Aset GA", "brandTitle", wrap=False)
    name.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.addWidget(name)
    v.addSpacing(6)
    sub = label("Sistem Manajemen Aset & Inventaris", "brandPoint")
    sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
    v.addWidget(sub)
    v.addStretch(5)
    foot = label(copyright_text(), None, wrap=False)
    foot.setObjectName("copyright")
    foot.setStyleSheet("font-size: 11pt; color: #FFFFFF;")
    v.addWidget(foot, alignment=Qt.AlignmentFlag.AlignLeft)
    panel.copyright = foot
    return panel


class _Split(QWidget):
    """Layar masuk dua panel; di jendela sempit panel merek disembunyikan, logo kecil tampil di atas isian
    dan hak cipta pindah ke pojok kiri bawah panel isian."""

    brand: QWidget
    compact_logo: QWidget
    compact_copyright: QWidget

    def resizeEvent(self, event):  # noqa: N802 - nama dari Qt
        wide = self.width() >= 900
        self.brand.setVisible(wide)
        self.compact_logo.setVisible(not wide)
        self.compact_copyright.setVisible(not wide)
        super().resizeEvent(event)


def _centered(inner: QWidget) -> QWidget:
    """Layar masuk dua panel: panel merek berilustrasi di kiri (lebih lebar), isian tanpa kartu di kanan."""
    from ..core.about import copyright_text
    from .widgets import app_logo

    outer = _Split()
    h = QHBoxLayout(outer)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(0)
    brand = _brand_panel()
    outer.brand = brand
    h.addWidget(brand, 3)
    right = QWidget()
    right.setMinimumWidth(inner.width() + 64)
    rv = QVBoxLayout(right)
    rv.setContentsMargins(24, 24, 24, 24)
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
    foot = label(copyright_text(), None, wrap=False)
    foot.setObjectName("copyrightCompact")
    foot.setStyleSheet("font-size: 11pt;")
    foot.hide()
    rv.addWidget(foot, alignment=Qt.AlignmentFlag.AlignLeft)
    outer.compact_copyright = foot
    h.addWidget(right, 2)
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
