import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

CLIENT = Path(__file__).resolve().parents[1] / "usr/share/pantherprint/pp_package_client.py"
spec = importlib.util.spec_from_file_location("pp_package_client", CLIENT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PackageClientTests(unittest.TestCase):
    def test_winshell_native_names_and_no_terminal(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        groups = [("tesseract", "tesseract-ocr"), ("cups", "cups-ipp-utils"),
                  ("net-snmp-utils",), ("libreoffice-writer",)]
        listed = "tesseract\ncups-common\ncups-ipp-utils\nnet-snmp-utils\nlibreoffice-writer\n"
        with patch.object(module, "is_winshell_271", return_value=True), \
             patch.object(module, "missing_components", return_value=groups), \
             patch.object(module, "native_urpmq_command", return_value=["/usr/bin/perl", "/usr/bin/urpmq", "--list"]), \
             patch("subprocess.run", return_value=SimpleNamespace(stdout=listed, returncode=0)):
            plan = module.resolve_components()
        for name in ("tesseract", "tesseract-eng", "cups-common", "net-snmp-utils",
                     "perl-Mail-Sender", "libreoffice-writer", "lib64boost_locale1.92.0",
                     "lib64boost_thread1.92.0"):
            self.assertIn(name, plan["packages"])
        self.assertNotIn("cups-ipp-utils", plan["packages"])
        with patch.object(module.shutil, "which", return_value="/usr/bin/tool"):
            cmd = module.install_command(plan["packages"])
        self.assertNotIn("konsole", " ".join(cmd).lower())
        self.assertNotIn("xterm", " ".join(cmd).lower())
        self.assertEqual(cmd[2], "install")

    def test_validate_names(self):
        with patch.object(module.shutil, "which", return_value="/usr/bin/pkcon"):
            self.assertIsNone(module.install_command(["--allow-untrusted"]))
            self.assertIsNone(module.install_command(["cups;bad"]))
            self.assertIsNone(module.install_command([]))
            self.assertEqual(module.install_command(["cups", "cups"])[-2:], ["install", "cups"])

    def test_missing_backend(self):
        with patch.object(module.shutil, "which", return_value=None):
            self.assertIsNone(module.install_command(["cups"]))

    def test_components(self):
        all_tools = {t for tools, _ in module.COMPONENTS for t in tools}
        self.assertEqual(module.missing_components(lambda t: t if t in all_tools else None, lambda _: True, lambda: True), [])
        all_tools.remove("libreoffice")
        self.assertEqual(module.missing_components(lambda t: t if t in all_tools else None, lambda _: True, lambda: True), [])
        all_tools.remove("soffice")
        self.assertEqual(module.missing_components(lambda t: t if t in all_tools else None, lambda _: True, lambda: True), [("libreoffice-core",)])

    def test_hungarian_ocr_detection(self):
        all_tools = {t for tools, _ in module.COMPONENTS for t in tools}
        which = lambda t: t if t in all_tools else None
        self.assertIn(module.HUNGARIAN_OCR_PACKAGES, module.missing_components(which, lambda _: False, lambda: True))
        self.assertNotIn(module.HUNGARIAN_OCR_PACKAGES, module.missing_components(which, lambda _: True, lambda: True))
        all_tools.remove("tesseract")
        self.assertIn(("tesseract", "tesseract-ocr"), module.missing_components(which, lambda _: True, lambda: True))

    def test_writer_is_required_even_when_core_exists(self):
        all_tools = {t for tools, _ in module.COMPONENTS for t in tools}
        missing = module.missing_components(lambda t: t if t in all_tools else None,
                                            lambda _: True, lambda: False)
        self.assertIn(("libreoffice-writer",), missing)
        self.assertIn("libreoffice-writer", module.expand_winshell_packages(["libreoffice-writer"]))

    def test_language_probe(self):
        from types import SimpleNamespace
        for code, output, expected in ((0, "eng\nhun\n", True), (0, "eng\n", False), (1, "hun\n", False)):
            with patch("subprocess.run", return_value=SimpleNamespace(returncode=code, stdout=output)):
                self.assertEqual(module.has_hungarian_ocr("/usr/bin/tesseract"), expected)

    def test_missing_authorization_rejected(self):
        with patch.object(module.shutil, "which", side_effect=lambda n: "/usr/bin/pkcon" if n == "pkcon" else None):
            self.assertIsNone(module.install_command(["cups"]))

    def test_one_graphical_authorization(self):
        with patch.object(module.os, "access", return_value=True), \
             patch("subprocess.call", return_value=1) as call:
            self.assertEqual(module.authorized_install(["qpdf", "net-snmp-utils"]), 1)
            call.assert_called_once()
            self.assertEqual(call.call_args.args[0], [
                "/usr/bin/pkexec", "/usr/libexec/pantherprint/pp-component-install-helper",
                "qpdf", "net-snmp-utils"])

    def test_winshell_dependency_names(self):
        self.assertEqual(module.expand_winshell_packages(
            ["tesseract", "tesseract-hun", "net-snmp-utils", "libreoffice-core"]),
            ["tesseract-eng", "tesseract", "tesseract-hun", "perl-Mail-Sender",
             "net-snmp-utils", "lib64boost_thread1.92.0", "lib64boost_locale1.92.0",
             "libreoffice-core"])

    def test_other_distribution_does_not_add_winshell_packages(self):
        from types import SimpleNamespace
        with patch.object(module, "is_winshell_271", return_value=False), \
             patch.object(module, "missing_components", return_value=[("net-snmp-utils",)]), \
             patch.object(module.shutil, "which", return_value="/usr/bin/pkcon"), \
             patch("subprocess.run", return_value=SimpleNamespace(
                 returncode=0, stdout=b"Available net-snmp-utils", stderr=b"")):
            self.assertEqual(module.resolve_components()["packages"], ["net-snmp-utils"])

    def test_resolve_rejects_missing_even_with_zero_exit(self):
        from types import SimpleNamespace
        with patch.object(module, "missing_components", return_value=[("tesseract",)]), \
             patch.object(module.shutil, "which", return_value="/usr/bin/pkcon"), \
             patch("subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=b"Package not found: tesseract", stderr=b"")):
            self.assertEqual(module.resolve_components(), {"packages": [], "unavailable": ["tesseract"]})

    def test_empty_resolve_is_not_available(self):
        from types import SimpleNamespace
        with patch.object(module, "is_winshell_271", return_value=False), \
             patch.object(module, "missing_components", return_value=[("qpdf",)]), \
             patch.object(module.shutil, "which", return_value="/usr/bin/pkcon"), \
             patch("subprocess.run", return_value=SimpleNamespace(
                 returncode=0, stdout=b"Finished", stderr=b"")):
            self.assertEqual(module.resolve_components(), {"packages": [], "unavailable": ["qpdf"]})

    def test_repository_failure(self):
        self.assertTrue(module.repository_failure("nothing provides perl(Mail::Sender)"))
        self.assertTrue(module.repository_failure("Package not found: tesseract"))
        self.assertFalse(module.repository_failure("Waiting for authentication"))


if __name__ == "__main__":
    unittest.main()
