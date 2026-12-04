"""
Show files and folders in the system file manager (Explorer, Finder, ...).
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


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


def _bring_explorer_to_front(folder: Path, timeout: float = 4.0) -> None:
    """
    Windows only: wait for the Explorer window showing ``folder`` and make it the active window.

    Explorer does not always activate its window itself (e.g., when an Explorer window for the folder is already
    open, or when another Explorer process ends up showing it). Only works when called from the process that owns
    the active window, i.e., the Tribler window process; elsewhere Windows ignores it.
    """
    import ctypes  # noqa: PLC0415 (Windows only)
    import time  # noqa: PLC0415

    import pythoncom  # noqa: PLC0415 (Windows only)
    import win32com.client  # noqa: PLC0415 (Windows only)

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    wanted = os.path.normcase(str(folder))
    pythoncom.CoInitialize()
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for window in win32com.client.Dispatch("Shell.Application").Windows():
                try:
                    shown = os.path.normcase(window.Document.Folder.Self.Path)
                    hwnd = int(window.HWND)
                except Exception:  # noqa: S112 (other shell windows without a folder)
                    continue
                if shown == wanted:
                    if user32.IsIconic(hwnd):
                        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                    ok = user32.SetForegroundWindow(hwnd)
                    logger.info("Explorer window %s for %s: SetForegroundWindow=%s, now active=%s",
                                hwnd, folder, ok, user32.GetForegroundWindow() == hwnd)
                    return
            time.sleep(0.15)
        logger.warning("No Explorer window for %s appeared", folder)
    except Exception:
        logger.exception("Could not bring the Explorer window to the front")
    finally:
        pythoncom.CoUninitialize()


def reveal_in_file_manager(path: Path, bring_to_front: bool = False) -> None:
    """
    Open the system file manager at the given path. Files are shown selected inside their folder.

    Files are never opened or executed: only folders are opened, a file is only selected in its folder.

    :param bring_to_front: Windows only: also activate the Explorer window (only possible from the process that owns
                           the active window, so only the Tribler window process should pass True).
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
        if bring_to_front:
            import threading  # noqa: PLC0415

            folder = path.parent if is_file else path
            threading.Thread(target=_bring_explorer_to_front, args=(folder,), daemon=True).start()
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)] if is_file else ["open", str(path)])  # noqa: S603
    else:
        subprocess.Popen(["xdg-open", str(path.parent if is_file else path)])  # noqa: S603, S607
