"""Policy and simulated dialog tests. These do not perform a real installation."""
import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "usr/share/pantherprint"
sys.path.insert(0, str(SOURCE))
from pp_update_wait import update_activity, wait_outcome


class PolicyTests(unittest.TestCase):
    def test_idle(self):
        self.assertEqual(update_activity(False, "", False, False, False), "ready")

    def test_only_read_only_work_can_be_waited_for(self):
        for mode in ("discover", "probe", "levels"):
            for active, running in ((True, True), (True, False), (False, True)):
                self.assertEqual(update_activity(active, mode, running, False, False), "wait")
        for mode in ("action", "lp", "hp", "component-install", "query-dependencies", ""):
            self.assertEqual(update_activity(True, mode, True, False, False), "blocked")

    def test_document_and_scanner_never_bypassed(self):
        for doc, scan in ((True, False), (False, True), (True, True)):
            self.assertEqual(update_activity(False, "levels", False, doc, scan), "blocked")
            self.assertEqual(update_activity(True, "levels", True, doc, scan), "blocked")

    def test_timeout_and_readiness(self):
        self.assertEqual(wait_outcome("wait", 119.9), "wait")
        self.assertEqual(wait_outcome("wait", 120), "timeout")
        self.assertEqual(wait_outcome("ready", 120), "ready")
        self.assertEqual(wait_outcome("blocked", 1), "blocked")


class Signal:
    def connect(self, callback):
        self.callback = callback


class FakeTimer:
    current = None
    def __init__(self, parent):
        self.timeout = Signal()
        FakeTimer.current = self
        self.stopped = False
    def setInterval(self, value): pass
    def start(self): pass
    def stop(self): self.stopped = True


class FakeDialog:
    Accepted = 1
    script = []
    cancel = False
    def __init__(self, parent):
        self.result = 0
    def setWindowTitle(self, value): pass
    def setWindowModality(self, value): pass
    def accept(self): self.result = 1
    def reject(self): self.result = 0
    def exec(self):
        if not self.cancel:
            for _ in range(len(self.script)):
                FakeTimer.current.timeout.callback()
                if self.result:
                    break
        return self.result


class Widget:
    def __init__(self, *args):
        self.rejected = Signal()
    def setRange(self, *args): pass
    def addWidget(self, *args): pass


class Messages:
    calls = []
    @classmethod
    def warning(cls, *args): cls.calls.append("warning")
    @classmethod
    def information(cls, *args): cls.calls.append("information")


def load_wait_method():
    tree = ast.parse((SOURCE / "pantherprint.py").read_text())
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "PantherPrint")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "wait_for_update_idle")
    w = types.SimpleNamespace(QDialog=FakeDialog, QVBoxLayout=Widget, QLabel=Widget,
        QProgressBar=Widget, QDialogButtonBox=type("Buttons", (Widget,), {"Cancel": 1}),
        QMessageBox=Messages)
    c = types.SimpleNamespace(QTimer=FakeTimer, Qt=types.SimpleNamespace(ApplicationModal=1))
    namespace = {"W": w, "C": c, "tr": lambda s: s}
    exec(compile(ast.Module(body=[method], type_ignores=[]), "wait-method", "exec"), namespace)
    return namespace["wait_for_update_idle"]


class SimulatedDialogTests(unittest.TestCase):
    def setUp(self):
        self.wait = load_wait_method()
        self.owner = types.SimpleNamespace(update_activity_state=None)
        FakeDialog.cancel = False
        Messages.calls = []
    def test_immediate_ready(self):
        self.owner.update_activity_state = lambda: "ready"
        self.assertTrue(self.wait(self.owner))
    def test_background_finishes(self):
        states = iter(["wait", "wait", "ready", "ready"])
        self.owner.update_activity_state = lambda: next(states)
        FakeDialog.script = [1, 2]
        self.assertTrue(self.wait(self.owner))
        self.assertTrue(FakeTimer.current.stopped)
    def test_cancel_never_authorizes(self):
        self.owner.update_activity_state = lambda: "wait"
        FakeDialog.cancel = True
        self.assertFalse(self.wait(self.owner))
    def test_busy_document_blocks(self):
        self.owner.update_activity_state = lambda: "blocked"
        self.assertFalse(self.wait(self.owner))
        self.assertEqual(Messages.calls, ["information"])
    def test_timeout_never_authorizes(self):
        self.owner.update_activity_state = lambda: "wait"
        FakeDialog.script = [1]
        with patch("time.monotonic", side_effect=[0, 121]):
            self.assertFalse(self.wait(self.owner))
        self.assertEqual(Messages.calls, ["warning"])
    def test_state_changes_after_wait(self):
        states = iter(["wait", "ready", "blocked"])
        self.owner.update_activity_state = lambda: next(states)
        FakeDialog.script = [1]
        self.assertFalse(self.wait(self.owner))


if __name__ == "__main__":
    unittest.main()
