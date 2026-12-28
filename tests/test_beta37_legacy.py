import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "usr/share/pantherprint"))
from pp_update_versions import expected_filename, rpm_version, version_key

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

legacy = load_module("legacy18", ROOT / "tests/beta18_legacy_fixture.py")
release = load_module("release37", ROOT / "kiadas/jegyzek.py")

class Beta37Compatibility(unittest.TestCase):
    def test_legacy_accepts_release_manifest(self):
        manifest = release.make_manifest(b"test payload", "abcdefghijk", "abcdefghijkl")
        result = legacy.update_manifest(json.loads(json.dumps(manifest)))
        self.assertTrue(result["newer"])
        self.assertEqual(result["package"]["filename"], expected_filename("0.5.0-beta.37"))

    def test_legacy_rejects_revised_beta(self):
        with self.assertRaises(ValueError):
            legacy.update_version_key("0.5.0-beta.35.1")

    def test_versions_agree(self):
        self.assertEqual(rpm_version("0.5.0", "0.beta.37", "(none)", "noarch"), release.VERSION)
        self.assertGreater(version_key(release.VERSION), version_key("0.5.0-beta.35.1"))
        self.assertEqual(expected_filename(release.VERSION), release.FILENAME)
        app = (ROOT / "usr/share/pantherprint/pantherprint.py").read_text()
        self.assertIn("UPDATE_VERSION='0.5.0-beta.37'", app)
        self.assertIn('APP_DISPLAY_VERSION = "0.5.0 Beta 37"', app)

    def test_invalid_ids_rejected(self):
        for a, b in (("bad", "abcdefghijkl"), ("abcdefghijk", "abcdefghijk")):
            with self.assertRaises(ValueError):
                release.make_manifest(b"data", a, b)

if __name__ == "__main__":
    unittest.main()
