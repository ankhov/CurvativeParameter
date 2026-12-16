import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve

from main.security import StandSecurity
from tools.stand_backup import check, create


class OperationsTests(SimpleTestCase):
    def test_incident_excludes_request_and_exception_details(self):
        request = RequestFactory().post("/login/?q=private-query", {"name": "private-name"})
        request.resolver_match = resolve("/login/")
        middleware = StandSecurity(lambda req: HttpResponse(status=500))
        middleware.process_exception(request, ValueError("private-message"))
        with self.assertLogs("stand.audit", "ERROR") as logs:
            response = middleware(request)
        self.assertRegex(response["X-Incident-ID"], r"^[a-f0-9]{24}$")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(logs.records[0].getMessage(),
                         f"server_error id={response['X-Incident-ID']} status=500 operation=login exception=ValueError")

    def test_backup_lifecycle(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        source = folder / "source.sqlite3"
        self.assertEqual(check(folder, 24), "missing")
        with closing(sqlite3.connect(source)) as db:
            db.execute("CREATE TABLE django_migrations (id INTEGER)")
            with self.assertRaises(sqlite3.Error):
                create(source, folder)
            self.assertEqual(list(folder.iterdir()), [source])
            db.execute("CREATE TABLE main_table (id INTEGER PRIMARY KEY)")
            db.execute("CREATE TABLE main_calculationresult (t INTEGER REFERENCES main_table)")
            db.execute("INSERT INTO main_calculationresult VALUES (1)")
            db.commit()
            with self.assertRaises(ValueError):
                create(source, folder)
            db.execute("INSERT INTO main_table VALUES (1)")
            db.commit()
        first = create(source, folder)
        self.assertEqual(check(folder, 24), "ok")
        with patch("tools.stand_backup.time.time", return_value=first.stat().st_mtime + 90000):
            self.assertEqual(check(folder, 24), "age")
        latest = create(source, folder)
        latest.write_bytes(b"incomplete")
        with self.assertRaises(sqlite3.Error):
            check(folder, 24)
        self.assertTrue(first.exists())
