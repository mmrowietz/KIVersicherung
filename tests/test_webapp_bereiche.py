import unittest
from unittest.mock import patch
from http.server import SimpleHTTPRequestHandler

from backend.api.channels import ROUTES, match
from backend.api.handlers import HANDLERS
from backend.server import AppHandler


class AreaTests(unittest.TestCase):
    def test_only_listed_routes_exist(self):
        self.assertEqual(match("POST", "/api/public/applications")[:2], ("public", "public_application"))
        self.assertEqual(match("POST", "/api/customer/policies/id/changes")[2], ["id"])
        for method, path in (("GET", "/api/applications"), ("GET", "/api/database"),
                             ("GET", "/api/public/applications"), ("POST", "/api/public/applications/id/issue"),
                             ("GET", "/api/public/products/versions"), ("GET", "/api/customer/customers/merges"),
                             ("GET", "/api/customer/applications"), ("GET", "/api/internal/database"),
                             ("GET", "/api/public/product-catalog/privathaftpflicht/phv-demo/demo-1")):
            self.assertIsNone(match(method, path), path)

    def test_every_route_has_a_handler(self):
        missing = {name for routes in ROUTES.values() for _, _, name in routes} - set(HANDLERS)
        self.assertEqual(missing, set())

    def test_browser_must_revalidate_webapp_files(self):
        for path, expected in (("/app.js", 1), ("/index.html", 1), ("/api/public/health", 0)):
            handler = object.__new__(AppHandler)
            handler.path = path
            with patch.object(AppHandler, "send_header") as send, \
                    patch.object(SimpleHTTPRequestHandler, "end_headers"):
                handler.end_headers()
            self.assertEqual([c.args for c in send.call_args_list].count(("Cache-Control", "no-cache")), expected, path)

    def test_area_entrypoints_serve_the_webapp(self):
        for path in ("/", "/kundenportal", "/intern/", "/technik", "/verwaltung"):
            handler = object.__new__(AppHandler)
            handler.path = path
            with patch.object(SimpleHTTPRequestHandler, "do_GET") as serve:
                AppHandler.do_GET(handler)
                self.assertEqual(handler.path, "/index.html")
                serve.assert_called_once()
