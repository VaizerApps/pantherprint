import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

path = Path(__file__).resolve().parents[1] / 'usr/libexec/pantherprint/pp-queue-helper'
loader = importlib.machinery.SourceFileLoader('queue_helper', str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
helper = importlib.util.module_from_spec(spec)
loader.exec_module(helper)

class QueueTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(helper.validate_uri('ipp://192.168.0.80/ipp/print').hostname, '192.168.0.80')
        self.assertEqual(helper.validate_uri('ipps://10.0.0.1:631/ipp').port, 631)

    def test_invalid(self):
        for uri in ('http://192.168.0.80/ipp/print', 'ipp://127.0.0.1/ipp/print',
                    'ipp://example.com/ipp/print', 'ipp://192.168.0.80@evil/ipp/print',
                    'ipp://192.168.0.80/ipp/print?x=1', 'ipp://192.168.0.80:22/ipp/print',
                    'ipp://192.168.0.80/other'):
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                helper.validate_uri(uri)

    def test_response(self):
        body = (b'\x02\x00\x00\x00\x00\x00\x00\x01\x04'
                + helper.attribute(0x44, 'ipp-features-supported', 'ipp-everywhere') + b'\x03')
        self.assertEqual(helper.ipp_attributes(body)['ipp-features-supported'], [b'ipp-everywhere'])
        with self.assertRaises(ValueError):
            helper.ipp_attributes(body[:-1])

    def test_existing_queue_unchanged(self):
        cups = MagicMock()
        cups.Connection.return_value.getPrinters.return_value = {
            'Existing': {'device-uri': 'ipp://192.168.0.80/ipp/print'}}
        with patch.dict('sys.modules', cups=cups), patch.object(helper, 'verify_printer'), patch.object(helper.subprocess, 'run') as run:
            self.assertEqual(helper.create_queue('ipp://192.168.0.80/ipp/print'), 'Existing')
            run.assert_not_called()
