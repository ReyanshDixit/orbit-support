import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

from database import admin
from seed import seed_demo
from test_database import isolated

ROOT = Path(__file__).parent
FRONTEND = ROOT / "frontend"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return str(sock.getsockname()[1])


def wait_http(url):
    for _ in range(80):
        try:
            httpx.get(url, trust_env=False, follow_redirects=True).raise_for_status()
            return
        except (httpx.ConnectError, httpx.HTTPStatusError):
            time.sleep(0.25)
    raise RuntimeError(f"Server did not start: {url}")


def signin(page, url, workspace, username, password):
    page.goto(url + "/signin")
    page.fill("#workspace", workspace)
    page.fill("#username", username)
    page.fill("#password", password)
    page.click("button:has-text('Sign in')")
    page.wait_for_url(lambda current: "/signin" not in current, timeout=10000)


def exercise(browser, url, password, width):
    viewport = {"width": width, "height": 900}
    student = browser.new_context(viewport=viewport).new_page()
    stranger = browser.new_context(viewport=viewport).new_page()
    staff = browser.new_context(viewport=viewport).new_page()
    outsider = browser.new_context(viewport=viewport).new_page()
    pages = [student, stranger, staff, outsider]
    errors = []
    watching = [True]
    for page in pages:
        page.set_default_timeout(12000)
        page.on("pageerror", lambda error: errors.append(str(error)))
    student.goto(url)
    expect(student.get_by_role("heading", name="What would you like to learn?")).to_be_visible()
    signin(student, url, "northridge", "asha", password)
    signin(stranger, url, "lakeside", "asha", password)
    signin(staff, url, "northridge", "agent", password)
    signin(outsider, url, "lakeside", "agent", password)
    student.goto(url + "/tickets")
    stranger.goto(url + "/tickets")
    staff.goto(url + "/staff")
    outsider.goto(url + "/staff")
    for page in (student, stranger, staff, outsider):
        expect(page.locator("#live")).to_have_text("Live")
        page.on(
            "framenavigated",
            lambda frame: errors.append("Unexpected navigation") if watching[0] else None,
        )
    question = f"Question about my invoice {width}"
    student.fill("#body", question)
    student.click("button:has-text('Save ticket')")
    expect(staff.locator("#conversation")).to_contain_text(question)
    staff.fill("#message", "Please check the setup steps")
    staff.click("button:has-text('Send reply')")
    expect(student.locator("#list")).to_contain_text("Please check the setup steps")
    expect(stranger.locator("#list")).to_have_text("No tickets yet.")
    expect(outsider.locator("#list")).to_contain_text("No matching tickets.")
    watching[0] = False
    tab = student.context.new_page()
    tab.goto(url + "/tickets")
    expect(tab.locator("#live")).to_have_text("Live")
    student.click("#logout")
    for view in (student, tab):
        expect(view.locator("#workspace")).to_be_visible()
        expect(view.locator("#list")).to_have_count(0)
    for page in pages:
        assert page.evaluate("document.body.scrollWidth <= innerWidth + 1")
        page.context.close()
    assert not errors, errors
    print(width, "live workflow passed")


def capture(browser, url, password):
    shots = ROOT / "docs" / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    desktop = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    mobile = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
    desktop.goto(url)
    expect(desktop.get_by_role("heading", name="What would you like to learn?")).to_be_visible()
    desktop.screenshot(path=str(shots / "home-desktop.png"), full_page=True)
    mobile.goto(url)
    expect(mobile.get_by_role("heading", name="What would you like to learn?")).to_be_visible()
    mobile.screenshot(path=str(shots / "home-mobile.png"), full_page=True)
    desktop.goto(url + "/lessons/how-a-language-model-works")
    expect(desktop.get_by_role("heading", name="How a language model works")).to_be_visible()
    desktop.screenshot(path=str(shots / "lesson-desktop.png"), full_page=True)
    desktop.goto(url + "/projects/first-chatbot")
    expect(desktop.get_by_role("heading", name="First chatbot")).to_be_visible()
    desktop.screenshot(path=str(shots / "project-desktop.png"), full_page=True)
    mobile.goto(url + "/projects/first-chatbot")
    expect(mobile.get_by_role("heading", name="First chatbot")).to_be_visible()
    mobile.screenshot(path=str(shots / "project-mobile.png"), full_page=True)
    signin(desktop, url, "northridge", "agent", password)
    desktop.goto(url + "/staff")
    expect(desktop.get_by_role("heading", name="Support inbox")).to_be_visible()
    desktop.screenshot(path=str(shots / "staff-desktop.png"), full_page=True)
    desktop.context.close()
    mobile.context.close()
    print("screenshots saved")


with isolated(), sync_playwright() as playwright:
    password = secrets.token_hex(24)
    api_port = free_port()
    ui_port = free_port()
    api = "http://127.0.0.1:" + api_port
    url = "http://127.0.0.1:" + ui_port
    with admin() as db:
        seed_demo(db, password)
    env = dict(os.environ)
    env["BACKEND_URL"] = api
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--port",
            api_port,
            "--log-level",
            "warning",
            "--timeout-graceful-shutdown",
            "1",
        ],
        env=env,
        cwd=ROOT,
    )
    frontend = subprocess.Popen(
        ["npx", "next", "start", "--port", ui_port],
        env=env,
        cwd=FRONTEND,
    )
    browser = None
    try:
        wait_http(api + "/api/health")
        wait_http(url)
        launch = {"executable_path": os.getenv("CHROMIUM_PATH") or "/usr/local/bin/google-chrome"}
        browser = playwright.chromium.launch(**launch)
        for width in (390, 1280):
            exercise(browser, url, password, width)
        capture(browser, url, password)
        browser.close()
    finally:
        if browser and browser.is_connected():
            browser.close()
        frontend.terminate()
        server.terminate()
        frontend.wait(timeout=10)
        server.wait(timeout=10)
