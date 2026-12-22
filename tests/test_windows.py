import sys
import unittest
from unittest.mock import patch

from bluedeck import windows


class FakeKey:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeRegistry:
    HKEY_CURRENT_USER = object()
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1

    def __init__(self):
        self.key_exists = False
        self.values = {}

    def CreateKeyEx(self, *args):
        self.key_exists = True
        return FakeKey()

    def OpenKey(self, *args):
        if not self.key_exists:
            raise FileNotFoundError()
        return FakeKey()

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values[name] = (kind, value)

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError()
        return self.values[name]

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise FileNotFoundError()
        del self.values[name]


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRegistry()
        self.patches = [
            patch.object(windows, "WIN", True),
            patch.dict(sys.modules, {"winreg": self.registry}),
            patch.object(sys, "frozen", False, create=True),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_enable_creates_missing_run_key(self):
        self.assertTrue(windows.autostart(True))
        self.assertTrue(self.registry.key_exists)

    def test_enable_writes_pythonw_command(self):
        windows.autostart(True)
        kind, command = self.registry.values[windows.APP]
        expected_exe = windows.os.path.join(windows.os.path.dirname(sys.executable), "pythonw.exe")
        expected_script = windows.os.path.abspath(sys.argv[0])
        self.assertEqual(kind, self.registry.REG_SZ)
        self.assertEqual(command, f'"{expected_exe}" "{expected_script}" --tray')

    def test_check_missing_run_key_returns_false(self):
        self.assertFalse(windows.autostart())

    def test_check_missing_app_entry_returns_false(self):
        self.registry.key_exists = True
        self.assertFalse(windows.autostart())

    def test_disable_removes_existing_entry(self):
        self.registry.key_exists = True
        self.registry.values[windows.APP] = (self.registry.REG_SZ, "example")
        self.assertFalse(windows.autostart(False))
        self.assertNotIn(windows.APP, self.registry.values)

    def test_disable_missing_entry_is_safe(self):
        self.registry.key_exists = True
        self.assertFalse(windows.autostart(False))

    def test_disable_missing_run_key_is_safe(self):
        self.assertFalse(windows.autostart(False))


if __name__ == "__main__":
    unittest.main()

