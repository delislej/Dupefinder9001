

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import QRunnable, QThreadPool, QTimer
import hashlib
import os
import queue
import shutil
import multiprocessing
import sys


class Worker(QRunnable):

    def __init__(self, fn, *args, **kwargs):
        super(Worker, self).__init__()
        # Store constructor arguments (re-used for processing)
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self):
        # Initialise the runner function with passed args, kwargs.
        self.fn(*self.args, **self.kwargs)


def generate_file_md5(filepath, blocksize=128*2**20):
    """Hash in blocks, propagating read errors to the parent process."""
    m = hashlib.md5()
    with open(filepath, "rb") as f:
        for block in iter(lambda: f.read(blocksize), b""):
            m.update(block)
    return m.hexdigest()


def fileChecker(inp, outp, cores, progress=None):
    for label, folder in (("Input", inp), ("Output", outp)):
        if not folder or not os.path.isdir(folder):
            raise ValueError("{} folder does not exist: {}".format(label, folder))
    if os.path.samefile(inp, outp):
        raise ValueError("Input and output must be different folders")
    if not os.access(outp, os.W_OK | os.X_OK):
        raise PermissionError("Cannot write to output folder: {}".format(outp))

    # List the literal directory so a bracket in its name is not a glob pattern.
    with os.scandir(inp) as entries:
        files = sorted(entry.path for entry in entries
                       if "." in entry.name and not entry.name.startswith(".")
                       and entry.is_file(follow_symlinks=False))

    print("Found {} files".format(len(files)))
    seen = set()
    moves = []
    if files:
        # Pool results propagate read errors to this process. A failed worker
        # previously left the parent waiting for a queue item that never came.
        with multiprocessing.get_context("spawn").Pool(min(cores, len(files))) as pool:
            for index, digest in enumerate(pool.imap(generate_file_md5, files)):
                if digest in seen:
                    source = files[index]
                    target = os.path.join(outp, os.path.basename(source))
                    if os.path.lexists(target):
                        raise FileExistsError("Destination already exists: {}".format(target))
                    moves.append(source)
                seen.add(digest)
                if progress:
                    progress(99 * (index + 1) // len(files))

    # Finish all reads and destination checks before moving the first file.
    for source in moves:
        # Passing the directory lets shutil check for an existing name again.
        if not os.path.isdir(outp):
            raise NotADirectoryError("Output folder is missing: {}".format(outp))
        shutil.move(source, outp)
    print("Moved {} duplicates".format(len(moves)))


class EmittingStream(QtCore.QObject):
    # Create emitter to let our GUI know whenever something is printed
    textWritten = QtCore.pyqtSignal(str)

    def write(self, text):
        self.textWritten.emit(str(text))

    def flush(self):
        pass


class Ui_Dialog(object):

    def __init__(self, parent=None, **kwargs):
        self.threadpool = QThreadPool()
        self.done_q = queue.Queue()
        sys.stdout = EmittingStream(textWritten=self.normalOutputWritten)

    def __del__(self):
        sys.stdout = sys.__stdout__

    def start(self, source, target, cores):
        try:
            fileChecker(source, target, cores, self.done_q.put)
        except (OSError, ValueError) as exc:
            print("Error: {}".format(exc))
            self.done_q.put(None)
        else:
            self.done_q.put(100)

    def threader(self):
        self.progressBar.setValue(0)
        self.pushButton.setEnabled(False)
        self.worker = Worker(self.start, self.startpath.text(), self.wheretopath.text(),
                             self.coresSelector.value())
        self.threadpool.start(self.worker)
        self.timer = QTimer()
        self.timer.timeout.connect(self.updateProgbar)
        self.timer.start(10)

    def normalOutputWritten(self, text):
        # Append text to the QTextEdit.
        cursor = self.plainTextEdit.textCursor()
        cursor.movePosition(QtGui.QTextCursor.End)
        cursor.insertText(text)
        self.plainTextEdit.setTextCursor(cursor)
        self.plainTextEdit.ensureCursorVisible()

    def setupUi(self, Dialog):
        Dialog.setObjectName("Dialog")
        Dialog.resize(587, 418)

        self.coresSelector = QtWidgets.QSpinBox(Dialog)
        self.coresSelector.setGeometry(QtCore.QRect(500, 70, 42, 22))
        self.coresSelector.setMinimum(1)
        self.coresSelector.setMaximum(multiprocessing.cpu_count()-1)
        self.coresSelector.setObjectName("spinBox")

        self.label = QtWidgets.QLabel(Dialog)
        self.label.setGeometry(QtCore.QRect(500, 50, 47, 13))
        self.label.setObjectName("label")

        self.pushButton = QtWidgets.QPushButton(Dialog)
        self.pushButton.setGeometry(QtCore.QRect(230, 380, 75, 23))
        self.pushButton.setObjectName("pushButton")

        self.plainTextEdit = QtWidgets.QPlainTextEdit(Dialog)
        self.plainTextEdit.setGeometry(QtCore.QRect(30, 20, 461, 131))
        self.plainTextEdit.setObjectName("plainTextEdit")

        self.startpath = QtWidgets.QLineEdit(Dialog)
        self.startpath.setGeometry(QtCore.QRect(50, 230, 321, 20))
        self.startpath.setObjectName("startpath")

        self.wheretopath = QtWidgets.QLineEdit(Dialog)
        self.wheretopath.setGeometry(QtCore.QRect(50, 280, 321, 20))
        self.wheretopath.setObjectName("wheretopath")

        self.input = QtWidgets.QPushButton(Dialog)
        self.input.setGeometry(QtCore.QRect(380, 230, 75, 23))
        self.input.setObjectName("input")

        self.output = QtWidgets.QPushButton(Dialog)
        self.output.setGeometry(QtCore.QRect(380, 280, 75, 23))
        self.output.setObjectName("output")

        self.progressBar = QtWidgets.QProgressBar(Dialog)
        self.progressBar.setGeometry(QtCore.QRect(130, 340, 300, 23))
        self.progressBar.setProperty("value", 0)
        self.progressBar.setObjectName("progressBar")

        self.retranslateUi(Dialog)
        QtCore.QMetaObject.connectSlotsByName(Dialog)
        self.pushButton.clicked.connect(self.threader)
        self.input.clicked.connect(self.inputFolderSelect)
        self.output.clicked.connect(self.outputFolderSelect)


    def retranslateUi(self, Dialog):
        # text on widgets
        _translate = QtCore.QCoreApplication.translate
        Dialog.setWindowTitle(_translate("Dialog", "DuperFinder 9001"))
        self.pushButton.setText(_translate("Dialog", "Find dupes!"))
        self.startpath.setPlaceholderText(_translate("Dialog", "Please select a folder"))
        self.wheretopath.setPlaceholderText(_translate("Dialog", "Please select an output folder"))
        self.input.setText(_translate("Dialog", "select folder"))
        self.output.setText(_translate("Dialog", "Output folder"))
        self.label.setText(_translate("Dialog", "Cores"))

    def inputFolderSelect(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(None, "Select Directory")
        if folder:
            self.startpath.setText(folder)

    def outputFolderSelect(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(None, "Select Directory")
        if folder:
            self.wheretopath.setText(folder)

    def updateProgbar(self):
        while True:
            try:
                progress = self.done_q.get_nowait()
            except queue.Empty:
                return
            self.progressBar.setValue(progress or 0)
            if progress is None or progress == 100:
                self.timer.stop()
                self.pushButton.setEnabled(True)
                return


def run_cli(args):
    if len(args) != 3:
        print("Usage: DupeFindermultiprocess.py INPUT OUTPUT CORES", file=sys.stderr)
        return 2
    try:
        cores = int(args[2])
    except ValueError:
        cores = 1
    if not 1 <= cores <= multiprocessing.cpu_count():
        cores = 1
    try:
        fileChecker(args[0], args[1], cores)
    except (OSError, ValueError) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1:
        sys.exit(run_cli(sys.argv[1:]))
    app = QtWidgets.QApplication(sys.argv)
    Dialog = QtWidgets.QDialog()
    ui = Ui_Dialog()
    ui.setupUi(Dialog)
    Dialog.show()
    sys.exit(app.exec_())
