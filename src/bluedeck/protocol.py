"""Messages the earbuds understand. Pure functions: no Bluetooth, no files.

The login function follows jlab-movie-mode-keeper and OpenRCSP-SDK (both MIT), and
the message layout follows OraimoBuds (MIT). See THIRD_PARTY_NOTICES.md.
"""

SERVICE = "0000ae00-0000-1000-8000-00805f9b34fb"
WRITE = "0000ae01-0000-1000-8000-00805f9b34fb"
NOTIFY = "0000ae02-0000-1000-8000-00805f9b34fb"
ORAIMO_ID = 0x0942
MODELS = {21: "SpaceBuds", 25: "SpaceBuds", 32: "SpaceBuds", 33: "SpaceBuds",
          34: "SpaceBuds Neo", 37: "SpaceBuds Neo+", 41: "SpaceBuds Neo+"}

GET_INFO, GET_SYS, SET_SYS, PUSH_SYS, SET_ADV, GET_ADV, PUSH_ADV = 0x03, 0x07, 0x08, 0x09, 0xC0, 0xC1, 0xC2
A_EQ, A_NOISE, A_NOISE_LIST = 4, 13, 14  # read with GET_SYS
V_BATTERY, V_KEYS, V_GAME = 0, 2, 5  # read with GET_ADV
I_FIRMWARE = 5  # read with GET_INFO
EQ_CUSTOM = 6
MODES = {1: "Noise cancelling", 0: "Off", 2: "Transparency"}
TAP_FUNCTIONS = {0, 2, 3, 4, 5, 8, 9, 10, 11, 255}
RESET_LOGIN = bytes.fromhex("fedcbac00600020001ef")  # restarts the login only
PASS = b"\x02pass"


class StepFailed(Exception):
    """A problem worth showing to the user as it is written."""


# ---------------------------------------------------------------- login maths
# Bluetooth "E1" function (SAFER+) with JieLi's default key.
KEY = bytes.fromhex("06775f87918dd423005df1d8cf0c142b")
ADDR = bytes.fromhex("112233332211")
EXP = [pow(45, i, 257) % 256 for i in range(256)]
POS = {v: i for i, v in enumerate(EXP)}
MIX = {0, 3, 4, 7, 8, 11, 12, 15}
PERM = (8, 11, 12, 15, 2, 1, 6, 5, 10, 9, 14, 13, 0, 7, 4, 3)


def _mix(a, b, xor_on_mix):
    return [(x ^ y) if (i in MIX) == xor_on_mix else (x + y) & 255
            for i, (x, y) in enumerate(zip(a, b))]


def _schedule(key):
    parity = 0
    for x in key:
        parity ^= x
    state = list(key) + [parity]
    keys = [None, state[:16]]
    for n in range(2, 18):
        state = [((x << 3) & 255) | (x >> 5) for x in state]
        rotated = state[n - 1:] + state[:n - 1]
        bias = [pow(45, pow(45, 17 * n + i + 1, 257), 257) % 256 for i in range(16)]
        keys.append([(x + y) & 255 for x, y in zip(rotated, bias)])
    return keys


def _rounds(keys, block, prime):
    first, s = list(block), list(block)
    for r in range(1, 9):
        if prime and r == 3:
            s = _mix(s, first, True)
        s = _mix(s, keys[2 * r - 1], True)
        s = [EXP[x] if i in MIX else POS[x] for i, x in enumerate(s)]
        s = _mix(s, keys[2 * r], False)
        for stage in range(4):
            t = []
            for i in range(0, 16, 2):
                t += [(2 * s[i] + s[i + 1]) & 255, (s[i] + s[i + 1]) & 255]
            s = t if stage == 3 else [t[i] for i in PERM]
    return _mix(s, keys[17], True)


def answer(challenge):
    a = _rounds(_schedule(KEY), challenge, False)
    block = [((x ^ y) + ADDR[i % 6]) & 255 for i, (x, y) in enumerate(zip(a, challenge))]
    k, add = KEY, (233, 229, 223, 193, 179, 167, 149, 131)
    tilde = [(k[i] + add[i]) & 255 if i % 2 == 0 else k[i] ^ add[i] for i in range(8)]
    tilde += [k[i + 8] ^ add[i] if i % 2 == 0 else (k[i + 8] + add[i]) & 255 for i in range(8)]
    return bytes(_rounds(_schedule(tilde), block, True))




