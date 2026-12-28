from pathlib import Path
import unittest

class PrintingDependencyTest(unittest.TestCase):
    def test_required_by_rpm_spec(self):
        spec = (Path(__file__).resolve().parents[1] / "pantherprint.spec").read_text()
        requirements = [line.split(":", 1)[1].strip() for line in spec.splitlines()
                        if line.startswith("Requires:")]
        self.assertIn("printing-system", requirements)
        self.assertIn("cups-common", requirements)

if __name__ == "__main__":
    unittest.main()
