import logging
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.search import SearchOptions
from core.workspace_search import (
    WorkspaceDocument,
    WorkspaceSearchRequest,
    WorkspaceSearchResult,
    search_workspace,
)

logger = logging.getLogger(__name__)


class SearchSignals(QObject):
    finished = Signal(int, object)


class WorkspaceSearchJob(QRunnable):
    def __init__(self, generation: int, request: WorkspaceSearchRequest) -> None:
        super().__init__()
        self.generation = generation
        self.request = request
        self.cancel = threading.Event()
        self.signals = SearchSignals()

    def run(self) -> None:
        try:
            result = search_workspace(self.request, self.cancel)
        except Exception as error:
            logger.exception("Workspace search failed")
            result = WorkspaceSearchResult(error=f"Search failed: {error}")
        self.signals.finished.emit(self.generation, result)


class WorkspaceSearchView(QWidget):
    close_requested = Signal()
    result_requested = Signal(object)

    def __init__(self, documents: Callable[[], tuple[WorkspaceDocument, ...]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.documents = documents
        self.root = Path.cwd().resolve()
        self.job: WorkspaceSearchJob | None = None
        self.pending: WorkspaceSearchRequest | None = None
        self.generation = 0
        self.active = True
        self.cancelled_by_user = False
        self.last_result = WorkspaceSearchResult()
        self.setObjectName("WorkspaceSearch")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        title = QLabel("Search in project")
        title.setObjectName("WorkspaceSearchTitle")
        back = QPushButton("Back to editor")
        back.clicked.connect(self.close_requested.emit)
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        heading.addWidget(back)
        self.folder = QLabel()
        self.folder.setTextFormat(Qt.TextFormat.PlainText)
        self.folder.setWordWrap(True)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search text or regular expression")
        self.query.setAccessibleName("Search across workspace files")
        self.query.returnPressed.connect(self.search)
        self.query.textChanged.connect(self._query_changed)
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.search)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_search)
        search_row = QHBoxLayout()
        search_row.addWidget(self.query, 1)
        search_row.addWidget(self.search_button)
        search_row.addWidget(self.cancel_button)
        self.case = QCheckBox("Match case")
        self.words = QCheckBox("Whole word")
        self.regex = QCheckBox("Regex")
        options = QHBoxLayout()
        for control in (self.case, self.words, self.regex):
            options.addWidget(control)
            control.toggled.connect(self._query_changed)
        options.addStretch()
        self.status = QLabel("Enter a query and press Search.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Workspace search status")
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["File / match", "Line", "Column"])
        self.results.setAccessibleName("Workspace search results; double-click or press Enter to open")
        self.results.setUniformRowHeights(True)
        self.results.setIndentation(18)
        self.results.header().setStretchLastSection(False)
        self.results.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.results.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.results.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.results.itemActivated.connect(self._activate_result)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addLayout(heading)
        layout.addWidget(self.folder)
        layout.addLayout(search_row)
        layout.addLayout(options)
        layout.addWidget(self.status)
        layout.addWidget(self.results, 1)
        self.set_workspace(self.root)

    def set_workspace(self, folder: str | Path) -> None:
        root = Path(folder).resolve()
        if root != self.root:
            self._query_changed()
            self.root = root
        self.folder.setText(f"Search in: {root}")

    def activate(self, selected: str = "") -> None:
        if selected and "\u2029" not in selected and len(selected) <= 200:
            self.query.setText(selected)
        self.query.setFocus()
        self.query.selectAll()

    def _query_changed(self, *_args: object) -> None:
        self.cancelled_by_user = False
        self.generation += 1
        self.pending = None
        if self.job is not None:
            self.job.cancel.set()
        self.results.clear()
        self.last_result = WorkspaceSearchResult()
        self.status.setText("Press Search to update results.")

    def search(self) -> None:
        if not self.active:
            return
        self.cancelled_by_user = False
        self.generation += 1
        self.results.clear()
        self.last_result = WorkspaceSearchResult()
        self.pending = WorkspaceSearchRequest(self.root, self.query.text(), SearchOptions(self.case.isChecked(), self.words.isChecked(), self.regex.isChecked()), self.documents())
        self.status.setText("Searching project files…")
        self.cancel_button.setEnabled(True)
        if self.job is None:
            self._launch()
        else:
            self.job.cancel.set()

    def _launch(self) -> None:
        if not self.active or self.pending is None:
            self.cancel_button.setEnabled(False)
            return
        self.job = WorkspaceSearchJob(self.generation, self.pending)
        self.pending = None
        self.job.signals.finished.connect(self._finished)
        QThreadPool.globalInstance().start(self.job)

    def cancel_search(self) -> None:
        self.cancelled_by_user = True
        self.pending = None
        if self.job is not None:
            self.job.cancel.set()
            self.status.setText("Cancelling search…")

    @Slot(int, object)
    def _finished(self, generation: int, result: WorkspaceSearchResult) -> None:
        self.job = None
        if not self.active:
            return
        if generation != self.generation:
            self._launch()
            if self.pending is None and self.job is None and self.cancelled_by_user:
                self.status.setText("Search cancelled.")
            return
        self.cancel_button.setEnabled(False)
        self.last_result = result
        self.results.clear()
        groups: dict[Path, QTreeWidgetItem] = {}
        for hit in result.hits:
            if hit.path not in groups:
                group = QTreeWidgetItem([str(hit.path.relative_to(self.root)), "", ""])
                self.results.addTopLevelItem(group)
                group.setExpanded(True)
                groups[hit.path] = group
            item = QTreeWidgetItem([hit.preview, str(hit.line), str(hit.column + 1)])
            item.setData(0, Qt.ItemDataRole.UserRole, hit)
            item.setToolTip(0, f"{hit.path}:{hit.line}:{hit.column + 1}")
            groups[hit.path].addChild(item)
        self.results.expandAll()
        suffix = " — cancelled" if result.cancelled else " — search limit reached; narrow the query" if result.truncated else ""
        skipped = f" · {result.skipped_files} skipped" if result.skipped_files else ""
        self.status.setText(result.error or f"{len(result.hits)} matches in {len(groups)} files · {result.files_searched} files searched{skipped}{suffix}")

    def _activate_result(self, item: QTreeWidgetItem, _column: int) -> None:
        hit = item.data(0, Qt.ItemDataRole.UserRole)
        if hit is not None:
            self.result_requested.emit(hit)

    def shutdown(self) -> None:
        self.active = False
        self.pending = None
        self.generation += 1
        if self.job is not None:
            self.job.cancel.set()
