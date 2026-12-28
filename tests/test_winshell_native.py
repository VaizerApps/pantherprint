"""WinShell routing tests with a simulated package manager."""
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
helper = runpy.run_path(str(ROOT / "usr/libexec/pantherprint/pp-component-install-helper"))
g = helper["run_transactions"].__globals__

def result(code=0, text=""):
    return SimpleNamespace(returncode=code, stdout=text)

class NativeTests(unittest.TestCase):
    def test_native_groups_without_packagekit(self):
        names = ["tesseract", "tesseract-eng", "tesseract-hun", "net-snmp-utils",
                 "perl-Mail-Sender", "lib64boost_locale1.92.0",
                 "lib64boost_thread1.92.0", "libreoffice-core", "libreoffice-writer", "hplip"]
        runner = Mock(return_value=result())
        with patch.dict(g, {"is_winshell_271": lambda: True,
                            "winshell_dbus_recovery_available": lambda r: True,
                            "native_urpmi": lambda: ["/usr/bin/perl", "/usr/sbin/urpmi"]}):
            self.assertEqual(helper["run_transactions"](names, runner), 0)
        commands = [c.args[0] for c in runner.call_args_list]
        self.assertFalse(any("pkcon" in str(c) or "pkexec" in str(c) for c in commands))
        office = [c for c in commands if c[0] == "/usr/bin/perl" and "libreoffice-writer" in c]
        self.assertEqual(len(office), 2)
        self.assertIn("--test", office[0])
        self.assertIn("lib64boost_locale1.92.0", office[0])
        self.assertIn("lib64boost_thread1.92.0", office[0])
        self.assertTrue(all("--no-uninstall" in c and "--skip" in c for c in office))

    def test_unverified_dbus_never_installs(self):
        runner = Mock()
        with patch.dict(g, {"is_winshell_271": lambda: True,
                            "winshell_dbus_recovery_available": lambda r: False}):
            self.assertEqual(helper["run_transactions"](["qpdf"], runner), 1)
        runner.assert_not_called()

    def test_failed_preflight_does_not_install_group(self):
        runner = Mock(side_effect=[result(1), result(0, "nothing provides X")])
        with patch.dict(g, {"is_winshell_271": lambda: True,
                            "winshell_dbus_recovery_available": lambda r: True,
                            "native_urpmi": lambda: ["/usr/bin/perl", "/usr/sbin/urpmi"]}):
            self.assertEqual(helper["run_transactions"](["qpdf"], runner), 1)
        self.assertEqual(runner.call_count, 2)
        self.assertIn("--test", runner.call_args.args[0])

if __name__ == "__main__":
    unittest.main()
