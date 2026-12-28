"""Regression checks for the Beta 29 audit; no package installation."""
import ast
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'usr/share/pantherprint'))
import pp_package_client as client
import pp_update_backend as update
import pp_update_versions as versions
helper = runpy.run_path(str(ROOT / 'usr/libexec/pantherprint/pp-component-install-helper'))

class Repairs(unittest.TestCase):
    def test_exact_package_names(self):
        for requested, wrong in [('hplip', 'hplip-hpijs'), ('cups', 'cups-common'), ('tesseract', 'tesseract-hun')]:
            with self.subTest(requested=requested), patch.object(client, 'is_winshell_271', return_value=False), \
                 patch.object(client, 'missing_components', return_value=[(requested,)]), \
                 patch.object(client.shutil, 'which', return_value='/usr/bin/pkcon'), \
                 patch('subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=('Available '+wrong+'-1.0.x86_64').encode(), stderr=b'')):
                self.assertEqual(client.resolve_components()['packages'], [])

    def test_auth_failure_during_retry_stops(self):
        from unittest.mock import Mock
        result = lambda c, s: SimpleNamespace(returncode=c, stdout=s)
        runner = Mock(side_effect=[result(1, 'nothing provides X'), result(1, 'Failed to obtain authentication.')])
        with patch.dict(helper['run_transactions'].__globals__, {'is_winshell_271': lambda: False}):
            self.assertEqual(helper['run_transactions'](['qpdf', 'hplip'], runner), 1)
        self.assertEqual(runner.call_count, 2)

    def test_new_driver_names_are_allowed_without_accepting_arbitrary_names(self):
        for name in ['hplip-hpijs', 'hplip-model-data', 'gutenprint', 'cnijfilter', 'cnijfilter2', 'foomatic-db', 'cups-browsed']:
            self.assertTrue(helper['valid_packages']([name]), name)
        self.assertFalse(helper['valid_packages'](['--force']))

    def test_unknown_dbus_prevents_winshell_installation(self):
        from unittest.mock import Mock
        g = helper['run_transactions'].__globals__
        runner = Mock()
        with patch.dict(g, {'is_winshell_271': lambda: True,
                            'winshell_dbus_recovery_available': lambda runner: False}):
            self.assertEqual(helper['run_transactions'](['hplip', 'qpdf'], runner), 1)
        runner.assert_not_called()

    def test_tesseract_languages_checked_independently(self):
        tools = {t for names, _ in client.COMPONENTS for t in names}
        with patch.object(client, 'ocr_languages', return_value={'hun'}):
            missing = client.missing_components(lambda t: t if t in tools else None, writer_present=lambda: True)
        self.assertIn(client.ENGLISH_OCR_PACKAGES, missing)
        self.assertNotIn(client.HUNGARIAN_OCR_PACKAGES, missing)
        with patch.object(client, 'ocr_languages', return_value={'eng'}):
            missing = client.missing_components(lambda t: t if t in tools else None, writer_present=lambda: True)
        self.assertIn(client.HUNGARIAN_OCR_PACKAGES, missing)
        self.assertNotIn(client.ENGLISH_OCR_PACKAGES, missing)
        with patch.object(client, 'ocr_languages', return_value=None):
            missing = client.missing_components(lambda t: t if t in tools else None, writer_present=lambda: True)
        self.assertNotIn(client.HUNGARIAN_OCR_PACKAGES, missing)
        self.assertNotIn(client.ENGLISH_OCR_PACKAGES, missing)

    def test_existing_dbus_provider_is_verified_before_hplip(self):
        from unittest.mock import Mock
        globals_ = helper['winshell_dbus_recovery_available'].__globals__
        release = 'ID=blackpantheros\nVERSION_ID=27.1\nPRETTY_NAME="WinShell"\n'
        result = lambda c, text: SimpleNamespace(returncode=c, stdout=text)
        runner = Mock(side_effect=[result(0, ''), result(0, 'lib64dbus1_3'),
                  result(0, 'libdbus-1.so.3()(64bit)\nlibdbus-1.so.3(LIBDBUS_1_3)(64bit)\n')])
        with patch.object(Path, 'read_text', return_value=release), patch.object(helper['os'], 'access', return_value=True), patch.dict(globals_, {'native_urpmi': lambda: ['/usr/sbin/urpmi']}):
            self.assertTrue(helper['winshell_dbus_recovery_available'](runner))
        runner = Mock(side_effect=[result(0, ''), result(0, 'unexpected'), result(0, '')])
        with patch.object(Path, 'read_text', return_value=release), patch.object(helper['os'], 'access', return_value=True), patch.dict(globals_, {'native_urpmi': lambda: ['/usr/sbin/urpmi']}):
            self.assertFalse(helper['winshell_dbus_recovery_available'](runner))

    def test_nonexecutable_urpmi_runs_via_fixed_perl(self):
        import stat
        from unittest.mock import mock_open
        g = helper['native_urpmi'].__globals__
        fake_os = SimpleNamespace(X_OK=1, access=lambda path, mode: path == '/usr/bin/perl',
                                  stat=lambda *a, **k: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0))
        with patch.dict(g, {'is_winshell_271': lambda: True, 'os': fake_os}), \
             patch('builtins.open', mock_open(read_data=b'#!/usr/bin/perl\n')):
            self.assertEqual(helper['native_urpmi'](), ['/usr/bin/perl', '/usr/sbin/urpmi'])
        fake_os.stat = lambda *a, **k: SimpleNamespace(st_mode=stat.S_IFREG | 0o666, st_uid=0)
        with patch.dict(g, {'is_winshell_271': lambda: True, 'os': fake_os}):
            self.assertIsNone(helper['native_urpmi']())

    def test_perl_prefix_is_kept_for_native_transactions(self):
        from unittest.mock import Mock
        globals_ = helper['recover_winshell_components'].__globals__
        runner = Mock(return_value=SimpleNamespace(returncode=0, stdout='ok'))
        with patch.dict(globals_, {'is_winshell_271': lambda: True,
                                  'native_urpmi': lambda: ['/usr/bin/perl', '/usr/sbin/urpmi']}):
            self.assertTrue(helper['recover_winshell_components'](['tesseract'], runner))
        commands = [call.args[0] for call in runner.call_args_list]
        self.assertEqual(commands[0][:2], ['/usr/bin/perl', '/usr/sbin/urpmi'])
        self.assertIn('--test', commands[0])
        self.assertEqual(commands[1][:2], ['/usr/bin/perl', '/usr/sbin/urpmi'])

    def test_native_component_retry_is_tested_and_stays_within_one_helper(self):
        from unittest.mock import Mock
        globals_ = helper['recover_winshell_components'].__globals__
        release = 'ID=blackpantheros\nVERSION_ID=27.1\nPRETTY_NAME="WinShell"\n'
        runner = Mock(return_value=SimpleNamespace(returncode=0, stdout='ok'))
        with patch.object(Path, 'read_text', return_value=release), patch.dict(globals_, {'native_urpmi': lambda: ['/usr/sbin/urpmi']}):
            self.assertTrue(helper['recover_winshell_components'](['tesseract', 'tesseract-eng'], runner))
        commands = [c.args[0] for c in runner.call_args_list]
        self.assertIn('--test', commands[0])
        self.assertIn('--no-uninstall', commands[1])
        self.assertEqual(commands[2][:3], ['/usr/bin/rpm', '-q', '--quiet'])
        runner.reset_mock()
        runner.return_value = SimpleNamespace(returncode=1, stdout='conflict')
        with patch.object(Path, 'read_text', return_value=release), patch.dict(globals_, {'native_urpmi': lambda: ['/usr/sbin/urpmi']}):
            self.assertFalse(helper['recover_winshell_components'](['tesseract'], runner))
        self.assertEqual(runner.call_count, 1)

    def test_troubleshooting_packages_need_no_queue(self):
        import pp_troubleshoot
        with patch.object(client.shutil, 'which', return_value='/usr/bin/pkcon'):
            command = pp_troubleshoot.action_command({'id': 'install-packages', 'packages': ['hplip']})
        self.assertEqual(command[-2:], ['install', 'hplip'])
        with self.assertRaises(ValueError):
            pp_troubleshoot.action_command({'id': 'enable-queue', 'queue': ''})

    def test_manifest_rejects_test_packages_and_noncanonical_version(self):
        version='0.5.0-beta.30'
        package=dict(id='abcdefghij', signature_id='abcdefghij', sha256='a'*64, size=1, filename=versions.expected_filename(version))
        for value in (True, 'true', 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                update.validate_package_metadata(dict(package, test_only=value), version, 'rpm')
        for value in ('0.5.0-beta.030', '0.5.0-beta.30.0'):
            with self.assertRaises(ValueError):
                versions.expected_filename(value)
        with self.assertRaises(ValueError):
            update.select_manifest_package({'packages': {'rpm': package}, 'package': dict(package, size=2)}, version, False)

    def test_automatic_notification_retried_after_busy(self):
        sys.path.insert(0, str(ROOT / 'tests'))
        import test_update_schedule as schedule
        done=schedule.methods()['update_done']
        schedule.Timer.singles.clear()
        shown=[]
        window=SimpleNamespace(update_pending=True, update_manual=False, update_notified=set(),
            update_proc=SimpleNamespace(readAllStandardOutput=lambda: json.dumps({'newer': True, 'version': '0.5.0-beta.30'}).encode()),
            update_reset=lambda: None, update_activity_state=lambda: 'blocked', check_update=lambda manual: shown.append(('check', manual)),
            isVisible=lambda: True, tray=SimpleNamespace(isVisible=lambda: True), show_update_dialog=lambda r: shown.append(r['version']))
        done(window)
        self.assertEqual(window.update_notified, set())
        self.assertEqual(schedule.Timer.singles[-1][0], 60000)
        window.update_activity_state=lambda: 'ready'
        done(window)
        self.assertEqual(shown, ['0.5.0-beta.30'])

if __name__ == '__main__': unittest.main()
