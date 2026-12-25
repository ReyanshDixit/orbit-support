import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import expect, sync_playwright


def exercise(browser, url, password, width):
    viewport = {"width": width, "height": 850}
    staff = browser.new_page(viewport=viewport, http_credentials={"username": "staff", "password": password})
    customer = browser.new_page(viewport=viewport)
    stranger = browser.new_page(viewport=viewport)
    pages = [customer, stranger, staff]
    errors = []
    for page in pages:
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + ("/staff/" if page == staff else "/"))
        expect(page.locator("#live")).to_have_text("Live")
        page.on("framenavigated", lambda frame: errors.append("Unexpected navigation"))
    staff.click("[data-filter=open]")
    stranger_requests = []
    stranger.on("request", lambda request: stranger_requests.append(request.url))
    customer.fill("#body", "Question about my invoice")
    customer.click("#ticket button")
    expect(staff.locator("#conversation")).to_contain_text("Question about my invoice")
    staff.fill("#message", "Please check your billing date")
    staff.click("#reply button:not([type])")
    expect(customer.locator("#list")).to_contain_text("Please check your billing date")
    staff.once("dialog", lambda dialog: dialog.accept())
    staff.click("#close")
    expect(customer.locator("#list .closed")).to_be_visible()
    expect(stranger.locator("#list")).to_have_text("No tickets yet.")
    assert not any(u.endswith("/tickets") for u in stranger_requests), stranger_requests
    for page in pages:
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.context.close()
    assert not errors, errors
    print(width, "live workflow passed")


with tempfile.TemporaryDirectory() as directory, sync_playwright() as playwright:
    password = secrets.token_hex(24)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    url = "http://127.0.0.1:" + port
    env = dict(os.environ, ORBIT_DB=directory + "/demo.db", ORBIT_STAFF_PASSWORD=password)
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", port, "--log-level", "warning", "--timeout-graceful-shutdown", "1"], env=env)
    try:
        for _ in range(50):
            try:
                httpx.get(url, trust_env=False).raise_for_status()
                break
            except httpx.ConnectError:
                time.sleep(0.1)
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for width in (390, 1280):
            exercise(browser, url, password, width)
        browser.close()
    finally:
        if "browser" in locals() and browser.is_connected():
            browser.close()
        server.terminate()
        server.wait(timeout=10)
