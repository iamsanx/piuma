import unittest
from unittest.mock import patch

from core.version import APP_VERSION
from gui.ui.components.packages.index import PackageIndex


class VersionIdentityTests(unittest.TestCase):
    def test_pypi_requests_use_current_application_identity(self):
        with patch("gui.ui.components.packages.index.QNetworkAccessManager") as network:
            index = PackageIndex()
            index.lookup("requests")
            request = network.return_value.get.call_args.args[0]
            self.assertEqual(bytes(request.rawHeader("User-Agent")), APP_VERSION.user_agent.encode("ascii"))
            self.assertNotEqual(bytes(request.rawHeader("User-Agent")), b"Piuma/0.0.1")
            index.cancel()
