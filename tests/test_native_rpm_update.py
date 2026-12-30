import os
from pathlib import Path
import stat
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "usr/share/pantherprint"))
import pp_update_backend as backend


class NativeInstallerTests(unittest.TestCase):
    def test_supported_system_uses_root_owned_urpmi(self):
        info = SimpleNamespace(st_mode=stat.S_IFREG | 0o755, st_uid=0)
        with patch("platform.freedesktop_os_release", return_value={"ID": "blackpantheros", "VERSION_ID": "27.1"}), \
             patch.object(backend.os, "stat", return_value=info), \
             patch.object(backend.os, "access", return_value=True):
            self.assertEqual(backend.native_rpm_installer(), ["/usr/sbin/urpmi", "--auto", "--no-uninstall"])

    def test_other_system_uses_packagekit(self):
        with patch("platform.freedesktop_os_release", return_value={"ID": "debian", "VERSION_ID": "12"}):
            self.assertIsNone(backend.native_rpm_installer())

    def test_writable_installer_rejected(self):
        info = SimpleNamespace(st_mode=stat.S_IFREG | 0o777, st_uid=0)
        with patch("platform.freedesktop_os_release", return_value={"ID": "blackpantheros", "VERSION_ID": "22.1"}), \
             patch.object(backend.os, "stat", return_value=info):
            self.assertIsNone(backend.native_rpm_installer())
