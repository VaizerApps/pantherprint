import gzip
import io
from pathlib import Path
import tarfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

def read_ar(data):
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("ar magic")
    result, offset = {}, 8
    while offset < len(data):
        header = data[offset:offset + 60]
        if len(header) != 60 or header[-2:] != b"`\n":
            raise ValueError("ar header")
        name = header[:16].decode().strip().removesuffix("/")
        size = int(header[48:58].decode().strip())
        offset += 60
        result[name] = data[offset:offset + size]
        offset += size + size % 2
    return result

class DebianArtifactTest(unittest.TestCase):
    @unittest.skipUnless((ROOT / "dist/pantherprint_0.5.0~beta.37-1_all.deb").is_file(), "Historical DEB artifact not included in source archive")
    def test_package(self):
        members = read_ar((ROOT / "dist/pantherprint_0.5.0~beta.37-1_all.deb").read_bytes())
        self.assertEqual(members["debian-binary"], b"2.0\n")
        with tarfile.open(fileobj=io.BytesIO(members["control.tar.gz"])) as archive:
            control = archive.extractfile("./control").read().decode()
        self.assertIn("Version: 0.5.0~beta.37-1", control)
        self.assertIn("Architecture: all", control)
        self.assertIn("cups", control)
        with tarfile.open(fileobj=io.BytesIO(members["data.tar.gz"])) as archive:
            self.assertTrue(archive.getmember("./usr/bin/pantherprint").issym())
            self.assertTrue(archive.getmember("./usr/libexec/pantherprint/pp-install-helper").mode & 0o111)
            self.assertIn("./usr/share/pantherprint/pantherprint.py", archive.getnames())

if __name__ == "__main__":
    unittest.main()
