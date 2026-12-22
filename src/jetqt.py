import sys
import random
from PySide6 import QtCore, QtWidgets, QtGui
from PySide6.QtCore import QThread, Signal
import subprocess
from jet import full_extract, full_pack
from pathlib import Path
import tempfile
import shutil

class MainWindow(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()

        self.layout = QtWidgets.QVBoxLayout(self)
        self.layout.addWidget(TabManager())

class TabManager(QtWidgets.QTabWidget):
    def __init__(self):
        super().__init__()

        self.addTab(ExtractTab(), "Extract")
        self.addTab(ArchiveTab(), "Archive")

class ExtractTab(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()

        self.single_button = QtWidgets.QPushButton("Extract Archive")
        self.single_button.setEnabled(False)
        self.single_button.clicked.connect(self.call_extract)

        self.source_selector = FileSelectorLine(
            "Source File:",
            QtGui.QIcon.fromTheme(QtGui.QIcon.ThemeIcon.DocumentOpen),
            0
        )

        self.destination_selector = FileSelectorLine(
            "Destination Folder:",
            QtGui.QIcon.fromTheme(QtGui.QIcon.ThemeIcon.FolderOpen),
            2
        )

        def update_single_button():
            self.update_button(
                self.single_button,
                [
                    self.source_selector.line_edit.text(),
                    self.destination_selector.line_edit.text()
                ]
            )

        self.source_selector.line_edit.textChanged.connect(update_single_button)

        self.destination_selector.line_edit.textChanged.connect(update_single_button)

        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.Shape.HLine)

        self.project_button = QtWidgets.QPushButton("Extract Project")
        self.project_button.setEnabled(False)
        self.project_button.clicked.connect(self.extract_whole_project)

        self.is_extracting_project = False

        self.project_in_selector = FileSelectorLine(
            "Asset Bundles Folder:",
            QtGui.QIcon.fromTheme(QtGui.QIcon.ThemeIcon.DocumentOpen),
            2
        )

        self.project_out_selector = FileSelectorLine(
            "Output Folder:",
            QtGui.QIcon.fromTheme(QtGui.QIcon.ThemeIcon.FolderOpen),
            2
        )

        def update_project_button():
            self.update_button(
                self.project_button,
                [
                    self.project_in_selector.line_edit.text(),
                    self.project_out_selector.line_edit.text()
                ]
            )

        self.project_in_selector.line_edit.textChanged.connect(update_project_button)
        self.project_out_selector.line_edit.textChanged.connect(update_project_button)

        self.project_extract_bar = QtWidgets.QProgressBar()
        self.project_extract_bar.hide()

        self.layout = QtWidgets.QVBoxLayout(self)

        self.layout.addWidget(QtWidgets.QLabel("Single File Extract"))
        self.layout.addWidget(self.source_selector)
        self.layout.addWidget(self.destination_selector)
        self.layout.addWidget(self.single_button)

        self.layout.addWidget(line)

        self.layout.addWidget(QtWidgets.QLabel("Whole Project Extract"))
        self.layout.addWidget(self.project_in_selector)
        self.layout.addWidget(self.project_out_selector)
        self.layout.addWidget(self.project_extract_bar)
        self.layout.addWidget(self.project_button)

    @QtCore.Slot()
    def call_extract(self):
        dest_path = self.destination_selector.line_edit.text() + "/" + Path(self.source_selector.line_edit.text()).stem
        Path(dest_path).mkdir(parents=True, exist_ok=True)

        try:
            full_extract(
              self.source_selector.line_edit.text(),
              dest_path
            )
            QtWidgets.QMessageBox.information(None, "Success", "Archive extracted successfully")

        except Exception as e:
            QtWidgets.QMessageBox.critical(None, "Error", f"An error occurred:\n{e}")

    # Enable button if line edits aren't empty
    def update_button(self, button : QtWidgets.QPushButton, text_array : list[str]):
        flag = not self.is_extracting_project

        for text in text_array:
            if text == "":
                flag = False
                break

        button.setEnabled(flag)

    def extract_whole_project(self):
        source = Path(self.project_in_selector.line_edit.text())

        if (not source.is_dir()) or (not source.exists()):
            QtWidgets.QMessageBox.critical(None, "Error", "Invalid asset bundles folder")
            return

        destination = Path(self.project_out_selector.line_edit.text())

        #if not destination.is_dir():
        #    QtWidgets.QMessageBox.critical(None, "Error", "Invalid output folder")
        #    return

        destination = destination / "Battles_2_Project"

        self.worker = ProjectExtractWorker(source, destination)

        self.worker.finished.connect(self.worker_success)
        self.worker.error.connect(self.worker_error)
        self.worker.progress.connect(self.worker_progress)

        self.is_extracting_project = True
        self.project_button.setEnabled(False)

        self.worker.start()

    def worker_success(self):
        QtWidgets.QMessageBox.information(None, "Success", "Project extracted successfully")
        self.project_extract_bar.hide()

        self.is_extracting_project = False

        self.update_button(
            self.project_button,
            [
                self.project_in_selector.line_edit.text(),
                self.project_out_selector.line_edit.text()
            ]
        )

    def worker_error(self, error):
        QtWidgets.QMessageBox.critical(None, "Error", error)

    def worker_progress(self, a, b):
        self.project_extract_bar.show()
        self.project_extract_bar.setValue(a)
        self.project_extract_bar.setMaximum(b)


class ProjectExtractWorker(QThread):

    error = Signal(str)
    progress = Signal(int, int)

    def __init__(self, source, destination):
        super().__init__()
        self.source = source
        self.destination = destination

    def run(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            working_dir = Path(temp_dir)

            files = list(self.source.glob("*.jet"))

            for i, f in enumerate(files):
                if not f.is_file():
                    continue

                dest_path = working_dir / f.stem

                try:
                    dest_path.mkdir(parents=True, exist_ok=True)

                except Exception as e:
                    self.error.emit(e)

                try:
                    full_extract(f, dest_path)

                except Exception as e:
                    self.error.emit(e)

                # This should be all combined into one huge database
                # But for now I'm just deleting it
                asset_db_path = dest_path / "game_data" / "game_project" / "asset_db"
                shutil.rmtree(asset_db_path)

                assets_path = dest_path / "game_data" / "game_project" / "assets"

                try:
                    shutil.copytree(
                        assets_path,
                        self.destination,
                        ignore=shutil.ignore_patterns(".DS_Store"),
                        dirs_exist_ok=True
                    )

                except Exception as e:
                    self.error.emit(e)

                self.progress.emit(i + 1, len(files))


class ArchiveTab(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()

        self.button = QtWidgets.QPushButton("Pack Archive")
        self.button.setEnabled(False)
        self.button.clicked.connect(self.call_pack)
        self.source_selector = FileSelectorLine(
            "Source Folder:",
            QtGui.QIcon.fromTheme(QtGui.QIcon.ThemeIcon.FolderOpen),
            2
        )
        self.destination_selector = FileSelectorLine(
            "Destination File:",
            QtGui.QIcon.fromTheme(QtGui.QIcon.ThemeIcon.DocumentOpen),
            1
        )
        self.source_selector.line_edit.textChanged.connect(self.update_button)
        self.destination_selector.line_edit.textChanged.connect(self.update_button)

        self.layout = QtWidgets.QVBoxLayout(self)
        self.layout.addWidget(self.source_selector)
        self.layout.addWidget(self.destination_selector)
        self.layout.addWidget(self.button)

    @QtCore.Slot()
    def call_pack(self):
        try:
            full_pack(
                Path(self.source_selector.line_edit.text()),
                Path(self.destination_selector.line_edit.text())
            )
            QtWidgets.QMessageBox.information(None, "Success", "File saved successfully")
        except Exception as e:
            QtWidgets.QMessageBox.critical(None, "Error", f"An error occurred:\n{e}")

    def update_button(self): # Enable button if both line edits aren't empty
        self.button.setEnabled(
            self.source_selector.line_edit.text() != "" and
            self.destination_selector.line_edit.text() != ""
        )

class FileSelectorLine(QtWidgets.QWidget):
    def __init__(self, label_text : str, picker_icon : QtGui.QIcon, mode : int):
        super().__init__()

        self.line_edit = QtWidgets.QLineEdit()
        self.select_button =  QtWidgets.QPushButton(picker_icon, "")
        self.select_button.clicked.connect(lambda x: self.set_line_edit_text(self.line_edit, mode))

        self.layout = QtWidgets.QVBoxLayout(self)
        self.layout.addWidget(QtWidgets.QLabel(label_text))
        self.row = QtWidgets.QHBoxLayout()
        self.layout.addLayout(self.row)
        self.row.addWidget(self.line_edit)
        self.row.addWidget(self.select_button)

    @QtCore.Slot()
    def set_line_edit_text(self, line_edit : QtWidgets.QLineEdit, mode : int):
        match mode:
            case 0:
                self.open_file_dialog(self.line_edit)
            case 1:
                self.save_file_dialog(self.line_edit)
            case 2:
                self.open_directory_dialog(self.line_edit)

    def open_file_dialog(self, line_edit : QtWidgets.QLineEdit):
        file_name = QtWidgets.QFileDialog.getOpenFileName(
            self,
            self.tr("Select File"),
            "",
            self.tr("JET files (*.jet);; All files (*)"
        ))
        line_edit.setText(file_name[0])

    def save_file_dialog(self, line_edit : QtWidgets.QLineEdit):
        dialog = QtWidgets.QFileDialog()
        dialog.defaultSuffix = ".jet"
        file_name = dialog.getSaveFileName(
            self,
            self.tr("Save Archive"),
            "",
            self.tr("JET files (*.jet);; All files (*)"
        ))
        line_edit.setText(file_name[0])

    def open_directory_dialog(self, line_edit):
        dir_name = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            self.tr("Select Directory"),
            "",
            QtWidgets.QFileDialog.ShowDirsOnly | QtWidgets.QFileDialog.DontResolveSymlinks
        )
        line_edit.setText(dir_name)

if __name__ == "__main__":
    app = QtWidgets.QApplication([])

    app.setWindowIcon(QtGui.QIcon("media/overclock.png"))
    app.setApplicationName("JETQT")

    widget = MainWindow()
    widget.resize(400, 240)
    widget.setWindowTitle("JET Archive Manager")
    widget.show()

    sys.exit(app.exec())
