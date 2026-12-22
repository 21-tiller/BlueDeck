# Contributing

Bug reports, testing on other SpaceBuds models and code are all welcome.

1. Run `py BlueDeck.pyw --demo` to work on the window without earbuds.
2. Run the tests: `set PYTHONPATH=src` then `py -m unittest discover -s tests`.
3. Keep changes small, and say which earbuds and firmware you tested.

## Rules

- **New earbud commands** need evidence of what they do, an entry in `allowed()` and a test. Read first, write second. Firmware, reset and file commands will not be accepted.
- **No network access, tracking or accounts.**
- **Don't post** Bluetooth addresses, raw captures, or code or images taken from oraimo's app.
- If you add a dependency, refresh the pinned list:
  `uv pip compile packaging/requirements.in --python-platform windows --python-version 3.14 --generate-hashes --only-binary :all: -o packaging/requirements.lock`

## Releasing

Update `__version__`, `CHANGELOG.md` and `docs/release-notes.md`, then push a tag such as `v0.2.0`.
GitHub builds a draft release. Install it on a real PC before publishing.
