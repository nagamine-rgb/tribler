from __future__ import annotations

import sys
import traceback
from asyncio import sleep
from typing import TYPE_CHECKING, overload

if TYPE_CHECKING:
    from typing import Literal, NoReturn

    from pystray import Icon


# ruff: noqa: PLC0415

@overload
def show_error(exc: Exception, shutdown: Literal[True] = True) -> NoReturn:
    ...


@overload
def show_error(exc: Exception, shutdown: Literal[False] = True) -> None:
    ...


def show_error(exc: Exception, shutdown: bool = True) -> NoReturn:
    """
    Create a native pop-up without any third party dependency.

    :param exc: the error to show to the user
    :param shutdown: whether to shut down after showing the error
    """
    title = f"A {exc.__class__.__name__} occurred"
    text = "\n\n".join([str(a) for a in exc.args])
    sep = "*" * 80

    print("\n".join([sep, title, sep, traceback.format_exc(), sep]), file=sys.stderr)  # noqa: T201, FLY002
    try:
        if sys.platform == "win32":
            import win32api

            win32api.MessageBox(0, text, title)
        elif sys.platform == "linux":
            import subprocess

            subprocess.Popen(["xmessage", "-center", text])  # noqa: S603, S607
        elif sys.platform == "darwin":
            import subprocess

            subprocess.Popen(["/usr/bin/osascript", "-e", text])  # noqa: S603
        else:
            print(f"cannot create native pop-up for system {sys.platform}")  # noqa: T201
    except Exception as exception:
        # Use base Exception, because code above can raise many
        # non-obvious types of exceptions:
        # (SubprocessError, ImportError, win32api.error, FileNotFoundError)
        print(f"Error while showing a message box: {exception}")  # noqa: T201

    if shutdown:
        sys.exit(1)


try:
    import argparse
    import asyncio
    import encodings.idna  # noqa: F401 (https://github.com/pyinstaller/pyinstaller/issues/1113)
    import json
    import logging.config
    import os
    import threading
    import typing
    import webbrowser
    from contextlib import suppress
    from pathlib import Path

    from aiohttp import ClientSession
    from PIL import Image, ImageChops, ImageColor, ImageEnhance, ImageOps

    import tribler
    from tribler.core.session import Session
    from tribler.tribler_config import VERSION_SUBDIR, TriblerConfigManager

except Exception as e:
    show_error(e, True)

logger = logging.getLogger(__name__)


class Arguments(typing.TypedDict):
    """
    The possible command-line arguments to the core process.
    """

    torrent: str
    log_level: str
    server: bool


def parse_args() -> Arguments:
    """
    Parse the command-line arguments.
    """
    parser = argparse.ArgumentParser(prog="Tribler", description="Run Tribler BitTorrent client")
    parser.add_argument("torrent", help="Torrent file to download", default="", nargs="?")
    parser.add_argument("--log-level", default="INFO" if VERSION_SUBDIR == "git" else "CRITICAL",
                        action="store", nargs="?", help="Set the log level. The default is 'CRITICAL'",
                        choices=["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"],
                        dest="log_level")
    parser.add_argument("-s", "--server", action="store_true",
                        help="Run headless as a server without graphical pystray interface")
    return vars(parser.parse_args())


def get_root_state_directory(requested_path: os.PathLike | None) -> Path:
    """
    Get the default application state directory.
    """
    root_state_dir = (Path(requested_path) if os.path.isabs(requested_path)
                      else (Path(os.environ.get("APPDATA", "~")) / ".Tribler").expanduser().absolute())
    root_state_dir.mkdir(parents=True, exist_ok=True)
    return root_state_dir


async def start_download(config: TriblerConfigManager, server_url: str, torrent_uri: str) -> None:
    """
    Start a download by calling the REST API.
    """
    always_ask = config.get("libtorrent/ask_download_settings")
    no_gui = True
    # Edge case for when the GUI is still starting, but we want to user to OK every download
    while always_ask and no_gui:
        async with ClientSession() as client, client.get(server_url + "/api/events/info",
                                                         headers={"X-Api-Key": config.get("api/key")}) as response:
            if response.status == 200:
                data_body = await response.content.read()
                if data_body != b"":
                    sessions_info = json.loads(data_body)
                    logger.info("Waiting for GUI to offload start of %s", torrent_uri)
                    if int(sessions_info.get("sessions", "0")) > 0:
                        no_gui = False
                        continue  # Skip the sleep
            else:
                logger.warning("Waiting for GUI connection")
        await sleep(0.5)

    async with ClientSession() as client, client.put(server_url + "/api/downloads",
                                                     headers={"X-Api-Key": config.get("api/key")},
                                                     json={"uri": torrent_uri, "cli": True}) as response:
        if response.status == 200:
            logger.info("Successfully started torrent %s", torrent_uri)
        else:
            logger.warning("Failed to start torrent %s: %s", torrent_uri, await response.text())


