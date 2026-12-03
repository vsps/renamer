from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..rename_logic import EditState, StructureMismatch
from ..sequence import detect_sequences
from .token_bar import TokenBar


class RenamerWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("renamer")
        self.resize(1040, 680)

        self.folder: str | None = None
        self.sequences = []
        self.sample_name: str | None = None
        self.sample_state: EditState | None = None

        self._build_ui()

    # -- UI construction -------------------------------------------------

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 0)
        root.setSpacing(8)

        browse_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText("No folder selected")
        browse_btn = QPushButton("Browse\u2026")
        browse_btn.clicked.connect(self.on_browse)
        browse_row.addWidget(self.path_edit)
        browse_row.addWidget(browse_btn)
        root.addLayout(browse_row)

        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.addWidget(self._section_label("Files  (check = rename target)"))
        self.file_list = QListWidget()
        self.file_list.itemClicked.connect(self.on_file_clicked)
        left_l.addWidget(self.file_list)
        splitter.addWidget(left)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(6)

        right_l.addWidget(self._section_label("Sample  (click a chip to delete it, drag edges to resize/pad, shift+drag to insert)"))
        self.token_bar = TokenBar()
        self.token_bar.changed.connect(self.on_token_bar_changed)
        token_scroll = QScrollArea()
        token_scroll.setWidget(self.token_bar)
        token_scroll.setWidgetResizable(False)
        token_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        token_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        token_scroll.setFixedHeight(self.token_bar.minimumHeight() + 14)
        token_scroll.setFrameShape(QScrollArea.NoFrame)
        right_l.addWidget(token_scroll)

        right_l.addWidget(self._section_label("Output order  (drag chips to reorder)"))
        self.output_list = QListWidget()
        self.output_list.setFlow(QListView.LeftToRight)
        self.output_list.setWrapping(True)
        self.output_list.setResizeMode(QListView.Adjust)
        self.output_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.output_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.output_list.setFixedHeight(46)
        self.output_list.model().rowsMoved.connect(self.on_output_reordered)
        right_l.addWidget(self.output_list)

        right_l.addWidget(self._section_label("Preview"))
        self.preview_label = QLabel("\u2014")
        self.preview_label.setObjectName("preview")
        right_l.addWidget(self.preview_label)

        self.target_count_label = QLabel("")
        right_l.addWidget(self.target_count_label)
        right_l.addStretch(1)

        process_row = QHBoxLayout()
        process_row.addStretch(1)
        self.process_btn = QPushButton("Process\u2026")
        self.process_btn.setObjectName("primary")
        self.process_btn.clicked.connect(self.on_process)
        self.process_btn.setEnabled(False)
        process_row.addWidget(self.process_btn)
        right_l.addLayout(process_row)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, 1)

        self.status = QStatusBar()
        root.addWidget(self.status)

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("sectionLabel")
        return lbl

    # -- folder browsing -------------------------------------------------

    def on_browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a source folder")
        if not folder:
            return
        self.load_folder(folder)

    def load_folder(self, folder: str):
        self.folder = folder
        self.path_edit.setText(folder)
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

        self.file_list.clear()
        for name in names:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            self.file_list.addItem(item)

        self.sample_name = None
        self.sample_state = None
        self.token_bar.set_state(None)
        self.output_list.clear()
        self.preview_label.setText("\u2014")
        self.target_count_label.setText("")
        self.process_btn.setEnabled(False)
        self.status.showMessage(f"{len(names)} files in {folder}")

    # -- sample selection -------------------------------------------------

    def on_file_clicked(self, item: QListWidgetItem):
        name = item.text()
        if name == self.sample_name:
            return
        self.sample_name = name
        self.sample_state = EditState.from_name(name)
        self.token_bar.set_state(self.sample_state)
        self.rebuild_output_list()
        self.update_preview()

        seq = self._seq_by_name.get(name)
        self.file_list.blockSignals(True)
        for i in range(self.file_list.count()):
            it = self.file_list.item(i)
            if seq and seq.is_sequence:
                it.setCheckState(Qt.Checked if it.text() in seq.members else Qt.Unchecked)
            else:
                it.setCheckState(Qt.Checked if it.text() == name else Qt.Unchecked)
        self.file_list.blockSignals(False)
        self.update_target_count()
        self.process_btn.setEnabled(True)

    def update_target_count(self):
        n = sum(
            1
            for i in range(self.file_list.count())
            if self.file_list.item(i).checkState() == Qt.Checked
        )
        self.target_count_label.setText(f"{n} file(s) marked as targets")

    # -- token bar / output list sync -------------------------------------------------

    def on_token_bar_changed(self):
        self.token_bar.refresh()
        self.rebuild_output_list()
        self.update_preview()

    def rebuild_output_list(self):
        es = self.sample_state
        if es is None:
            self.output_list.clear()
            return

        existing_order = [
            self.output_list.item(i).data(Qt.UserRole) for i in range(self.output_list.count())
        ]
        visible_kept = [i for i in existing_order if not es.tokens[i].deleted]
        newly_visible = [
            i for i in es.output_order if not es.tokens[i].deleted and i not in visible_kept
        ]
        visible = visible_kept + newly_visible
        tail = [i for i in range(len(es.tokens)) if i not in visible]
        es.reorder_output(visible + tail)

        self.output_list.blockSignals(True)
        self.output_list.clear()
        for i in visible:
            text = es.piece_text(i) or "\u2205"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, i)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
            self.output_list.addItem(item)
        self.output_list.blockSignals(False)

    def on_output_reordered(self, *_args):
        es = self.sample_state
        if es is None:
            return
        visible = [
            self.output_list.item(i).data(Qt.UserRole) for i in range(self.output_list.count())
        ]
        tail = [i for i in range(len(es.tokens)) if i not in visible]
        es.reorder_output(visible + tail)
        self.update_preview()

    def update_preview(self):
        if self.sample_state is None:
            self.preview_label.setText("\u2014")
            return
        self.preview_label.setText(self.sample_state.render())

    # -- processing -------------------------------------------------

    def on_process(self):
        if not self.sample_state or not self.folder:
            return
        targets = [
            self.file_list.item(i).text()
            for i in range(self.file_list.count())
            if self.file_list.item(i).checkState() == Qt.Checked
        ]
        if not targets:
            QMessageBox.information(self, "renamer", "No target files are checked.")
            return

        plan = []
        for name in targets:
            try:
                new_name = (
                    self.sample_state.render()
                    if name == self.sample_name
                    else self.sample_state.replay_on(name)
                )
                plan.append((name, new_name, None))
            except StructureMismatch as e:
                plan.append((name, None, str(e)))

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
        layout.addWidget(QLabel("The following files will be renamed:"))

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
        buttons.button(QDialogButtonBox.Ok).setText("Apply")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
