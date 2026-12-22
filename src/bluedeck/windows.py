"""Windows pieces: tray icon, shortcuts, window, startup entry, volume and now playing."""
import ctypes
import os
import queue
import re
import subprocess
import sys
import threading
import webbrowser

from . import APP
from .protocol import MODES, StepFailed
from .storage import DATA, DEMO, log

WIN = sys.platform == "win32"
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def paired_addresses():
    """Addresses of the Bluetooth devices paired with Windows."""
    try:
        import winreg
        path = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return {winreg.EnumKey(key, i).lower() for i in range(winreg.QueryInfoKey(key)[0])}
    except (ImportError, OSError) as e:
        log.warning("paired list: %s", e)
        return set()


def headsets():
    """Bluetooth headsets Windows knows: [{name, address, connected, battery}].

    Windows keeps one overall battery figure for many headsets, whatever their make.
    """
    if not WIN:
        return []
    from ctypes import wintypes as w
    c = ctypes.WinDLL("cfgmgr32")

    class Guid(ctypes.Structure):
        _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]

    class Key(ctypes.Structure):
        _fields_ = [("guid", Guid), ("pid", w.ULONG)]

    def key(text, pid):
        p = text.split("-")
        rest = bytes.fromhex(p[3] + p[4])
        return Key(Guid(int(p[0], 16), int(p[1], 16), int(p[2], 16), (ctypes.c_ubyte * 8)(*rest)), pid)

    battery_key = key("104EA319-6EE2-4701-BD47-8DDBF425BBE5", 2)
    connected_key = key("83DA6326-97A6-4088-9453-A1923F573B29", 15)
    name_key = key("B725F130-47EF-101A-A5F1-02608C9EEBAC", 10)
    c.CM_Get_Device_ID_List_SizeW.argtypes = [ctypes.POINTER(w.ULONG), w.LPCWSTR, w.ULONG]
    c.CM_Get_Device_ID_ListW.argtypes = [w.LPCWSTR, ctypes.c_void_p, w.ULONG, w.ULONG]
    c.CM_Locate_DevNodeW.argtypes = [ctypes.POINTER(w.DWORD), w.LPCWSTR, w.ULONG]
    c.CM_Get_DevNode_PropertyW.argtypes = [w.DWORD, ctypes.POINTER(Key), ctypes.POINTER(w.ULONG), ctypes.c_void_p,
                                           ctypes.POINTER(w.ULONG), w.ULONG]

    def read(device, which):
        node, kind, size, data = w.DWORD(), w.ULONG(), w.ULONG(1024), ctypes.create_string_buffer(1024)
        if c.CM_Locate_DevNodeW(ctypes.byref(node), device, 0):
            return None
        if c.CM_Get_DevNode_PropertyW(node, ctypes.byref(which), ctypes.byref(kind), data, ctypes.byref(size), 0):
            return None
        raw = data.raw[:size.value]
        return raw.decode("utf-16-le").rstrip("\0") if kind.value == 0x12 else raw[0] if raw else None

    size = w.ULONG()
    if c.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), "BTHENUM", 0x101) or not size.value:
        return []
    names = (ctypes.c_wchar * size.value)()
    if c.CM_Get_Device_ID_ListW("BTHENUM", names, size, 0x101):
        return []
    ids, found = [n for n in "".join(names).split("\0") if n], {}
    for device in ids:  # 111E is the hands-free service, which every headset with a microphone has
        match = re.search(r"\{0000111E-.*?[&_]([0-9A-F]{12})(?:_|$)", device, re.I)
        if match:
            found[match[1].lower()] = {"address": match[1].lower(), "battery": read(device, battery_key)}
    for device in ids:
        match = re.match(r"BTHENUM\\DEV_([0-9A-F]{12})", device, re.I)
        if match and match[1].lower() in found:
            found[match[1].lower()].update(name=read(device, name_key) or "Headset", connected=bool(read(device, connected_key)))
    return [h for h in found.values() if h.get("connected")]


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart(value=None):
    'Read or change the user startup setting.'
    if not WIN:
        return False
    import winreg
    if value:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if getattr(sys, "frozen", False):
                command = f'"{sys.executable}" --tray'
            else:
                exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                command = f'"{exe}" "{os.path.abspath(sys.argv[0])}" --tray'
            winreg.SetValueEx(key, APP, 0, winreg.REG_SZ, command)
        return True
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | (winreg.KEY_SET_VALUE if value is False else 0)) as key:
            if value is False:
                try:
                    winreg.DeleteValue(key, APP)
                except FileNotFoundError:
                    pass
                return False
            try:
                winreg.QueryValueEx(key, APP)
                return True
            except FileNotFoundError:
                return False
    except FileNotFoundError:
        return False

