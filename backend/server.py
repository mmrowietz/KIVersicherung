"""Startet den lokalen HTTP-Server für API und Weboberfläche."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path

from .api.routes import handle_api_post, handle_api_request
from .database import privacy_record_store
from .database.migrations.temporal_startup import migrate_existing_databases
from .jobs import claim_analysis, legal_agent, legal_daily, legal_opinions, market_refresh, readings
from .jobs.daily import start_background

ROOT = Path(__file__).resolve().parent.parent
WEBAPP_DIR = ROOT / "webapp"


class AppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEBAPP_DIR), **kwargs)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            if handle_api_request(self):
                return
        if path.rstrip("/") in ("", "/kundenportal", "/intern", "/technik", "/verwaltung"):
            self.path = "/index.html"
        super().do_GET()

    def end_headers(self):
        # Die API setzt no-store selbst. Dateien der Oberfläche muss der Browser vor jeder Nutzung abgleichen,
        # sonst läuft nach einem Update die alte Oberfläche gegen die neue API.
        if not getattr(self, "path", "").startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)

    def do_POST(self):
        handle_api_post(self)

    def log_message(self, format_string, *args):
        print(f"[{self.log_date_time_string()}] {format_string % args}")


def run():
    migrate_existing_databases()
    legal_opinions.run()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    privacy_record_store.mark_new_installation()
    print(f"KIVersicherung läuft lokal unter http://127.0.0.1:{port}")
    print("Beenden mit Strg+C")
    jobs, stop_legal, stop_agent = start_background(), legal_daily.start_background(), legal_agent.start_background()
    stop_analysis = claim_analysis.start_background()
    stop_readings = readings.start_background()
    stop_market = market_refresh.start_background()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer wird beendet.")
    finally:
        jobs.set()
        stop_legal()
        stop_agent()
        stop_analysis()
        stop_readings()
        stop_market()
        server.server_close()


if __name__ == "__main__":
    run()
