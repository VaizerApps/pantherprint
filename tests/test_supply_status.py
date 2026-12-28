import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "usr/share/pantherprint"))
from pp_supply_status import merge_supplies, informational_description, redact_report


class SupplyTests(unittest.TestCase):
    def test_deskjet(self):
        ipp = {"tricolor": {"level": 100}, "black": {"level": 40}}
        snmp = {"snmp-1.1": {"level": None, "label": "tri-color ink cartridge HP unknown"},
                "black": {"level": None}}
        result = merge_supplies(ipp, snmp)
        self.assertEqual(set(result), {"tricolor", "black"})
        self.assertEqual(result["black"]["level"], 40)
        self.assertEqual(result["tricolor"]["level"], 100)

    def test_zero_and_fallback(self):
        result = merge_supplies({"black": {"level": 0}, "cyan": {"level": None}},
                                {"black": {"level": 80}, "cyan": {"level": 50}})
        self.assertEqual(result["black"]["level"], 0)
        self.assertEqual(result["cyan"]["level"], 50)

    def test_messages(self):
        self.assertTrue(informational_description("Genuine %s cartridge."))
        self.assertFalse(informational_description("Genuine %s cartridge. Paper jam"))
        self.assertFalse(informational_description("Paper jam"))

    def test_redaction(self):
        text = "printer-wifi-ssid (name) = TestNet\nprinter-geo-location (uri) = geo:1,2\nSN:ABC123;\nusb?serial=12345"
        result = redact_report(text)
        for secret in ("TestNet", "geo:1,2", "ABC123", "12345"):
            self.assertNotIn(secret, result)


if __name__ == "__main__":
    unittest.main()
