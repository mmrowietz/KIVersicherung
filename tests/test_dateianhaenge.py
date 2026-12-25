"""Dateianhänge: Annahme, Prüfung vor dem Öffnen, Ablage, Zugriff, Wiederholung und Löschung."""
import hashlib
import io
import json
import os
import stat
import tempfile
import time
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from api_client import USERS, Handler
from api_client import request as call
from business_time import today
from file_samples import JPEG, pdf, png
from test_postfach import MailboxCase
from backend.api import routes
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import attachment_store
from backend.database.paths import data_dir
from backend.jobs import daily, erasure
from backend.modules.claims.repository import UnknownClaim
from backend.modules.customers import conversations
from backend.modules.customers.privacy import inventory, retention
from backend.modules.documents import attachments, file_checks, files


class CheckTests(unittest.TestCase):
    def test_type_follows_the_content(self):
        for data, kind in ((pdf(), "application/pdf"), (JPEG, "image/jpeg"), (png(), "image/png"), (b"<svg onload=x>", None),
                           (b"MZ\x90", None), (b" %PDF-1.7", None), (b"PK\x03\x04", None)):
            with self.subTest(data[:8]):
                self.assertEqual(file_checks.media_type(data), kind)

    def result(self, data):
        return file_checks.check(file_checks.media_type(data), data)[:2]

    def test_harmless_files_are_released(self):
        for data in (pdf(), pdf(packed=b"6 0 << /Type /Page >>"), pdf(packed=b"6 0 << /Type /Page >>", head=b""), pdf(b"(JavaScript ist ein Wort)"), JPEG, png()):
            with self.subTest(data[-60:]):
                self.assertEqual(self.result(data), ("released", file_checks.CLEAN))

    def test_active_and_unreadable_content_is_blocked(self):
        script = b"<< /S /JavaScript /JS (app.alert(1)) >>"
        for data, reason in (
                (pdf(script), file_checks.ACTIVE), (pdf(b"<< /S /J#61vaScript >>"), file_checks.ACTIVE), (pdf(packed=script), file_checks.ACTIVE),
                (pdf(packed=script, head=b""), file_checks.ACTIVE), (pdf(packed=script, head=b"/#46ilter /Flate#44ecode"), file_checks.ACTIVE),
                (pdf(b"<< /Type /EmbeddedFile >>"), file_checks.ACTIVE), (pdf(b"<< /S /Launch /F (x) >>"), file_checks.ACTIVE),
                (pdf(b"<< /Encrypt 9 0 R >>"), file_checks.UNREADABLE), (pdf(packed=script, head=b"/Filter /LZWDecode"), file_checks.UNREADABLE),
                (pdf(packed=script, head=b"/Filter [/ASCIIHexDecode /FlateDecode]"), file_checks.UNREADABLE),
                (pdf(packed=script, head=b"/Filter 7 0 R"), file_checks.UNREADABLE),
                (pdf(packed=script, head=b"/Filter /FlateDecode /DecodeParms << /Predictor 12 >>"), file_checks.UNREADABLE),
                (pdf().replace(b"%%EOF", b""), file_checks.INCOMPLETE), (JPEG[:-2], file_checks.INCOMPLETE), (png()[:-8], file_checks.INCOMPLETE)):
            with self.subTest(data[60:200]):
                self.assertEqual(self.result(data), ("blocked", reason))

    def test_unpacking_is_limited(self):
        with patch.object(file_checks, "MAX_UNPACKED", 1000):
            self.assertEqual(self.result(pdf(packed=bytes(5000))), ("blocked", file_checks.UNREADABLE))

    def scanner(self, code):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "scanner"
        path.write_text(f"#!/bin/sh\ncat > /dev/null\nexit {code}\n")
        path.chmod(0o700)
        return patch.dict(os.environ, {"KIV_FILE_SCANNER": str(path)})

    def test_optional_virus_scanner(self):
        for code, outcome in ((0, ("released", file_checks.CLEAN, "scanner")), (1, ("blocked", file_checks.FOUND, "scanner"))):
            with self.subTest(code), self.scanner(code):
                self.assertEqual(file_checks.check("image/jpeg", JPEG), outcome)
        for broken in (self.scanner(2), patch.dict(os.environ, {"KIV_FILE_SCANNER": "/gibt/es/nicht"})):
            with broken, self.assertRaises(file_checks.CheckUnavailable):
                file_checks.check("image/jpeg", JPEG)


