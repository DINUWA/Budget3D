import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from audit_runtime import audit


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.meta = self.root / "example.dist-info/METADATA"
        self.meta.parent.mkdir()
        self.meta.write_text("Name: example\nVersion: 1.0\n")
        self.license = self.meta.parent / "licenses/LICENSE"
        self.license.parent.mkdir()
        self.index = self.root / "Notices/Runtime-Index.json"
        self.index.parent.mkdir()
        self.index.write_text(json.dumps({
            "pythonMetadata": ["example.dist-info/METADATA"], "notices": []
        }))

    def test_evidence_without_relabeling(self):
        self.assertIsNone(audit(self.root)[0]["bundled_license"])
        text = b"  GNU GENERAL PUBLIC LICENSE\n Version 3, 29 June 2007\n"
        self.license.write_bytes(text)
        row = audit(self.root)[0]
        self.assertEqual(row["license"], "Unspecified")
        self.assertEqual(row["bundled_license"], {
            "path": "example.dist-info/licenses/LICENSE",
            "sha256": hashlib.sha256(text).hexdigest(),
            "gpl_v3_header": True,
        })
        self.license.write_bytes(b"This project is licensed under the GNU General Public License v3.0.")
        self.assertTrue(audit(self.root)[0]["bundled_license"]["gpl_v3_header"])
        self.license.write_bytes(b"Unrelated license")
        self.assertFalse(audit(self.root)[0]["bundled_license"]["gpl_v3_header"])

    def test_missing_notice_rejected(self):
        self.index.write_text(json.dumps({
            "pythonMetadata": ["example.dist-info/METADATA"], "notices": ["missing"]
        }))
        with self.assertRaises(ValueError):
            audit(self.root)
