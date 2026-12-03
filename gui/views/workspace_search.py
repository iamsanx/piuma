import logging
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import (
    QFileInfo,
    QObject,
    QRunnable,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QToolButton,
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
from gui.ui.components.search.results import (
    COUNT_ROLE,
    SearchResultDelegate,
    preview_for_hit,
)
from gui.ui.icons.files import PiumaFileIconProvider
from gui.ui.icons.svg import load_icon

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


class SearchField(QLineEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTextMargins(0, 0, 88, 0)
        self.case = self._option("Aa", "Match case")
        self.words = self._option("ab", "Match whole word")
        word_font = self.words.font()
        word_font.setUnderline(True)
        self.words.setFont(word_font)
        self.regex = self._option(".*", "Use regular expression")

    def _option(self, text: str, tooltip: str) -> QToolButton:
        button = QToolButton(self)
        button.setObjectName("SearchOption")
        button.setText(text)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setCheckable(True)
        button.setFixedSize(26, 24)
        return button

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        for index, button in enumerate((self.case, self.words, self.regex)):
            button.move(self.width() - 84 + index * 27, (self.height() - 24) // 2)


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
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(300)
        self.debounce.timeout.connect(self.search)
        self.icon_provider = PiumaFileIconProvider()
        title = QLabel("SEARCH")
        title.setObjectName("WorkspaceSearchTitle")
        self.search_button = QToolButton()
        self.search_button.setIcon(load_icon("refresh.svg", "#ABA3B6"))
        self.search_button.setToolTip("Search again · Enter")
        self.search_button.setAccessibleName("Search again")
        self.search_button.clicked.connect(self.search)
        self.cancel_button = QToolButton()
        self.cancel_button.setIcon(load_icon("stop.svg", "#ABA3B6"))
        self.cancel_button.setToolTip("Cancel search")
        self.cancel_button.setAccessibleName("Cancel search")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_search)
        close = QToolButton()
        close.setIcon(load_icon("close.svg", "#ABA3B6"))
        close.setToolTip("Return to Explorer")
        close.setAccessibleName("Return to Explorer")
        close.clicked.connect(self.close_requested.emit)
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        heading.addWidget(self.search_button)
        heading.addWidget(self.cancel_button)
        heading.addWidget(close)
        self.folder = QLabel()
        self.folder.setTextFormat(Qt.TextFormat.PlainText)
        self.folder.setObjectName("SearchFolder")
        self.folder.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.query = SearchField()
        self.query.setPlaceholderText("Search")
        self.query.setAccessibleName("Search across workspace files")
        self.query.returnPressed.connect(self.search)
        self.query.textChanged.connect(self._query_changed)
        self.case, self.words, self.regex = self.query.case, self.query.words, self.query.regex
        for control in (self.case, self.words, self.regex):
            control.toggled.connect(self._query_changed)
        self.status = QLabel("Type to search in project.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setAccessibleName("Workspace search status")
        self.results = QTreeWidget()
        self.results.setColumnCount(1)
        self.results.setHeaderHidden(True)
        self.results.setMinimumWidth(0)
        self.results.setAccessibleName("Workspace search results; click or press Enter to open")
        self.results.setUniformRowHeights(True)
        self.results.setIndentation(14)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results.setItemDelegate(SearchResultDelegate(self.results))
        self.results.itemClicked.connect(self._activate_result)
        self.results.itemActivated.connect(self._activate_result)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 0)
        layout.setSpacing(10)
        layout.addLayout(heading)
        layout.addWidget(self.folder)
        layout.addWidget(self.query)
        layout.addWidget(self.status)
        layout.addWidget(self.results, 1)
        self.set_workspace(self.root)

    def set_workspace(self, folder: str | Path) -> None:
        root = Path(folder).resolve()
        if root != self.root:
            self._query_changed()
            self.root = root
        self.folder.setText(f"In {root.name}")
        self.folder.setToolTip(str(root))

    def activate(self, selected: str = "") -> None:
        if selected and "\u2029" not in selected and len(selected) <= 200:
            self.query.setText(selected)
        self.query.setFocus()
        self.query.selectAll()
        if self.query.text() and not self.last_result.hits and self.job is None:
            self.debounce.start()

    def _query_changed(self, *_args: object) -> None:
        self.debounce.stop()
        self.cancelled_by_user = False
        self.generation += 1
        self.pending = None
        if self.job is not None:
            self.job.cancel.set()
        self.results.clear()
        self.last_result = WorkspaceSearchResult()
        self.status.setText("Type to search in project." if not self.query.text() else "Waiting to search…")
        if self.query.text() and self.isVisible():
            self.debounce.start()

    def search(self) -> None:
        self.debounce.stop()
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
        self.debounce.stop()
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
                relative = hit.path.relative_to(self.root)
                label = relative.name + (f"  {relative.parent}" if str(relative.parent) != "." else "")
                group = QTreeWidgetItem([label])
                group.setIcon(0, self.icon_provider.icon(QFileInfo(str(hit.path))))
                group.setToolTip(0, str(hit.path))
                self.results.addTopLevelItem(group)
                group.setExpanded(True)
                groups[hit.path] = group
            item = QTreeWidgetItem([f"{hit.line}: {preview_for_hit(hit).text}"])
            item.setData(0, Qt.ItemDataRole.UserRole, hit)
            item.setToolTip(0, f"{hit.path}:{hit.line}:{hit.column + 1}")
            groups[hit.path].addChild(item)
            groups[hit.path].setData(0, COUNT_ROLE, groups[hit.path].childCount())
        self.results.expandAll()
        suffix = " — cancelled" if result.cancelled else " — search limit reached; narrow the query" if result.truncated else ""
        skipped = f" · {result.skipped_files} skipped" if result.skipped_files else ""
        self.status.setText(result.error or f"{len(result.hits)} results in {len(groups)} files{suffix}")
        self.status.setToolTip(f"{result.files_searched} files searched{skipped}")

    def _activate_result(self, item: QTreeWidgetItem, _column: int) -> None:
        hit = item.data(0, Qt.ItemDataRole.UserRole)
        if hit is not None:
            self.result_requested.emit(hit)

    def shutdown(self) -> None:
        self.debounce.stop()
        self.active = False
        self.pending = None
        self.generation += 1
        if self.job is not None:
            self.job.cancel.set()
