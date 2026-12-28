import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "usr/share/pantherprint"))
import pp_update_backend as backend


class PrivilegedHelperTests(unittest.TestCase):
    def test_unprivileged_install_rejected(self):
        with patch.object(backend.os, "geteuid", return_value=1000):
            with self.assertRaises(ValueError):
                backend.install_update_privileged({})

    def test_bounded_regular_files_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            file = root / "data"
            file.write_bytes(b"abc")
            self.assertEqual(backend.read_regular_file(file, 3), b"abc")
            with self.assertRaises(ValueError):
                backend.read_regular_file(file, 2)
            link = root / "link"
            link.symlink_to(file)
            with self.assertRaises(OSError):
                backend.read_regular_file(link, 3)
            with self.assertRaises(ValueError):
                backend.read_regular_file(root, 3)

    def test_client_requires_privileged_result_and_installed_identity(self):
        request = dict(path="/tmp/pantherprint-0.5.0-0.beta.22.noarch.rpm",
                       filename="pantherprint-0.5.0-0.beta.22.noarch.rpm",
                       version="0.5.0-beta.22", size=123, sha256="a"*64)
        target = backend.parse_rpm("pantherprint\t(none)\t0.5.0\t0.beta.22\tnoarch")
        output = "PPPRIV_OK:" + json.dumps(target) + "\n"
        with patch.object(backend.os.path, "isfile", return_value=True), \
             patch.object(backend, "require", return_value="/usr/bin/pkexec"), \
             patch.object(backend.subprocess, "run") as run, \
             patch.object(backend, "installed_identity", return_value=target):
            run.return_value = subprocess.CompletedProcess([], 0, output, "")
            self.assertEqual(backend.install_update(request), target)
            self.assertEqual(run.call_args.args[0][1], "/usr/libexec/pantherprint/pp-install-helper")
            for code, out in ((126, ""), (127, ""), (0, "missing"), (0, "PPPRIV_OK:[]")):
                run.return_value = subprocess.CompletedProcess([], code, out, "failure")
                with self.assertRaises(ValueError):
                    backend.install_update(request)
        with patch.object(backend.os.path, "isfile", return_value=True), \
             patch.object(backend, "require", return_value="/usr/bin/pkexec"), \
             patch.object(backend.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, output, "")), \
             patch.object(backend, "installed_identity", return_value=()):
            with self.assertRaises(ValueError):
                backend.install_update(request)


if __name__ == "__main__":
    unittest.main()
