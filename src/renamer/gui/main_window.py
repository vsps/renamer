from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import context_menu
from ..rename_logic import EditState, StructureMismatch
from ..sequence import detect_sequences
from .style import COLORS
from .token_bar import TokenBar
from .update_banner import UpdateBanner


class PathBar(QLineEdit):
    """Path input you can paste into directly. Plain Enter is swallowed
    (so a half-typed/pasted path can't fire early); Shift+Enter confirms
    it as the folder to load."""

    confirmed = Signal(str)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & Qt.ShiftModifier:
                self.confirmed.emit(self.text())
            event.accept()
            return
        super().keyPressEvent(event)


class RenamerWindow(QWidget):
    def __init__(self, restore_last: bool = True):
        super().__init__()
        self.setWindowTitle("renamer")
        self.resize(1040, 760)

        self.folder: str | None = None
        self.sequences = []
        self._seq_by_name: dict = {}
        self.sample_name: str | None = None
        self.sample_state: EditState | None = None

        self.settings = QSettings("renamer", "renamer")
        self._build_ui()

        last = self.settings.value("last_folder", "", type=str)
        if restore_last and last and os.path.isdir(last):
            self.load_folder(last)

    # -- UI construction -------------------------------------------------

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 0)
        root.setSpacing(6)

        self.update_banner = UpdateBanner()
        root.addWidget(self.update_banner)

        browse_row = QHBoxLayout()
        self.path_edit = PathBar()
        self.path_edit.setPlaceholderText(
            "No folder selected \u2014 paste a path, Shift+Enter to confirm"
        )
        self.path_edit.confirmed.connect(self.on_path_entered)
        browse_btn = QPushButton("BROWSE\u2026")
        browse_btn.setFixedWidth(110)
        browse_btn.clicked.connect(self.on_browse)
        browse_row.addWidget(self.path_edit)
        browse_row.addWidget(browse_btn)
        if sys.platform == "win32":
            self.context_menu_btn = QPushButton("")
            self.context_menu_btn.clicked.connect(self.on_toggle_context_menu)
            browse_row.addWidget(self.context_menu_btn)
            self._refresh_context_menu_btn()
        root.addLayout(browse_row)

        sample_row = QHBoxLayout()
        sample_row.addWidget(self._section_label(
            "Sample  (drag chips to rearrange or down to TEMP to leave them out, delimiters "
            "anywhere incl. between letters, drag a number's handle to zero-pad, click a "
            "delimiter to merge/skip it, click the + between chips to join them, "
            "double-click to edit/add/split (#### = counter))"
        ))
        sample_row.addStretch(1)
        self.reset_btn = QPushButton("RESET")
        self.reset_btn.setObjectName("danger")
        self.reset_btn.setFixedWidth(110)  # same as BROWSE
        self.reset_btn.setToolTip("Throw away all edits to the sample")
        self.reset_btn.clicked.connect(self.on_reset)
        self.reset_btn.setEnabled(False)
        sample_row.addWidget(self.reset_btn)
        root.addLayout(sample_row)
        self.token_bar = TokenBar()
        self.token_bar.changed.connect(self.on_token_bar_changed)
        token_scroll = QScrollArea()
        token_scroll.setWidget(self.token_bar)
        token_scroll.setWidgetResizable(True)
        token_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        token_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        token_scroll.setFixedHeight(self.token_bar.minimumHeight() + 16)
        token_scroll.setFrameShape(QScrollArea.NoFrame)
        root.addWidget(token_scroll)

        root.addWidget(self._section_label("Output"))
        self.output_name = QLabel("")
        self.output_name.setObjectName("outputName")
        self.output_name.setAlignment(Qt.AlignCenter)
        self.output_name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(self.output_name)

        files_row = QHBoxLayout()
        files_row.addWidget(
            self._section_label("Preview  (tick the files to rename, click a row to use it as the sample)")
        )
        files_row.addStretch(1)
        self.target_count_label = QLabel("")
        files_row.addWidget(self.target_count_label)
        root.addLayout(files_row)

        self.file_table = QTableWidget(0, 2)
        self.file_table.setHorizontalHeaderLabels(["ORIGINAL", "NEW"])
        self.file_table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.file_table.setAlternatingRowColors(True)
        self.file_table.verticalHeader().setVisible(False)
        self.file_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.file_table.horizontalHeader().setHighlightSections(False)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.file_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.file_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.file_table.setShowGrid(False)
        self.file_table.setFocusPolicy(Qt.NoFocus)
        self.file_table.cellClicked.connect(self.on_row_clicked)
        self.file_table.itemChanged.connect(self.on_target_toggled)
        root.addWidget(self.file_table, 1)

        process_row = QHBoxLayout()
        process_row.addStretch(1)
        self.process_btn = QPushButton("PROCESS\u2026")
        self.process_btn.setObjectName("primary")
        self.process_btn.clicked.connect(self.on_process)
        self.process_btn.setEnabled(False)
        process_row.addWidget(self.process_btn)
        root.addLayout(process_row)

        self.status = QStatusBar()
        root.addWidget(self.status)

    def _status(self, text: str, timeout: int = 0):
        self.status.showMessage(text.upper(), timeout)

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text.upper())
        lbl.setObjectName("sectionLabel")
        return lbl

    # -- folder browsing -------------------------------------------------

    def on_browse(self):
        start = self.folder or self.settings.value("last_folder", "", type=str)
        folder = QFileDialog.getExistingDirectory(self, "Choose a source folder", start)
        if not folder:
            return
        self.load_folder(folder)

    def on_path_entered(self, text: str):
        """Shift+Enter in the path bar: accept a pasted/typed path."""
        path = text.strip().strip('"')
        if not path or not os.path.isdir(path):
            self._status(f"Not a folder: {path or '(empty)'}", 4000)
            return
        self.load_folder(path)

    def on_toggle_context_menu(self):
        try:
            if context_menu.is_installed():
                context_menu.uninstall()
            else:
                context_menu.install()
        except Exception as e:
            QMessageBox.warning(self, "renamer", f"Couldn't update the registry:\n{e}")
        self._refresh_context_menu_btn()

    def _refresh_context_menu_btn(self):
        installed = context_menu.is_installed()
        self.context_menu_btn.setText(
            "REMOVE \u201cRENAME HERE\u201d" if installed else "ADD \u201cRENAME HERE\u201d"
        )
        self.context_menu_btn.setToolTip(
            "Remove the Explorer right-click \u201cRename here\u201d entry"
            if installed
            else "Add \u201cRename here\u201d to the Explorer right-click menu for folders"
        )

    def load_folder(self, folder: str):
        self.folder = folder
        self.path_edit.setText(folder)
        self.settings.setValue("last_folder", folder)
        try:
            names = sorted(
                n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n))
            )
        except OSError as e:
            QMessageBox.warning(self, "renamer", f"Couldn't read that folder:\n{e}")
            return

        self.sequences = detect_sequences(names)
        self._seq_by_name = {}
        for seq in self.sequences:
            for m in seq.members:
                self._seq_by_name[m] = seq

        self.file_table.blockSignals(True)
        self.file_table.clearSelection()
        self.file_table.setRowCount(len(names))
        for row, name in enumerate(names):
            orig = QTableWidgetItem(name)
            orig.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            orig.setCheckState(Qt.Unchecked)
            new = QTableWidgetItem("")
            new.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.file_table.setItem(row, 0, orig)
            self.file_table.setItem(row, 1, new)
        self.file_table.blockSignals(False)

        self.sample_name = None
        self.sample_state = None
        self.token_bar.set_state(None)
        self.output_name.setText("")
        self.target_count_label.setText("")
        self.process_btn.setEnabled(False)
        self.reset_btn.setEnabled(False)
        self._status(f"{len(names)} files in {folder}")

    # -- table helpers ---------------------------------------------------

    def row_names(self) -> list[str]:
        return [self.file_table.item(r, 0).text() for r in range(self.file_table.rowCount())]

    def checked_names(self) -> list[str]:
        return [
            self.file_table.item(r, 0).text()
            for r in range(self.file_table.rowCount())
            if self.file_table.item(r, 0).checkState() == Qt.Checked
        ]

    def new_name_for(self, name: str) -> str:
        """The 'New' column text currently shown for `name`."""
        for r in range(self.file_table.rowCount()):
            if self.file_table.item(r, 0).text() == name:
                return self.file_table.item(r, 1).text()
        return ""

    # -- sample selection -------------------------------------------------

    def on_row_clicked(self, row: int, _col: int):
        self.select_sample(self.file_table.item(row, 0).text())

    def select_sample(self, name: str):
        if name == self.sample_name:
            return
        self.sample_name = name
        self.sample_state = EditState.from_name(name)
        self.token_bar.set_state(self.sample_state)

        seq = self._seq_by_name.get(name)
        self.file_table.blockSignals(True)
        for r in range(self.file_table.rowCount()):
            it = self.file_table.item(r, 0)
            if it.text() == name:
                self.file_table.selectRow(r)
            if seq and seq.is_sequence:
                it.setCheckState(Qt.Checked if it.text() in seq.members else Qt.Unchecked)
            else:
                it.setCheckState(Qt.Checked if it.text() == name else Qt.Unchecked)
        self.file_table.blockSignals(False)
        self.on_token_bar_changed()
        self.process_btn.setEnabled(True)
        self.reset_btn.setEnabled(True)

    def on_reset(self):
        """Back to the sample's freshly tokenized chips."""
        if self.sample_name is None:
            return
        self.sample_state = EditState.from_name(self.sample_name)
        self.token_bar.set_state(self.sample_state)
        self.on_token_bar_changed()
        self._status("Sample reset", 3000)

    def update_target_count(self):
        n = len(self.checked_names())
        self.target_count_label.setText(f"{n} FILE(S) MARKED AS TARGETS")

    def on_target_toggled(self, item):
        if item.column() != 0:
            return
        if self.sample_state is not None:
            self.on_token_bar_changed()
        else:
            self.update_target_count()

    # -- token bar / output list / preview sync ---------------------------

    def on_token_bar_changed(self):
        if self.sample_state is not None:
            # "####" counters number files by their place among the checked targets
            names = self.checked_names()
            self.sample_state.seq_index = (
                names.index(self.sample_name) if self.sample_name in names else 0
            )
        self.token_bar.refresh()
        self.update_preview()
        self.output_name.setText(self.sample_state.render() if self.sample_state else "")

    def build_plan(self) -> list[tuple[str, str | None, str | None]]:
        """(old, new, error) for every checked file, in list order."""
        if self.sample_state is None:
            return []
        plan = []
        for n, name in enumerate(self.checked_names()):
            try:
                new_name = (
                    self.sample_state.render(n)
                    if name == self.sample_name
                    else self.sample_state.replay_on(name, n)
                )
                plan.append((name, new_name, None))
            except StructureMismatch:
                plan.append((name, None, "doesn't match the sample's pattern"))

        # two files can't both become the same name
        counts: dict[str, int] = {}
        for _, new, err in plan:
            if not err and new:
                counts[new] = counts.get(new, 0) + 1
        return [
            (old, new, f"collides with another file: {new}")
            if (not err and new and counts[new] > 1)
            else (old, new, err)
            for old, new, err in plan
        ]

    def update_preview(self):
        """Fill the 'New' column for every ticked row."""
        self.update_target_count()
        plan = {old: (new, err) for old, new, err in self.build_plan()}
        self.file_table.blockSignals(True)
        for r in range(self.file_table.rowCount()):
            name = self.file_table.item(r, 0).text()
            cell = self.file_table.item(r, 1)
            if name not in plan:
                cell.setText("")
                continue
            new, err = plan[name]
            if err:
                cell.setText(f"\u2716 {err}")
                color = COLORS["danger"]
            elif new == name:
                cell.setText(new)
                color = COLORS["muted"]
            else:
                cell.setText(new)
                color = COLORS["text"]
            cell.setForeground(QBrush(QColor(color)))
        self.file_table.blockSignals(False)

    # -- processing -------------------------------------------------

    def on_process(self):
        if not self.sample_state or not self.folder:
            return
        plan = self.build_plan()
        if not plan:
            QMessageBox.information(self, "renamer", "No target files are checked.")
            return

        dlg = ProcessPreviewDialog(plan, self)
        if dlg.exec() != QDialog.Accepted:
            return

        done, errors = 0, []
        for old, new, err in plan:
            if err or new is None or old == new:
                continue
            src = os.path.join(self.folder, old)
            dst = os.path.join(self.folder, new)
            if os.path.exists(dst) and os.path.normcase(dst) != os.path.normcase(src):
                errors.append(f"{old} -> {new}: target already exists, skipped")
                continue
            try:
                os.rename(src, dst)
                done += 1
            except OSError as e:
                errors.append(f"{old} -> {new}: {e}")

        msg = f"Renamed {done} file(s)."
        if errors:
            msg += "\n\n" + "\n".join(errors)
        QMessageBox.information(self, "renamer", msg)
        self.load_folder(self.folder)


class ProcessPreviewDialog(QDialog):
    def __init__(self, plan, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirm rename")
        self.resize(520, 420)
        layout = QVBoxLayout(self)
        title = QLabel("THE FOLLOWING FILES WILL BE RENAMED")
        title.setObjectName("sectionLabel")
        layout.addWidget(title)

        listw = QListWidget()
        for old, new, err in plan:
            if err:
                text = f"{old}  \u2716  {err}"
            elif old == new:
                text = f"{old}  (unchanged)"
            else:
                text = f"{old}  \u2192  {new}"
            listw.addItem(QListWidgetItem(text))
        layout.addWidget(listw, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("APPLY")
        buttons.button(QDialogButtonBox.Cancel).setText("CANCEL")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
