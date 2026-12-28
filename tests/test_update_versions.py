import ast
import re
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "usr/share/pantherprint"))
source = Path(__file__).resolve().parents[1] / "usr/share/pantherprint/pantherprint.py"
tree = ast.parse(source.read_text())
nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
         and node.name in ("update_version_key", "update_manifest")]
scope = {"re": re, "UPDATE_VERSION": "0.5.0-beta.20"}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), scope)
key = scope["update_version_key"]
manifest = scope["update_manifest"]


class UpdateTests(unittest.TestCase):
    def test_order(self):
        self.assertLess(key("0.5.0-beta.19"), key("0.5.0-beta.19.5"))
        self.assertLess(key("0.5.0-beta.19.5"), key("0.5.0-beta.20"))
        self.assertLess(key("0.5.0-beta.20"), key("0.5.0"))
        self.assertEqual(key("0.5.0-beta.19"), key("0.5.0-beta.19.0"))

    def test_invalid(self):
        for v in ("0.5", "0.5.0-beta.19.5.1", "../x", "0.5.0-beta.-1"):
            with self.assertRaises(ValueError):
                key(v)

    @patch("pp_update_backend.detect_installed_format", return_value="rpm")
    def test_manifest(self, detect_format):
        package = dict(id="abcdefghijk", signature_id="abcdefghijkl",
                       size=123, sha256="a"*64,
                       filename="pantherprint-0.5.0-0.beta.21.noarch.rpm")
        data = dict(schema=1, channel="beta", available=True,
                    version="0.5.0-beta.21", package=package)
        self.assertTrue(manifest(data)["newer"])
        data["version"] = "0.5.0-beta.21.1"
        with self.assertRaises(ValueError):
            manifest(data)
        package["filename"] = "pantherprint-0.5.0-0.beta.21.1.noarch.rpm"
        self.assertTrue(manifest(data)["newer"])


if __name__ == "__main__":
    unittest.main()