def find_browser():
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        for tail in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            path = os.path.join(os.environ.get(base, ""), tail)
            if os.path.isabs(path) and os.path.exists(path):
                return path
    return None


def _window():
    u = ctypes.WinDLL("user32")
    u.FindWindowW.restype = ctypes.c_void_p
    return u, u.FindWindowW(None, APP)


def close_window():
    if WIN:
        u, hwnd = _window()
        if hwnd:
            u.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)


def open_window(url):
    if WIN:
        u, hwnd = _window()
        if hwnd:
            u.ShowWindow(ctypes.c_void_p(hwnd), 9)
            u.SetForegroundWindow(ctypes.c_void_p(hwnd))
            return
        browser = find_browser()
        if browser:
            subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={os.path.join(DATA, 'window')}",
                              "--window-size=1056,730", "--no-first-run", "--no-default-browser-check",
                              "--disable-sync", "--disable-background-networking", "--disable-component-update"])
            return
    webbrowser.open(url)


class Foreground:
    """Name of the program in front, such as "vlc.exe"; None when it can't be read."""

    def __init__(self):
        self.ok = WIN
        if not WIN:
            return
        from ctypes import wintypes as w
        self.u, self.k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        self.u.GetForegroundWindow.restype = w.HWND
        self.u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        self.u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        self.k.OpenProcess.argtypes, self.k.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
        self.k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
        self.k.CloseHandle.argtypes = [w.HANDLE]

    def read(self):
        if not self.ok:
            return "vlc.exe" if DEMO else None
        hwnd, pid = self.u.GetForegroundWindow(), ctypes.c_ulong()
        if not hwnd:
            return None
        title = ctypes.create_unicode_buffer(256)
        self.u.GetWindowTextW(hwnd, title, 256)
        if title.value == APP:
            return None
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = self.k.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return None
        try:
            size = ctypes.c_ulong(1024)
            name = ctypes.create_unicode_buffer(1024)
            if self.k.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
                return os.path.basename(name.value).lower()
        finally:
            self.k.CloseHandle(handle)
        return None


