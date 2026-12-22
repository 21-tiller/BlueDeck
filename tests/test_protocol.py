"""Message format, the command filter, battery parsing and presets. No Bluetooth needed."""
import asyncio
import unittest

from bluedeck import protocol as p
from bluedeck.app import App
from bluedeck.link import DemoLink
from bluedeck.presets import FACTORY, FACTORY_CURVES, STUDIO_ALL, clean_gains


class Login(unittest.TestCase):
    def test_published_vectors(self):
        for sent, expected in (("abb2cdc69bb454110e827441213ddc87", "61721f97c869523ccce093d7f849ca02"),
                               ("67c6697351ff4aec29cdbaabf2fbe346", "023a02126fa284879236e9da27ba0b8d"),
                               ("1439e36f5cb18111a44538232a5f9ee5", "f050c81c51dea64adbc55ae692729b0c")):
            self.assertEqual(p.answer(bytes.fromhex(sent)).hex(), expected)


class Filter(unittest.TestCase):
    def test_allows_only_reads_and_known_settings(self):
        ff = b"\xff"
        good = [(3, bytes(5)), (7, bytes(5)), (0xC1, bytes(4)), (8, ff + p.record(13, bytes(9))),
                (8, ff + p.record(4, bytes(11))), (0xC0, p.record(2, bytes([1, 2, 5]))), (0xC0, p.record(5, b"\x02"))]
        for args in good:
            self.assertTrue(p.allowed(*args), args)

    def test_refuses_everything_else(self):
        ff = b"\xff"
        bad = [(8, ff + p.record(0, bytes(9))), (8, ff + p.record(13, bytes(9)) + b"\x02\x01\x00"),
               (0xC0, p.record(1, b"abc")), (0xC0, p.record(2, bytes([1, 2, 77]))), (0xC0, p.record(5, b"\x09"))]
        bad += [(op, bytes(size)) for op in range(256) if op not in (3, 7, 0xC1) for size in range(16)]
        for args in bad:
            self.assertFalse(p.allowed(*args), args)


class Messages(unittest.TestCase):
    def test_frame(self):
        self.assertEqual(p.frame(7, 3, b"\xff\0\0\x20\0").hex(), "fedcbac007000603ff00002000ef")

    def test_records_survive_damage(self):
        self.assertEqual(p.records(bytes([4, 0, 60, 70, 0, 9, 1, 2])), {0: bytes([60, 70, 0])})
        self.assertEqual(p.records(b"\x00\x00"), {})

    def test_firmware(self):
        self.assertEqual(p.firmware_name(b"\x01\x21"), "0.1.2.1")
        self.assertIsNone(p.firmware_name(b""))


class Battery(unittest.TestCase):
    def test_zero_means_not_reporting(self):
        self.assertEqual(p.battery_levels(bytes([60, 70, 0])), [(60, False), (70, False), (None, False)])

    def test_charging_flag(self):
        self.assertEqual(p.battery_levels(bytes([60, 70 | 128, 55])), [(60, False), (70, True), (55, False)])

    def test_pushed_block(self):
        block = bytes(13) + bytes([2, 96, 94 | 128, 55, 7])
        self.assertEqual(p.pushed_battery(block), bytes([96, 94 | 128, 55]))

    def test_pushed_records(self):
        self.assertEqual(p.pushed_battery(bytes([4, 0, 60, 70, 50])), bytes([60, 70, 50]))
        self.assertIsNone(p.pushed_battery(b"\x01\x02"))


class TesterReport(unittest.TestCase):
    ADDRESS = bytes.fromhex("123456abcdef")

    def test_beacon(self):
        advert = bytes([1, 37, 0]) + bytes(b ^ 0xAD for b in self.ADDRESS) + b"\x28"
        self.assertEqual(p.beacon(advert), (37, self.ADDRESS))
        self.assertIsNone(p.beacon(b"\x01\x02"))
        self.assertIsNone(p.beacon(None))

    def test_addresses_never_reach_a_report(self):
        for form in (self.ADDRESS, self.ADDRESS[::-1]):
            for data in (form, bytes(b ^ 0xAD for b in form)):
                text = p.hide_addresses(b"\x01" + data + b"\x28" + data, [self.ADDRESS])
                self.assertEqual(text, "01 [address] 28 [address]")

    def test_reports_never_ask_for_names_addresses_or_keys(self):
        self.assertFalse({2, 11, 17} & set(p.REPORT_INFO))
        self.assertFalse({1, 7} & set(p.REPORT_ADV))
        for op, params in ((p.GET_INFO, p.mask(p.REPORT_INFO)), (p.GET_ADV, p.mask(p.REPORT_ADV)), (p.GET_SYS, p.mask(p.REPORT_SYS))):
            self.assertTrue(p.allowed(op, params))


class Presets(unittest.TestCase):
    def test_every_preset_is_valid(self):
        self.assertFalse(set(FACTORY) & set(STUDIO_ALL))
        for name, gains in STUDIO_ALL.items():
            self.assertEqual(clean_gains(gains), gains, name)
            self.assertLessEqual(max(map(abs, gains)), 6, name)

    def choose(self, name):
        """Pick a preset on the stand-in earbuds and return what they now hold."""
        app = App.__new__(App)
        app.cfg = {"active": {"name": None, "gains": None}, "protect": False, "mine": {}}
        app.state, app.link, app.changed = {"compare": False}, DemoLink(None), lambda: None
        number, gains = app.find(name)
        app.cfg["active"] = {"name": name, "gains": gains}
        asyncio.run(app.write_eq(number, gains or [0] * 7))
        return app

    def test_balance_is_sent_with_its_curve(self):
        app = self.choose("Factory Balance")
        self.assertEqual(app.link.eq, (8, FACTORY_CURVES[8] + [0] * 3))
        self.assertEqual((app.state["preset"], app.state["gains"]), ("Factory Balance", FACTORY_CURVES[8]))
        self.assertTrue(any(FACTORY_CURVES[8]))

    def test_every_preset_shows_its_own_name(self):
        for name in (*FACTORY, *STUDIO_ALL):
            self.assertEqual(self.choose(name).state["preset"], name)

    def test_rejects_bad_gains(self):
        for bad in (None, [1] * 6, [1.5] * 7, ["1"] * 7, [True] * 7):
            with self.assertRaises(p.StepFailed):
                clean_gains(bad)


if __name__ == "__main__":
    unittest.main()
