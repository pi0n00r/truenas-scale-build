# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:Copyright-Holder=Transcend Spectrum Inc.
# AI-NOTICE:License=GPL-3.0-only
# AI-NOTICE:Project=genasis
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

class BrandScanTest(unittest.TestCase):
    def test_links_and_utf16_without_target_traversal(self):
        script = Path(__file__).resolve().parents[1] / "scripts/scan-brand-provenance.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input"
            source.mkdir()
            outside = root / "outside"
            outside.mkdir()
            (outside / "hidden").write_text("TrueNAS")
            (source / "truenas-broken").symlink_to("missing-ixsystems")
            (source / "directory").symlink_to(outside, target_is_directory=True)
            (source / "file").symlink_to("TrueCommand-target")
            (source / "wide").write_bytes("TrueCloud".encode("utf-16-le"))
            (source / "cloud").write_text("TrueCloud Backup Tasks")
            result = subprocess.run(["python3", str(script), str(source), "--out", str(root / "hits")], capture_output=True, text=True, check=True)
            hits = [json.loads(line) for line in (root / "hits").read_text().splitlines()]
            self.assertTrue(any(hit["kind"] == "path" for hit in hits))
            self.assertEqual(sum(hit["kind"] == "symlink_target" for hit in hits), 2)
            self.assertTrue(any(hit["kind"] == "utf16le" for hit in hits))
            self.assertTrue(any(hit["path"] == "cloud" for hit in hits))
            self.assertFalse(any("hidden" in hit["path"] for hit in hits))
            self.assertEqual(json.loads(result.stdout)["symlinks"], 3)
            self.assertEqual(json.loads(result.stdout)["unreadable"], 0)

    def test_unreadable_directory_fails(self):
        script = Path(__file__).resolve().parents[1] / "scripts/scan-brand-provenance.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input"
            source.mkdir()
            denied = source / "denied"
            denied.mkdir()
            denied.chmod(0)
            try:
                result = subprocess.run(["python3", str(script), str(source), "--out", str(root / "hits")], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["unreadable"], 1)
                self.assertEqual(json.loads((root / "hits").read_text())["kind"], "error")
            finally:
                denied.chmod(0o700)
