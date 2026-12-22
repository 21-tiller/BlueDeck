# Security

Please report security problems privately: on this project's GitHub page, open **Security**
and choose **Report a vulnerability**. Don't open a public issue for them.
Only the latest release gets fixes.

## How it is protected

- **Earbuds:** commands pass one allow-list (`allowed()` in `protocol.py`). Firmware, reset, file and unknown commands are refused. It connects only to earbuds already paired with the PC.
- **Window:** its local server listens on `127.0.0.1` at a random port, and checks the exact Host and Origin. Reading data or changing anything needs a random key that is new each time the program starts. The page allows no outside content or inline scripts.
- **Data from outside** (song titles, app names, imported presets) is checked and shown as plain text only.
- **Builds:** made by GitHub Actions from this code, with every dependency and action pinned, then given checksums and a signed build record.

## Limits

- Other software already running as you can read what you can, including BlueDeck' files and session key.
- The earbuds' own login uses a key shared by many JieLi-based products. BlueDeck can't change that.
