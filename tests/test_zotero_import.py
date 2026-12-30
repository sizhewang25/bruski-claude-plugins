"""Exercise the importer without contacting a library or loading credentials."""
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "skills/zotero-import/scripts/import_paper.py"
spec = importlib.util.spec_from_file_location("import_paper", SCRIPT)
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.paper = {"title": "A Test Paper", "itemType": "report", "date": "2025",
                      "creators": [{"creatorType": "author", "lastName": "Example"}]}
        self.library = []
        self.collections = [{"key": "TARGET", "data": {"name": "Reading"}}]
        self.children = []
        self.z = Mock()
        self.z.create_items.side_effect = self.create
        self.z.addto_collection.side_effect = lambda key, row: row["data"]["collections"].append(key)
        self.api = {"collections": self.collections, "items/top": self.library,
                    "items/PARENT/children": self.children}
        for name, value in [("rows", self.api.__getitem__), ("writer", Mock(return_value=self.z))]:
            p = patch.object(imp, name, value)
            p.start()
            self.addCleanup(p.stop)

    def create(self, payload):
        self.library.append({"data": payload[0], "key": "PARENT"})
        return {"success": {"0": "PARENT"}}

    def test_preview_and_repeat(self):
        self.assertEqual(imp.run("Reading", self.paper, None, False)["actions"], ["create"])
        imp.writer.assert_not_called()
        result = imp.run("TARGET", self.paper, None, True)
        self.assertTrue(result["missing_pdf"])
        self.assertEqual(result["item"], "PARENT")
        self.assertEqual(imp.run("TARGET", self.paper, None, True)["actions"], [])
        self.z.create_items.assert_called_once()

    def test_existing_parent_keeps_other_memberships(self):
        self.create([dict(self.paper, collections=["OLD"], title="A Test: Paper")])
        result = imp.run("Reading", self.paper, None, True)
        self.assertEqual(result["actions"], ["add membership"])
        self.assertEqual(self.library[0]["data"]["collections"], ["OLD", "TARGET"])
        self.z.create_items.assert_not_called()

    def test_ambiguous_target_or_records_stop_before_write(self):
        self.collections.append({"key": "OTHER", "data": {"name": "Reading"}})
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            imp.run("Reading", self.paper, None, True)
        self.create([dict(self.paper, collections=[])])
        self.library.append(dict(self.library[0], key="SECOND"))
        with self.assertRaisesRegex(ValueError, "Multiple"):
            imp.run("TARGET", self.paper, None, True)
        imp.writer.assert_not_called()

    def test_identifiers_and_year_conflicts(self):
        self.create([dict(self.paper, collections=[], DOI="https://doi.org/10.1234/AbC",
                          extra="arXiv: 2501.12345v1")])
        for change in [dict(title="Different", DOI="10.1234/abc"),
                       dict(title="Different", url="https://arxiv.org/abs/2501.12345v2"),
                       dict(DOI="10.1234/other"), dict(date="2024")]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "conflict"):
                imp.run("TARGET", dict(self.paper, **change), None, True)
        imp.writer.assert_not_called()

    def test_html_download_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "paper.pdf"
            source.write_bytes(b"<html>sign in</html>")
            with self.assertRaisesRegex(ValueError, "Expected a PDF"):
                imp.run("TARGET", self.paper, source, True)
        imp.writer.assert_not_called()

    def test_attachment_failure_resumes_without_recreating_parent(self):
        def attach(*args):
            self.children.append({"key": "PDF", "data": {"parentItem": "PARENT",
                                  "contentType": "application/pdf", "linkMode": "imported_file"}})

        with tempfile.TemporaryDirectory() as tmp, patch.object(imp, "check_pdf", return_value=3):
            source = Path(tmp) / "paper.pdf"
            stored = Path(tmp) / "stored.pdf"
            source.write_bytes(b"example")
            stored.write_bytes(source.read_bytes())
            with patch.object(imp, "upload", side_effect=TimeoutError), self.assertRaises(TimeoutError):
                imp.run("TARGET", self.paper, source, True)
            self.assertEqual(imp.run("TARGET", self.paper, source, False)["actions"], ["attach"])
            with patch.object(imp, "upload", side_effect=attach) as upload, \
                    patch.object(imp, "get", side_effect=lambda url: io.BytesIO(stored.as_uri().encode())):
                self.assertEqual(imp.run("TARGET", self.paper, source, True)["attachment"], "PDF")
                self.assertEqual(imp.run("TARGET", self.paper, source, True)["actions"], [])
                stored.write_bytes(b"different")
                with self.assertRaisesRegex(ValueError, "differs"):
                    imp.run("TARGET", self.paper, source, True)
                upload.assert_called_once()
            self.z.create_items.assert_called_once()

    def test_scan_does_not_stop_at_first_page(self):
        def fake_get(path):
            offset = int(path.split("start=")[1])
            page = io.BytesIO(json.dumps(list(range(offset, min(offset + 100, 101)))).encode())
            page.headers = {"Total-Results": "101", "Last-Modified-Version": "5"}
            return page

        with patch.object(imp, "get", side_effect=fake_get):
            self.assertEqual(original_rows("items/top"), list(range(101)))


original_rows = imp.rows
