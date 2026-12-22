"""Equalizer presets.

FACTORY presets are the ones oraimo made.

STUDIO presets are the widely used ten-band set with iTunes-style names, as published
in eqMac (Apache-2.0) and Cog. tools/make_presets.py converts the
ten published bands to the seven on the earbuds. They are not official Apple presets.
Two presets on which the published sources disagree (Acoustic, Lounge) are left out.
"""
from .protocol import StepFailed

FACTORY = {"Factory Standard": 0, "Factory Bass": 1, "Factory Rock": 2, "Factory Jazz": 3, "Factory Vocal": 4,
           "Factory Treble": 5, "Factory Balance": 8}
# The earbuds hold the curves of presets 0 to 5 themselves. They do not hold Balance:
# they play whatever curve arrives with it, so this is the one oraimo sound shows for it.
FACTORY_CURVES = {8: [-2, 0, -1, 0, 1, 1, 3]}
# 50, 100, 400, 1k, 2.5k, 6.3k, 16k Hz
STUDIO = {
    "Music": {
        "Classical": [4, 3, 0, -2, 1, 3, 4], "Dance": [6, 6, 1, 4, 5, 4, 0], "Deep": [4, 2, 2, 3, 0, -3, -5],
        "Electronic": [4, 2, -1, 2, 1, 3, 5], "Hip-Hop": [5, 2, 0, -1, 1, 1, 3], "Jazz": [3, 2, 0, -2, 0, 2, 4],
        "Latin": [4, 1, -1, -2, -1, 2, 5], "Piano": [2, 1, 3, 2, 4, 4, 4], "Pop": [-1, 0, 3, 4, 1, -1, -2],
        "R&B": [5, 6, -1, -2, 2, 3, 4], "Rock": [4, 3, 0, -1, 1, 3, 5]},
    "Listening": {
        "Flat": [0, 0, 0, 0, 0, 0, 0], "Bass Booster": [5, 4, 2, 0, 0, 0, 0], "Bass Reducer": [-5, -4, -2, 0, 0, 0, 0],
        "Treble Booster": [0, 0, 0, 1, 3, 4, 6], "Treble Reducer": [0, 0, 0, -1, -3, -4, -6],
        "Vocal Booster": [-2, -3, 3, 4, 3, 1, -2], "Spoken Word": [-2, 0, 3, 5, 5, 3, 0],
        "Loudness": [5, 1, -1, 0, -2, 2, 1], "Small Speakers": [5, 4, 2, 0, -2, -3, -4]},
}
STUDIO_ALL = {name: gains for group in STUDIO.values() for name, gains in group.items()}


def clean_gains(values):
    if not isinstance(values, list) or len(values) != 7 or any(type(v) is not int for v in values):
        raise StepFailed("An equalizer setting needs seven whole numbers.")
    return [max(-10, min(10, v)) for v in values]