# ------------------------------------------------------------------ messages
def frame(opcode, seq, params):
    body = bytes([seq]) + params
    return b"\xfe\xdc\xba\xc0" + bytes([opcode]) + len(body).to_bytes(2, "big") + body + b"\xef"


def record(kind, data):
    return bytes([len(data) + 1, kind]) + data


def records(data):
    """Split [len][type][data...] records, where len counts the type byte."""
    out, i = {}, 0
    while i + 2 <= len(data):
        n = data[i]
        if n < 1 or i + 1 + n > len(data):
            break
        out[data[i + 1]] = data[i + 2:i + 1 + n]
        i += 1 + n
    return out


def sys_records(data):
    return records(data[1:] if data[:1] == b"\xff" else data)


def allowed(opcode, p):
    """The only messages this app may send once logged in."""
    if opcode in (GET_INFO, GET_SYS, GET_ADV):
        return True
    if opcode == SET_SYS:  # noise mode (9 bytes) or equalizer (11 bytes), one at a time
        return len(p) >= 3 and p[0] == 0xFF and (p[2], p[1], len(p)) in ((A_NOISE, 10, 12), (A_EQ, 12, 14))
    if opcode == SET_ADV:  # one tap action, or game mode off (1) or on (2)
        return ((len(p) == 5 and p[0] == 4 and p[1] == V_KEYS and p[4] in TAP_FUNCTIONS)
                or (len(p) == 3 and p[0] == 2 and p[1] == V_GAME and p[2] in (1, 2)))
    return False


def signed(data):
    return [b - 256 if b > 127 else b for b in data]


def pushed_battery(data):
    """Battery bytes (left, right, case) from a PUSH_ADV message, or None.

    The usual form is a fixed block: ids (6), type (1), address (6), action (1),
    left, right, case, sequence. Some firmware sends records instead.
    """
    if len(data) >= 18 and all(b & 127 <= 100 for b in data[14:17]):
        return data[14:17]
    found = records(data).get(V_BATTERY)
    return found if found and len(found) >= 2 else None


def battery_levels(data):
    """[(percent or None, charging)] for left, right and case.

    0 means "not reporting": the case has no radio, so it can only report while an
    earbud sits in it.
    """
    out = []
    for b in bytes(data[:3]).ljust(3, b"\x00"):
        level = b & 127
        out.append((level, bool(b & 128)) if 0 < level <= 100 else (None, False))
    return out


def firmware_name(data):
    if len(data) < 2:
        return None
    return ".".join(str(n) for n in (data[0] >> 4, data[0] & 15, data[1] >> 4, data[1] & 15))


def beacon(data):
    """(product id, classic address) from oraimo's advert, or None. The company id is already removed."""
    if not data or len(data) < 9:
        return None
    return data[1] | data[2] << 8, bytes(b ^ 0xAD for b in data[3:9])


def hide_addresses(data, addresses):
    """Hex text of data with any of the given 6-byte addresses, in any usual form, left out."""
    forms = set()
    for a in addresses:
        for form in (a, a[::-1]):
            forms |= {form, bytes(b ^ 0xAD for b in form)}
    out, i = [], 0
    while i < len(data):
        if any(data[i:i + 6] == f for f in forms):
            out.append("[address]")
            i += 6
        else:
            out.append(f"{data[i]:02x}")
            i += 1
    return " ".join(out)


# What a tester report may contain. Names, addresses and keys are never asked for.
REPORT_INFO = (0, 4, 5, 6, 8, 10, 13, 19)
REPORT_ADV = (0, 2, 3, 4, 5, 6, 8, 9, 10)
REPORT_SYS = (A_EQ, 12, A_NOISE, A_NOISE_LIST)


def mask(kinds):
    return sum(1 << k for k in kinds).to_bytes(4, "big")
