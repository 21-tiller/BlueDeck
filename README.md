# BlueDeck

A Windows program for controlling oraimo SpaceBuds earbuds from your PC: noise control,
equalizer, tap actions, battery and more.

> **Unofficial.** BlueDeck is an independent project. It is not affiliated with, endorsed
> by or sponsored by oraimo.

![The BlueDeck window](docs/home.png)

## What it does

- **Noise control:** noise cancelling, off and transparency, plus game mode if your earbuds report it
- **Equalizer:** oraimo's 7 built-in presets, 20 widely used studio presets, and your own
- **Tap actions:** choose what each tap does. They are saved on the earbuds
- **Battery:** both earbuds, a small card when they connect, a 24-hour chart and a low-battery warning. The case charge shows when the earbuds report it
- **App sounds:** a different preset for each program
- **PC sound:** volume for the PC and each app, output switching, now playing and a sleep timer
- **Always at hand:** tray icon, keyboard shortcuts and start with Windows

## Which earbuds work

| Earbuds | What you get |
|---|---|
| SpaceBuds Neo+ (OTW-323P) | Everything. Tested on real earbuds, with the case charge still being worked out |
| SpaceBuds (OTW-630), SpaceBuds Neo (OTW-323) | Should have full control: another project reports the same messages. Not tested here |
| Other oraimo earbuds and headphones | BlueDeck tries them and shows whatever they report. Otherwise, battery and PC features only |
| Any other Bluetooth headset | One battery figure, if Windows knows it, and PC features such as volume and the sleep timer |

### Help add a model

Open **Settings > About and privacy > Help add your earbuds**. The test takes about two
minutes, only reads from the earbuds and removes Bluetooth addresses from the result. Then
open an issue here with the **Add my earbuds** form.

You need Windows 10 (version 1809 or newer) or 11, 64-bit, with Bluetooth 4.0 or newer.

## Install

1. Download `BlueDeck-x.y.z-setup.exe` from this project's **Releases** page. That is the only official download.
2. Run it. It installs for you only and does not ask for an administrator.
3. Pair the earbuds in Windows, close oraimo sound on your phone, and open BlueDeck.

**Windows may say it "protected your PC".** The program isn't signed with a paid
certificate, so Windows doesn't know it yet. Check the download first, then choose
*More info* and *Run anyway* if you are happy with it. To check it:

```
certutil -hashfile BlueDeck-x.y.z-setup.exe SHA256
```

The result should match `SHA256SUMS.txt` on the release. With the
[GitHub CLI](https://cli.github.com/) you can also confirm that GitHub built it from this code:

```
gh attestation verify BlueDeck-x.y.z-setup.exe --repo OWNER/REPO
```

## Privacy and safety

BlueDeck has no account, adverts, tracking or automatic updates, and contains no code
that sends your data anywhere. See [PRIVACY.md](PRIVACY.md) for exactly what it reads and keeps.

It can change only four things on the earbuds: noise mode, equalizer, tap actions and game
mode. Every other command, including firmware updates, is refused in
[`protocol.py`](src/bluedeck/protocol.py) and covered by tests.

## Good to know

- **The case shows "–" or an older number.** The case has no Bluetooth of its own. It tells the earbuds its charge only while they sit in it with the lid open, and some models drop the connection at that moment.
- **It won't connect.** Only one app can control the earbuds at a time, so close oraimo sound on your phone.
- **Not included:** firmware updates, AI translation and voice prompts. Use oraimo sound for those.

## Run or build it yourself

With 64-bit Python 3.11 or newer, double-click `Install BlueDeck.bat` to build it on your PC, or:

```
py -m pip install -r requirements.txt
py BlueDeck.pyw
py BlueDeck.pyw --demo      (no earbuds needed)
```

See [CONTRIBUTING.md](CONTRIBUTING.md) to help, and [SECURITY.md](SECURITY.md) to report a security problem.

## Licence

[MIT](LICENSE). It builds on work by others: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The studio presets are published, iTunes-style settings converted to seven bands. They are not official Apple presets.
