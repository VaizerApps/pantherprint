import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "usr/share/pantherprint"))
import pp_update_backend as backend
import pp_update_versions as versions
import pp_release_verify as verifier


class VersionTests(unittest.TestCase):
    def test_order_and_formats(self):
        self.assertLess(versions.version_key("0.5.0-beta.19"), versions.version_key("0.5.0-beta.19.5"))
        self.assertLess(versions.version_key("0.5.0-beta.20.1"), versions.version_key("0.5.0-beta.21"))
        self.assertEqual(versions.expected_filename("0.5.0-beta.21"),
                         "pantherprint-0.5.0-0.beta.21.noarch.rpm")
        self.assertEqual(versions.expected_filename("0.5.0-beta.21", "deb"),
                         "pantherprint_0.5.0~beta.21-1_all.deb")
        self.assertEqual(versions.deb_version("0.5.0~beta.20.1-1", "all"), "0.5.0-beta.20.1")

    def test_invalid_identity(self):
        for text in ("other\t(none)\t0.5.0\t0.beta.21\tnoarch",
                     "pantherprint\t1\t0.5.0\t0.beta.21\tnoarch",
                     "pantherprint\t0\t0.5.0\t0.beta.21\tx86_64",
                     "pantherprint\t0\t0.5.0\t0.beta.21\tnoarch\nother"):
            with self.assertRaises(ValueError):
                backend.parse_rpm(text)
        for version in ("../x", "0.5.0-beta.1;bad", None):
            with self.assertRaises(ValueError):
                versions.expected_filename(version)

    def test_result_requires_all_conditions(self):
        request = {"version": "0.5.0-beta.21"}
        marker = b'PPUPDATE_OK:["rpm","pantherprint","0.5.0","0.beta.21","0","noarch","0.5.0-beta.21"]\n'
        self.assertTrue(backend.installation_confirmed(0, True, marker, request))
        self.assertFalse(backend.installation_confirmed(5, True, marker, request))
        self.assertFalse(backend.installation_confirmed(0, False, marker, request))
        self.assertFalse(backend.installation_confirmed(0, True, b"success\n", request))
        self.assertFalse(backend.installation_confirmed(0, True, marker, {"version": "0.5.0-beta.22"}))