class AttachmentCase(MailboxCase):
    def stored(self):
        folder = data_dir() / "anhaenge"
        return {path.name: path.read_bytes() for path in folder.iterdir()} if folder.is_dir() else {}

    def add(self, item, data=JPEG, name="foto.jpg", customer=True):
        return store.attach_to_conversation(item["id"], name, data, "ada" if customer else "bea", customer_id=self.ada if customer else None)

    def add_to_claim(self, claim, data=JPEG, name="foto.jpg", customer=True):
        return store.attach_to_claim(claim["id"], name, data, "ada" if customer else "bea", customer_id=self.ada if customer else None)


class UploadTests(AttachmentCase):
    def test_file_is_stored_checked_and_returned_unchanged(self):
        file = self.add(self.ask())
        self.assertEqual((file["state"], file["media_type"], file["size"], file["file_name"]), ("released", "image/jpeg", len(JPEG), "foto.jpg"))
        self.assertEqual(self.stored(), {file["id"]: JPEG})
        path = data_dir() / "anhaenge" / file["id"]
        self.assertEqual((stat.S_IMODE(path.stat().st_mode), stat.S_IMODE(path.parent.stat().st_mode)), (0o600, 0o700))
        content, kind, name = store.open_file(file["id"], customer_id=self.ada)
        self.assertEqual((content, kind), (JPEG, "image/jpeg"))
        self.assertRegex(name, r"^anhang-\d{4}-\d\d-\d\d-[0-9a-f]{8}\.jpg$")
        self.assertEqual(self.rows("SELECT sha256 FROM attachments")[0]["sha256"], hashlib.sha256(JPEG).hexdigest())

    def test_rejected_files_leave_nothing(self):
        item = self.ask()
        for name, data in (("a.svg", b"<svg/>"), ("a.pdf", b"MZ"), ("", JPEG), ("..", b""), (None, JPEG), ("\x00\n", JPEG), ("gross.jpg", JPEG + bytes(attachments.MAX_BYTES))):
            with self.subTest(name), self.assertRaises(ValueError):
                self.add(item, data, name)
        self.assertEqual((self.stored(), self.rows("SELECT id FROM attachments")), ({}, []))

    def test_names_lose_paths_and_control_characters(self):
        item = self.ask()
        for number, (given, kept) in enumerate((("../../etc/passwd", "passwd"), ("C:\\Fotos\\Bild 1.jpg", "Bild 1.jpg"), ("a\u202eb\r\n.jpg", "ab.jpg"),
                                                ("x" * 300 + ".jpg", "x" * 116 + ".jpg"))):
            with self.subTest(kept):
                self.assertEqual(self.add(item, png(str(number).encode()), given)["file_name"], kept)

    def test_active_content_is_blocked_and_removed(self):
        item = self.ask()
        file = self.add(item, pdf(b"<< /S /JavaScript >>"), "brief.pdf")
        self.assertEqual((file["state"], file["reason"], self.stored()), ("blocked", file_checks.ACTIVE, {}))
        with self.assertRaisesRegex(ValueError, "nicht angenommen"):
            store.open_file(file["id"])
        self.assertEqual(store.conversation_details(item["id"], customer_id=self.ada)["entries"][-1]["file"]["reason"], file_checks.ACTIVE)

    def test_same_file_and_limits(self):
        item = self.ask()
        self.add(item)
        with self.assertRaisesRegex(ValueError, "bereits gespeichert"):
            self.add(item, name="anderer-name.jpg")
        with patch.object(attachments, "MAX_FILES", 1), self.assertRaisesRegex(ValueError, "höchstens 1 Dateien"):
            self.add(item, png())
        claim, limit = self.report(), conversations.MailboxRules("t", 3, 3)
        with patch.object(conversations, "RULES", limit):
            self.add_to_claim(claim)
            with self.assertRaisesRegex(ValueError, "Heute sind keine weiteren"):
                self.add_to_claim(claim, png())
            self.add_to_claim(claim, png(), customer=False)
        self.assertEqual(len(self.stored()), 3)

    def test_failed_transaction_removes_the_content(self):
        item = self.ask()
        with patch.object(attachment_store, "assign_by_rule", side_effect=RuntimeError("Abbruch")), self.assertRaises(RuntimeError):
            self.add(item)
        self.assertEqual((self.stored(), self.rows("SELECT id FROM attachments")), ({}, []))

    def test_failed_check_is_repeated_by_the_daily_job(self):
        item = self.ask()
        with patch.object(file_checks, "check", side_effect=file_checks.CheckUnavailable("Scanner")), patch("builtins.print") as shown:
            good, bad = self.add(item), self.add(item, pdf(b"/Launch"), "b.pdf")
            self.assertEqual(daily.run_mailbox()["failed"], 2)
        self.assertNotIn("foto", str(shown.call_args_list))
        self.assertEqual((good["state"], bad["state"]), ("pending", "pending"))
        with self.assertRaisesRegex(ValueError, "wird noch geprüft"):
            store.open_file(good["id"])
        self.assertEqual(daily.run_mailbox()["created"], 2)
        self.assertEqual({name: item["state"] for name in (good["id"], bad["id"]) for item in [self.found(name)]},
                         {good["id"]: "released", bad["id"]: "blocked"})
        self.assertEqual(set(self.stored()), {good["id"]})

    def found(self, file_id):
        with closing(store.open_store()) as db:
            return attachments.find(db, file_id)

    def test_changed_or_missing_content_is_not_returned(self):
        file = self.add(self.ask())
        path = data_dir() / "anhaenge" / file["id"]
        path.write_bytes(JPEG + b"x")
        with self.assertRaisesRegex(attachments.DamagedFile, "Prüfsumme"):
            store.open_file(file["id"])
        path.unlink()
        self.assertEqual(call(f"/api/internal/attachments/{file['id']}", user=USERS["internal"]).status, 503)

    def test_files_without_a_record_are_removed_after_a_day(self):
        file = self.add(self.ask())
        for name in ("alt", "neu", "halb.part"):
            files.save(name, b"Rest")
        yesterday = time.time() - attachment_store.ORPHAN_SECONDS - 60
        for name in ("alt", "halb.part", file["id"]):
            os.utime(data_dir() / "anhaenge" / name, (yesterday, yesterday))
        daily.run_mailbox()
        self.assertEqual(set(self.stored()), {file["id"], "neu"})


