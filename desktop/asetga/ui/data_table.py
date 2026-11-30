"""Tabel data lengkap: kotak cari di bawah setiap judul kolom, urut dengan klik judul, urutan kolom bisa digeser (drag),
kolom bisa dipilih (ceklis), lebar kolom mengikuti isi sehingga tidak ada teks terpotong. Pengaturan disimpan per laptop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QTableView, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import _Delegate

SORT_ROLE = Qt.ItemDataRole.UserRole + 10


@dataclass(frozen=True)
class Column:
    key: str
    title: str
    get: Callable[[object], str]
    sort: Callable[[object], object] | None = None   # nilai urut (angka/tanggal); None = teks
    visible: bool = True                              # tampil secara bawaan
    right: bool = False
    chip: bool = False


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
        offset = self.table.frameWidth()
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
            self.setColumnWidth(i, max(self.columnWidth(i) + 14, 110))

    def sizeHintForColumn(self, column: int) -> int:  # noqa: N802 - nama dari Qt
        from PySide6.QtGui import QFont, QFontMetrics

        f = QFont(self.font())
        f.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(f)
        extra = 44 if column in self.chip_columns else 28
        n = min(self.proxy.rowCount(), 3000)
        widest = max((fm.horizontalAdvance(self.proxy.index(r, column).data() or "") for r in range(n)), default=0)
        head = fm.horizontalAdvance(self.columns[column].title.upper()) + 30
        return max(widest + extra, head)

    def _filter(self, col: int, text: str) -> None:
        self.proxy.set_filter(col, text)
        self.filtered.emit()

    def clear_filters(self) -> None:
        for e in self.editors:
            e.blockSignals(True)
            e.clear()
            e.blockSignals(False)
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

    def paintEvent(self, event):  # noqa: N802 - nama dari Qt
        super().paintEvent(event)
        if self.proxy.rowCount() == 0 and self.empty_text:
            from PySide6.QtGui import QColor, QPainter

            p = QPainter(self.viewport())
            p.setPen(QColor(theme.c()["muted"]))
            p.drawText(self.viewport().rect().adjusted(0, 24, 0, 0), int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop),
                       self.empty_text)
            p.end()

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
            self.resizeColumnToContents(col)
            self.setColumnWidth(col, max(self.columnWidth(col) + 14, 110))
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
            self.resizeColumnToContents(col)
            self.setColumnWidth(col, max(self.columnWidth(col) + 14, 110))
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
            # Kolom baru (belum ada di urutan tersimpan) ditaruh di akhir.
            order += [k for k in keys if k not in order]
            for target, key in enumerate(order):
                logical = keys.index(key)
                self.header_.moveSection(self.header_.visualIndex(logical), target)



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
