"""Start BlueDeck. Options: --tray starts without a window, --demo needs no earbuds,
--check only confirms that every part loads."""
import asyncio
import ctypes
import os
import sys

from bluedeck import APP, __version__
from bluedeck.storage import DATA, DEMO, log, redact, start_log

INSTALL = "py -m pip install -r requirements.txt"


def tell(text):
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, APP, 0x10)
    else:
        print(text)


def check():
    """Load every Windows part without starting anything. Used after building."""
    import importlib
    parts = ["bluedeck.app"]
    if sys.platform == "win32":
        parts += ["bleak", "bleak.backends.winrt.client", "bleak.backends.winrt.scanner", "pycaw.pycaw",
                  "pycaw.constants", "winrt.windows.media.control", "winrt.windows.storage.streams"]
    for part in parts:
        importlib.import_module(part)
    log.info("check passed")
    return 0


def main():
    start_log()
    if "--check" in sys.argv:
        try:
            return check()
        except Exception:
            log.exception("check")
            return 1
    log.info("start: %s, Python %s", __version__, sys.version.split()[0])
    try:
        if not DEMO:
            import bleak  # noqa: F401
        from bluedeck.app import App

        async def run():
            await App().main()

        asyncio.run(run())
    except KeyboardInterrupt:
        return 0
    except ImportError:
        log.exception("missing package")
        tell(f"A package is missing. In Command Prompt, run:\n\n{INSTALL}")
        return 1
    except Exception as e:
        log.exception("stopped")
        tell(f"{APP} stopped: {redact(str(e))}\n\nLog: {os.path.join(DATA, 'log.txt')}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