def init_config(parsed_args: Arguments) -> TriblerConfigManager:
    """
    Add environment variables to the configuration.
    """
    logging.basicConfig(level=parsed_args["log_level"], stream=sys.stdout)
    logger.info("Run Tribler: %s", parsed_args)

    root_state_dir = get_root_state_directory(os.environ.get("TSTATEDIR", "state_directory"))
    (root_state_dir / VERSION_SUBDIR).mkdir(exist_ok=True, parents=True)
    logger.info("Root state dir: %s", root_state_dir)
    config = TriblerConfigManager(root_state_dir / VERSION_SUBDIR / "configuration.json")
    config.set("state_dir", str(root_state_dir))
    config.set("ipv8/working_directory", str(root_state_dir))
    new_key_paths = []
    for key_entry in config.get("ipv8/keys"):
        if "file" in key_entry:
            key_entry["file"] = str(root_state_dir / Path(key_entry["file"]).parts[-1])
        new_key_paths.append(key_entry)
    config.set("ipv8/keys", new_key_paths)

    if "CORE_API_PORT" in os.environ:
        config.set("api/http_port", int(os.environ.get("CORE_API_PORT")))
        config.write()

    if "CORE_API_KEY" in os.environ:
        config.set("api/key", os.environ.get("CORE_API_KEY"))
        config.write()

    if config.get("api/key") is None:
        config.set("api/key", os.urandom(16).hex())
        config.write()
    return config


def load_torrent_uri(parsed_args: Arguments) -> str | None:
    """
    Loads the torrent URI.
    """
    torrent_uri = parsed_args.get("torrent")
    if torrent_uri and os.path.exists(torrent_uri):
        if torrent_uri.endswith(".torrent"):
            torrent_uri = Path(torrent_uri).as_uri()
        if torrent_uri.endswith(".magnet"):
            torrent_uri = Path(torrent_uri).read_text()
    return torrent_uri


async def mac_event_loop() -> None:
    """
    Consume Mac events on the asyncio main thread.

    WARNING: ``sendEvent_`` can block on some events. In particular, while the tray menu is open.
    """
    from AppKit import NSApp, NSEventMaskAny
    from Foundation import NSDate, NSDefaultRunLoopMode

    while True:
        event = NSApp().nextEventMatchingMask_untilDate_inMode_dequeue_(NSEventMaskAny, NSDate.now(),
                                                                        NSDefaultRunLoopMode, True)
        if event is None:
            await asyncio.sleep(0.5)
        else:
            NSApp().sendEvent_(event)
            await asyncio.sleep(0.01)


def open_webbrowser_tab(url: str) -> None:
    """
    Open a webbrowser tab with the given URL.
    """
    if sys.platform == "darwin":
        os.system(f"open {url}")  # noqa: S605
    else:
        webbrowser.open_new_tab(url)


WINDOW_URL_ENV = "TRIBLER_WINDOW_URL"
WINDOW_STORAGE_ENV = "TRIBLER_WINDOW_STORAGE"
WINDOW_TITLE = "Tribler"


def native_window_available() -> bool:
    """
    Whether the GUI can be shown in its own native window (pywebview) instead of a browser tab.

    Set the environment variable ``TRIBLER_BROWSER_UI=1`` to always use the browser.
    """
    if os.environ.get("TRIBLER_BROWSER_UI"):
        return False
    try:
        import webview  # noqa: F401
    except ImportError:
        return False
    return True


def open_ui(url: str, config: TriblerConfigManager) -> None:
    """
    Show the GUI: in a native window when possible, otherwise in a browser tab.

    The window runs in its own process, because the GUI toolkit needs the main thread, which belongs to asyncio here.
    Closing the window keeps Tribler running in the tray, just like closing the browser tab did.
    """
    if not native_window_available():
        open_webbrowser_tab(url)
        return

    import subprocess

    command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(__file__)]
    env = dict(os.environ)
    # Passed through the environment (not the command line) so the API key does not show up in process listings.
    env[WINDOW_URL_ENV] = url
    env[WINDOW_STORAGE_ENV] = str(Path(config.get("state_dir")) / "webview")
    try:
        subprocess.Popen(command, env=env)  # noqa: S603
    except OSError:
        logger.exception("Could not start the Tribler window, falling back to the browser")
        open_webbrowser_tab(url)


