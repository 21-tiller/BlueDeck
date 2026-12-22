"""Run BlueDeck from the source folder."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from bluedeck.__main__ import main  # noqa: E402

sys.exit(main())
