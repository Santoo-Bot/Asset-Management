"""Akun & pengaturan: ganti kata sandi sendiri, kunci, keluar, tema, dan pengaturan aplikasi (Admin GA)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QGridLayout, QGroupBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.permissions import Access, Module
from .. import VERSION
from .users_page import ResetPasswordDialog
from ..core.models import AppError
from .widgets import Combo, button, label, notify, page_header, page_layout, primary

THEMES = [("Ikuti sistem", "SYSTEM"), ("Terang", "LIGHT"), ("Gelap", "DARK")]


class AccountPage(QWidget):
    theme_changed = Signal(str)
    lock_requested = Signal()
    logout_requested = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        v = page_layout(self)
        v.addLayout(page_header("Akun & pengaturan", label("Kata sandi, kunci aplikasi, tema, dan pengaturan aplikasi", "subtitle", wrap=False)))
        g = QGroupBox("Akun")
        gl = QVBoxLayout(g)
        self.who = label("")
        gl.addWidget(self.who)
        row = QHBoxLayout()
        pw = button("Ganti kata sandi", icon_name="kunci")
        pw.clicked.connect(self._change_password)
        lock = button("Kunci sekarang", icon_name="kunci")
        lock.clicked.connect(self.lock_requested.emit)
        out = button("Keluar", danger=True, icon_name="keluar")
        out.clicked.connect(self.logout_requested.emit)
        for b in (pw, lock, out):
            row.addWidget(b)
        row.addStretch(1)
        gl.addLayout(row)
        gl.addWidget(label("Aplikasi terkunci otomatis setelah 5 menit tidak dipakai.", "muted"))
        v.addWidget(g)

        t = QGroupBox("Tampilan")
        tl = QHBoxLayout(t)
        tl.addWidget(label("Tema", "muted", wrap=False))
        self.theme = Combo()
        self.theme.set_items(THEMES)
        self.theme.currentIndexChanged.connect(lambda _: self._theme())
        tl.addWidget(self.theme)
        tl.addStretch(1)
        v.addWidget(t)

        # Pengaturan aplikasi (sama dengan Pengaturan di Android; tersimpan di database & ikut backup).
        self.app_box = QGroupBox("Pengaturan aplikasi")
        g2 = QGridLayout(self.app_box)
        g2.setHorizontalSpacing(12)
        g2.setVerticalSpacing(8)
        self.company = QLineEdit()
        self.company.setMaxLength(60)
        self.company.setPlaceholderText("Mis. PT BCA Life")
        self.residual = QLineEdit()
        self.residual.setPlaceholderText("Mis. 10 atau 12,5")
        self.residual.setMaximumWidth(160)
        g2.addWidget(label("Nama perusahaan", "muted", wrap=False), 0, 0)
        g2.addWidget(self.company, 0, 1)
        g2.addWidget(label("Nilai residu default (%)", "muted", wrap=False), 1, 0)
        g2.addWidget(self.residual, 1, 1)
        g2.addWidget(label("Persentase harga perolehan yang tersisa di akhir umur ekonomis. Dipakai bila kategori tidak "
                           "mengatur residu sendiri.", "small"), 2, 1)
        self.app_error = label("", "error")
        self.app_error.hide()
        g2.addWidget(self.app_error, 3, 1)
        save = primary("Simpan pengaturan")
        save.clicked.connect(self._save_settings)
        row2 = QHBoxLayout()
        row2.addWidget(save)
        row2.addStretch(1)
        g2.addLayout(row2, 4, 1)
        g2.setColumnStretch(1, 1)
        v.addWidget(self.app_box)
        v.addWidget(label(f"Aset GA Desktop · build {VERSION}", "muted"))
        v.addStretch(1)

    def on_show(self) -> None:
        u = self.ctx.session.user
        self.who.setText(f"{u.full_name} (@{u.username}) · {u.role_label}" if u else "")
        self.theme.blockSignals(True)
        self.theme.set_value(self.ctx.pref("theme_mode", "SYSTEM"))
        self.theme.blockSignals(False)
        self.app_box.setVisible(self.ctx.session.can(Module.MASTER, Access.UPDATE))
        from ..core import fmt

        self.company.setText(self.ctx.settings.company_name())
        self.residual.setText(fmt.percent(self.ctx.settings.default_residual_percent()).replace("%", "").strip())
        self.app_error.hide()

    def _save_settings(self) -> None:
        try:
            self.ctx.settings.set_company_name(self.company.text())
            self.ctx.settings.set_default_residual_percent(self.residual.text())
        except AppError as e:
            self.app_error.setText(next(iter(e.fields.values()), e.message) if e.fields else e.message)
            self.app_error.show()
            return
        self.app_error.hide()
        notify(self, "Pengaturan tersimpan")

    def _theme(self) -> None:
        mode = self.theme.value() or "SYSTEM"
        self.ctx.set_pref("theme_mode", mode)
        self.theme_changed.emit(mode)

    def _change_password(self) -> None:
        from .widgets import confirm_password

        u = self.ctx.session.user
        if u is None or not confirm_password(self, self.ctx, "Masukkan kata sandi Anda saat ini."):
            return
        if ResetPasswordDialog(self, self.ctx, u, "Ganti kata sandi").exec() == QDialog.DialogCode.Accepted:
            notify(self, "Kata sandi sudah diubah")
