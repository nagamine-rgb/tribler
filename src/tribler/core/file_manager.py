"""
Show files and folders in the system file manager (Explorer, Finder, ...).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def _allow_any_foreground_window() -> None:
    """
    Windows only: let the file manager window come to the front.

    Windows keeps windows of background processes behind the active window. When the file manager is started from
    the process that owns the active (Tribler) window, this hands that right over to the file manager, which may be
    an already running explorer.exe rather than the process we start.
    """
    import ctypes  # noqa: PLC0415 (Windows only)

    asfw_any = -1
    ctypes.windll.user32.AllowSetForegroundWindow(asfw_any)  # type: ignore[attr-defined]


def reveal_in_file_manager(path: Path) -> None:
    """
    Open the system file manager at the given path. Files are shown selected inside their folder.

    Files are never opened or executed: only folders are opened, a file is only selected in its folder.

    :raises OSError: if the path does not exist or the file manager cannot be started.
    """
    path = Path(os.path.normpath(Path(path).absolute()))
    if not path.exists():
        raise FileNotFoundError(str(path))
    is_file = not path.is_dir()

    if sys.platform == "win32":
        _allow_any_foreground_window()
        if is_file:
            # Explorer parses its own command line: "/select," must come before the (quoted) path. Passing a list
            # would quote the whole argument, which makes Explorer ignore it as soon as the path has a space.
            # Windows paths cannot contain double quotes, so the path cannot break out of the quotes.
            subprocess.Popen(f'explorer /select,"{path}"')  # noqa: S603
        else:
            os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)] if is_file else ["open", str(path)])  # noqa: S603
    else:
        subprocess.Popen(["xdg-open", str(path.parent if is_file else path)])  # noqa: S603, S607
