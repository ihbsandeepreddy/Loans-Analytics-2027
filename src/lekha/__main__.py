"""``python -m lekha ...``: the same commands as the ``lekha`` executable.

Use this where the ``lekha.exe`` launcher is blocked (for example Windows Smart App
Control): ``python -m lekha ui`` opens the dashboards.
"""

import sys

from lekha.cli import main

if __name__ == "__main__":
    sys.exit(main())
