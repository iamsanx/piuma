from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


class SettingRow(QWidget):
    def __init__(self, title: str, description: str, control, parent=None):
        super().__init__(parent)
        self.search_text = f"{title} {description}".lower()
        self.setObjectName("SettingRow")
        self.setMinimumHeight(80)
        name = QLabel(title)
        name.setObjectName("SettingName")
        detail = QLabel(description)
        detail.setObjectName("SettingDescription")
        detail.setWordWrap(True)
        control.setAccessibleName(title)
        control.setToolTip(description)
        text = QVBoxLayout()
        text.setSpacing(5)
        text.addWidget(name)
        text.addWidget(detail)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 15, 0, 15)
        layout.setSpacing(24)
        layout.addLayout(text, 1)
        layout.addWidget(control)
