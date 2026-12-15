"""Show the app in its own window without a program of ours that Windows must trust.

Windows Smart App Control (and company allow-lists) block unsigned programs, which any
.exe we build is until it is code-signed. Microsoft Edge, which every Windows 10 and 11 PC
has, is signed and can show a page as an app window (``--app``: no tabs, no address bar,
its own taskbar button). The engine runs in the signed ``pythonw.exe`` with no console, so
a shortcut to it opens the app in one click on any PC.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


def _candidates() -> list[Path]:
    if sys.platform == "win32":
        roots = [
            os.environ.get(v)
            for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
            if os.environ.get(v)
        ]
        rel = (
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
        )
        return [Path(r) / x for x in rel for r in roots]
    names = ("microsoft-edge", "google-chrome", "chromium", "chromium-browser")
    if sys.platform == "darwin":
        return [
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
    return [Path(p) for n in names if (p := shutil.which(n))]


def find_browser() -> Path | None:
    """Edge, else Chrome: browsers that can open a page as an app window."""
    override = os.environ.get("LEKHA_BROWSER")
    if override:
        return Path(override)
    return next((p for p in _candidates() if p.is_file()), None)


def profile_dir() -> Path:
    """A browser profile only for the app window, so it opens apart from the user's own
    browser windows and keeps none of their history or extensions."""
    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home() / ".local" / "state"
    return root / "Lekha" / "window"


def open_app_window(url: str, on_close=None) -> bool:
    """Open ``url`` in an app window. ``on_close()`` runs when the window process ends
    (only if it stayed open more than a few seconds: a browser that hands the window to an
    instance already running ends at once). Returns False when no suitable browser."""
    exe = find_browser()
    if exe is None:
        return False
    args = [
        str(exe),
        f"--app={url}",
        f"--user-data-dir={profile_dir()}",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1440,920",
    ]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(args, creationflags=flags)  # noqa: S603
    except OSError:
        return False
    if on_close is not None:

        def wait() -> None:
            started = time.monotonic()
            proc.wait()
            if time.monotonic() - started > 8:
                on_close()

        threading.Thread(target=wait, name="lekha-window", daemon=True).start()
    return True


def message(text: str, title: str = "Lekhaparikhsa") -> None:
    """Tell the user something when there is no console (pythonw)."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)  # MB_ICONINFORMATION
    else:
        print(text)
