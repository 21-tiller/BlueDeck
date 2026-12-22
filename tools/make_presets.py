"""Convert the published ten-band presets to the earbuds' seven bands.

Each value is read off the published curve at the new frequency (straight line between
neighbouring bands on a logarithmic scale) and rounded to a whole dB. The numbers are
eqMac's (Apache-2.0), halved to match the second source, Cog, which lists the same set
in plain dB: https://github.com/bitgapp/eqMac  https://github.com/losnoco/Cog
"""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from bluedeck.presets import STUDIO_ALL  # noqa: E402

TEN = [32, 64, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
SEVEN = [50, 100, 400, 1000, 2500, 6300, 16000]
PUBLISHED = {
    "Bass Booster": [5.5, 4.3, 3.5, 2.5, 1.3, 0, 0, 0, 0, 0],
    "Bass Reducer": [-5.5, -4.3, -3.5, -2.5, -1.3, 0, 0, 0, 0, 0],
    "Classical": [4.8, 3.8, 3, 2.5, -1.5, -1.5, 0, 2.3, 3.3, 3.8],
    "Dance": [3.6, 6.6, 5, 0, 1.9, 3.7, 5.2, 4.5, 3.6, 0],
    "Deep": [5, 3.6, 1.8, 1, 2.9, 2.5, 1.5, -2.2, -3.6, -4.6],
    "Electronic": [4.3, 3.8, 1.2, 0, -2.2, 2.3, 0.9, 1.3, 4, 4.8],
    "Flat": [0] * 10,
    "Hip-Hop": [5, 4.3, 1.5, 3, -1, -1, 1.5, -0.5, 2, 3],
    "Jazz": [4, 3, 1.5, 2.3, -1.5, -1.5, 0, 1.5, 3, 3.8],
    "Latin": [4.5, 3, 0, 0, -1.5, -1.5, -1.5, 0, 3, 4.5],
    "Loudness": [6, 4, 0, 0, -2, 0, -1, -5, 5, 1],
    "Piano": [3, 2, 0, 2.5, 3, 1.5, 3.5, 4.5, 3, 3.5],
    "Pop": [-1.5, -1, 0, 2, 4, 4, 2, 0, -1, -1.5],
    "R&B": [2.6, 6.9, 5.7, 1.3, -2.2, -1.5, 2.3, 2.7, 3, 3.8],
    "Rock": [5, 4, 3, 1.5, -0.5, -1, 0.5, 2.5, 3.5, 4.5],
    "Small Speakers": [5.5, 4.3, 3.5, 2.5, 1.3, 0, -1.3, -2.5, -3.5, -4.3],
    "Spoken Word": [-3.5, -0.5, 0, 0.7, 3.5, 4.6, 4.8, 4.3, 2.5, 0],
    "Treble Booster": [0, 0, 0, 0, 0, 1.3, 2.3, 3.5, 4.3, 5.5],
    "Treble Reducer": [0, 0, 0, 0, 0, -1.3, -2.3, -3.5, -4.3, -5.5],
    "Vocal Booster": [-1.5, -3, -3, 1.5, 3.8, 3.8, 3, 1.5, 0, -1.5],
}


def at(gains, hz):
    for low, high, a, b in zip(TEN, TEN[1:], gains, gains[1:]):
        if low <= hz <= high:
            return a + (b - a) * math.log(hz / low) / math.log(high / low)


def whole(x):
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


if __name__ == "__main__":
    wrong = 0
    for name, gains in PUBLISHED.items():
        seven = [whole(at(gains, hz)) for hz in SEVEN]
        same = STUDIO_ALL.get(name) == seven
        wrong += not same
        print(f"{name:15} {seven} {'' if same else '<- differs from presets.py'}")
    sys.exit(bool(wrong or set(PUBLISHED) != set(STUDIO_ALL)))
