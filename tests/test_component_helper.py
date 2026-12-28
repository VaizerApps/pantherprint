"""Simulated privileged transactions; no system packages are changed."""
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HELPER = Path(__file__).resolve().parents[1] / "usr/libexec/pantherprint/pp-component-install-helper"
helper = runpy.run_path(str(HELPER))

def result(code, output):
    return SimpleNamespace(returncode=code, stdout=output)

class HelperTests(unittest.TestCase):
    def setUp(self):
        # These tests cover the distribution-independent PackageKit route.
        # WinShell-specific paths are exercised by dedicated tests.
        environment = patch.dict(helper["run_transactions"].__globals__,
                                 {"is_winshell_271": lambda: False})
        environment.start()
        self.addCleanup(environment.stop)

    def test_reject_options_and_paths(self):
        for names in ([], ["--allow-untrusted"], ["/tmp/test.rpm"], ["qpdf;id"], ["unknown"]):
            self.assertFalse(helper["valid_packages"](names))
            runner = Mock()
            self.assertEqual(helper["run_transactions"](names, runner), 2)
            runner.assert_not_called()

    def test_all_builtin_driver_packages_allowed(self):
        import runpy
        root = Path(__file__).resolve().parents[1]
        drivers = runpy.run_path(str(root / "usr/share/pantherprint/pp_drivers.py"))
        names = {p for entry in drivers["BUILTIN"]["entries"]
                 for kind in ("print", "scan")
                 for p in (entry.get(kind) or {}).get("packages", [])}
        self.assertTrue(names <= helper["ALLOWED"], names - helper["ALLOWED"])
        self.assertFalse(helper["valid_packages"](["untrusted-driver"]))
        self.assertFalse(helper["valid_packages"](["lib64dbus-1_3"]))

    def test_dbus_conflict_only_recognizes_observed_pair(self):
        conflict = ("file /usr/lib64/libdbus-1.so.3 from install of lib64dbus-1_3 "
                    "conflicts with file from package lib64dbus1_3")
        self.assertTrue(helper["observed_dbus_conflict"](conflict))
        self.assertFalse(helper["observed_dbus_conflict"]("dependency conflict"))

    def test_native_test_failure_never_installs(self):
        globals_ = helper["recover_winshell_hplip"].__globals__
        runner = Mock(return_value=result(1, "file conflict"))
        with patch.dict(globals_, {"winshell_dbus_recovery_available": lambda r: True,
                                   "native_urpmi": lambda: ["/usr/sbin/urpmi"]}):
            self.assertFalse(helper["recover_winshell_hplip"](runner))
        self.assertEqual(runner.call_count, 2)
        self.assertIn("--test", runner.call_args.args[0])

    def test_native_recovery_tests_before_install_and_checks_rpm(self):
        globals_ = helper["recover_winshell_hplip"].__globals__
        runner = Mock(return_value=result(0, "OK"))
        with patch.dict(globals_, {"winshell_dbus_recovery_available": lambda r: True,
                                   "native_urpmi": lambda: ["/usr/sbin/urpmi"]}):
            self.assertTrue(helper["recover_winshell_hplip"](runner))
        commands = [c.args[0] for c in runner.call_args_list][1:]
        self.assertIn("--test", commands[0])
        self.assertNotIn("--test", commands[1])
        self.assertIn("--no-uninstall", commands[1])
        self.assertIn("lib64dbus-1_3,lib64dbus-1-devel,lib64dbus1_3,lib64dbus-devel", commands[1])
        self.assertEqual(commands[2], ["/usr/bin/rpm", "-q", "--quiet", "hplip"])

    def test_single_success(self):
        runner = Mock(return_value=result(0, "Installed qpdf"))
        self.assertEqual(helper["run_transactions"](["qpdf"], runner), 0)
        runner.assert_called_once()
        self.assertEqual(runner.call_args.args[0],
                         ["/usr/bin/pkcon", "--noninteractive", "install", "qpdf"])

    def test_grouped_retry_without_more_authorizations(self):
        runner = Mock(side_effect=[
            result(1, "Fatal error: nothing provides tesseract-eng"),
            result(1, "Fatal error: package not found"),
            result(0, "Installed qpdf"),
        ])
        self.assertEqual(helper["run_transactions"](
            ["tesseract", "tesseract-eng", "tesseract-hun", "qpdf"], runner), 1)
        self.assertEqual(runner.call_count, 3)
        self.assertEqual(runner.call_args_list[1].args[0][-3:],
                         ["tesseract", "tesseract-eng", "tesseract-hun"])
        for call in runner.call_args_list:
            self.assertEqual(call.args[0][0], "/usr/bin/pkcon")

    def test_authentication_failure_never_retries(self):
        runner = Mock(return_value=result(1, "Authentication failed: not authorized"))
        self.assertEqual(helper["run_transactions"](["qpdf", "hplip"], runner), 1)
        runner.assert_called_once()

    def test_auth_failure_during_retry_stops_remaining_groups(self):
        runner = Mock(side_effect=[result(1, "nothing provides dependency"),
                                   result(1, "Authentication failed")])
        self.assertEqual(helper["run_transactions"](["qpdf", "hplip"], runner), 1)
        self.assertEqual(runner.call_count, 2)

    def test_zero_exit_with_fatal_error_is_failure(self):
        runner = Mock(return_value=result(0, "Fatal error: package not found"))
        self.assertEqual(helper["run_transactions"](["qpdf"], runner), 1)
        runner.assert_called_once()

    def test_office_and_snmp_dependencies_stay_together(self):
        names = ["perl-Mail-Sender", "net-snmp-utils", "lib64boost_thread1.92.0",
                 "lib64boost_locale1.92.0", "libreoffice-core", "libreoffice-writer", "hplip"]
        groups = helper["groups_for"](names)
        self.assertEqual(len(groups), 3)
        self.assertEqual(set(groups[0]), {"perl-Mail-Sender", "net-snmp-utils"})
        self.assertEqual(set(groups[1]), {"lib64boost_thread1.92.0",
                                        "lib64boost_locale1.92.0", "libreoffice-core", "libreoffice-writer"})

if __name__ == "__main__":
    unittest.main()