def focus_existing_window() -> bool:
    """
    Windows only: if a Tribler window is already open, bring it to the front.

    :returns: True if another window instance is running (whether or not it could be focused).
    """
    import win32api
    import win32con
    import win32event
    import win32gui
    import winerror

    # Keep a reference for the lifetime of the process: the mutex is released when the handle is closed.
    global _window_mutex  # noqa: PLW0603
    _window_mutex = win32event.CreateMutex(None, False, "Local\\TriblerNativeWindow")
    if win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS:
        return False

    def visit(hwnd: int, _: object) -> bool:
        if win32gui.GetWindowText(hwnd) == WINDOW_TITLE and win32gui.GetClassName(hwnd).startswith("WindowsForms"):
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            with suppress(Exception):
                win32gui.SetForegroundWindow(hwnd)
            return False
        return True

    with suppress(Exception):
        win32gui.EnumWindows(visit, None)
    return True


_window_mutex = None


class WindowApi:
    """
    Functions the GUI can call in the window process (as ``window.pywebview.api.<name>``).
    """

    def reveal(self, path: str) -> bool:
        """
        Show a file or folder in the file manager.

        Done here rather than in the core: Windows only lets the process that owns the active window bring a new
        window (Explorer) to the front. Started from the core, Explorer opens behind the Tribler window.
        """
        from tribler.core.file_manager import reveal_in_file_manager

        try:
            reveal_in_file_manager(Path(path), bring_to_front=True)
        except OSError:
            logger.exception("Could not show %s in the file manager", path)
            return False
        return True


def run_native_window(url: str, storage_path: str) -> None:
    """
    Show the web GUI in a native window (WebView2 on Windows). Blocks until the window is closed.
    """
    import webview

    if sys.platform == "win32" and focus_existing_window():
        return

    webview.settings["ALLOW_DOWNLOADS"] = True  # "Export torrent" saves a file
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    if debug_port := os.environ.get("TRIBLER_WINDOW_DEBUG_PORT"):
        # For automated tests: lets a test drive the real window over the DevTools protocol (localhost only).
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(debug_port)
    webview.create_window(WINDOW_TITLE, url, width=1280, height=820, min_size=(800, 500), text_select=True,
                          js_api=WindowApi())
    Path(storage_path).mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=str(Path(storage_path) / "window.log"), encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # Not private: the GUI keeps column, sorting and language choices in the browser storage.
    webview.start(private_mode=False, storage_path=storage_path)


def recolor_tray_icon(pil_icon: Image, rgb_code: str) -> Image:
    """
    Use the given RGB code to recolor the image.
    """
    try:
        gray = ImageEnhance.Brightness(ImageOps.grayscale(pil_icon.convert("RGB"))).enhance(1.0625)
        colored = Image.new("RGB", (pil_icon.width, pil_icon.height), ImageColor.getrgb(rgb_code))
        recolored = ImageChops.multiply(gray.convert("RGB"), colored)

        isolated_hl = gray.point(lambda i: i if (i > 250) else 0)
        highlights = ImageEnhance.Brightness(isolated_hl).enhance(1.85).convert("RGB")
        nudge_hl = ImageEnhance.Brightness(isolated_hl).enhance(1.5).convert("RGB")

        rehighlighted = ImageEnhance.Brightness(
            ImageChops.add(
                ImageEnhance.Brightness(ImageChops.add(recolored, highlights)).enhance(2.0),
                nudge_hl
            )
        ).enhance(1.25)
        rehighlighted.putalpha(pil_icon.split()[-1])
        return rehighlighted
    except ValueError:
        logger.exception("Failed to recolor tray icon!")
        return pil_icon


def get_tray_labels(config: TriblerConfigManager) -> dict[str, str]:
    """
    Read tray labels from the web UI catalogs, with an English fallback.
    """
    directory = tribler.get_webui_root() / "public" / "locales"
    english = directory / "en_US.json"
    settings = config.get("ui")
    language = settings.get("lang") if isinstance(settings, dict) else None
    selected = next((path for path in directory.glob("*.json") if path.stem == language), english)
    labels = {"Open": "Open", "Quit": "Quit"}
    for path in dict.fromkeys((english, selected)):
        try:
            catalog = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(catalog, dict):
            for key in labels:
                if isinstance(text := catalog.get(key), str) and text:
                    labels[key] = text
    return labels


