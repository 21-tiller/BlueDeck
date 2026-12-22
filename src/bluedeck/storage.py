"""Settings and log, kept in this Windows user's own folder. Nothing is uploaded."""
import json
import logging
import logging.handlers
import os
import re
import shutil
import sys
import time

from . import APP

DEMO = "--demo" in sys.argv
DATA = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP + ("-demo" if DEMO else ""))
log = logging.getLogger(APP)
_ADDRESS = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
_DEVICE_ID = re.compile(r"(?i)\b(?:BluetoothLE|Bluetooth|BTHENUM|BTHLE)[#\\]\S+")


def redact(text):
    """Remove Bluetooth addresses and the Windows user name."""
    text = _ADDRESS.sub("[address]", _DEVICE_ID.sub("[device]", text))
    home = os.path.expanduser("~")
    if len(home) > 3:
        for form in (home, home.replace("\\", "\\\\"), home.replace("\\", "/")):
            text = re.sub(re.escape(form), "~", text, flags=re.I)
    return text


class _Redacted(logging.Formatter):
    def format(self, entry):
        return redact(super().format(entry))


def start_log():
    os.makedirs(DATA, exist_ok=True)
    log.setLevel(logging.INFO)
    handler = logging.handlers.RotatingFileHandler(os.path.join(DATA, "log.txt"), maxBytes=300_000, backupCount=1,
                                                   encoding="utf-8")
    handler.setFormatter(_Redacted("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)


def last_log_lines(count=60):
    try:
        with open(os.path.join(DATA, "log.txt"), encoding="utf-8") as f:
            return redact("".join(f.readlines()[-count:]))
    except OSError:
        return ""


def load_json(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            value = json.load(f)
        return value if isinstance(value, type(default)) else default
    except (OSError, ValueError):
        return default


def save_json(name, value):
    path = os.path.join(DATA, name)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def forget(name):
    try:
        os.remove(os.path.join(DATA, name))
    except OSError:
        pass


def erase_everything():
    """Delete the whole data folder, waiting for the window to let go of its files."""
    logging.shutdown()
    for handler in log.handlers[:]:
        log.removeHandler(handler)
    for _ in range(20):
        shutil.rmtree(DATA, ignore_errors=True)
        if not os.path.exists(DATA):
            return
        time.sleep(0.5)
