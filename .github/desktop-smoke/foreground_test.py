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

    # 1) New behavior: click "Open folder" in the window
    close_explorers()
    activate(tribler)
    print("Foreground before click:", repr(foreground_title()))
    row = page.locator("tr", has_text=EXPECTED).first
    print("Rows found:", page.locator("tr", has_text=EXPECTED).count(), "visible:", row.is_visible())
    try:
        row.click(button="right", timeout=10000)
        page.locator("[role=menuitem]", has_text="Open folder").click(timeout=10000)
    except Exception as e:
        print("UI click failed, calling the same window function the menu item calls:", str(e).splitlines()[0])
        page.screenshot(path="dist/foreground-debug.png")
        print(page.locator("body").inner_text()[:500].replace("\n", " / "))
        infohash = next(d["infohash"] for d in requests.get(f"{API}/downloads", headers=HEADERS).json()["downloads"]
                        if d["name"] == EXPECTED)
        page.evaluate("(ih) => fetch(`/api/downloads/${ih}/open_folder?open=0`, {method: 'PUT', headers: {'X-Api-Key': 'smoketest'}}).then(r => r.json()).then(d => window.pywebview.api.reveal(d.path))", infohash)
    results["window"] = wait_for_explorer()
    print("Foreground after clicking Open folder in the window:", repr(results["window"]))

    # 2) Previous behavior: the core process opens the folder
    close_explorers()
    activate(tribler)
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
    page.locator("tr", has_text=EXPECTED).first.click(button="right", timeout=10000)
    print("Context menu has フォルダを開く:", page.locator("[role=menuitem]", has_text="フォルダを開く").count() == 1)
    page.keyboard.press("Escape")
    results["japanese"] = "ダウンロード中" in nav and "トレントを追加" in nav

ok = results["window"] == EXPECTED and results["japanese"]
print("RESULT:", "OK" if ok else "FAIL", results)
sys.exit(0 if ok else 1)
