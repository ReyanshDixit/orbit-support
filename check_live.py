import os
import secrets
import socket
import subprocess
import sys
import time

import httpx
from playwright.sync_api import expect, sync_playwright

from database import admin, provision
from test_database import isolated


def exercise(browser, url, password, width):
    viewport = {"width": width, "height": 850}
    customer, stranger, staff, outsider = [
        browser.new_context(viewport=viewport).new_page() for _ in range(4)
    ]
    pages = [customer, stranger, staff, outsider]
    errors = []
    watching = [True]
    for page in pages:
        page.set_default_timeout(6000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.fill("#tenant", "beta" if page == outsider else "alpha")
        page.fill(
            "#username",
            (
                "agent"
                if page in (staff, outsider)
                else "jane"
                if page == customer
                else "john"
            )
            + str(width),
        )
        page.fill("#password", password)
        page.click("#login button")
        expect(page.locator("#live")).to_have_text("Live")
        page.on(
            "framenavigated",
            lambda frame: (
                errors.append("Unexpected navigation") if watching[0] else None
            ),
        )
    staff.click("[data-filter=open]")
    stranger_requests = []
    outsider.on("request", lambda request: stranger_requests.append(request.url))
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
    expect(outsider.locator("#list")).to_have_text("No matching tickets.")
    assert not any(u.endswith("/tickets") for u in stranger_requests), stranger_requests
    watching[0] = False
    tab = customer.context.new_page()
    tab.goto(url)
    expect(tab.locator("#live")).to_have_text("Live")
    customer.click("#logout")
    for view in (customer, tab):
        expect(view.locator("#login")).to_be_visible()
        expect(view.locator("#list")).to_have_count(0)
    for page in pages:
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.context.close()
    assert not errors, errors
    print(width, "live workflow passed")


with isolated(), sync_playwright() as playwright:
    password = secrets.token_hex(24)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    url = "http://127.0.0.1:" + port
    with admin() as db:
        for width in (390, 1280):
            for tenant, name in [
                ("alpha", "agent"),
                ("alpha", "jane"),
                ("alpha", "john"),
                ("beta", "agent"),
            ]:
                provision(
                    db,
                    tenant,
                    name + str(width),
                    "staff" if name == "agent" else "customer",
                    password,
                )
    env = dict(os.environ)
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--port",
            port,
            "--log-level",
            "warning",
            "--timeout-graceful-shutdown",
            "1",
        ],
        env=env,
    )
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