def spawn_tray_icon(session: Session, config: TriblerConfigManager) -> Icon:
    """
    Create the tray icon.
    """
    import pystray

    # Remove w3m, if available, until it is fixed by CPython (https://github.com/Tribler/tribler/issues/8602)
    webbrowser.get()  # First, populate the initial ``_browsers`` and ``_tryorder``
    webbrowser._browsers.pop("w3m", None)  # noqa: SLF001
    with suppress(ValueError):
        webbrowser._tryorder.remove("w3m")  # noqa: SLF001

    image_path = tribler.get_webui_root() / "public" / "tribler.png"
    image = Image.open(image_path.resolve())
    custom_image_col = config.get("tray_icon_color")
    if custom_image_col:  # Not None or empty
        image = recolor_tray_icon(image, custom_image_col)
    api_port = session.rest_manager.get_api_port()
    url = f"http://{config.get('api/http_host')}:{api_port}/ui/#/downloads/all?key={config.get('api/key')}"
    labels = get_tray_labels(config)
    menu = (pystray.MenuItem(lambda _: labels["Open"], lambda: open_ui(url, config)),
            pystray.MenuItem(lambda _: labels["Quit"], session.shutdown_event.set))
    icon = pystray.Icon("Tribler", icon=image, title="Tribler", menu=menu)

    def update_language(option: str, _old: object, _new: object) -> None:
        nonlocal labels
        if option in {"ui/lang", "ui"}:
            labels = get_tray_labels(config)
            icon.update_menu()

    config.add_trigger("ui", update_language)
    if not config.get("start_minimized"):
        open_ui(url, config)
    if sys.platform == "darwin":
        icon.run_detached(None)
        asyncio.ensure_future(mac_event_loop())  # noqa: RUF006
    else:
        threading.Thread(target=icon.run).start()
    return icon


async def main() -> bool:
    """
    The main script entry point.

    :returns: Whether we wish to restart the process.
    """
    try:
        parsed_args = parse_args()
        config = init_config(parsed_args)

        logger.info("Creating session. API port: %d. API key: %s.", config.get("api/http_port"), config.get("api/key"))
        session = Session(config)

        torrent_uri = load_torrent_uri(parsed_args)
        server_url, initial_message = await session.find_api_server()

        headless = parsed_args.get("server") | config.get("headless")
        if server_url:
            logger.info("Core already running at %s", server_url)
            # 1. Never open a tab if we're running headless.
            # 2.a. When starting without a torrent URI, we do a normal boot with a new tab.
            # 2.b. OR, open a tab if we need user input to launch the download and we have no existing GUI connection.
            if not headless and (not torrent_uri
                                 or (initial_message is not None
                                    and json.loads(initial_message).get("sessions", "0") == "0"
                                    and config.get("libtorrent/ask_download_settings"))):
                open_ui(server_url + f"/ui/#/downloads/all?key={config.get('api/key')}", config)
            # Block this process until our download has been delivered.
            if torrent_uri:
                logger.info("Starting torrent using existing core")
                await start_download(config, server_url, torrent_uri)
            logger.info("Shutting down")
            return False

        await session.start()
    except Exception as exc:
        show_error(exc, True)

    server_url, _ = await session.find_api_server()
    icon = None if headless else spawn_tray_icon(session, config)

    if server_url and torrent_uri:
        # Don't block a "shutdown" event while waiting for a GUI that may never come.
        session.download_manager.register_task("Download on start", start_download, config, server_url, torrent_uri)

    await session.shutdown_event.wait()
    await session.shutdown()
    if icon:
        icon.stop()
    logger.info("Tribler shutdown completed, restarting? %r", session.restart_requested)

    return session.restart_requested


if __name__ == "__main__":
    if os.environ.get(WINDOW_URL_ENV):
        # Started by ``open_ui``: this process only shows the window, the core is already running.
        run_native_window(os.environ[WINDOW_URL_ENV], os.environ.get(WINDOW_STORAGE_ENV, "webview"))
        sys.exit(0)
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    __restart = True
    while __restart:
        __restart = asyncio.run(main())
        if __restart:
            import gc
            gc.collect()
