"""Ties the earbuds, the window and Windows together."""
import asyncio
import json
import os
import platform
import re
import sys
import threading
import time
import webbrowser

from . import APP, REPO, __version__
from .link import DemoLink, Link
from .presets import FACTORY, FACTORY_CURVES, STUDIO, STUDIO_ALL, clean_gains
from .protocol import (A_EQ, A_NOISE, A_NOISE_LIST, EQ_CUSTOM, MODELS, MODES, NOTIFY, ORAIMO_ID, PUSH_ADV, PUSH_SYS,
                       GET_ADV, GET_INFO, GET_SYS, REPORT_ADV, REPORT_INFO, REPORT_SYS, TAP_FUNCTIONS, V_BATTERY, V_GAME,
                       V_KEYS, StepFailed, battery_levels, beacon, firmware_name, hide_addresses, mask, pushed_battery,
                       signed, sys_records)
from .server import Server, answers
from .storage import DEMO, erase_everything, forget, last_log_lines, load_json, log, redact, save_json
from .windows import WIN, Audio, Foreground, Media, Shell, autostart, close_window, headsets, open_window, paired_addresses

DEFAULTS = {"active": {"name": None, "gains": None}, "mine": {}, "stars": ["Factory Bass", "Rock", "Bass Booster", "Vocal Booster", "Spoken Word"],
            "protect": True, "reapply": False, "rules": [], "rules_on": True, "low_alert": True, "popup": True, "low_at": 20, "case": None,
            "hotkeys": {"noise": "N", "preset": "E", "battery": "B", "open": "O"}}
SWITCHES = {"protect", "reapply", "rules_on", "low_alert", "popup"}
PAGES = {"sound": "ms-settings:sound", "bluetooth": "ms-settings:bluetooth"}
RETRY = 3
EARBUD_COMMANDS = ("mode", "preset", "gains", "key", "compare", "game")
TEST_STEPS = 4


def read_settings():
    """Saved settings, with anything missing, damaged or no longer known replaced."""
    cfg, saved = json.loads(json.dumps(DEFAULTS)), load_json("settings.json", {})
    for key, default in DEFAULTS.items():
        if key in saved and type(saved[key]) is type(default):
            cfg[key] = saved[key]
    case = saved.get("case")
    cfg["case"] = case if isinstance(case, list) and len(case) == 2 and all(type(v) is int for v in case) else None
    mine = {}
    for name, gains in cfg["mine"].items():
        try:
            if name not in FACTORY and name not in STUDIO_ALL:
                mine[name[:24]] = clean_gains(gains)
        except StepFailed:
            pass
    cfg["mine"] = mine
    known = {*FACTORY, *STUDIO_ALL, *mine}
    cfg["stars"] = [n for n in cfg["stars"] if n in known] or DEFAULTS["stars"][:]
    cfg["rules"] = [{"exe": str(r["exe"]), "preset": r["preset"]} for r in cfg["rules"]
                    if isinstance(r, dict) and r.get("preset") in known and "exe" in r]
    keys = {**DEFAULTS["hotkeys"], **{k: v for k, v in cfg["hotkeys"].items() if k in DEFAULTS["hotkeys"]}}
    cfg["hotkeys"] = {k: v if isinstance(v, str) and re.fullmatch("[A-Z]?", v) else "" for k, v in keys.items()}
    if set(cfg["active"]) != {"name", "gains"} or cfg["active"]["name"] not in known | {"Custom"}:
        cfg["active"] = {"name": None, "gains": None}
    return cfg


