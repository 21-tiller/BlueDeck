# Privacy

BlueDeck works on your PC only. It has no server, account, adverts, analytics, crash
reporting or automatic update check.

## What it reads

| What | Why | Kept? |
|---|---|---|
| Battery, settings and firmware version of your earbuds | To show and change them | Battery history, up to 3,000 entries |
| Addresses of Bluetooth devices paired with this PC | To connect to your earbuds and not a stranger's | No |
| Name and battery of a connected Bluetooth headset, as Windows reports them | Basic support for other models | No |
| File name of the program in front, such as `vlc.exe` | App sounds | Only for rules you add. The "recent" list is forgotten when you quit |
| Title and artist now playing | To show them in the window | No |
| Names and volume of apps playing sound | The volume page | No |

It does not read your files, browsing, keystrokes, microphone, location or contacts.
Keyboard shortcuts are registered with Windows one by one, so BlueDeck never sees other typing.

## Where it is kept

In `%LOCALAPPDATA%\BlueDeck`: `settings.json`, `battery.json` and `log.txt`, plus a `window`
folder with the browser profile for the window. While running, `running.json` holds a
temporary key for this session. If you turn on "Start with Windows", one entry is added to
your own startup list.

The log leaves out Bluetooth addresses and your Windows user name. A problem report is shown
to you first, and goes nowhere unless you copy it yourself.

"Help add your earbuds" listens to your earbuds' Bluetooth adverts and reads their settings.
It never asks the earbuds for their name, address or keys, and takes out any address it finds.
The result is shown to you, isn't saved, and isn't sent anywhere.

## The window

The window is drawn by Microsoft Edge (or Chrome) in its own separate profile, with sync and
background networking turned off. BlueDeck loads nothing from the internet into it, but the
browser itself is Microsoft's or Google's product and follows their privacy terms.

"See the latest version" opens this project's page in your normal browser, only when you click it.

## Deleting it

Use **Settings > About and privacy > Delete my data**. Uninstalling removes it too.