class ConversationFileTests(AttachmentCase):
    def test_customer_file_waits_for_an_answer(self):
        item = self.ask()
        self.write(item, "Bitte ein Foto senden", "bea")
        self.add(item)
        self.assertEqual(self.staff(item)["state"], "waiting")
        self.add(item, png(), "antwort.png", customer=False)
        full = store.conversation_details(item["id"], customer_id=self.ada)
        self.assertEqual((full["state"], full["unread"], [entry["kind"] for entry in full["entries"]]), ("waiting", 2, ["message", "message", "file", "file"]))
        self.assertNotRegex(json.dumps(full), r"\bbea\b")

    def test_insurer_file_needs_a_reachable_customer(self):
        item = self.ask()
        auth.disable_user("ada")
        with self.assertRaisesRegex(ValueError, "keinen nutzbaren Zugang"):
            self.add(item, customer=False)
        self.assertEqual(self.stored(), {})


class ClaimFileTests(AttachmentCase):
    def test_customer_file_is_new_information(self):
        claim = self.report()
        store.start_claim_review(claim["id"], "bea")
        self.add_to_claim(claim, customer=False)
        self.assertFalse(store.claim_details(claim["id"])["new_information"])
        self.add_to_claim(claim)
        self.assertTrue(store.claim_details(claim["id"])["new_information"])
        store.start_claim_review(claim["id"], "bea")
        self.assertFalse(store.claim_details(claim["id"])["new_information"])

    def test_insurer_file_stays_internal(self):
        claim = self.report()
        own, internal = self.add_to_claim(claim), self.add_to_claim(claim, png(), "gutachten.png", customer=False)
        self.assertEqual([item["id"] for item in store.claim_details(claim["id"], customer_id=self.ada)["attachments"]], [own["id"]])
        self.assertEqual(len(store.claim_details(claim["id"])["attachments"]), 2)
        with self.assertRaises(attachments.UnknownFile):
            store.open_file(internal["id"], customer_id=self.ada)
        self.assertEqual(store.open_file(internal["id"])[0], png())
        self.assertEqual(self.add_to_claim(claim, png())["state"], "released")  # Verrät nicht, dass es sie intern schon gibt.
        self.assertNotIn("gutachten", str(store.disclose(self.ada, "Ersuchen", "tester")))

    def test_foreign_claims_and_files_are_unknown(self):
        claim = self.report()
        file, berta = self.add_to_claim(claim), self.change(str(today() + timedelta(days=1)))
        with self.assertRaises(UnknownClaim):
            store.attach_to_claim(claim["id"], "x.jpg", png(), "berta", customer_id=berta)
        with self.assertRaises(attachments.UnknownFile):
            store.open_file(file["id"], customer_id=berta)
        self.assertEqual(len(self.stored()), 1)