class Shell(threading.Thread):
    """Tray icon, its menu, balloon messages and keyboard shortcuts, on one thread."""

    def __init__(self, app):
        super().__init__(daemon=True, name="shell")
        self.app, self.jobs, self.hwnd = app, queue.Queue(), None
        self.started, self.ok, self.failed_keys, self.card = threading.Event(), False, [], None

    def run(self):
        try:
            self._setup()
        except Exception:
            log.exception("tray icon")
            self.started.set()
            return
        self.ok = True
        self.started.set()
        msg = self.w.MSG()
        while self.u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            self.u.TranslateMessage(ctypes.byref(msg))
            self.u.DispatchMessageW(ctypes.byref(msg))

    def _setup(self):
        from ctypes import wintypes as w
        self.w = w
        u = self.u = ctypes.WinDLL("user32", use_last_error=True)
        s = self.s = ctypes.WinDLL("shell32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        u.SetProcessDPIAware()
        lresult, ptr = ctypes.c_ssize_t, ctypes.c_void_p
        wndproc = ctypes.WINFUNCTYPE(lresult, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class WndClass(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("proc", wndproc), ("a", ctypes.c_int), ("b", ctypes.c_int),
                        ("inst", w.HINSTANCE), ("icon", ptr), ("cursor", ptr), ("brush", ptr),
                        ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

        class NotifyData(ctypes.Structure):
            _fields_ = [("size", w.DWORD), ("hwnd", w.HWND), ("id", w.UINT), ("flags", w.UINT),
                        ("message", w.UINT), ("icon", ptr), ("tip", w.WCHAR * 128), ("state", w.DWORD),
                        ("mask", w.DWORD), ("info", w.WCHAR * 256), ("version", w.UINT),
                        ("title", w.WCHAR * 64), ("info_flags", w.DWORD), ("guid", ctypes.c_byte * 16),
                        ("balloon", ptr)]

        for fn, args, res in (
                (u.DefWindowProcW, [w.HWND, w.UINT, w.WPARAM, w.LPARAM], lresult),
                (u.RegisterClassW, [ctypes.POINTER(WndClass)], w.ATOM),
                (u.CreateWindowExW, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, w.HWND, ptr, w.HINSTANCE, ptr], w.HWND),
                (u.GetMessageW, [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT], ctypes.c_int),
                (u.DispatchMessageW, [ctypes.POINTER(w.MSG)], lresult),
                (u.PostMessageW, [w.HWND, w.UINT, w.WPARAM, w.LPARAM], w.BOOL),
                (u.RegisterHotKey, [w.HWND, ctypes.c_int, w.UINT, w.UINT], w.BOOL),
                (u.UnregisterHotKey, [w.HWND, ctypes.c_int], w.BOOL),
                (u.LoadImageW, [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT], ptr),
                (u.CreatePopupMenu, [], ptr), (u.DestroyMenu, [ptr], w.BOOL),
                (u.AppendMenuW, [ptr, w.UINT, ctypes.c_size_t, w.LPCWSTR], w.BOOL),
                (u.TrackPopupMenu, [ptr, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, ptr], ctypes.c_int),
                (u.SetForegroundWindow, [w.HWND], w.BOOL), (u.GetCursorPos, [ctypes.POINTER(w.POINT)], w.BOOL),
                (u.RegisterWindowMessageW, [w.LPCWSTR], w.UINT),
                (s.Shell_NotifyIconW, [w.DWORD, ctypes.POINTER(NotifyData)], w.BOOL),
                (k.GetModuleHandleW, [w.LPCWSTR], w.HINSTANCE)):
            fn.argtypes, fn.restype = args, res

        self.wndproc, self.WndClass = wndproc, WndClass
        self.proc = wndproc(self._message)  # keep a reference, Windows holds only a pointer
        cls = WndClass(proc=self.proc, inst=k.GetModuleHandleW(None), name=APP + "Tray")
        if not u.RegisterClassW(ctypes.byref(cls)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.taskbar_created = u.RegisterWindowMessageW("TaskbarCreated")
        self.hwnd = u.CreateWindowExW(0, APP + "Tray", APP + "Tray", 0, 0, 0, 0, 0, None, None, cls.inst, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        path = os.path.join(ASSETS, "icon.ico")
        self.nid = NotifyData(size=ctypes.sizeof(NotifyData), hwnd=self.hwnd, id=1, flags=7, message=0x8001,
                              icon=u.LoadImageW(None, path, 1, 0, 0, 0x10 | 0x40), tip=APP)
        s.Shell_NotifyIconW(0, ctypes.byref(self.nid))
        self._hotkeys()

    def post(self, job):
        if self.ok:
            self.jobs.put(job)
            self.u.PostMessageW(self.hwnd, 0x8002, 0, 0)

    def tip(self, text):
        def job():
            self.nid.flags, self.nid.tip = 7, text[:127]
            self.s.Shell_NotifyIconW(1, ctypes.byref(self.nid))
        self.post(job)

    def balloon(self, title, text):
        def job():
            self.nid.flags, self.nid.title, self.nid.info, self.nid.info_flags = 0x10, title[:63], text[:255], 1
            self.s.Shell_NotifyIconW(1, ctypes.byref(self.nid))
            self.nid.flags = 7
        self.post(job)

    def popup(self, title, levels):
        """Small card near the clock: levels is [(name, percent or None)]."""
        def job():
            try:
                if not self.card:
                    self.card = Card(self)
                self.card.show(title, levels)
            except Exception:
                log.exception("pop-up")
                self.balloon(title, "   ".join(f"{n} {v}%" for n, v in levels if v is not None))
        self.post(job)

    def refresh_hotkeys(self):
        self.post(self._hotkeys)

    def _hotkeys(self):
        failed = []
        for i, (action, letter) in enumerate(self.app.cfg["hotkeys"].items(), 1):
            self.u.UnregisterHotKey(self.hwnd, i)
            if letter and not self.u.RegisterHotKey(self.hwnd, i, 0x4003, ord(letter)):  # Ctrl+Alt, no repeat
                failed.append(action)
        self.failed_keys = failed
        self.app.later(self.app.changed)

    def remove(self):
        if self.ok:
            self.s.Shell_NotifyIconW(2, ctypes.byref(self.nid))

    def _message(self, hwnd, msg, wp, lp):
        try:
            if msg == 0x8002:
                while not self.jobs.empty():
                    self.jobs.get_nowait()()
                return 0
            if msg == 0x8001 and lp in (0x0202, 0x0203):
                self.app.show()
                return 0
            if msg == 0x8001 and lp == 0x0205:
                self._menu()
                return 0
            if msg == 0x0312:
                actions = list(self.app.cfg["hotkeys"])
                if 1 <= wp <= len(actions):
                    self.app.later(self.app.hotkey, actions[wp - 1])
                return 0
            if msg == self.taskbar_created:
                self.s.Shell_NotifyIconW(0, ctypes.byref(self.nid))
                return 0
        except Exception:
            log.exception("tray message")
        return self.u.DefWindowProcW(hwnd, msg, wp, lp)

    def _menu(self):
        app, u, actions = self.app, self.u, []

        def add(menu, text, job=None, checked=False, greyed=False):
            actions.append(job)
            u.AppendMenuW(menu, (8 if checked else 0) | (1 if greyed else 0), len(actions), text.replace("&", "&&"))

        st = app.state
        menu, presets = u.CreatePopupMenu(), u.CreatePopupMenu()
        add(menu, app.battery_text(), greyed=True)
        u.AppendMenuW(menu, 0x800, 0, None)
        if st["phase"] == "ready":
            for value, name in MODES.items():
                add(menu, name, {"cmd": "mode", "value": value}, st["mode"] == value)
            for name in app.favourites():
                add(presets, name, {"cmd": "preset", "name": name}, st["preset"] == name)
            u.AppendMenuW(menu, 0x10, presets, "Equalizer")
            u.AppendMenuW(menu, 0x800, 0, None)
        add(menu, "Open " + APP, app.show)
        add(menu, "Quit", app.quit)
        pos = self.w.POINT()
        u.GetCursorPos(ctypes.byref(pos))
        u.SetForegroundWindow(self.hwnd)
        picked = u.TrackPopupMenu(menu, 0x100 | 0x2, pos.x, pos.y, 0, self.hwnd, None)
        u.DestroyMenu(menu)
        if st["phase"] != "ready":
            u.DestroyMenu(presets)
        if picked:
            job = actions[picked - 1]
            if callable(job):
                job()
            elif job:
                app.later(app.quiet, job)


class Card:
    """The connect pop-up. It never takes the keyboard, and closes itself."""

    WIDTH, HEIGHT = 300, 124

    def __init__(self, shell):
        from ctypes import wintypes as w
        self.w, self.u, self.app = w, shell.u, shell.app
        u, g, ptr = self.u, ctypes.WinDLL("gdi32"), ctypes.c_void_p
        self.g = g

        class Paint(ctypes.Structure):
            _fields_ = [("hdc", ptr), ("erase", w.BOOL), ("rect", w.RECT), ("restore", w.BOOL), ("update", w.BOOL),
                        ("reserved", ctypes.c_byte * 32)]

        self.Paint = Paint
        n, rect = ctypes.c_int, ctypes.POINTER(w.RECT)
        for fn, args, res in (
                (u.BeginPaint, [w.HWND, ctypes.POINTER(Paint)], ptr), (u.EndPaint, [w.HWND, ctypes.POINTER(Paint)], w.BOOL),
                (u.FillRect, [ptr, rect, ptr], n), (u.DrawTextW, [ptr, w.LPCWSTR, n, rect, w.UINT], n),
                (u.SetWindowRgn, [w.HWND, ptr, w.BOOL], n), (u.SetTimer, [w.HWND, ctypes.c_size_t, w.UINT, ptr], ctypes.c_size_t),
                (u.KillTimer, [w.HWND, ctypes.c_size_t], w.BOOL), (u.ShowWindow, [w.HWND, n], w.BOOL),
                (u.InvalidateRect, [w.HWND, rect, w.BOOL], w.BOOL),
                (u.SetWindowPos, [w.HWND, w.HWND, n, n, n, n, w.UINT], w.BOOL),
                (u.SystemParametersInfoW, [w.UINT, w.UINT, ptr, w.UINT], w.BOOL),
                (g.CreateSolidBrush, [w.DWORD], ptr), (g.DeleteObject, [ptr], w.BOOL), (g.SelectObject, [ptr, ptr], ptr),
                (g.CreateRoundRectRgn, [n] * 6, ptr), (g.SetBkMode, [ptr, n], n), (g.SetTextColor, [ptr, w.DWORD], w.DWORD),
                (g.CreateFontW, [n] * 5 + [w.DWORD] * 8 + [w.LPCWSTR], ptr)):
            fn.argtypes, fn.restype = args, res
        self.scale = u.GetDpiForSystem() / 96
        self.title, self.levels = "", []
        self.proc = shell.wndproc(self._message)
        inst = ctypes.WinDLL("kernel32").GetModuleHandleW
        inst.argtypes, inst.restype = [w.LPCWSTR], w.HINSTANCE
        cls = shell.WndClass(proc=self.proc, inst=inst(None), name=APP + "Card")
        if not u.RegisterClassW(ctypes.byref(cls)):
            raise ctypes.WinError(ctypes.get_last_error())
        # Always on top, not in the taskbar, never active.
        self.hwnd = u.CreateWindowExW(0x08000088, APP + "Card", APP + "Card", 0x80000000, 0, 0, self.px(self.WIDTH),
                                      self.px(self.HEIGHT), None, None, cls.inst, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        u.SetWindowRgn(self.hwnd, g.CreateRoundRectRgn(0, 0, self.px(self.WIDTH) + 1, self.px(self.HEIGHT) + 1,
                                                       self.px(20), self.px(20)), False)

    def px(self, n):
        return round(n * self.scale)

    def show(self, title, levels):
        state = ctypes.c_int()
        if not ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state)) and state.value in (2, 3, 4):
            return  # a full-screen game, film or presentation is running
        self.title, self.levels = title, levels
        area = self.w.RECT()
        self.u.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        x, y = area.right - self.px(self.WIDTH + 16), area.bottom - self.px(self.HEIGHT + 16)
        self.u.InvalidateRect(self.hwnd, None, True)
        self.u.SetWindowPos(self.hwnd, self.w.HWND(-1), x, y, 0, 0, 0x0001 | 0x0010 | 0x0040)  # keep size, stay inactive, show
        self.u.SetTimer(self.hwnd, 1, 5000, None)

    def _message(self, hwnd, msg, wp, lp):
        try:
            if msg == 0x000F:
                self._paint(hwnd)
                return 0
            if msg in (0x0113, 0x0201):  # time is up, or clicked
                self.u.KillTimer(hwnd, 1)
                self.u.ShowWindow(hwnd, 0)
                if msg == 0x0201:
                    self.app.show()
                return 0
            if msg == 0x0021:
                return 3  # a click must not activate it
        except Exception:
            log.exception("pop-up message")
            self.u.ShowWindow(hwnd, 0)
            return 0
        return self.u.DefWindowProcW(hwnd, msg, wp, lp)

    def _paint(self, hwnd):
        p, g, px = self.Paint(), self.g, self.px
        dc = self.u.BeginPaint(hwnd, ctypes.byref(p))
        made = []

        def box(x, y, width, height, colour):
            brush = g.CreateSolidBrush(colour)
            self.u.FillRect(dc, ctypes.byref(self.w.RECT(px(x), px(y), px(x + width), px(y + height))), brush)
            g.DeleteObject(brush)

        def text(value, x, y, width, size, colour, weight=400):
            font = g.CreateFontW(-px(size), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
            old = g.SelectObject(dc, font)
            made.append((font, old))
            g.SetTextColor(dc, colour)
            where = self.w.RECT(px(x), px(y), px(x + width), px(y + size + 10))
            self.u.DrawTextW(dc, value, -1, ctypes.byref(where), 0x8820)  # one line, shortened to fit, & as typed

        try:  # colours are 0xBBGGRR
            g.SetBkMode(dc, 1)
            box(0, 0, self.WIDTH, self.HEIGHT, 0x2A1D15)
            text(self.title, 18, 12, self.WIDTH - 36, 15, 0xFBF6F2, 600)
            step = (self.WIDTH - 36) / max(1, len(self.levels))
            for i, (name, level) in enumerate(self.levels):
                x, width = 18 + i * step, step - 14
                text(name, x, 44, width, 12, 0xC5B09F)
                text("\u2013" if level is None else f"{level}%", x, 60, width, 18, 0xFBF6F2, 600)
                box(x, 98, width, 5, 0x4B372A)
                if level:
                    box(x, 98, max(2, width * level / 100), 5, 0xFF9D3B)
        finally:
            for font, old in reversed(made):
                g.SelectObject(dc, old)
                g.DeleteObject(font)
            self.u.EndPaint(hwnd, ctypes.byref(p))


class Audio(threading.Thread):
    """PC volume, app volumes and sound output through pycaw, on one COM thread."""

    def __init__(self, app):
        super().__init__(daemon=True, name="audio")
        self.app, self.jobs = app, queue.Queue()

    def run(self):
        if DEMO:
            self.app.later(self.app.set_audio, {"volume": 45, "muted": False, "output": "b", "outputs": [
                {"id": "a", "name": "Speakers (Realtek)"}, {"id": "b", "name": "Headphones (oraimo SpaceBuds Neo+)"}],
                "apps": [{"name": "vlc.exe", "volume": 80, "muted": False}, {"name": "chrome.exe", "volume": 100, "muted": False}]})
            return
        try:
            import comtypes
            comtypes.CoInitialize()
            from pycaw.pycaw import AudioUtilities
            self.tools = AudioUtilities
        except Exception as e:
            log.warning("volume controls unavailable: %s", e)
            return
        last = None
        while True:
            try:
                job = self.jobs.get(timeout=2)
            except queue.Empty:
                job = None
                if not self.app.clients:
                    continue
            try:
                if job:
                    self._apply(job)
                now = self._read()
                if now != last:
                    last = now
                    self.app.later(self.app.set_audio, now)
            except Exception as e:  # the output device can vanish at any moment
                log.info("volume: %s", e)

    def _sessions(self):
        for s in self.tools.GetAllSessions():
            try:
                if s.Process:
                    yield s.Process.name(), s.SimpleAudioVolume
            except Exception:
                continue

    def _read(self):
        dev = self.tools.GetSpeakers()
        vol = dev.EndpointVolume
        apps = {}
        for name, v in self._sessions():
            apps.setdefault(name, {"name": name, "volume": round(v.GetMasterVolume() * 100), "muted": bool(v.GetMute())})
        outputs = [{"id": d.id, "name": d.FriendlyName or "Unknown"} for d in self.tools.GetAllDevices(0, 1)]
        return {"volume": round(vol.GetMasterVolumeLevelScalar() * 100), "muted": bool(vol.GetMute()),
                "output": dev.id, "outputs": outputs, "apps": sorted(apps.values(), key=lambda a: a["name"].lower())}

    def _apply(self, job):
        target, volume, muted, output = job
        if output:
            from pycaw.constants import ERole
            if output in {d.id for d in self.tools.GetAllDevices(0, 1)}:
                self.tools.SetDefaultDevice(output, [ERole.eConsole, ERole.eMultimedia])
        elif target is None:
            v = self.tools.GetSpeakers().EndpointVolume
            if volume is not None:
                v.SetMasterVolumeLevelScalar(volume / 100, None)
            if muted is not None:
                v.SetMute(int(muted), None)
        else:
            for name, v in self._sessions():
                if name == target:
                    if volume is not None:
                        v.SetMasterVolume(volume / 100, None)
                    if muted is not None:
                        v.SetMute(int(muted), None)


class Media:
    """What Windows says is playing, plus play, next and previous."""

    def __init__(self):
        self.manager, self.off = None, False
        self.demo = {"title": "Sample track", "artist": "Sample artist", "playing": True}

    async def _session(self):
        if self.off or not WIN:
            return None
        if not self.manager:
            try:
                from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
                self.manager = await M.request_async()
            except Exception as e:
                log.warning("now playing unavailable: %s", e)
                self.off = True
                return None
        return self.manager.get_current_session()

    async def read(self):
        if DEMO:
            return dict(self.demo)
        try:
            s = await self._session()
            if not s:
                return None
            p = await s.try_get_media_properties_async()
            return {"title": p.title or "Unknown", "artist": p.artist or "",
                    "playing": int(s.get_playback_info().playback_status) == 4}
        except Exception as e:
            log.info("now playing: %s", e)
            return None

    async def do(self, action):
        if DEMO:
            self.demo["playing"] = False if action == "pause" else not self.demo["playing"] if action == "toggle" else True
            return
        s = await self._session()
        if not s:
            raise StepFailed("Nothing is playing that Windows can control.")
        await {"toggle": s.try_toggle_play_pause_async, "next": s.try_skip_next_async,
               "previous": s.try_skip_previous_async, "pause": s.try_pause_async}[action]()
