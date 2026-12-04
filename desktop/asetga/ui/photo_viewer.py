"""Penampil foto aset: klik foto di detail aset untuk membukanya besar.
Gulir mouse (atau cubit di touchpad) untuk zoom, seret untuk menggeser, klik dua kali untuk perbesar / kembali pas layar.
Tombol Unduh menyimpan salinan foto dengan nama file = kode aset (mis. 2026-001.jpg)."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QVBoxLayout, QWidget,
)

from ..core.photos import download_name
from . import theme
from .widgets import button, error, label, notify, primary

MAX_SCALE = 8.0   # 800 %
STEP = 1.25


class PhotoView(QGraphicsView):
    """Gambar yang bisa di-zoom & digeser. [zoom_changed] mengirim skala sekarang (1.0 = ukuran asli)."""

    zoom_changed = Signal(float)

    def __init__(self, pixmap: QPixmap):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.item = QGraphicsPixmapItem(pixmap)
        self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.scene().addItem(self.item)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setBackgroundBrush(QColor("#0E1216"))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fitted = True
        self.viewport().grabGesture(Qt.GestureType.PinchGesture)

    # ------------------------------------------------------------ skala
    def scale_now(self) -> float:
        return self.transform().m11()

    def fit_scale(self) -> float:
        """Skala agar seluruh foto terlihat (tidak lebih besar dari ukuran asli)."""
        r = self.item.boundingRect()
        vp = self.viewport().rect()
        if r.width() <= 0 or r.height() <= 0 or vp.width() <= 0 or vp.height() <= 0:
            return 1.0
        return min(vp.width() / r.width(), vp.height() / r.height(), 1.0)

    def fit(self) -> None:
        self.resetTransform()
        s = self.fit_scale()
        self.scale(s, s)
        self.centerOn(self.item)
        self.fitted = True
        self.zoom_changed.emit(self.scale_now())

    def set_scale(self, target: float) -> None:
        lo = self.fit_scale()
        target = max(lo, min(MAX_SCALE, target))
        f = target / self.scale_now()
        if abs(f - 1.0) > 1e-6:
            self.scale(f, f)
        self.fitted = abs(target - lo) < 1e-6
        self.zoom_changed.emit(self.scale_now())

    def zoom_in(self) -> None:
        self.set_scale(self.scale_now() * STEP)

    def zoom_out(self) -> None:
        self.set_scale(self.scale_now() / STEP)

    # ------------------------------------------------------------ input
    def wheelEvent(self, event):  # noqa: N802 - nama dari Qt
        dy = event.angleDelta().y()
        if dy:
            self.set_scale(self.scale_now() * (STEP ** (dy / 120)))
        event.accept()

    def mouseDoubleClickEvent(self, event):  # noqa: N802 - nama dari Qt
        if self.fitted:
            self.set_scale(max(self.fit_scale() * 2.5, 1.0))
            self.centerOn(self.mapToScene(event.position().toPoint()))
        else:
            self.fit()
        event.accept()

    def viewportEvent(self, event):  # noqa: N802 - nama dari Qt
        t = event.type()
        if t == QEvent.Type.NativeGesture and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
            self.set_scale(self.scale_now() * (1.0 + event.value()))
            return True
        if t == QEvent.Type.Gesture:
            pinch = event.gesture(Qt.GestureType.PinchGesture)
            if pinch is not None:
                self.set_scale(self.scale_now() * pinch.scaleFactor())
                return True
        return super().viewportEvent(event)

    def resizeEvent(self, event):  # noqa: N802 - nama dari Qt
        super().resizeEvent(event)
        if self.fitted:
            self.fit()

    def showEvent(self, event):  # noqa: N802 - nama dari Qt
        super().showEvent(event)
        self.fit()


class PhotoViewerDialog(QDialog):
    """Jendela foto besar dengan zoom dan tombol Unduh."""

    def __init__(self, parent, photo: str | Path, asset_code: str, asset_name: str = ""):
        super().__init__(parent)
        self.photo = Path(photo)
        self.code = asset_code
        self.setWindowTitle(f"Foto {asset_code}")
        self.setModal(True)
        k = theme.c()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        bar = QWidget()
        # Gaya hanya untuk bilah ini (#photoBar). Tanpa pemilih, latar putih ikut menimpa tombol di dalamnya
        # sehingga tombol Unduh (teks putih) tidak terlihat.
        bar.setObjectName("photoBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setStyleSheet(f"QWidget#photoBar {{ background: {k['surface']}; border-bottom: 1px solid {k['border']}; }}")
        h = QHBoxLayout(bar)
        h.setContentsMargins(18, 10, 14, 10)
        h.setSpacing(8)
        title = label(asset_code + (f" · {asset_name}" if asset_name else ""), None, wrap=False)
        title.setStyleSheet("font-weight: 700; border: none;")
        h.addWidget(title, 1)
        self.zoom_out_btn = button("−")
        self.zoom_out_btn.setToolTip("Perkecil (Ctrl + −)")
        self.zoom_label = label("100%", "small", wrap=False)
        self.zoom_label.setMinimumWidth(48)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setStyleSheet("border: none;")
        self.zoom_in_btn = button("+")
        self.zoom_in_btn.setToolTip("Perbesar (Ctrl + +)")
        self.fit_btn = button("Pas layar")
        self.fit_btn.setToolTip("Tampilkan seluruh foto (Ctrl + 0)")
        self.download_btn = primary("Unduh", "unduh")
        self.download_btn.setToolTip(f"Simpan foto sebagai {download_name(asset_code, self.photo.suffix)}")
        self.close_btn = button("Tutup")
        for w in (self.zoom_out_btn, self.zoom_label, self.zoom_in_btn, self.fit_btn, self.download_btn, self.close_btn):
            h.addWidget(w)
        v.addWidget(bar)

        self.view = PhotoView(QPixmap(str(self.photo)))
        v.addWidget(self.view, 1)
        hint = label("Gulir untuk zoom · seret untuk menggeser · klik dua kali untuk perbesar / pas layar", "small", wrap=False)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(f"padding: 6px; background: {k['surface']}; border-top: 1px solid {k['border']};")
        v.addWidget(hint)

        self.view.zoom_changed.connect(lambda s: self.zoom_label.setText(f"{round(s * 100)}%"))
        self.zoom_in_btn.clicked.connect(self.view.zoom_in)
        self.zoom_out_btn.clicked.connect(self.view.zoom_out)
        self.fit_btn.clicked.connect(self.view.fit)
        self.download_btn.clicked.connect(self.download)
        self.close_btn.clicked.connect(self.accept)
        from PySide6.QtGui import QKeySequence, QShortcut

        QShortcut(QKeySequence.StandardKey.ZoomIn, self, activated=self.view.zoom_in)
        QShortcut(QKeySequence("Ctrl+="), self, activated=self.view.zoom_in)
        QShortcut(QKeySequence.StandardKey.ZoomOut, self, activated=self.view.zoom_out)
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self.view.fit)

        screen = parent.screen().availableGeometry() if parent is not None and parent.screen() else None
        if screen is not None:
            self.resize(int(screen.width() * 0.8), int(screen.height() * 0.85))
        else:
            self.resize(1100, 800)

    def download(self) -> Path | None:
        return download_photo(self, self.photo, self.code)


def default_download_dir() -> Path:
    d = Path.home() / "Downloads"
    return d if d.is_dir() else Path.home()


def download_photo(parent, photo: str | Path, asset_code: str, target: str | Path | None = None) -> Path | None:
    """Simpan salinan foto. Nama yang disarankan = kode aset (mis. 2026-001.jpg), di folder Downloads.
    [target] diisi langsung oleh test; selain itu jendela Simpan dibuka."""
    src = Path(photo)
    name = download_name(asset_code, src.suffix)
    if target is None:
        chosen, _ = QFileDialog.getSaveFileName(parent, "Unduh foto aset", str(default_download_dir() / name),
                                                "Gambar (*.jpg *.jpeg *.png);;Semua file (*)")
        if not chosen:
            return None
        target = chosen
    dest = Path(target)
    if not dest.suffix:
        dest = dest.with_suffix(src.suffix or ".jpg")
    try:
        shutil.copyfile(src, dest)
    except OSError as e:
        error(parent, f"Foto tidak bisa disimpan ke {dest}: {e.strerror or e}")
        return None
    notify(parent, f"Foto disimpan: {dest.name}")
    return dest
