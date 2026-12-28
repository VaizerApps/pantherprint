import ast
import hashlib
import io
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "usr/share/pantherprint/pantherprint.py"
tree = ast.parse(SOURCE.read_text())
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "package_download")
scope = {}
exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), scope)
download = scope["package_download"]


class DownloadTests(unittest.TestCase):
    def test_formats_and_integrity(self):
        for fmt, data in (("rpm", bytes.fromhex("edabeedb") + b"fixture"), ("deb", b"!<arch>\nfixture")):
            package = dict(format=fmt, size=len(data), sha256=hashlib.sha256(data).hexdigest())
            self.assertEqual(download(io.BytesIO(data), lambda _: None, package), data)
            for broken in (data[:-1], data + b"x", data[:-1] + b"X"):
                with self.assertRaises(ValueError):
                    download(io.BytesIO(broken), lambda _: None, package)

    def test_html_rejected(self):
        data = b"<html>not a package</html>"
        package = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        with self.assertRaisesRegex(ValueError, "html"):
            download(io.BytesIO(data), lambda _: None, package)


if __name__ == "__main__":
    unittest.main()
