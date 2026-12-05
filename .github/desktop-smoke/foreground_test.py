"""
Drive the real Tribler window (WebView2, over the DevTools protocol): check that the window process can open the
download folder (what "Open folder" does in the window), and that the Japanese translation loads.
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


tribler = find_tribler_window()
results = {}

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    page = next(pg for ctx in browser.contexts for pg in ctx.pages if "/ui/" in pg.url)
    print("Window page:", page.url.split("?")[0])
    page.on("console", lambda m: print("  console:", m.type, m.text[:300]))
    page.on("requestfailed", lambda r: print("  request failed:", r.url[:150], r.failure))
    page.on("response", lambda r: r.status >= 400 and print("  HTTP", r.status, r.url[:150]))
    for attempt in range(3):
        try:
            if attempt:
                page.goto(page.url.split("#")[0] + "#/downloads/all")
            page.wait_for_selector(f"tr:has-text('{EXPECTED}')", timeout=20000)
            break
        except Exception as e:
            print(f"Attempt {attempt}: row not shown yet ({str(e).splitlines()[0]})")
            print("  root:", page.evaluate("() => document.getElementById('root').innerHTML.slice(0, 300)"))
            print("  locale fetch:", page.evaluate("() => fetch('/locales/en_US.json').then(r => r.status).catch(e => String(e))"))
            print("  api fetch:", page.evaluate("() => fetch('/api/settings', {headers: {'X-Api-Key': 'smoketest'}}).then(r => r.status).catch(e => String(e))"))
            print("  API downloads:", [d["name"] for d in requests.get(f"{API}/downloads", headers=HEADERS).json()["downloads"]])
    else:
        sys.exit(1)
    print("pywebview API in page:", page.evaluate("() => !!(window.pywebview && window.pywebview.api && window.pywebview.api.reveal)"))

    # 1) "Open folder" in the window: the GUI asks the window process to open the folder.
    #    Mouse input cannot be injected on the CI desktop, so call the same code path the button uses.
    #    Note: whether Explorer comes to the FRONT cannot be checked here: Windows only allows that for the process
    #    that received the user's last click, and there is no user on a CI machine.
    close_explorers()
    activate(tribler)
    infohash = next(d["infohash"] for d in requests.get(f"{API}/downloads", headers=HEADERS).json()["downloads"]
                    if d["name"] == EXPECTED)
    revealed = page.evaluate(
        "(ih) => fetch(`/api/downloads/${ih}/open_folder?open=0`, {method: 'PUT', headers: {'X-Api-Key': 'smoketest'}})"
        ".then(r => r.json()).then(d => window.pywebview.api.reveal(d.path))", infohash)
    time.sleep(3)
    shown = [w.LocationName for w in win32com.client.Dispatch("Shell.Application").Windows()]
    print("window reveal() returned:", revealed, "- Explorer windows:", shown)
    results["window"] = bool(revealed) and EXPECTED in shown
    close_explorers()

    # 3) Japanese
    requests.post(f"{API}/settings", headers=HEADERS, json={"ui": {"lang": "ja_JP"}})
    for attempt in range(3):
        page.goto(page.url.split("#")[0] + "#/downloads/all") if attempt else page.reload()
        try:
            page.wait_for_selector(f"tr:has-text('{EXPECTED}')", timeout=20000)
            break
        except Exception:
            print("  after reload, url:", page.url.split("?")[0], "html:", page.content()[:600].replace("\n", " "))
    page.wait_for_timeout(1500)
    nav = page.locator("body").inner_text()
    print("Page text in Japanese:", nav.replace("\n", " / ")[:300])
    results["japanese"] = "ダウンロード中" in nav and "トレントを追加" in nav

import glob, os  # noqa: E401
for log in glob.glob(os.path.join(os.environ.get("TSTATEDIR", "."), "**", "window.log"), recursive=True):
    print("---", log); print(open(log, encoding="utf-8").read()[-3000:])

ok = results["window"] and results["japanese"]
print("RESULT:", "OK" if ok else "FAIL", results)
sys.exit(0 if ok else 1)
