from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox, QComboBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from gui.ui.components.buttons.toggle import Toggle
from gui.ui.settings.row import SettingRow
from gui.ui.styles.fonts import editor_families, safe_editor_family


class SettingsView(QWidget):
    close_requested = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        settings.set("font_family", safe_editor_family(settings.values["font_family"]))
        self.controls = {}
        self.sections = []
        self.setObjectName("SettingsView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        title = QLabel("Settings")
        title.setObjectName("SettingsTitle")
        back = QPushButton("Back to editor")
        back.setObjectName("SettingsBack")
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.clicked.connect(self.close_requested)
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        heading.addWidget(back)
        subtitle = QLabel("Changes apply immediately and are saved automatically.")
        subtitle.setObjectName("SettingsSubtitle")
        subtitle.setWordWrap(True)
        self.search = QLineEdit()
        self.search.setObjectName("SettingsSearch")
        self.search.setPlaceholderText("Search settings...")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Search settings")
        self.search.textChanged.connect(self.filter_rows)

        header = QVBoxLayout()
        header.setContentsMargins(36, 28, 36, 16)
        header.setSpacing(12)
        header.addLayout(heading)
        header.addWidget(subtitle)
        header.addSpacing(8)
        header.addWidget(self.search)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(36, 4, 36, 28)
        self.body.setSpacing(0)
        section = self.section("Files & saving")
        self.toggle(section, "auto_save", "Auto save", "Save named files after a pause in typing.")
        self.number(section, "auto_save_delay", "Auto save delay", "Wait this long after the last edit before saving.", 300, 10000, " ms", 100)
        self.choice(section, "default_newline", "New file line endings", "Existing files keep their original line endings.", [("LF", "\n"), ("CRLF", "\r\n")])

        section = self.section("Editor")
        families = editor_families()
        self.choice(section, "font_family", "Font family", "Use a monospace font for code.", [(family, family) for family in families])
        self.controls["font_family"].setFixedWidth(190)
        self.number(section, "font_size", "Font size", "Text size in the editor.", 10, 32, " px")
        self.toggle(section, "word_wrap", "Word wrap", "Keep long lines inside the editor window.")
        self.toggle(section, "line_numbers", "Line numbers", "Show the line number gutter.")
        self.toggle(section, "highlight_current_line", "Highlight current line", "Give the active line a subtle background.")
        self.toggle(section, "show_whitespace", "Show whitespace", "Make spaces and tab characters visible.")
        self.number(section, "cursor_width", "Cursor width", "Make the text cursor easier to see.", 1, 4, " px")
        self.toggle(section, "syntax_highlighting", "Syntax highlighting", "Color code using its language syntax.")
        self.toggle(section, "python_diagnostics", "Python diagnostics", "Underline undefined names, syntax errors and common mistakes as you type.")

        section = self.section("Editing")
        self.choice(section, "tab_size", "Tab size", "Number of columns in one indentation level.", [("2 spaces", 2), ("4 spaces", 4), ("8 spaces", 8)])
        self.toggle(section, "insert_spaces", "Insert spaces", "Use spaces for new indentation. Existing tab indentation is preserved.")
        self.toggle(section, "auto_indent", "Auto indent", "Carry indentation onto new lines and indent new blocks.")
        self.toggle(section, "auto_pairs", "Auto close pairs", "Close brackets and quotes, and wrap selected text.")

        section = self.section("Run")
        self.toggle(section, "clear_output_on_run", "Clear output before running", "Start each run with an empty output console.")
        self.choice(section, "run_working_directory", "Working directory", "Choose where relative file paths are resolved when running Python.", [("Workspace folder", "workspace"), ("Script folder", "script")])

        section = self.section("Workspace")
        self.toggle(section, "restore_session", "Restore previous session", "Reopen the workspace, saved file tabs and cursor positions after a normal exit.")
        self.toggle(section, "show_hidden_files", "Show hidden files", "Include hidden files and folders in the explorer.")
        self.toggle(section, "compact_tabs", "Compact tabs", "Use a smaller tab bar to leave more room for code.")
        self.toggle(section, "tab_close_buttons", "Tab close buttons", "Show a close button on every file tab. Ctrl+W always works.")

        self.empty = QLabel("No settings match your search.")
        self.empty.setObjectName("SettingsEmpty")
        self.empty.hide()
        self.body.addWidget(self.empty)
        self.body.addStretch()
        content = QWidget()
        content.setObjectName("SettingsContent")
        content.setLayout(self.body)
        content.setMaximumWidth(960)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        scroll.setWidget(content)

        reset = QPushButton("Reset defaults")
        reset.setObjectName("SettingsReset")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(settings.reset)
        footer = QHBoxLayout()
        footer.setContentsMargins(36, 12, 36, 20)
        footer.addWidget(reset)
        footer.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(header)
        layout.addWidget(scroll, 1)
        layout.addLayout(footer)
        for key, value in settings.values.items():
            self.update_control(key, value)
        settings.changed.connect(self.update_control)
        for field in self.findChildren(QLineEdit):
            field.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if (
            event.type() in {QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress}
            and event.key() == Qt.Key.Key_W
            and event.modifiers() == Qt.KeyboardModifier.ControlModifier
        ):
            event.accept()
            if event.type() == QEvent.Type.KeyPress:
                self.close_requested.emit()
            return True
        return super().eventFilter(watched, event)

    def section(self, title):
        label = QLabel(title.upper())
        label.setObjectName("SettingsSection")
        self.body.addWidget(label)
        rows = []
        self.sections.append((label, rows))
        return rows

    def add_row(self, section, key, title, description, control):
        row = SettingRow(title, description, control)
        section.append(row)
        self.body.addWidget(row)
        self.controls[key] = control

    def toggle(self, section, key, title, description):
        control = Toggle()
        self.add_row(section, key, title, description, control)
        control.toggled.connect(lambda value: self.settings.set(key, value))

    def number(self, section, key, title, description, minimum, maximum, suffix, step=1):
        control = QSpinBox()
        control.setRange(minimum, maximum)
        control.setSingleStep(step)
        control.setSuffix(suffix)
        control.setFixedWidth(118)
        control.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.add_row(section, key, title, description, control)
        control.valueChanged.connect(lambda value: self.settings.set(key, value))

    def choice(self, section, key, title, description, options):
        control = QComboBox()
        control.setFixedWidth(150)
        for label, value in options:
            control.addItem(label, value)
        self.add_row(section, key, title, description, control)
        control.currentIndexChanged.connect(lambda index: self.settings.set(key, control.itemData(index)))

    def update_control(self, key, value):
        control = self.controls[key]
        control.blockSignals(True)
        if isinstance(control, Toggle):
            control.setChecked(value)
        elif isinstance(control, QSpinBox):
            control.setValue(value)
        else:
            control.setCurrentIndex(control.findData(value))
        control.blockSignals(False)
        self.controls["auto_save_delay"].setEnabled(self.settings.values["auto_save"])

    def filter_rows(self, text):
        query = text.strip().lower()
        matches = 0
        for label, rows in self.sections:
            visible = False
            for row in rows:
                match = query in row.search_text or query in label.text().lower()
                row.setVisible(match)
                visible |= match
                matches += match
            label.setVisible(visible)
        self.empty.setVisible(matches == 0)
