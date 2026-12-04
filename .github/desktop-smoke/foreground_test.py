"""
Click "Open folder" in the real Tribler window (WebView2, driven over the DevTools protocol) and check that the
Explorer window comes to the FRONT. For comparison, also let the core open it (the previous behavior).
Also checks that the Japanese translation loads in the real window.
"""
import ctypes
import sys
import time
from ctypes import wintypes

import requests
import win32com.client
from playwright.sync_api import sync_playwright

user32 = ctypes.windll.user32
API = "http://localhost:8085/api"
HEADERS = {"X-Api-Key": "smoketest"}
EXPECTED = "My Show [1080p]"


def window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def foreground_title() -> str:
    return window_title(user32.GetForegroundWindow())


def find_tribler_window() -> int:
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if window_title(hwnd) == "Tribler" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return found[0]


def activate(hwnd: int) -> None:
    """Make the Tribler window the active one, as if the user had clicked on it (no key presses: they hang WebView2)."""
    if user32.GetForegroundWindow() == hwnd:
        return
    kernel32 = ctypes.windll.kernel32
    fg_thread = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    me = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(me, fg_thread, True)
    user32.ShowWindow(hwnd, 9)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.AttachThreadInput(me, fg_thread, False)
    time.sleep(1)


def real_click(page, locator) -> None:
    """Click like a user: move the real mouse onto the element in the Tribler window and press the button."""
    box = locator.bounding_box()
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(tribler, ctypes.byref(origin))
    scale = page.evaluate("() => window.devicePixelRatio")
    x = int(origin.x + (box["x"] + box["width"] / 2) * scale)
    y = int(origin.y + (box["y"] + box["height"] / 2) * scale)
    user32.SetCursorPos(x, y)
    time.sleep(0.2)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # left up
    time.sleep(0.5)


def close_explorers() -> None:
    for w in win32com.client.Dispatch("Shell.Application").Windows():
        try:
            w.Quit()
        except Exception:
            pass
    time.sleep(1.5)


def wait_for_explorer() -> str:
    for _ in range(10):
        time.sleep(1)
        if foreground_title() == EXPECTED:
            break
    return foreground_title()


tribler = find_tribler_window()
results = {}

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    page = next(pg for ctx in browser.contexts for pg in ctx.pages if "/ui/" in pg.url)
    print("Window page:", page.url.split("?")[0])
    for attempt in range(3):
        try:
            page.reload()
            page.wait_for_selector(f"tr:has-text('{EXPECTED}')", timeout=20000)
            break
        except Exception as e:
            print(f"Attempt {attempt}: row not shown yet ({str(e).splitlines()[0]})")
            print("  page text:", page.locator("body").inner_text(timeout=5000)[:400].replace("\n", " / "))
            print("  API downloads:", [d["name"] for d in requests.get(f"{API}/downloads", headers=HEADERS).json()["downloads"]])
    else:
        sys.exit(1)
    print("pywebview API in page:", page.evaluate("() => !!(window.pywebview && window.pywebview.api && window.pywebview.api.reveal)"))

    # 1) New behavior: with the real mouse, select the download and press the "Open folder" toolbar button
    close_explorers()
    activate(tribler)
    print("Foreground before:", repr(foreground_title()))
    real_click(page, page.locator("tr", has_text=EXPECTED).first.locator("td").nth(2))
    folder_button = page.locator("button:has(svg.lucide-folder-open)").first
    print("Folder button enabled:", folder_button.is_enabled())
    real_click(page, folder_button)
    results["window"] = wait_for_explorer()
    print("Explorer windows:", [w.LocationName for w in win32com.client.Dispatch("Shell.Application").Windows()])
    print("Foreground after clicking Open folder:", repr(results["window"]))

    # 2) Previous behavior: the core process opens the folder (right after a real click in the window)
    close_explorers()
    activate(tribler)
    real_click(page, page.locator("tr", has_text=EXPECTED).first.locator("td").nth(2))
    infohash = next(d["infohash"] for d in requests.get(f"{API}/downloads", headers=HEADERS).json()["downloads"]
                    if d["name"] == EXPECTED)
    requests.put(f"{API}/downloads/{infohash}/open_folder", headers=HEADERS)
    results["core"] = wait_for_explorer()
    print("Foreground when the core opens it (previous behavior):", repr(results["core"]))
    close_explorers()

    # 3) Japanese
    requests.post(f"{API}/settings", headers=HEADERS, json={"ui": {"lang": "ja_JP"}})
    page.reload()
    page.wait_for_selector(f"text={EXPECTED}", timeout=30000)
    page.wait_for_timeout(1500)
    nav = page.locator("body").inner_text()
    print("Page text in Japanese:", nav.replace("\n", " / ")[:300])
    results["japanese"] = "ダウンロード中" in nav and "トレントを追加" in nav

import glob, os  # noqa: E401
for log in glob.glob(os.path.join(os.environ.get("TSTATEDIR", "."), "**", "window.log"), recursive=True):
    print("---", log); print(open(log, encoding="utf-8").read()[-3000:])

ok = results["window"] == EXPECTED and results["japanese"]
print("RESULT:", "OK" if ok else "FAIL", results)
sys.exit(0 if ok else 1)