class InstallTests(unittest.TestCase):

    def setUp(self):
        self.native_patch = patch.object(backend, "native_rpm_installer", return_value=None)
        self.native_patch.start()
        self.addCleanup(self.native_patch.stop)
        self.uid_patch = patch.object(backend.os, "geteuid", return_value=0)
        self.uid_patch.start()
        self.addCleanup(self.uid_patch.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "pantherprint-0.5.0-0.beta.21.noarch.rpm"
        self.payload = bytes.fromhex("edabeedb") + b"test fixture"
        self.path.write_bytes(self.payload)
        self.path.with_name("." + self.path.name + ".asc").write_bytes(b"test signature")
        self.request = dict(path=str(self.path), version="0.5.0-beta.21", size=len(self.payload),
                            sha256=hashlib.sha256(self.payload).hexdigest(), filename=self.path.name)
        self.old = backend.parse_rpm("pantherprint\t(none)\t0.5.0\t0.beta.20\tnoarch")
        self.new = backend.parse_rpm("pantherprint\t(none)\t0.5.0\t0.beta.21\tnoarch")

    def test_tampering_stops_before_signature_or_install(self):
        self.path.write_bytes(self.payload[:-1] + b"X")
        with patch.object(backend, "verify_release_signature") as verify, patch.object(backend.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                backend.install_update_privileged(self.request)
            verify.assert_not_called()
            run.assert_not_called()

    def test_invalid_signature_stops(self):
        with patch.object(backend, "verify_release_signature", side_effect=ValueError("signature")), \
             patch.object(backend.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                backend.install_update_privileged(self.request)
            run.assert_not_called()

    def test_transaction_outcomes(self):
        for code, installed, success in ((0, self.new, True), (5, self.new, False), (0, self.old, False)):
            with self.subTest(code=code, installed=installed), \
                 patch.object(backend, "verify_release_signature") as verify, \
                 patch.object(backend, "require", return_value="/usr/bin/pkcon"), \
                 patch.object(backend, "file_identity", return_value=self.new), \
                 patch.object(backend, "installed_identity", side_effect=[self.old, installed]), \
                 patch.object(backend.subprocess, "run", return_value=subprocess.CompletedProcess([], code, "log")) as run:
                if success:
                    self.assertEqual(backend.install_update_privileged(self.request), self.new)
                else:
                    with self.assertRaises(ValueError):
                        backend.install_update_privileged(self.request)
                verify.assert_called_once_with(self.payload, b"test signature")
                args = run.call_args.args[0]
                self.assertEqual(args[:4], ["/usr/bin/pkcon", "--noninteractive", "--allow-untrusted", "install-local"])
                self.assertTrue(run.call_args.kwargs["start_new_session"])

    def test_no_downgrade_or_wrong_target(self):
        for candidate, before in ((self.old, self.new), (self.new, self.new)):
            with patch.object(backend, "verify_release_signature"), \
                 patch.object(backend, "require", return_value="/usr/bin/pkcon"), \
                 patch.object(backend, "file_identity", return_value=candidate), \
                 patch.object(backend, "installed_identity", return_value=before), \
                 patch.object(backend.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    backend.install_update_privileged(self.request)
                run.assert_not_called()

    def test_deb_transaction_simulation(self):
        data = b"!<arch>\nfixture"
        path = Path(self.tmp.name) / versions.expected_filename("0.5.0-beta.21", "deb")
        path.write_bytes(data)
        path.with_name("." + path.name + ".asc").write_bytes(b"sig")
        request = dict(path=str(path), format="deb", version="0.5.0-beta.21", filename=path.name,
                       size=len(data), sha256=hashlib.sha256(data).hexdigest())
        old = backend.parse_deb("pantherprint\t0.5.0~beta.20-1\tall")
        new = backend.parse_deb("pantherprint\t0.5.0~beta.21-1\tall")
        with patch.object(backend, "verify_release_signature"), patch.object(backend, "require", return_value="pkcon"), \
             patch.object(backend, "file_identity", return_value=new), \
             patch.object(backend, "installed_identity", side_effect=[old, new]), \
             patch.object(backend.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "")):
            self.assertEqual(backend.install_update_privileged(request), new)


class SignatureTests(unittest.TestCase):
    def test_invalid_signature_rejected_without_tool(self):
        with self.assertRaises(ValueError):
            verifier.verify_release_signature(b"data", b"invalid")

    def test_wrong_fingerprint_rejected(self):
        result = subprocess.CompletedProcess([], 0, b"[GNUPG:] VALIDSIG WRONG\n", b"")
        with patch("shutil.which", return_value="/usr/bin/gpgv"), patch("subprocess.run", return_value=result):
            with self.assertRaises(ValueError):
                verifier.verify_release_signature(b"data", b"-----BEGIN PGP SIGNATURE-----\n")


class ManifestSelectionTests(unittest.TestCase):
    def package(self, fmt):
        return dict(format=fmt, filename=versions.expected_filename("0.5.0-beta.21", fmt),
                    id="abcdefghijk", signature_id="abcdefghijkl", size=123, sha256="a"*64)

    def test_legacy_and_multiple_formats(self):
        rpm, deb = self.package("rpm"), self.package("deb")
        rpm.pop("format")
        with patch.object(backend, "detect_installed_format", return_value="rpm"):
            self.assertEqual(backend.select_manifest_package({"package": rpm}, "0.5.0-beta.21", True)["format"], "rpm")
        with patch.object(backend, "detect_installed_format", return_value="deb"):
            selected = backend.select_manifest_package({"package": rpm, "packages": {"rpm": rpm, "deb": deb}},
                                                       "0.5.0-beta.21", True)
        self.assertEqual(selected["format"], "deb")

    def test_missing_and_mismatched_formats(self):
        with patch.object(backend, "detect_installed_format", return_value="deb"):
            with self.assertRaises(ValueError):
                backend.select_manifest_package({"packages": {"rpm": self.package("rpm")}}, "0.5.0-beta.21", True)
        with self.assertRaises(ValueError):
            backend.select_manifest_package({"packages": {"rpm": self.package("deb")}}, "0.5.0-beta.21", True)
        with self.assertRaises(ValueError):
            backend.select_manifest_package({"package": None}, "0.5.0-beta.21", True)

    def test_ambiguous_installed_database_fails(self):
        with patch.object(backend, "installed_identity", return_value=("installed",)):
            with self.assertRaises(ValueError):
                backend.detect_installed_format()


if __name__ == "__main__":
    unittest.main()