class UploadRouteTests(AttachmentCase):
    def send(self, path, data=JPEG, name="Foto ä.jpg", user=None, **headers):
        handler = Handler(path, headers={"Content-Type": "application/octet-stream", "Content-Length": str(len(data)), "X-File-Name": quote(name), **headers})
        handler.rfile = io.BytesIO(data)
        with patch.object(routes.auth, "session_user", lambda token: user or dict(USERS["customer"], customer_id=self.ada)):
            routes.handle_api_post(handler)
        return handler

    def test_upload_and_download(self):
        claim, item = self.report(), self.ask()
        for path in (f"claims/{claim['id']}", f"conversations/{item['id']}"):
            with self.subTest(path):
                made = self.send(f"/api/customer/{path}/attachments")
                self.assertEqual((made.status, made.json()["attachment"]["file_name"]), (200, "Foto ä.jpg"))
                answer = call(f"/api/customer/attachments/{made.json()['attachment']['id']}", user=dict(USERS["customer"], customer_id=self.ada))
                headers = dict(answer.sent)
                self.assertEqual((answer.wfile.getvalue(), headers["Content-Type"]), (JPEG, "image/jpeg"))
                self.assertTrue(headers["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(self.send(f"/api/internal/claims/{claim['id']}/attachments", png(), user=USERS["internal"]).status, 200)

    def test_refused_uploads(self):
        path = f"/api/customer/conversations/{self.ask()['id']}/attachments"
        for status, headers in ((403, {"Content-Type": "application/json"}), (403, {"Content-Type": "multipart/form-data"}), (403, {"Origin": "http://boese.example"}),
                                (400, {"X-File-Name": "%ff.jpg"}), (400, {"X-File-Name": ""}), (400, {"Content-Length": "0"}),
                                (400, {"Content-Length": str(attachments.MAX_BYTES + 1)}), (400, {"Content-Length": str(len(JPEG) + 5)})):
            with self.subTest(headers):
                self.assertEqual(self.send(path, **headers).status, status)
        self.assertEqual(self.send("/api/customer/conversations/unbekannt/attachments").status, 404)
        self.assertEqual(self.send("/api/customer/conversations").status, 403)  # Nur Routen für Dateien nehmen rohe Inhalte an.
        self.assertEqual(self.stored(), {})


class FileErasureTests(AttachmentCase):
    def test_names_and_contents_are_erased_with_their_owner(self):
        self.add_to_claim(self.report(), name="ada-wohnung.jpg")
        general = self.ask()
        self.add(general, png(), "ada-ausweis.png")
        self.assertIn("ada-wohnung.jpg", str(store.disclose(self.ada, "Ersuchen", "tester")))
        store.close_conversation(general["id"], "Erledigt", "bea")
        store.cancel(self.pid, self.day(365), reason="customer_request")
        with patch.object(retention, "_account", lambda *_: (0, 0)), patch.object(retention.claims, "is_open", lambda *_: False), \
                self.at(f"{today().year + 12}-02-01"):
            erasure.approve(erasure.preview("admin")["run_id"], "admin")
        self.assertEqual(self.stored(), {})
        self.assertEqual({(row["file_name"], row["sha256"]) for row in self.rows("SELECT * FROM attachments")}, {(inventory.ERASED, inventory.ERASED_HASH)})

    def test_a_file_named_like_an_erased_one_survives(self):
        file = self.add(self.ask(), name=inventory.ERASED)
        daily.run_mailbox()
        self.assertEqual(store.open_file(file["id"])[0], JPEG)


if __name__ == "__main__":
    unittest.main()
