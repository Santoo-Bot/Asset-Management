"""Tabel data lengkap: kotak cari di bawah setiap judul kolom, urut dengan klik judul, urutan kolom bisa digeser (drag),
kolom bisa dipilih (ceklis), lebar kolom mengikuti isi sehingga tidak ada teks terpotong. Pengaturan disimpan per laptop."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import (
    QEvent, QItemSelectionModel, QModelIndex, QPoint, QPointF, QRect, QRectF, QSize, QSortFilterProxyModel, Qt, Signal,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSizePolicy, QStackedWidget, QStyle, QStyledItemDelegate, QTableView, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import _Delegate

SORT_ROLE = Qt.ItemDataRole.UserRole + 10
IMAGE_ROLE = Qt.ItemDataRole.UserRole + 11   # path file gambar (kolom gambar); "" = tanpa gambar
IMAGE_COL_WIDTH = 72
CHECK_COL_WIDTH = 44                          # lebar kolom kotak centang (pilih baris)


def paint_checkbox(p: QPainter, rect: QRect, state: Qt.CheckState) -> None:
    """Kotak centang bergaya aplikasi di tengah [rect]: kosong, dicentang (biru + ✓), atau sebagian (biru + garis)."""
    k = theme.c()
    s = 18.0
    box = QRectF(rect.center().x() - s / 2 + 0.5, rect.center().y() - s / 2 + 0.5, s, s)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    on = state != Qt.CheckState.Unchecked
    if on:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.PRIMARY))
    else:
        p.setPen(QPen(QColor(k["muted"]), 1.4))
        p.setBrush(QColor(k["surface"]))
    p.drawRoundedRect(box, 4.5, 4.5)
    if on:
        pen = QPen(QColor("#FFFFFF"), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if state == Qt.CheckState.Checked:
            path = QPainterPath()
            path.moveTo(box.left() + 4.4, box.center().y() + 0.3)
            path.lineTo(box.left() + 7.6, box.bottom() - 4.6)
            path.lineTo(box.right() - 4.0, box.top() + 5.0)
            p.drawPath(path)
        else:
            p.drawLine(QPointF(box.left() + 4.5, box.center().y()), QPointF(box.right() - 4.5, box.center().y()))
    p.restore()


class _CheckHeader(QHeaderView):
    """Kolom kotak centang di kiri tabel (memakai header vertikal). Klik kotak = pilih/batalkan baris itu
    tanpa menghapus pilihan baris lain."""

    def __init__(self, table: "DataTable"):
        super().__init__(Qt.Orientation.Vertical, table)
        self.table = table
        self.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.setDefaultSectionSize(42)
        self.setHighlightSections(False)
        self.setFixedWidth(CHECK_COL_WIDTH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Centang untuk memilih")

    def sizeHint(self):  # noqa: N802 - nama dari Qt
        return QSize(CHECK_COL_WIDTH, super().sizeHint().height())

    def paintSection(self, painter, rect, logical):  # noqa: N802 - nama dari Qt
        k = theme.c()
        on = self.table.is_row_checked(logical)
        painter.save()
        painter.fillRect(rect, QColor(k["select"] if on else k["surface"]))
        painter.fillRect(rect.adjusted(0, rect.height() - 1, 0, 0), QColor(k["border"]))
        painter.restore()
        paint_checkbox(painter, rect, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def mousePressEvent(self, event):  # noqa: N802 - nama dari Qt
        if event.button() == Qt.MouseButton.LeftButton:
            row = self.logicalIndexAt(event.position().toPoint())
            if row >= 0:
                self.table.toggle_row(row)
        event.accept()

    def mouseDoubleClickEvent(self, event):  # noqa: N802 - nama dari Qt
        self.mousePressEvent(event)  # klik cepat dua kali = dua kali centang/batal, seperti kotak centang biasa

    def mouseReleaseEvent(self, event):  # noqa: N802 - nama dari Qt
        event.accept()


@dataclass(frozen=True)
class Column:
    key: str
    title: str
    get: Callable[[object], str]
    sort: Callable[[object], object] | None = None   # nilai urut (angka/tanggal); None = teks
    visible: bool = True                              # tampil secara bawaan
    right: bool = False
    chip: bool = False
    image: Callable[[object], str | None] | None = None  # kolom gambar: path file foto (None = tanpa foto)


class FilterRow(QWidget):
    """Baris kotak "Cari…" tepat di atas judul kolom; tiap kotak mengikuti posisi & lebar kolomnya
    (ikut bergeser saat kolom diubah ukuran, digeser urutannya, atau tabel digulir ke samping)."""

    filter_changed = Signal(int, str)

    def __init__(self, table: QTableView, count: int):
        super().__init__()
        self.table = table
        self.editors: list[QLineEdit] = []
        for i in range(count):
            e = QLineEdit(self)
            e.setPlaceholderText("Cari…")
            e.setClearButtonEnabled(True)
            e.setStyleSheet("QLineEdit { padding: 3px 6px; border-radius: 7px; min-height: 16px; }")
            e.textChanged.connect(lambda text, col=i: self.filter_changed.emit(col, text))
            self.editors.append(e)
        h = self.editors[0].sizeHint().height() if self.editors else 24
        self.setFixedHeight(h + 10)
        hh = table.horizontalHeader()
        hh.sectionResized.connect(lambda *_: self.adjust())
        hh.sectionMoved.connect(lambda *_: self.adjust())
        table.horizontalScrollBar().valueChanged.connect(lambda *_: self.adjust())

    def resizeEvent(self, event):  # noqa: N802 - nama dari Qt
        super().resizeEvent(event)
        self.adjust()

    def showEvent(self, event):  # noqa: N802 - nama dari Qt
        super().showEvent(event)
        self.adjust()

    def adjust(self) -> None:
        hh = self.table.horizontalHeader()
        vh = self.table.verticalHeader()
        # Geser sejauh bingkai + kolom kotak centang (header vertikal) bila tampil.
        offset = self.table.frameWidth() + (vh.width() if not vh.isHidden() else 0)
        h = self.height() - 10
        for logical, e in enumerate(self.editors):
            x = hh.sectionViewportPosition(logical) + offset
            w = hh.sectionSize(logical)
            if hh.isSectionHidden(logical) or x + w <= offset or x >= self.width():
                e.hide()
                continue
            e.setGeometry(x + 4, 5, max(30, w - 8), h)
            e.show()


class _Proxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.filters: dict[int, str] = {}
        self.setSortRole(SORT_ROLE)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def set_filter(self, col: int, text: str) -> None:
        t = text.strip().lower()
        if t:
            self.filters[col] = t
        else:
            self.filters.pop(col, None)
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):  # noqa: N802 - nama dari Qt
        m = self.sourceModel()
        for col, text in self.filters.items():
            v = m.index(row, col, parent).data(Qt.ItemDataRole.DisplayRole) or ""
            if text not in v.lower():
                return False
        return True


class DataTable(QTableView):
    """Tabel data dengan pencarian per kolom. Data baris di UserRole kolom pertama (sumber)."""

    activated_row = Signal(object)
    filtered = Signal()

    def __init__(self, columns: list[Column], prefs=None, prefs_key: str = "", empty_text: str = "Tidak ada data"):
        super().__init__()
        self.columns = columns
        self.prefs = prefs
        self.prefs_key = prefs_key
        self.empty_text = empty_text
        self.chip_columns = {i for i, c in enumerate(columns) if c.chip}
        self.bold_first = True
        self.write_off_name: str | None = None
        self.empty_hint = ""
        self.empty_icon = "kosong"
        self.max_col_width: int | None = None
        self.filters_enabled = True
        self.source = QStandardItemModel(0, len(columns))
        self.source.setHorizontalHeaderLabels([c.title.upper() for c in columns])
        self.proxy = _Proxy()
        self.proxy.setSourceModel(self.source)
        self.setModel(self.proxy)
        self.header_ = self.horizontalHeader()
        self.header_.setSectionsMovable(True)
        self.header_.setSectionsClickable(True)
        self.header_.setSortIndicatorShown(True)
        self.header_.setHighlightSections(False)
        self.header_.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.filter_row = FilterRow(self, len(columns))
        self.filter_row.filter_changed.connect(self._filter)
        self.header_.sectionMoved.connect(lambda *_: self.save_state())
        self.setItemDelegate(_Delegate(self))
        self.setMouseTracking(True)
        self.setShowGrid(False)
        self.setSortingEnabled(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(42)
        self.header_.setStretchLastSection(False)
        self.header_.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.doubleClicked.connect(lambda idx: self.activated_row.emit(self.row_data(idx.row())))
        self._restore_state()
        self.header_.setSortIndicator(0, Qt.SortOrder.AscendingOrder)

    @property
    def editors(self) -> list[QLineEdit]:
        return self.filter_row.editors

    # ------------------------------------------------------------ data
    def set_rows(self, rows: list[tuple[object, object]], muted: Callable[[object], bool] | None = None) -> None:
        """[rows] = (data, objek baris) — nilai tiap kolom diambil lewat Column.get."""
        from PySide6.QtGui import QBrush, QColor

        sort_col, order = self.header_.sortIndicatorSection(), self.header_.sortIndicatorOrder()
        self.setSortingEnabled(False)
        self.source.setRowCount(0)
        gray = QBrush(QColor(theme.c()["muted"]))
        for data, row in rows:
            items = []
            for c in self.columns:
                text = c.get(row) or ""
                it = QStandardItem(text)
                if c.image is not None:
                    path = c.image(row) or ""
                    it.setData(path, IMAGE_ROLE)
                    if path:
                        # Pratinjau lebih besar saat kursor diarahkan ke foto.
                        from PySide6.QtCore import QUrl
                        it.setToolTip(f'<img src="{QUrl.fromLocalFile(path).toString()}" width="240">')
                it.setData(c.sort(row) if c.sort else text.lower(), SORT_ROLE)
                if c.right:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if muted and muted(data):
                    it.setForeground(gray)
                items.append(it)
            items[0].setData(data, Qt.ItemDataRole.UserRole)
            self.source.appendRow(items)
        self.setSortingEnabled(True)
        if 0 <= sort_col < len(self.columns):
            self.sortByColumn(sort_col, order)
        self.fit_columns()
        self.filtered.emit()

    def fit_columns(self) -> None:
        """Lebar kolom = isi terpanjang (judul, kotak cari, data) agar tidak ada yang terpotong."""
        self.resizeColumnsToContents()
        for i in range(len(self.columns)):
            self._fit_width(i, resized=True)

    def _fit_width(self, col: int, resized: bool = False) -> None:
        """Lebar satu kolom mengikuti isi (min. 110 px); kolom gambar memakai lebar tetap."""
        if self.columns[col].image is not None:
            self.setColumnWidth(col, IMAGE_COL_WIDTH)
            return
        if not resized:
            self.resizeColumnToContents(col)
        self.setColumnWidth(col, max(self.columnWidth(col) + 14, 110))

    def sizeHintForColumn(self, column: int) -> int:  # noqa: N802 - nama dari Qt
        from PySide6.QtGui import QFont, QFontMetrics

        f = QFont(self.font())
        f.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(f)
        extra = 44 if column in self.chip_columns else 28
        n = min(self.proxy.rowCount(), 3000)
        widest = max((max((fm.horizontalAdvance(line) for line in (self.proxy.index(r, column).data() or "").split("\n")), default=0)
                      for r in range(n)), default=0)
        head = fm.horizontalAdvance(self.columns[column].title.upper()) + 30
        w = max(widest + extra, head)
        return min(w, self.max_col_width) if self.max_col_width else w

    def _filter(self, col: int, text: str) -> None:
        self.proxy.set_filter(col, text)
        self.filtered.emit()

    def clear_filters(self) -> None:
        for e in self.editors:
            e.blockSignals(True)
            e.setText("")  # setText agar tombol × di kotak cari ikut hilang
            e.blockSignals(False)
            e.update()
        self.proxy.filters.clear()
        self.proxy.invalidateFilter()
        self.filtered.emit()

    def row_data(self, proxy_row: int):
        src = self.proxy.mapToSource(self.proxy.index(proxy_row, 0))
        it = self.source.item(src.row(), 0)
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def visible_data(self) -> list:
        return [self.row_data(r) for r in range(self.proxy.rowCount())]

    def selected_data(self) -> list:
        sm = self.selectionModel()
        if sm is None:
            return []
        return [self.row_data(r) for r in sorted({i.row() for i in sm.selectedRows()})]

    def current_data(self):
        sel = self.selected_data()
        return sel[0] if sel else None

    # ------------------------------------------------------------ kotak centang
    def enable_checkboxes(self) -> None:
        """Tampilkan kotak centang di kiri setiap baris dan kotak "Pilih semua" di pojok kiri atas (sejajar judul kolom).
        Centang = baris dipilih (memakai pilihan tabel yang sama dengan klik/Ctrl/Shift)."""
        self.check_header = _CheckHeader(self)
        self.setVerticalHeader(self.check_header)
        self.check_header.show()
        self.setCornerButtonEnabled(True)
        self.corner = next((b for b in self.findChildren(QAbstractButton)
                            if b.metaObject().className() == "QTableCornerButton"), None)
        if self.corner is not None:
            self.corner.installEventFilter(self)
            self.corner.setCursor(Qt.CursorShape.PointingHandCursor)
            self.corner.setToolTip("Pilih semua / batalkan semua")
        self.selectionModel().selectionChanged.connect(lambda *_: self._refresh_checks())
        self.filtered.connect(self._refresh_checks)
        self.filter_row.adjust()

    def is_row_checked(self, proxy_row: int) -> bool:
        sm = self.selectionModel()
        return sm is not None and sm.isRowSelected(proxy_row, QModelIndex())

    def toggle_row(self, proxy_row: int) -> None:
        """Centang/batalkan satu baris; pilihan baris lain tetap."""
        idx = self.proxy.index(proxy_row, 0)
        if not idx.isValid():
            return
        sm = self.selectionModel()
        sm.select(idx, QItemSelectionModel.SelectionFlag.Toggle | QItemSelectionModel.SelectionFlag.Rows)
        sm.setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)

    def select_all_state(self) -> Qt.CheckState:
        """Status kotak "Pilih semua": kosong, sebagian, atau semua baris yang tampil dipilih."""
        shown = self.proxy.rowCount()
        n = len(self.selectionModel().selectedRows()) if self.selectionModel() else 0
        if n == 0 or shown == 0:
            return Qt.CheckState.Unchecked
        return Qt.CheckState.Checked if n >= shown else Qt.CheckState.PartiallyChecked

    def toggle_all(self) -> None:
        """Semua tercentang → batalkan semua; selain itu → pilih semua baris yang tampil (hasil pencarian)."""
        if self.select_all_state() == Qt.CheckState.Checked:
            self.clearSelection()
        else:
            self.selectAll()

    def _refresh_checks(self) -> None:
        vh = self.verticalHeader()
        if vh is not None:
            vh.viewport().update()
        if getattr(self, "corner", None) is not None:
            self.corner.update()

    def eventFilter(self, obj, event):  # noqa: N802 - nama dari Qt
        if obj is getattr(self, "corner", None):
            t = event.type()
            if t == QEvent.Type.Paint:
                k = theme.c()
                p = QPainter(obj)
                p.fillRect(obj.rect(), QColor(k["surface"]))
                p.fillRect(obj.rect().adjusted(0, obj.height() - 1, 0, 0), QColor(k["border"]))
                paint_checkbox(p, obj.rect(), self.select_all_state())
                p.end()
                return True
            if t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
                if event.button() == Qt.MouseButton.LeftButton:
                    self.toggle_all()
                return True
            if t == QEvent.Type.MouseButtonRelease:
                return True
        return super().eventFilter(obj, event)

    def paintEvent(self, event):  # noqa: N802 - nama dari Qt
        super().paintEvent(event)
        if self.proxy.rowCount() == 0:
            if self.proxy.filters:
                paint_empty(self.viewport(), "cari", "Tidak ada yang cocok", "Ubah kata pencarian atau klik Hapus pencarian.")
            elif self.empty_text:
                paint_empty(self.viewport(), self.empty_icon, self.empty_text, self.empty_hint)

    # ------------------------------------------------------------ kolom
    def layout_state(self) -> list[tuple[str, bool]]:
        """Urutan tampilan sekarang: (kunci kolom, tampil?)."""
        out = []
        for v in range(len(self.columns)):
            i = self.header_.logicalIndex(v)
            out.append((self.columns[i].key, not self.isColumnHidden(i)))
        return out

    def apply_layout(self, state: list[tuple[str, bool]]) -> None:
        """Terapkan urutan & tampil/sembunyi sekaligus (kolom pertama selalu tampil)."""
        keys = [c.key for c in self.columns]
        newly_shown = []
        for target, (key, vis) in enumerate(state):
            logical = keys.index(key)
            self.header_.moveSection(self.header_.visualIndex(logical), target)
            if logical == 0:
                vis = True
            if vis and self.isColumnHidden(logical):
                newly_shown.append(logical)
            self.setColumnHidden(logical, not vis)
        for col in newly_shown:
            self._fit_width(col)
        self.filter_row.adjust()
        self.save_state()

    def edit_columns(self, anchor) -> "ColumnPopover":
        """Panel Kolom di bawah tombol: seret untuk mengurutkan, sakelar untuk tampil/sembunyi. Langsung diterapkan."""
        pop = ColumnPopover(anchor, self)
        pop.show_below(anchor)
        return pop

    def set_column_visible(self, col: int, on: bool) -> None:
        self.setColumnHidden(col, not on)
        if on:
            self._fit_width(col)
        self.filter_row.adjust()
        self.save_state()

    def reset_columns(self) -> None:
        for i, c in enumerate(self.columns):
            vis = self.header_.visualIndex(i)
            if vis != i:
                self.header_.moveSection(vis, i)
            self.setColumnHidden(i, not c.visible)
        self.fit_columns()
        self.filter_row.adjust()
        self.save_state()

    def save_state(self) -> None:
        if not self.prefs or not self.prefs_key:
            return
        order = [self.header_.logicalIndex(v) for v in range(len(self.columns))]
        self.prefs.set_pref(f"{self.prefs_key}/order", ",".join(self.columns[i].key for i in order))
        self.prefs.set_pref(f"{self.prefs_key}/hidden", ",".join(c.key for i, c in enumerate(self.columns) if self.isColumnHidden(i)))

    def _restore_state(self) -> None:
        keys = [c.key for c in self.columns]
        hidden = None
        order = None
        if self.prefs and self.prefs_key:
            h = self.prefs.pref(f"{self.prefs_key}/hidden", "\0")
            hidden = None if h == "\0" else set(filter(None, h.split(",")))
            o = self.prefs.pref(f"{self.prefs_key}/order", "")
            order = [k for k in o.split(",") if k in keys] if o else None
        for i, c in enumerate(self.columns):
            self.setColumnHidden(i, (c.key in hidden) if hidden is not None else not c.visible)
        self.setColumnHidden(0, False)
        if order:
            # Kolom baru (belum ada di urutan tersimpan) ditaruh di posisi bawaannya.
            for k in keys:
                if k not in order:
                    order.insert(min(keys.index(k), len(order)), k)
            for target, key in enumerate(order):
                logical = keys.index(key)
                self.header_.moveSection(self.header_.visualIndex(logical), target)



def paint_empty(viewport, icon_name: str, title: str, hint: str = "") -> None:
    """Tampilan kosong: ikon dalam lingkaran lembut, judul, dan petunjuk singkat."""
    from PySide6.QtGui import QFont

    from . import icons

    k = theme.c()
    p = QPainter(viewport)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = viewport.rect()
    top = min(56, max(16, r.height() // 6))
    d = 64
    circle = QRectF(r.center().x() - d / 2, r.top() + top, d, d)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(k["primary_soft"]))
    p.drawEllipse(circle)
    pm = icons.icon(icon_name if icon_name in icons.PATHS else "kosong", theme.PRIMARY, 28, 2.0).pixmap(28, 28)
    p.drawPixmap(int(circle.center().x() - 14), int(circle.center().y() - 14), pm)
    f = QFont(viewport.font())
    f.setPointSizeF(f.pointSizeF() + 1.5)
    f.setWeight(QFont.Weight.DemiBold)
    p.setFont(f)
    p.setPen(QColor(k["text"]))
    w = max(120, min(440, r.width() - 32))
    tr = QRect(int(r.center().x() - w / 2), int(circle.bottom() + 14), w, 26)
    p.drawText(tr, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), title)
    if hint:
        p.setFont(viewport.font())
        p.setPen(QColor(k["muted"]))
        hr = QRect(tr.left(), tr.bottom() + 4, w, 60)
        p.drawText(hr, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap), hint)
    p.end()


_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "mei", "jun", "jul", "agu", "sep", "okt", "nov", "des"], 1)}
_RE_DMY = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})")
_RE_DTEXT = re.compile(r"^(\d{1,2}) ([A-Za-z]{3}) (\d{4})(?: (\d{2}):(\d{2}))?")
_RE_NUM = re.compile(r"^[+−-]?\s*(?:Rp\s*)?(\d[\d.]*)(?:,(\d+))?")


def sort_key(text: str) -> str:
    """Kunci urut otomatis untuk teks sel: tanggal (dd/mm/yyyy, "5 Jan 2025 10:00"), angka/Rupiah, atau teks biasa."""
    t = (text or "").strip()
    m = _RE_DMY.match(t)
    if m:
        return f"1|{int(m[3]):04d}{int(m[2]):02d}{int(m[1]):02d}"
    m = _RE_DTEXT.match(t)
    if m and m[2].lower() in _MONTHS:
        return f"1|{int(m[3]):04d}{_MONTHS[m[2].lower()]:02d}{int(m[1]):02d}{m[4] or '00'}{m[5] or '00'}"
    m = _RE_NUM.match(t)
    if m and (not t[:1].isalpha() or t.startswith("Rp")):
        whole = int(m[1].replace(".", "") or 0)
        return f"0|{whole:020d}.{(m[2] or '0'):<6}"
    return "2|" + t.lower()


class Table(DataTable):
    """Tabel sederhana (judul kolom + daftar sel) dengan tampilan & fitur yang sama seperti tabel Aset:
    urut lewat judul, cari per kolom (bila [filters]), lebar kolom mengikuti isi. Data baris di UserRole kolom pertama."""

    current_changed = Signal(object)

    def __init__(self, headers: list[str], multi: bool = False, chips: set[int] | None = None, empty_text: str = "Belum ada data",
                 bold_first: bool = True, empty_hint: str = "", empty_icon: str = "kosong", filters: bool = False):
        cols = [Column(f"c{i}", h, (lambda cells, i=i: cells[i])) for i, h in enumerate(headers)]
        super().__init__(cols, None, "", empty_text)
        self.chip_columns = set(chips or ())
        self.bold_first = bold_first
        self.empty_hint = empty_hint
        self.empty_icon = empty_icon
        self.filters_enabled = filters
        self.model_ = self.source
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi
                              else QAbstractItemView.SelectionMode.SingleSelection)
        self.header_.setStretchLastSection(True)
        self.header_.setSectionsMovable(filters)
        self.header_.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)  # urutan asli sampai judul diklik

    def currentChanged(self, current, previous):  # noqa: N802 - nama dari Qt
        super().currentChanged(current, previous)
        if current.isValid():
            self.current_changed.emit(self.row_data(current.row()))

    def set_rows(self, rows, muted=None, align_right: set[int] | None = None) -> None:  # type: ignore[override]
        from PySide6.QtGui import QBrush

        keep = self.current_data()
        right = align_right or set()
        sort_col, order = self.header_.sortIndicatorSection(), self.header_.sortIndicatorOrder()
        self.setSortingEnabled(False)
        self.source.setRowCount(0)
        gray = QBrush(QColor(theme.c()["muted"]))
        for data, cells in rows:
            items = []
            for i, text in enumerate(cells):
                it = QStandardItem(text)
                it.setData(sort_key(text), SORT_ROLE)
                if i in right:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if muted and muted(data):
                    it.setForeground(gray)
                items.append(it)
            items[0].setData(data, Qt.ItemDataRole.UserRole)
            self.source.appendRow(items)
        self.setSortingEnabled(True)
        if 0 <= sort_col < len(self.columns):
            self.sortByColumn(sort_col, order)
        else:
            self.proxy.sort(-1)
        self.fit_columns()
        if self.wordWrap():
            # Tinggi baris mengikuti jumlah baris teks (mis. "Perubahan" di audit log) agar tidak ada yang terpotong.
            lh = self.fontMetrics().lineSpacing()
            for r in range(self.proxy.rowCount()):
                n = max((len((self.proxy.index(r, c).data() or "").split("\n")) for c in range(len(self.columns))), default=1)
                self.setRowHeight(r, max(42, n * lh + 18))
        if keep is not None:
            for r in range(self.proxy.rowCount()):
                if self.row_data(r) == keep:
                    self.selectRow(r)
                    break
        self.filtered.emit()

    def set_widths(self, widths: list[int]) -> None:
        for i, w in enumerate(widths):
            self.setColumnWidth(i, max(w, self.columnWidth(i)))


class TablePanel(QFrame):
    """Kartu tabel seragam untuk semua halaman:
    - bilah atas: [kiri] + jumlah data … Hapus pencarian (bila ada) · [kanan] · Kolom
    - bilah pilihan (muncul saat baris dipilih): "N dipilih" + aksi + Pilih semua / Batal pilih
    - baris cari per kolom, tabel, dan [footer]."""

    def __init__(self, table: DataTable, noun: str = "data", left=(), right=(), selection_actions=(), columns: bool = True,
                 framed: bool = True, select_hint: str = ""):
        super().__init__()
        from PySide6.QtGui import QKeySequence, QShortcut

        from .widgets import button, label

        self.table = table
        self.noun = noun
        self.select_hint = select_hint
        self.selection_actions = list(selection_actions)
        if framed:
            self.setObjectName("card")
        pad = 16 if framed else 0
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.bars = QStackedWidget()
        self.bars.setFixedHeight(58)
        # Bilah normal
        normal = QWidget()
        h = QHBoxLayout(normal)
        h.setContentsMargins(pad, 10, pad, 8)
        h.setSpacing(8)
        for w in left:
            h.addWidget(w)
        self.count = label("", "small", wrap=False)
        h.addWidget(self.count)
        h.addStretch(1)
        self.clear_btn = button("Hapus pencarian")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(table.clear_filters)
        self.clear_btn.hide()
        h.addWidget(self.clear_btn)
        for w in right:
            h.addWidget(w)
        self.cols_btn = button("Kolom", icon_name="kolom")
        self.cols_btn.setToolTip("Atur kolom: seret untuk mengurutkan, sakelar untuk menampilkan")
        self.cols_btn.clicked.connect(lambda: table.edit_columns(self.cols_btn))
        self.cols_btn.setVisible(columns)
        h.addWidget(self.cols_btn)
        self.bars.addWidget(normal)
        # Bilah pilihan
        sel = QWidget()
        sh = QHBoxLayout(sel)
        sh.setContentsMargins(pad - 6 if framed else 0, 8, pad - 6 if framed else 0, 6)
        self.selbar = QFrame()
        self.selbar.setObjectName("selbar")
        sb = QHBoxLayout(self.selbar)
        sb.setContentsMargins(14, 3, 6, 3)
        sb.setSpacing(6)
        self.sel_count = label("", None, wrap=False)
        self.sel_count.setObjectName("selcount")
        sb.addWidget(self.sel_count)
        self.sel_hint = label("", "small", wrap=False)
        sb.addWidget(self.sel_hint)
        sb.addStretch(1)
        for b in self.selection_actions:
            sb.addWidget(b)
        multi = table.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
        self.all_btn = button("Pilih semua")
        self.all_btn.setObjectName("ghost")
        self.all_btn.clicked.connect(table.selectAll)
        self.all_btn.setVisible(multi)
        sb.addWidget(self.all_btn)
        self.cancel_btn = button("Batal pilih")
        self.cancel_btn.setObjectName("ghost")
        self.cancel_btn.setToolTip("Batalkan pilihan (Esc)")
        self.cancel_btn.clicked.connect(table.clearSelection)
        sb.addWidget(self.cancel_btn)
        sh.addWidget(self.selbar)
        self.bars.addWidget(sel)
        v.addWidget(self.bars)
        if table.filters_enabled:
            v.addWidget(table.filter_row)
        v.addWidget(table, 1)
        self.footer = QHBoxLayout()
        self.footer.setContentsMargins(pad, 0, pad, 0)
        v.addLayout(self.footer)
        self.use_selbar = bool(self.selection_actions) or multi
        table.filtered.connect(self.update_bar)
        table.selectionModel().selectionChanged.connect(lambda *_: self.update_bar())
        esc = QShortcut(QKeySequence("Escape"), table, activated=table.clearSelection)
        esc.setContext(Qt.ShortcutContext.WidgetShortcut)  # hanya saat tabel fokus (tidak bentrok dengan Esc lain)
        table.horizontalHeader().setToolTip("Klik judul untuk mengurutkan · seret judul untuk memindahkan kolom")
        self.update_bar()

    def update_bar(self) -> None:
        t = self.table
        shown, total = t.proxy.rowCount(), t.source.rowCount()
        self.count.setText(f"{shown} dari {total} {self.noun}" if shown != total else f"{total} {self.noun}")
        self.clear_btn.setVisible(bool(t.proxy.filters))
        n = len(t.selected_data())
        if n and self.use_selbar:
            self.sel_count.setText(f"{n} dipilih")
            self.sel_hint.setText(self.select_hint if n == 1 else "")
            self.all_btn.setText(f"Pilih semua ({shown})")
            self.all_btn.setEnabled(n < shown)
            self.bars.setCurrentIndex(1)
        else:
            self.bars.setCurrentIndex(0)


class _ColumnRowDelegate(QStyledItemDelegate):
    """Baris panel Kolom: pegangan seret (titik-titik), nama kolom, sakelar tampil."""

    ROW_H = 40
    SW_W, SW_H = 34, 20

    def __init__(self, popover):
        super().__init__(popover)
        self.pop = popover

    def sizeHint(self, option, index):  # noqa: N802 - nama dari Qt
        return QSize(option.rect.width(), self.ROW_H)

    def switch_rect(self, r: QRect) -> QRect:
        return QRect(r.right() - self.SW_W - 16, r.center().y() - self.SW_H // 2, self.SW_W, self.SW_H)

    def paint(self, painter, option, index):
        k = theme.c()
        p = painter
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = option.rect.adjusted(2, 2, -2, -2)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(k["hover"]))
            p.drawRoundedRect(QRectF(r), 9, 9)
        on = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked.value
        locked = bool(index.data(Qt.ItemDataRole.UserRole + 1))
        # Pegangan seret: 2 × 3 titik.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(k["muted"] if hover else k["border"] if not on else k["muted"]))
        cx, cy = r.left() + 14, r.center().y()
        for dx in (0, 6):
            for dy in (-6, 0, 6):
                p.drawEllipse(QRectF(cx + dx - 1.6, cy + dy - 1.6, 3.2, 3.2))
        # Nama kolom.
        f = option.font
        p.setFont(f)
        p.setPen(QColor(k["text"] if on else k["muted"]))
        tr = QRect(r.left() + 34, r.top(), r.width() - 34 - self.SW_W - 24, r.height())
        text = p.fontMetrics().elidedText(index.data(Qt.ItemDataRole.DisplayRole), Qt.TextElideMode.ElideRight, tr.width())
        p.drawText(tr, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        # Sakelar.
        sw = QRectF(self.switch_rect(r))
        track = QColor(theme.PRIMARY if on else k["border"])
        if locked:
            track.setAlphaF(0.45)
        p.setBrush(track)
        p.drawRoundedRect(sw, sw.height() / 2, sw.height() / 2)
        d = sw.height() - 6
        x = sw.right() - d - 3 if on else sw.left() + 3
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, sw.top() + 3, d, d))
        p.restore()

    def editorEvent(self, event, model, option, index):  # noqa: N802 - nama dari Qt
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            r = option.rect.adjusted(2, 2, -2, -2)
            if self.switch_rect(r).adjusted(-6, -6, 6, 6).contains(event.position().toPoint()):
                self.pop.toggle(index.row())
                return True
        return False


class ColumnPopover(QWidget):
    """Panel melayang di bawah tombol Kolom. Seret baris untuk mengurutkan; sakelar untuk tampil/sembunyi.
    Setiap perubahan langsung diterapkan ke tabel (tanpa tombol Terapkan)."""

    def __init__(self, parent, table: DataTable):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        from .widgets import label

        self.table = table
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        k = theme.c()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 18)  # ruang untuk bayangan
        card = QFrame()
        card.setObjectName("popover")
        card.setStyleSheet(f"QFrame#popover {{ background: {k['surface']}; border: 1px solid {k['border']}; border-radius: 14px; }}")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 60))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)
        v = QVBoxLayout(card)
        v.setContentsMargins(10, 14, 10, 10)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.setContentsMargins(8, 0, 8, 0)
        title = label("Kolom tabel", None, wrap=False)
        title.setStyleSheet("font-weight: 700; font-size: 10.5pt; background: transparent; border: none;")
        head.addWidget(title)
        head.addStretch(1)
        self.count = label("", "small", wrap=False)
        self.count.setStyleSheet("background: transparent; border: none;")
        head.addWidget(self.count)
        v.addLayout(head)
        hint = label("Seret ⠿ untuk mengatur urutan", "small", wrap=False)
        hint.setStyleSheet(f"color: {k['muted']}; padding: 0 8px 4px 8px; background: transparent; border: none;")
        v.addWidget(hint)

        self.list = QListWidget()
        self.list.setObjectName("columnList")
        self.list.setStyleSheet(
            f"QListWidget#columnList {{ background: transparent; border: none; outline: 0; }}"
            f"QListWidget#columnList::item {{ border: none; }}"
            f"QListWidget#columnList::item:selected {{ background: transparent; }}"
            f"QListWidget#columnList QScrollBar:vertical {{ width: 6px; background: transparent; margin: 2px 0; }}"
            f"QListWidget#columnList QScrollBar::handle:vertical {{ background: {k['border']}; border-radius: 3px; min-height: 30px; }}"
            f"QListWidget#columnList QScrollBar::add-line:vertical, QListWidget#columnList QScrollBar::sub-line:vertical {{ height: 0; }}")
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setDropIndicatorShown(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setMouseTracking(True)
        self.list.setCursor(Qt.CursorShape.OpenHandCursor)
        self.list.setItemDelegate(_ColumnRowDelegate(self))
        v.addWidget(self.list, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(4, 4, 4, 0)
        foot.addStretch(1)
        reset = QPushButton("Kembalikan susunan bawaan")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.setFlat(True)
        reset.setStyleSheet(f"QPushButton {{ color: {theme.PRIMARY}; border: none; background: transparent; padding: 6px 8px; font-weight: 600; }}"
                            f"QPushButton:hover {{ background: {k['hover']}; border-radius: 8px; }}")
        reset.clicked.connect(self.reset)
        foot.addWidget(reset)
        v.addLayout(foot)

        self._fill(table.layout_state())
        self.list.model().rowsMoved.connect(lambda *_: self._sync())
        self.setFixedWidth(330)
        rows = min(len(table.columns), 11)
        self.list.setFixedHeight(rows * _ColumnRowDelegate.ROW_H + 4)

    def _fill(self, state) -> None:
        titles = {c.key: c.title for c in self.table.columns}
        first_key = self.table.columns[0].key
        self.list.clear()
        for key, vis in state:
            it = QListWidgetItem(titles[key])
            it.setData(Qt.ItemDataRole.UserRole, key)
            locked = key == first_key  # kolom kunci selalu tampil
            it.setData(Qt.ItemDataRole.UserRole + 1, locked)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled)
            it.setCheckState(Qt.CheckState.Checked if (vis or locked) else Qt.CheckState.Unchecked)
            if locked:
                it.setToolTip("Kolom utama selalu ditampilkan")
            self.list.addItem(it)
        self._update_count()

    def _update_count(self) -> None:
        st = self.state()
        self.count.setText(f"{sum(1 for _, v in st if v)} dari {len(st)} tampil")

    def state(self) -> list[tuple[str, bool]]:
        out = []
        for i in range(self.list.count()):
            it = self.list.item(i)
            out.append((it.data(Qt.ItemDataRole.UserRole), it.checkState() == Qt.CheckState.Checked))
        return out

    def toggle(self, row: int) -> None:
        it = self.list.item(row)
        if it is None or it.data(Qt.ItemDataRole.UserRole + 1):
            return
        on = it.checkState() == Qt.CheckState.Checked
        it.setCheckState(Qt.CheckState.Unchecked if on else Qt.CheckState.Checked)
        self._sync()

    def reset(self) -> None:
        self._fill([(c.key, c.visible) for c in self.table.columns])
        self._sync()

    def _sync(self) -> None:
        self.table.apply_layout(self.state())
        self._update_count()
        self.list.viewport().update()

    def show_below(self, anchor) -> None:
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 2))
        x = pos.x() - self.width() + 14
        screen = anchor.screen().availableGeometry() if anchor.screen() else None
        if screen is not None:
            x = max(screen.left(), min(x, screen.right() - self.width()))
        self.move(x, pos.y() - 6)
        self.show()
