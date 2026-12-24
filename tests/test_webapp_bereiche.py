import unittest
from unittest.mock import patch
from http.server import SimpleHTTPRequestHandler

from backend.api.channels import channel_path
from backend.server import AppHandler


class AreaTests(unittest.TestCase):
    def test_channel_routes_use_shared_services(self):
        self.assertEqual(channel_path("/api/public/applications", "POST"), "/api/applications")
        self.assertEqual(channel_path("/api/customer/policies/id/changes", "POST"), "/api/policies/id/changes")
        self.assertEqual(channel_path("/api/technical/database/contracts/tables", "GET"), "/api/database/contracts/tables")
        self.assertEqual(channel_path("/api/internal/applications", "GET"), "/api/applications")
        self.assertEqual(channel_path("/api/applications", "GET"), "/api/applications")
        self.assertNotEqual(channel_path("/api/public/applications", "GET"), "/api/applications")

    def test_area_entrypoints_serve_the_webapp(self):
        for path in ("/", "/kundenportal", "/intern/", "/technik"):
            handler = object.__new__(AppHandler)
            handler.path = path
            with patch.object(SimpleHTTPRequestHandler, "do_GET") as serve:
                AppHandler.do_GET(handler)
                self.assertEqual(handler.path, "/index.html")
                serve.assert_called_once()
