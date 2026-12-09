"""Dismissible startup banner for a newer GitHub release.

The network call and version compare live in `renamer.update_check`
(Qt-free); this module is just the Qt glue: run that check on a
background QThread so a slow/offline GitHub never stalls the window
opening, then show a banner if (and only if) it found something newer
that the user hasn't already dismissed with "skip this version"."""
from __future__ import annotations

import sys

from PySide6.QtCore import QSettings, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from .._version import __version__
from ..update_check import UpdateInfo, check_for_update
from .style import COLORS


class _UpdateCheckWorker(QThread):
    found = Signal(object)  # UpdateInfo | None

    def run(self):
        try:
            info = check_for_update(__version__, sys.platform)
        except Exception:
            info = None
        self.found.emit(info)


class UpdateBanner(QWidget):
    """Hidden until `start_check()` finds a newer, non-skipped release."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = QSettings("renamer", "renamer")
        self._info: UpdateInfo | None = None
        self._worker: _UpdateCheckWorker | None = None

        self.setVisible(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 8)

        self.label = QLabel("")
        self.label.setStyleSheet(f"color: {COLORS['check']};")
        layout.addWidget(self.label)
        layout.addStretch(1)

        self.download_btn = QPushButton("DOWNLOAD")
        self.download_btn.setObjectName("primary")
        self.download_btn.clicked.connect(self._on_download)
        layout.addWidget(self.download_btn)

        self.skip_btn = QPushButton("SKIP THIS VERSION")
        self.skip_btn.clicked.connect(self._on_skip)
        layout.addWidget(self.skip_btn)

        self.dismiss_btn = QPushButton("\u2715")
        self.dismiss_btn.setFixedWidth(32)
        self.dismiss_btn.setToolTip("Dismiss for now")
        self.dismiss_btn.clicked.connect(lambda: self.setVisible(False))
        layout.addWidget(self.dismiss_btn)

    def start_check(self):
        """Fire the background check. Call once, after the window is
        constructed; safe to call even though the window isn't shown
        yet, since the network call runs off the GUI thread."""
        self._worker = _UpdateCheckWorker(self)
        self._worker.found.connect(self._on_checked)
        self._worker.start()

    # -- internals ---------------------------------------------------

    def _on_checked(self, info: UpdateInfo | None):
        self._info = info
        if info is None:
            return
        if info.version == self.settings.value("skipped_update_version", "", type=str):
            return
        self.label.setText(f"RENAMER {info.version} IS AVAILABLE (YOU HAVE {__version__})")
        self.setVisible(True)

    def _on_download(self):
        if self._info:
            QDesktopServices.openUrl(QUrl(self._info.asset_url or self._info.html_url))

    def _on_skip(self):
        if self._info:
            self.settings.setValue("skipped_update_version", self._info.version)
        self.setVisible(False)
