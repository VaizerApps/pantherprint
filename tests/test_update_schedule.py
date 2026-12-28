"""Simulated Qt scheduling and notification tests. No network or installation."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "usr/share/pantherprint/pantherprint.py"

class Signal:
    def connect(self, callback):
        self.callback = callback
    def emit(self):
        self.callback()

class Timer:
    singles = []
    def __init__(self, parent):
        self.timeout = Signal()
        self.running = False
    def setInterval(self, value):
        self.interval = value
    def start(self):
        self.running = True
    @classmethod
    def singleShot(cls, delay, callback):
        cls.singles.append((delay, callback))

def methods():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "PantherPrint")
    names = {"setup_update_schedule", "start_update_schedule", "update_done"}
    nodes = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if len(nodes) != len(names):
        raise AssertionError("Hiányzó időzítési metódus")
    ns = {"C": SimpleNamespace(QTimer=Timer), "json": json}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), ns)
    return ns

class ScheduleTests(unittest.TestCase):
    def setUp(self):
        Timer.singles.clear()
        ns = methods()
        self.calls = []
        self.window = SimpleNamespace(check_update=lambda manual: self.calls.append(manual),
                                      update_activity_state=lambda: "ready")
        self.window.setup_update_schedule = lambda: ns["setup_update_schedule"](self.window)
        self.window.start_update_schedule = lambda: ns["start_update_schedule"](self.window)

    def test_startup_delay_and_hourly_repeat(self):
        self.window.setup_update_schedule()
        self.assertEqual(self.calls, [])
        self.assertFalse(self.window.update_schedule.running)
        self.assertEqual(len(Timer.singles), 1)
        delay, callback = Timer.singles[0]
        self.assertEqual(delay, 7000)
        callback()
        timer = self.window.update_schedule
        self.assertTrue(timer.running)
        self.assertEqual(timer.interval, 3600000)
        self.assertEqual(self.calls, [False])
        timer.timeout.emit()
        timer.timeout.emit()
        self.assertEqual(self.calls, [False, False, False])

    def test_automatic_notification_once_and_manual_still_works(self):
        done = methods()["update_done"]
        output = json.dumps({"newer": True, "version": "0.5.0-beta.27"}).encode()
        w = self.window
        w.update_pending = True
        w.update_manual = False
        w.update_notified = set()
        w.update_proc = SimpleNamespace(readAllStandardOutput=lambda: output)
        w.update_reset = lambda: None
        w.isVisible = lambda: True
        w.tray = SimpleNamespace(isVisible=lambda: True)
        seen = []
        w.show_update_dialog = lambda result: seen.append(result["version"])
        w.notify_update = lambda result: seen.append("tray")
        done(w)
        done(w)
        self.assertEqual(seen, ["0.5.0-beta.27"])
        w.update_manual = True
        done(w)
        self.assertEqual(len(seen), 2)

    def test_tray_notification_once(self):
        done = methods()["update_done"]
        output = json.dumps({"newer": True, "version": "0.5.0-beta.27"}).encode()
        w = self.window
        w.update_pending = True
        w.update_manual = False
        w.update_notified = set()
        w.update_proc = SimpleNamespace(readAllStandardOutput=lambda: output)
        w.update_reset = lambda: None
        w.isVisible = lambda: False
        w.tray = SimpleNamespace(isVisible=lambda: True)
        seen = []
        w.notify_update = lambda result: seen.append(result["version"])
        done(w)
        done(w)
        self.assertEqual(seen, ["0.5.0-beta.27"])

if __name__ == "__main__":
    unittest.main()
