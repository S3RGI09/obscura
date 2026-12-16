"""Obscura Desktop: a native PySide6 interface for encrypted backups."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QSpinBox, QStackedWidget,
    QVBoxLayout, QWidget,
)

from .workers import OperationWorker

VERSION = "2.1.0-dev"

STYLESHEET = """
* { font-family: 'Inter', 'Segoe UI', sans-serif; color: #e7edf5; }
QMainWindow, QWidget#root { background: #0b1017; }
QFrame#sidebar { background: #0e151f; border-right: 1px solid #202c3a; }
QLabel#brand { color: #f2f7fc; font-size: 19px; font-weight: 800; letter-spacing: 3px; }
QLabel#muted { color: #8292a6; }
QLabel#eyebrow { color: #56c8d8; font-size: 10px; font-weight: 800; letter-spacing: 2px; }
QLabel#pageTitle { color: #f4f7fb; font-size: 27px; font-weight: 750; }
QLabel#cardTitle { color: #f1f5fa; font-size: 15px; font-weight: 700; }
QLabel#metric { color: #57cad9; font-size: 25px; font-weight: 800; }
QFrame#panel { background: #111b27; border: 1px solid #233244; border-radius: 12px; }
QPushButton { background: #172535; border: 1px solid #2a4054; border-radius: 8px; padding: 10px 14px; color: #e8f1f8; font-weight: 650; }
QPushButton:hover { background: #20364a; border-color: #4ab8c9; }
QPushButton:disabled { color: #627184; background: #121b26; }
QPushButton#primary { background: #147d8d; border: 1px solid #219aaa; color: white; }
QPushButton#primary:hover { background: #1994a5; }
QPushButton#nav { text-align: left; background: transparent; border: 0; color: #9aabba; padding: 12px; }
QPushButton#nav:checked { color: #69d3df; background: #152b37; border-left: 3px solid #50c5d4; }
QLineEdit, QComboBox, QSpinBox { background: #0b131d; border: 1px solid #2a3a4d; border-radius: 7px; padding: 9px; selection-background-color: #147d8d; }
QCheckBox { spacing: 9px; }
QDialog { background: #0e151f; }
"""


def panel(title: str, description: str, button_text: str, callback) -> QFrame:
    frame = QFrame(objectName="panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)
    heading = QLabel(title, objectName="cardTitle")
    detail = QLabel(description, objectName="muted")
    detail.setWordWrap(True)
    action = QPushButton(button_text)
    action.setObjectName("primary")
    action.clicked.connect(callback)
    layout.addWidget(heading)
    layout.addWidget(detail)
    layout.addStretch(1)
    layout.addWidget(action)
    return frame


class ObscuraWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Obscura Desktop")
        self.resize(1120, 740)
        self.setMinimumSize(900, 620)
        self.worker: OperationWorker | None = None
        self.operation_statuses: dict[str, QLabel] = {}
        self.operation_buttons: list[QPushButton] = []
        self.secret_fields: list[QLineEdit] = []
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        sidebar = QFrame(objectName="sidebar")
        sidebar.setFixedWidth(218)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 24, 18, 20)
        side.setSpacing(8)
        side.addWidget(QLabel("◈  OBSCURA", objectName="brand"))
        side.addWidget(QLabel("SECURE ARCHIVE SYSTEM", objectName="eyebrow"))
        side.addSpacing(28)
        self.stack = QStackedWidget()
        self.nav_buttons = []
        for label, index in (("Overview", 0), ("Create backup", 1), ("Verify archive", 2), ("Restore archive", 3)):
            button = QPushButton(label, objectName="nav")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.navigate(i))
            side.addWidget(button)
            self.nav_buttons.append(button)
        side.addStretch(1)
        side.addWidget(QLabel("OBSCURA DESKTOP", objectName="eyebrow"))
        side.addWidget(QLabel(f"Version {VERSION}", objectName="muted"))
        outer.addWidget(sidebar)
        outer.addWidget(self.stack, 1)

        self.stack.addWidget(self.dashboard_page())
        self.stack.addWidget(self.operation_page("Create encrypted backup", "create"))
        self.stack.addWidget(self.operation_page("Verify backup", "verify"))
        self.stack.addWidget(self.operation_page("Restore backup", "restore"))
        self.navigate(0)
        self.statusBar().showMessage("Ready · 7-Zip archive engine")

    def navigate(self, index: int):
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)

    def dashboard_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 30, 34, 30)
        layout.setSpacing(18)
        layout.addWidget(QLabel("SECURE STORAGE / CONTROL ROOM", objectName="eyebrow"))
        layout.addWidget(QLabel("Your data. Under your control.", objectName="pageTitle"))
        intro = QLabel("Create encrypted archives, validate their integrity and restore them when needed.", objectName="muted")
        layout.addWidget(intro)
        metrics = QHBoxLayout()
        for value, label in (("AES-256", "Archive encryption"), ("SHA-256", "Volume integrity"), ("HMAC", "Manifest authentication")):
            card = QFrame(objectName="panel")
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 14, 16, 14)
            box.addWidget(QLabel(value, objectName="metric"))
            box.addWidget(QLabel(label, objectName="muted"))
            metrics.addWidget(card)
        layout.addLayout(metrics)
        layout.addWidget(QLabel("QUICK OPERATIONS", objectName="eyebrow"))
        actions = QGridLayout()
        actions.setSpacing(14)
        actions.addWidget(panel("Create a backup", "Encrypt a folder with 7-Zip AES-256 and generate authenticated integrity metadata.", "New backup  →", lambda: self.navigate(1)), 0, 0)
        actions.addWidget(panel("Verify an archive", "Check the manifest HMAC, every volume checksum and the archive itself.", "Verify archive  →", lambda: self.navigate(2)), 0, 1)
        actions.addWidget(panel("Restore your files", "Verify the backup before extracting its contents to a destination folder.", "Restore files  →", lambda: self.navigate(3)), 1, 0)
        actions.addWidget(panel("Security model", "The desktop interface reuses Obscura's existing archive and integrity routines.", "Project README", lambda: self.show_readme()), 1, 1)
        layout.addLayout(actions)
        layout.addStretch(1)
        foot = QLabel("LOCAL-FIRST  ·  NO ACCOUNT REQUIRED  ·  YOUR ARCHIVES STAY ON YOUR MACHINE", objectName="eyebrow")
        layout.addWidget(foot)
        return page

    def show_readme(self):
        QMessageBox.information(self, "Obscura", "See README.md for installation, archive format and security guidance.")

    def operation_page(self, title: str, operation: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(38, 34, 38, 30)
        layout.setSpacing(14)
        layout.addWidget(QLabel("ARCHIVE WORKFLOW", objectName="eyebrow"))
        layout.addWidget(QLabel(title, objectName="pageTitle"))
        hint = QLabel("All processing runs locally. The original command-line application remains unchanged.", objectName="muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        fields = QGridLayout()
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(12)
        widgets = {}

        def add_row(row, label, key, widget):
            fields.addWidget(QLabel(label), row, 0)
            fields.addWidget(widget, row, 1)
            widgets[key] = widget

        def path_field(row, label, key, directory=True):
            wrap = QWidget()
            line = QLineEdit()
            line.setPlaceholderText("Choose a folder…")
            browse = QPushButton("Browse")
            browse.clicked.connect(lambda: self.pick_folder(line))
            h = QHBoxLayout(wrap)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(line, 1)
            h.addWidget(browse)
            add_row(row, label, key, line)
            fields.removeWidget(fields.itemAtPosition(row, 1).widget())
            fields.addWidget(wrap, row, 1)

        row = 0
        if operation == "create":
            path_field(row, "Source folder", "source"); row += 1
            path_field(row, "Output folder", "output"); row += 1
            name = QLineEdit("backup")
            add_row(row, "Archive name", "name", name); row += 1
            compression = QCheckBox("Enable compression")
            compression.setChecked(False)
            add_row(row, "Compression", "compression", compression); row += 1
            level = QSpinBox(); level.setRange(1, 9); level.setValue(5)
            add_row(row, "Compression level", "level", level); row += 1
            volume = QComboBox(); volume.setEditable(True)
            volume.addItems(["none", "700M", "2G", "4G"])
            add_row(row, "Maximum volume size", "volume", volume); row += 1
            password = QLineEdit(); password.setEchoMode(QLineEdit.EchoMode.Password); password.setPlaceholderText("Long, unique passphrase")
            self.secret_fields.append(password)
            add_row(row, "Passphrase", "password", password); row += 1
            confirm = QLineEdit(); confirm.setEchoMode(QLineEdit.EchoMode.Password); confirm.setPlaceholderText("Repeat passphrase")
            self.secret_fields.append(confirm)
            add_row(row, "Confirm passphrase", "confirm", confirm); row += 1
        else:
            path_field(row, "Backup folder", "folder"); row += 1
            password = QLineEdit(); password.setEchoMode(QLineEdit.EchoMode.Password); password.setPlaceholderText("Backup passphrase")
            self.secret_fields.append(password)
            add_row(row, "Passphrase", "password", password); row += 1
            if operation == "restore":
                path_field(row, "Restore destination", "destination"); row += 1

        layout.addLayout(fields)
        layout.addSpacing(8)
        operation_status = QLabel("Ready. Select the required folders and options.", objectName="muted")
        operation_status.setWordWrap(True)
        self.operation_statuses[operation] = operation_status
        layout.addWidget(operation_status)
        layout.addStretch(1)
        run = QPushButton({"create": "Encrypt and create backup", "verify": "Verify archive", "restore": "Verify and restore"}[operation], objectName="primary")
        run.setMinimumHeight(44)
        run.clicked.connect(lambda: self.start_operation(operation, widgets, run))
        self.operation_buttons.append(run)
        layout.addWidget(run)
        return page

    def pick_folder(self, line: QLineEdit):
        chosen = QFileDialog.getExistingDirectory(self, "Select folder", line.text() or str(Path.home()))
        if chosen:
            line.setText(chosen)

    def start_operation(self, operation: str, widgets: dict, button: QPushButton):
        def value(key):
            widget = widgets[key]
            if isinstance(widget, QLineEdit): return widget.text().strip()
            if isinstance(widget, QCheckBox): return widget.isChecked()
            if isinstance(widget, QSpinBox): return widget.value()
            if isinstance(widget, QComboBox): return widget.currentText().strip()
            return ""

        password = value("password")
        if self.worker is not None:
            QMessageBox.information(self, "Operation in progress", "Wait for the current archive operation to finish.")
            return
        if not password:
            QMessageBox.warning(self, "Passphrase required", "Enter the archive passphrase to continue.")
            return
        options = {key: value(key) for key in widgets}
        if operation == "create":
            if len(password) < 3:
                QMessageBox.warning(self, "Passphrase too short", "Obscura requires at least 3 characters. Use a much longer passphrase for real backups.")
                return
            if password != value("confirm"):
                QMessageBox.warning(self, "Passphrases do not match", "Check both passphrase fields.")
                return
            if len(password) < 12:
                answer = QMessageBox.question(self, "Weak passphrase", "This passphrase is shorter than 12 characters. Continue anyway?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes: return
        for key in (("source", "output") if operation == "create" else (("folder", "destination") if operation == "restore" else ("folder",))):
            if not options.get(key):
                QMessageBox.warning(self, "Folder required", f"Choose a folder for {key}.")
                return
        options.pop("confirm", None)
        status_label = self.operation_statuses[operation]
        status_label.setText("Starting…")
        for operation_button in self.operation_buttons:
            operation_button.setEnabled(False)
        self.worker = OperationWorker(operation, **options)
        self.worker.progress.connect(status_label.setText)
        self.worker.succeeded.connect(lambda message: self.finish_operation(status_label, True, message))
        self.worker.failed.connect(lambda message: self.finish_operation(status_label, False, message))
        self.worker.finished.connect(self.clear_worker)
        self.worker.start()

    def clear_worker(self):
        self.worker = None
        for operation_button in self.operation_buttons:
            operation_button.setEnabled(True)

    def finish_operation(self, status_label: QLabel, success: bool, message: str):
        status_label.setText("Completed." if success else "Operation failed.")
        for field in self.secret_fields:
            field.clear()
        if success:
            QMessageBox.information(self, "Obscura · Complete", message)
        else:
            QMessageBox.critical(self, "Obscura · Error", message)

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.warning(self, "Operation in progress", "Wait for the current archive operation to finish before closing Obscura.")
            event.ignore()
            return
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Obscura Desktop")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    window = ObscuraWindow()
    window.show()
    return app.exec()
