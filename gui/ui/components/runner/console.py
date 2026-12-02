from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout

from gui.ui.icons.svg import load_icon
from .output import RunOutput


def tool_button(icon, tooltip, parent=None):
    button = QToolButton(parent)
    button.setIcon(load_icon(icon))
    button.setIconSize(QSize(16, 16))
    button.setFixedSize(28, 28)
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class RunConsole(QFrame):
    hide_requested = Signal()
    input_submitted = Signal(str)
    eof_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("RunConsole")
        self.setMinimumHeight(140)
        self.output = RunOutput()
        header = QFrame()
        header.setObjectName("RunConsoleHeader")
        header.setFixedHeight(40)
        title = QLabel("OUTPUT")
        title.setObjectName("RunConsoleTitle")
        self.file_label = QLabel("Python")
        self.file_label.setObjectName("RunConsoleFile")
        self.badge = QLabel("Ready")
        self.badge.setObjectName("RunBadge")
        self.badge.setFixedHeight(24)
        clear = tool_button("trash.svg", "Clear output")
        clear.clicked.connect(self.output.clear)
        hide = tool_button("chevron-down.svg", "Hide output · Ctrl+J")
        hide.clicked.connect(self.hide_requested)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 0, 8, 0)
        header_layout.setSpacing(12)
        header_layout.addWidget(title)
        header_layout.addWidget(self.file_label)
        header_layout.addStretch()
        header_layout.addWidget(self.badge)
        header_layout.addWidget(clear)
        header_layout.addWidget(hide)

        self.input_row = QFrame()
        self.input_row.setObjectName("RunInputRow")
        prompt = QLabel("›")
        prompt.setObjectName("RunPrompt")
        self.input = QLineEdit()
        self.input.setObjectName("RunInput")
        self.input.setPlaceholderText("Send input to the running program...")
        self.input.setAccessibleName("Program input")
        self.input.returnPressed.connect(self.submit_input)
        send = tool_button("send.svg", "Send input · Enter")
        send.clicked.connect(self.submit_input)
        row = QHBoxLayout(self.input_row)
        row.setContentsMargins(14, 4, 8, 4)
        row.setSpacing(10)
        row.addWidget(prompt)
        row.addWidget(self.input, 1)
        row.addWidget(send)
        self.input_row.hide()
        eof = QShortcut(QKeySequence("Ctrl+D"), self.input)
        eof.activated.connect(self.eof_requested)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(self.output, 1)
        layout.addWidget(self.input_row)

    def submit_input(self):
        self.input_submitted.emit(self.input.text())

    def set_status(self, text: str, state: str) -> None:
        self.badge.setText(text)
        self.badge.setProperty("state", state)
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.badge.update()
