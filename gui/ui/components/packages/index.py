import json

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkProxyFactory,
    QNetworkReply,
    QNetworkRequest,
)

from core.packages import package_requirement
from core.version import APP_VERSION


class PackageIndex(QObject):
    found = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        QNetworkProxyFactory.setUseSystemConfiguration(True)
        self.network = QNetworkAccessManager(self)
        self.reply = None

    def lookup(self, text):
        try:
            requirement = package_requirement(text)
        except ValueError as error:
            self.failed.emit(str(error))
            return
        self.cancel()
        request = QNetworkRequest(QUrl(f"https://pypi.org/pypi/{requirement.name}/json"))
        request.setRawHeader(b"Accept", b"application/json")
        request.setRawHeader(b"User-Agent", APP_VERSION.user_agent.encode("ascii"))
        request.setTransferTimeout(15000)
        reply = self.network.get(request)
        self.reply = reply
        reply.finished.connect(lambda: self._finished(reply, str(requirement)))

    def _finished(self, reply, requirement):
        if reply is not self.reply:
            reply.deleteLater()
            return
        self.reply = None
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status == 404:
            self.failed.emit("No package with this name was found on PyPI.")
        elif reply.error() != QNetworkReply.NetworkError.NoError:
            self.failed.emit(f"Unable to reach PyPI: {reply.errorString()}")
        else:
            try:
                info = json.loads(bytes(reply.readAll()))["info"]
                self.found.emit({
                    "name": info["name"], "version": info["version"],
                    "summary": (info.get("summary") or "No description available.")[:600],
                    "requirement": requirement,
                })
            except (ValueError, KeyError, TypeError):
                self.failed.emit("Unable to read the package information from PyPI.")
        reply.deleteLater()

    def cancel(self):
        reply = self.reply
        self.reply = None
        if reply is not None:
            reply.abort()