class App:
    def __init__(self):
        self.cfg = read_settings()
        self.history = load_json("battery.json", [])
        self.url = ""
        self.state = {"phase": "search", "hint": "", "model": "SpaceBuds Neo+", "battery": [None] * 3,
                      "charging": [False] * 3, "mode": None, "preset": None, "gains": [0] * 7, "keys": [],
                      "compare": False, "rule": None, "game": None, "firmware": None, "pid": None, "test": None}
        self.audio_state = self.media_state = None
        self.recent, self.clients, self.sleep_at, self.alerted = [], 0, None, set()
        self.levels, self.link, self.gone = {}, None, None
        self.version, self.cond = 0, threading.Condition()
        self.busy, self.battery_due, self.stop, self.erase = asyncio.Lock(), False, asyncio.Event(), False
        self.allowed, self.linked, self.lost_at, self.stranger = asyncio.Event(), asyncio.Event(), 0, False
        self.allowed.set()
        self.media, self.front = Media(), Foreground()
        self.autostart = False
        try:
            self.autostart = autostart()
            if self.autostart:
                autostart(True)  # the program may have moved since
        except OSError as e:
            log.warning("startup entry: %s", e)

    # -- plumbing
    def later(self, fn, *args):
        """Run fn on the main loop from any thread; coroutines become tasks."""
        def go():
            result = fn(*args)
            if asyncio.iscoroutine(result):
                task = asyncio.ensure_future(result)
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)
        try:
            self.loop.call_soon_threadsafe(go)
        except RuntimeError:
            pass

    def changed(self):
        with self.cond:
            self.version += 1
            self.cond.notify_all()

    def save(self):
        save_json("settings.json", self.cfg)

    def show(self):
        threading.Thread(target=open_window, args=(self.url,), daemon=True).start()

    def quit(self):
        self.later(self.stop.set)

    def view(self):
        c = self.cfg
        return {**self.state, "presets": [{"group": "Made by oraimo", "names": list(FACTORY)}]
                + [{"group": g, "names": list(p)} for g, p in STUDIO.items()] + [{"group": "My presets", "names": list(c["mine"])}],
                "stars": c["stars"], "protect": c["protect"], "reapply": c["reapply"], "rules": c["rules"],
                "rules_on": c["rules_on"], "low_alert": c["low_alert"], "popup": c["popup"], "low_at": c["low_at"], "hotkeys": c["hotkeys"],
                "mine": c["mine"], "hotkeys_failed": self.shell.failed_keys, "tray": self.shell.ok, "autostart": self.autostart,
                "audio": self.audio_state, "media": self.media_state, "recent": self.recent,
                "sleep_at": self.sleep_at, "left_hours": self.left_hours(),
                "case_last": c["case"], "version": __version__, "repo": REPO,
                "history": [h for h in self.history if h[0] > time.time() - 86400]}

    def battery_text(self):
        if self.state["phase"] not in ("ready", "again", "basic"):
            return "Earbuds not connected"
        if self.state["phase"] == "basic":
            level = self.state["battery"][0]
            return f"Battery {level}%" if level else "Battery unknown"
        return "   ".join(f"{n} {v}%" for n, v in zip(("Left", "Right", "Case"), self.state["battery"]) if v is not None) or "Battery unknown"

    # -- earbuds
    #
    # phase: search  nothing found yet          connect  found for the first time
    #        ready   logged in                  again    just lost: the window keeps its
    #        away    lost for a minute          basic    contents while we reconnect
    #                                                    (basic: battery from Windows only)
    async def keep_connected(self):
        while True:
            await self.allowed.wait()
            try:
                await (self.demo_session() if DEMO else self.session())
            except StepFailed as e:
                self.state["hint"] = str(e)
                log.info("connection: %s", e)
            except Exception as e:
                log.exception("connection")
                off = any(t in str(e).lower() for t in ("radio", "not available", "powered"))
                self.state["hint"] = "Bluetooth is off or unavailable." if off else ""
            self.link = None
            self.linked.clear()
            if self.state["phase"] == "ready":
                self.lost_at = time.monotonic()
                self.state.update(phase="again", compare=False)
            elif self.state["phase"] == "again" and time.monotonic() - self.lost_at > 60:
                self.state["phase"] = "away"
                self.shell.tip(APP + ": not connected")
            elif self.state["phase"] == "connect":
                self.state["phase"] = "search"
            self.changed()
            await asyncio.sleep(0.3 if self.state["phase"] == "again" else RETRY)

    async def demo_session(self):
        self.gone = asyncio.Event()
        self.state["pid"] = 37
        self.link = DemoLink(self.pushed)
        await self.serve()

    async def find_earbuds(self, seconds):
        """(device, product id, classic address) of earbuds paired with this PC, or None."""
        from bleak import BleakScanner
        paired = await asyncio.to_thread(paired_addresses)
        found, self.stranger = {}, False

        def mine(dev, adv):
            b = beacon(adv.manufacturer_data.get(ORAIMO_ID))
            if not b:
                return False
            if b[1].hex() not in paired:
                self.stranger = True
                return False
            found["pid"], found["address"] = b
            return True

        dev = await BleakScanner.find_device_by_filter(mine, timeout=seconds)
        return (dev, found["pid"], found["address"]) if dev else None

    def open_link(self, dev, gone):
        from bleak import BleakClient
        loop = asyncio.get_running_loop()
        return BleakClient(dev, timeout=25, winrt={"use_cached_services": False},
                           disconnected_callback=lambda _c: loop.call_soon_threadsafe(gone.set))

    async def session(self):
        found = await self.find_earbuds(15)
        if not found:
            await self.basic()
            return
        if not self.allowed.is_set():  # the guided test wants the earbuds
            return
        dev, pid, _ = found
        if self.state["phase"] == "search":
            self.state.update(phase="connect", hint="")
        self.state.update(pid=pid, model=MODELS.get(pid) or f"oraimo earbuds ({pid})")
        self.changed()
        gone = self.gone = asyncio.Event()
        async with self.open_link(dev, gone) as client:
            link = Link(client, self.pushed)
            await client.start_notify(NOTIFY, link.received)
            await link.login()
            self.link = link
            await self.serve()

    async def basic(self):
        """No controllable earbuds in sight: show what Windows itself knows about a connected headset."""
        self.state["hint"] = "Earbuds found nearby, but they aren't paired with this PC." if self.stranger else ""
        if self.state["phase"] not in ("again", "ready"):
            try:
                found = await asyncio.to_thread(headsets)
            except OSError:
                found = []
            found.sort(key=lambda x: ("oraimo" not in x["name"].lower(), x["battery"] is None))
            if found:
                level = found[0]["battery"]
                first = self.state["phase"] != "basic"
                self.state.update(phase="basic", model=found[0]["name"], charging=[False] * 3, mode=None, keys=[], game=None,
                                  battery=[level if level is not None and 0 < level <= 100 else None, None, None])
                self.shell.tip(f"{APP}: {self.battery_text()}")
                if first:
                    self.announce()
            elif self.state["phase"] == "basic":
                self.state.update(phase="search", battery=[None] * 3)
        self.changed()

    def announce(self):
        """The connect pop-up, unless this is only a short drop such as docking an earbud."""
        if self.cfg["popup"]:
            names = ("Battery",) if self.state["phase"] == "basic" else ("Left", "Right", "Case")
            self.shell.popup(self.state["model"], list(zip(names, self.state["battery"])))

    async def serve(self):
        """Read everything, then stay connected until the earbuds leave."""
        short = self.state["phase"] == "again" and time.monotonic() - self.lost_at < 120
        await self.read_battery()
        if self.state["phase"] in ("again", "away"):  # the window still shows the last values
            self.state["phase"] = "ready"
            self.linked.set()
        for job in (self.read_levels, self.read_mode, self.read_eq, self.read_keys, self.read_game, self.read_firmware):
            try:
                await job()
            except StepFailed as e:
                log.info("%s: %s", job.__name__, e)
        active = self.cfg["active"]
        if self.cfg["reapply"] and active["name"] and active["name"] != self.state["preset"]:
            await self.quiet({"cmd": "preset", "name": active["name"]})
        self.state.update(phase="ready", hint="")
        self.linked.set()
        log.info("connected: %s, product %s", self.state["model"], self.state["pid"])
        if not short:
            self.announce()
        self.changed()
        failures, next_read = 0, 0
        while not self.gone.is_set():
            try:
                await asyncio.wait_for(self.gone.wait(), 2)
            except asyncio.TimeoutError:
                pass
            if not self.gone.is_set() and (self.battery_due or time.monotonic() > next_read):
                self.battery_due = False
                try:
                    await self.read_battery()
                    failures = 0
                    # The case reports only while an earbud sits in it, so look often then.
                    docked = any(self.state["charging"]) or None in self.state["battery"][:2]
                    next_read = time.monotonic() + (4 if docked else 60)
                except StepFailed:
                    failures, next_read = failures + 1, time.monotonic() + 10
                    if failures == 3:
                        raise

    def pushed(self, op, data):
        if op == PUSH_ADV:
            found = pushed_battery(data)
            if found:
                self.got_battery(found)
            self.battery_due = True
        elif op == PUSH_SYS:
            r = sys_records(data)
            if A_NOISE in r:
                self.got_mode(r[A_NOISE])
            if A_EQ in r:
                self.got_eq(r[A_EQ])

    async def read_battery(self):
        self.got_battery(await self.link.get_adv(V_BATTERY))

    def got_battery(self, data):
        levels = battery_levels(data)
        before = (self.state["battery"], self.state["charging"])
        self.state["battery"], self.state["charging"] = [v for v, _ in levels], [c for _, c in levels]
        if levels[2][0]:
            self.cfg["case"] = [levels[2][0], int(time.time())]
        if before != (self.state["battery"], self.state["charging"]):
            log.info("battery bytes: %s", bytes(data[:3]).hex(" "))
            self.save()
        self.note_battery()
        self.shell.tip(f"{APP}: {self.battery_text()}")
        self.changed()

    async def read_game(self):
        d = await self.link.get_adv(V_GAME)
        self.state["game"] = d[0] == 2 if d and d[0] in (1, 2) else None

    async def read_firmware(self):
        self.state["firmware"] = firmware_name(await self.link.get_firmware())

    def note_battery(self):
        b, ch = self.state["battery"], self.state["charging"]
        entry = [int(time.time()), b[0], b[1], ch[0] or ch[1]]
        if b[0] is None and b[1] is None:
            return
        if not self.history or self.history[-1][1:] != entry[1:] or entry[0] - self.history[-1][0] > 900:
            self.history = (self.history + [entry])[-3000:]
            if not DEMO:
                save_json("battery.json", self.history)
        for i, name in ((0, "Left"), (1, "Right")):
            if b[i] is None:
                continue
            if b[i] > self.cfg["low_at"] or ch[i]:
                self.alerted.discard(i)
            elif self.cfg["low_alert"] and i not in self.alerted:
                self.alerted.add(i)
                self.shell.balloon("Earbuds battery low", f"{name} earbud is at {b[i]}%.")

    def left_hours(self):
        """Rough time left, from how fast the lower earbud fell since the last gap or charge."""
        run = []
        for h in reversed(self.history):
            low = min((v for v in h[1:3] if v is not None), default=None)
            if low is None or h[3] or (run and (run[-1][0] - h[0] > 1800 or low < run[-1][1])):
                break
            run.append((h[0], low))
        if len(run) < 2:
            return None
        hours, drop = (run[0][0] - run[-1][0]) / 3600, run[-1][1] - run[0][1]
        return round(run[0][1] / (drop / hours), 1) if drop >= 10 and hours > 0.25 else None

    async def read_levels(self):
        d = await self.link.get_sys(A_NOISE_LIST)
        self.levels = {d[i]: d[i + 1:i + 9] for i in range(1, len(d) - 8, 9)}

    async def read_mode(self):
        self.got_mode(await self.link.get_sys(A_NOISE))

    def got_mode(self, d):
        if len(d) == 9 and d[0] in MODES:
            self.state["mode"] = d[0]
            self.levels[d[0]] = d[1:]
            self.changed()

    async def read_eq(self):
        self.got_eq(await self.link.get_sys(A_EQ))

    def got_eq(self, d):
        if len(d) < 11:
            return
        gains, active = signed(d[1:8]), self.cfg["active"]
        self.eq_raw = (d[0], gains)
        if self.state["compare"]:
            return
        if d[0] != EQ_CUSTOM:
            name = next((n for n, i in FACTORY.items() if i == d[0]), "Custom")
        elif active["gains"] and self.sent(active["gains"]) == gains:
            name, gains = active["name"], active["gains"]
        else:
            name = "Custom"
        self.state.update(preset=name, gains=gains)
        self.changed()

    async def read_keys(self):
        d = await self.link.get_adv(V_KEYS)
        self.state["keys"] = sorted([d[i], d[i + 1], d[i + 2]] for i in range(0, len(d) - 2, 3))
        self.changed()

    def sent(self, gains):
        """Gains as sent: with clipping protection the highest band sits at 0 dB."""
        down = max(0, max(gains)) if self.cfg["protect"] else 0
        return [max(-10, g - down) for g in gains]

    async def write_eq(self, number, gains):
        curve = FACTORY_CURVES.get(number)
        wanted = self.sent(gains) if number == EQ_CUSTOM else curve or [0] * 7
        await self.link.set_sys(A_EQ, bytes([number]) + bytes(g & 255 for g in wanted) + bytes(3))
        await asyncio.sleep(0.15)
        await self.read_eq()
        if self.eq_raw[0] != number or ((curve or number == EQ_CUSTOM) and self.eq_raw[1] != wanted):
            raise StepFailed("The earbuds kept their old equalizer setting.")

    def find(self, name):
        if name in FACTORY:
            return FACTORY[name], None
        gains = self.cfg["mine"].get(name) or STUDIO_ALL.get(name)
        if gains is None:
            raise StepFailed(f"There is no preset called {name}.")
        return EQ_CUSTOM, gains

    def favourites(self):
        known = {**FACTORY, **STUDIO_ALL, **self.cfg["mine"]}
        return [n for n in self.cfg["stars"] if n in known] or list(FACTORY)

    # -- commands from the window, tray, shortcuts and app rules
    async def quiet(self, d):
        try:
            await self.command(d)
        except StepFailed as e:
            self.shell.balloon(APP, str(e))
        except Exception:
            log.exception("command")

    async def hotkey(self, action):
        if action == "open":
            self.show()
        elif action == "battery":
            self.shell.balloon("Earbuds battery", self.battery_text())
        elif action == "noise":
            order = list(MODES)
            now = self.state["mode"]
            value = order[(order.index(now) + 1) % 3] if now in order else 1
            await self.quiet({"cmd": "mode", "value": value})
            if self.state["mode"] == value:
                self.shell.balloon("Noise control", MODES[value])
        elif action == "preset":
            names = self.favourites()
            now = self.state["preset"]
            name = names[(names.index(now) + 1) % len(names)] if now in names else names[0]
            await self.quiet({"cmd": "preset", "name": name})
            if self.state["preset"] == name:
                self.shell.balloon("Equalizer", name)

    async def command(self, d):
        cmd = d.get("cmd")
        fn = getattr(self, "do_" + cmd, None) if isinstance(cmd, str) and re.fullmatch("[a-z_]+", cmd) else None
        if not fn:
            raise StepFailed("Unknown command.")
        if cmd in EARBUD_COMMANDS and not self.linked.is_set():
            try:
                await asyncio.wait_for(self.linked.wait(), 12 if self.state["phase"] == "again" else 0)
            except asyncio.TimeoutError:
                raise StepFailed("The earbuds aren't connected.") from None
        async with self.busy:
            result = await fn(d)
        self.changed()
        return result

    async def do_mode(self, d):
        value = d.get("value")
        if value not in MODES:
            raise StepFailed("Unknown noise mode.")
        await self.link.set_sys(A_NOISE, bytes([value]) + self.levels.get(value, b"\x40\x00" * 4))
        await asyncio.sleep(0.15)
        await self.read_mode()
        if self.state["mode"] != value:
            raise StepFailed("The earbuds didn't change mode. Wear both and try again.")

    async def do_preset(self, d, remember=True):
        number, gains = self.find(d.get("name"))
        before = self.cfg["active"]
        self.state["compare"] = False
        self.cfg["active"] = {"name": d["name"], "gains": gains}
        try:
            await self.write_eq(number, gains or [0] * 7)
        except StepFailed:
            self.cfg["active"] = before
            raise
        if remember:
            self.state["rule"] = None
            self.base, self.skip = d["name"], self.exe  # a choice by hand wins until you change app
        self.save()

    async def do_gains(self, d):
        gains, before = clean_gains(d.get("gains")), self.cfg["active"]
        self.state["compare"] = False
        self.cfg["active"] = {"name": "Custom", "gains": gains}
        try:
            await self.write_eq(EQ_CUSTOM, gains)
        except StepFailed:
            self.cfg["active"] = before
            raise
        self.state["rule"], self.base, self.skip = None, None, self.exe
        self.save()

    async def do_compare(self, d):
        """Switch to flat sound and back, without losing the current preset."""
        on = d.get("on") is True
        if on and not self.state["compare"]:
            self.before_compare = (self.eq_raw[0], self.state["gains"])
            self.state["compare"] = True
            await self.write_eq(EQ_CUSTOM, [0] * 7)
        elif not on and self.state["compare"]:
            self.state["compare"] = False
            await self.write_eq(*self.before_compare)

    async def do_save(self, d):
        name, gains = str(d.get("name", "")).strip()[:24], clean_gains(d.get("gains"))
        if not name or name in FACTORY or name in STUDIO_ALL or name == "Custom":
            raise StepFailed("Choose a name that isn't already used by a built-in preset.")
        if name not in self.cfg["mine"] and len(self.cfg["mine"]) >= 40:
            raise StepFailed("You can keep up to 40 presets. Delete one first.")
        self.cfg["mine"][name] = gains
        if self.state["preset"] == "Custom" and self.state["gains"] == gains:
            self.cfg["active"], self.state["preset"], self.base = {"name": name, "gains": gains}, name, name
        self.save()

    async def do_import(self, d):
        items = d.get("presets")
        if not isinstance(items, dict) or not items:
            raise StepFailed("That file has no BlueDeck presets in it.")
        for name, gains in list(items.items())[:40]:
            await self.do_save({"name": name, "gains": gains})

    async def do_delete(self, d):
        name = d.get("name")
        if self.cfg["mine"].pop(name, None) is None:
            raise StepFailed("Only your own presets can be deleted.")
        self.cfg["stars"] = [n for n in self.cfg["stars"] if n != name]
        self.cfg["rules"] = [r for r in self.cfg["rules"] if r["preset"] != name]
        if self.state["preset"] == name:
            self.state["preset"] = self.cfg["active"]["name"] = "Custom"
        self.save()

    async def do_star(self, d):
        name, stars = d.get("name"), self.cfg["stars"]
        self.find(name)
        stars.remove(name) if name in stars else stars.append(name)
        self.save()

    async def do_key(self, d):
        side, tap, function = d.get("side"), d.get("tap"), d.get("function")
        if function not in TAP_FUNCTIONS or [side, tap] not in [k[:2] for k in self.state["keys"]]:
            raise StepFailed("That tap can't be changed.")
        await self.link.set_key(side, tap, function)
        await asyncio.sleep(0.8)
        await self.read_keys()
        if [side, tap, function] not in self.state["keys"]:
            raise StepFailed("The earbuds kept their old tap setting.")

    async def do_set(self, d):
        key, value = d.get("key"), d.get("value")
        if key == "autostart" and type(value) is bool:
            try:
                self.autostart = autostart(value)
            except OSError:
                raise StepFailed("Windows didn't allow the startup change.") from None
            return
        if key == "low_at" and type(value) is int and 5 <= value <= 50:
            self.cfg[key] = value
        elif key in SWITCHES and type(value) is bool:
            self.cfg[key] = value
            if key == "protect" and self.link and not self.state["compare"] and self.eq_raw[0] == EQ_CUSTOM:
                await self.write_eq(EQ_CUSTOM, self.state["gains"])
        else:
            raise StepFailed("Unknown setting.")
        self.save()

    async def do_hotkey(self, d):
        action, letter = d.get("action"), d.get("letter")
        if action not in self.cfg["hotkeys"] or not isinstance(letter, str) or not re.fullmatch("[A-Z]?", letter):
            raise StepFailed("Pick a letter from A to Z.")
        if letter and letter in [v for k, v in self.cfg["hotkeys"].items() if k != action]:
            raise StepFailed("Another shortcut already uses that letter.")
        self.cfg["hotkeys"][action] = letter
        self.save()
        self.shell.refresh_hotkeys()

    async def do_rule(self, d):
        exe, preset = str(d.get("exe", "")).strip().lower(), d.get("preset")
        if not re.fullmatch(r"[^\\/:*?\"<>|]{1,80}\.exe", exe):
            raise StepFailed("Type the program's name, such as vlc.exe.")
        rules = [r for r in self.cfg["rules"] if r["exe"] != exe]
        if preset:
            self.find(preset)
            rules.append({"exe": exe, "preset": preset})
        self.cfg["rules"] = rules[:40]
        self.skip = None
        self.save()

    async def do_media(self, d):
        if d.get("action") not in ("toggle", "next", "previous"):
            raise StepFailed("Unknown media action.")
        await self.media.do(d["action"])
        await asyncio.sleep(0.4)
        self.media_state = await self.media.read()

    async def do_volume(self, d):
        volume, muted, target, output = d.get("volume"), d.get("muted"), d.get("app"), d.get("output")
        if volume is not None and not (type(volume) is int and 0 <= volume <= 100):
            raise StepFailed("Volume goes from 0 to 100.")
        self.audio.jobs.put((target, volume, None if muted is None else bool(muted), output))

    async def do_sleep(self, d):
        minutes = d.get("minutes")
        if type(minutes) is not int or not 0 <= minutes <= 180:
            raise StepFailed("Pick a time up to 3 hours.")
        self.sleep_at = int(time.time()) + minutes * 60 if minutes else None

    async def do_game(self, d):
        on = d.get("on") is True
        await self.link.set_game(on)
        await asyncio.sleep(0.4)
        await self.read_game()
        if self.state["game"] is not on:
            raise StepFailed("The earbuds didn't change game mode.")

    async def do_report(self, d):
        """Text for a bug report. It is shown to the user first and never sent anywhere."""
        s = self.state
        return redact("\n".join([
            f"{APP} {__version__} ({'program' if getattr(sys, 'frozen', False) else 'source'})",
            f"System: {platform.platform()}, Python {platform.python_version()}",
            f"Earbuds: {s['model']}, product {s['pid']}, firmware {s['firmware'] or 'unknown'}, {s['phase']}",
            f"Reported: battery {s['battery']}, noise {s['mode']}, game {s['game']}, tap settings {len(s['keys'])}",
            f"Tray {self.shell.ok}, volume {bool(self.audio_state)}, shortcuts in use elsewhere: {self.shell.failed_keys}",
            "", "Log:", last_log_lines()]))

    async def do_popup(self, d):
        if not self.shell.ok:
            raise StepFailed("Pop-ups need the tray icon, which didn't start.")
        self.announce_now()

    def announce_now(self):
        levels = list(zip(("Left", "Right", "Case"), self.state["battery"]))
        self.shell.popup(self.state["model"], levels)

    # -- the guided test, for the case charge and for new models
    async def do_test(self, d):
        """One step: listen to the earbuds' adverts, then connect and only read."""
        step = d.get("step")
        if type(step) is not int or not 0 <= step <= TEST_STEPS:
            raise StepFailed("Unknown step.")
        if step == 0:  # finished, or cancelled
            self.state["test"] = None
            self.allowed.set()
            return None
        self.state["test"], self.test_at = step, time.monotonic()
        self.changed()
        self.allowed.clear()
        if self.gone:
            self.gone.set()
        await asyncio.sleep(1)
        lines = [f"Step {step}"]
        try:
            lines += self.demo_test() if DEMO else await self.run_test(step)
        except Exception as e:
            log.info("test: %s", e)
            lines.append(f"  stopped: {type(e).__name__}: {e}")
        return redact("\n".join(lines))

    def demo_test(self):
        return ["  advert 01 25 00 [address] 28 00 00", "  battery 28 00 00"]

    async def run_test(self, step):
        from bleak import BleakScanner
        paired = await asyncio.to_thread(paired_addresses)
        private = [bytes.fromhex(a) for a in paired if len(a) == 12]
        seen, dev, lines = {}, None, []

        def heard(device, adv):
            nonlocal dev
            b = beacon(adv.manufacturer_data.get(ORAIMO_ID))
            name = (adv.local_name or "").lower()
            if b and b[1].hex() not in paired or not b and "oraimo" not in name:
                return
            dev = device
            own = private + [bytes.fromhex(re.sub("[^0-9A-Fa-f]", "", device.address))] if len(device.address) == 17 else private
            for company, data in adv.manufacturer_data.items():
                key = f"advert {company:04x}: {hide_addresses(data, own)}"
                seen[key] = seen.get(key, 0) + 1
            for uuid, data in adv.service_data.items():
                key = f"service data {uuid[4:8]}: {hide_addresses(data, own)}"
                seen[key] = seen.get(key, 0) + 1
            if adv.service_uuids:
                key = "services " + " ".join(sorted(u[4:8] for u in adv.service_uuids))
                seen[key] = seen.get(key, 0) + 1

        async with BleakScanner(heard):
            await asyncio.sleep(12)
        lines += [f"  {text}   x{count}" for text, count in sorted(seen.items())[:30]] or ["  no adverts heard"]
        if not dev:
            return lines
        gone, pushes = asyncio.Event(), []
        async with self.open_link(dev, gone) as client:
            link = Link(client, lambda op, data: pushes.append((op, data)))
            await client.start_notify(NOTIFY, link.received)
            await link.login()
            lines.append("  login ok")
            jobs = [("battery", GET_ADV, mask([V_BATTERY]), (V_BATTERY,))]
            if step == 1:
                jobs += [("info", GET_INFO, mask(REPORT_INFO) + b"\x00", REPORT_INFO), ("settings", GET_ADV, mask(REPORT_ADV), REPORT_ADV),
                         ("sound", GET_SYS, b"\xff" + mask(REPORT_SYS), REPORT_SYS)]
            for name, opcode, params, kinds in jobs:
                try:
                    got = await link.raw(opcode, params)
                    lines += [f"  {name} {k}: {hide_addresses(v, private)}" for k, v in sorted(got.items()) if k in kinds] or [f"  {name}: empty"]
                except StepFailed as e:
                    lines.append(f"  {name}: {e}")
            await asyncio.sleep(4)
            lines += [f"  push {op:02x}: {hide_addresses(data, private)}" for op, data in pushes[:10]]
        return lines

    async def do_erase(self, d):
        """Remove settings, history, log and the startup entry, then quit."""
        if d.get("sure") is not True:
            raise StepFailed("Confirm first.")
        self.erase = True
        try:
            autostart(False)
        except OSError:
            log.warning("startup entry not removed")
        self.loop.call_later(0.5, self.stop.set)

    async def do_updates(self, d):
        if not REPO.startswith("https://github.com/"):
            raise StepFailed("No download page is set.")
        webbrowser.open(REPO + "/releases")

    async def do_page(self, d):
        if d.get("page") not in PAGES:
            raise StepFailed("Unknown page.")
        if WIN:
            os.startfile(PAGES[d["page"]])

    def set_audio(self, value):
        self.audio_state = value
        self.changed()

    # -- background jobs
    async def watch(self):
        """Once a second: sleep timer, app rules, and what is playing."""
        last, since, tick = None, 0, 0
        while True:
            await asyncio.sleep(1)
            tick += 1
            try:
                if self.state["test"] and time.monotonic() - self.test_at > (20 if not self.clients else 600):
                    self.state["test"] = None  # the window was closed part-way
                    self.allowed.set()
                if self.sleep_at and time.time() >= self.sleep_at:
                    self.sleep_at = None
                    playing = await self.media.read()
                    if playing and playing["playing"]:
                        await self.media.do("pause")
                    self.changed()
                if self.clients and tick % 2 == 0:
                    now = await self.media.read()
                    if now != self.media_state:
                        self.media_state = now
                        self.changed()
                exe = self.front.read()
                if not exe:
                    continue
                if exe != last:
                    last, since = exe, tick
                    self.exe = exe
                    if exe not in self.recent:
                        self.recent = ([exe] + self.recent)[:12]
                        self.changed()
                    self.skip = None
                if tick - since >= 2:
                    await self.follow(exe)
            except Exception:
                log.exception("watch")

    async def follow(self, exe):
        """Use the preset chosen for this program, or go back to the usual one."""
        if exe == self.skip or not self.cfg["rules_on"] or self.state["phase"] != "ready" or self.state["compare"]:
            return
        rule = next((r for r in self.cfg["rules"] if r["exe"] == exe), None)
        if rule and self.state["rule"] != exe:
            if self.state["rule"] is None:
                self.base = self.state["preset"] if self.state["preset"] != "Custom" else None
                self.base_gains = list(self.state["gains"])
            name = rule["preset"]
        elif not rule and self.state["rule"]:
            name = self.base
        else:
            return
        try:
            async with self.busy:
                if name:
                    await self.do_preset({"name": name}, remember=False)
                else:
                    await self.do_gains({"gains": self.base_gains})
                    self.skip = None
                self.state["rule"] = exe if rule else None
        except StepFailed as e:
            log.info("app rule: %s", e)
        self.changed()

    async def main(self):
        self.loop, self.tasks = asyncio.get_running_loop(), set()
        self.exe = self.skip = None
        self.base, self.base_gains, self.eq_raw = None, [0] * 7, (0, [0] * 7)
        self.shell, self.audio = Shell(self), Audio(self)
        url = load_json("running.json", {}).get("url", "")
        if url.startswith("http://127.0.0.1:") and await asyncio.to_thread(answers, url):
            open_window(url)  # already running: show that window instead
            return
        server = Server(self)
        self.url = server.url
        save_json("running.json", {"url": self.url})
        if WIN:
            self.shell.start()
            await asyncio.to_thread(self.shell.started.wait, 10)
        self.audio.start()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        jobs = [asyncio.create_task(self.keep_connected()), asyncio.create_task(self.watch())]
        if "--tray" not in sys.argv or (WIN and not self.shell.ok):
            self.show()
        if WIN and not self.shell.ok:
            jobs.append(asyncio.create_task(self.quit_without_window()))
        await self.stop.wait()
        self.shell.remove()
        for j in jobs:
            j.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        close_window()
        forget("running.json")
        if self.erase:
            await asyncio.to_thread(erase_everything)

    async def quit_without_window(self):
        """With no tray icon there is no other way to quit, so follow the window."""
        idle = 0
        while idle < 60:
            await asyncio.sleep(1)
            idle = 0 if self.clients else idle + 1
        self.stop.set()
