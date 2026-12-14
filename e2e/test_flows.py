"""Browser tests of the main journeys, in Google Chrome.

Build the web app first (NEXT_PUBLIC_API_URL=http://localhost:8000), then from the repository root:
    api/.venv/bin/python -m pytest e2e
They start their own API (port 8123, a throwaway database) and web server (port 3123), so nothing you have
running or stored is touched.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
API, WEB = "http://localhost:8123", "http://localhost:3123"
BUILT_FOR = "http://localhost:8000"  # the API address compiled into the web app
ADMIN, STUDENT = "09120000000", "09121111111"


def wait_for(url):
    for _ in range(90):
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.TransportError:
            time.sleep(1)
    raise RuntimeError(f"{url} did not start")


@pytest.fixture(scope="session")
def servers():
    tmp = tempfile.mkdtemp()
    env = {**os.environ, "DEV_MODE": "true", "DATABASE_URL": f"sqlite:///{tmp}/e2e.db", "UPLOAD_DIR": f"{tmp}/up",
           "ADMIN_PHONES": ADMIN, "JOBS_INLINE": "true", "WEB_BASE_URL": WEB, "LLM_BASE_URL": "", "LLM_API_KEY": ""}
    subprocess.run([sys.executable, "-m", "scripts.seed_demo"], cwd=ROOT / "api", env=env, check=True)
    running = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8123"], cwd=ROOT / "api", env=env),
        subprocess.Popen(["node_modules/.bin/next", "start", "-p", "3123"], cwd=ROOT / "web"),
    ]
    try:
        wait_for(f"{API}/health")
        wait_for(WEB)
        yield
    finally:
        for p in running:
            p.terminate()
            p.wait(timeout=20)


@pytest.fixture(scope="session")
def browser(servers):
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        yield b
        b.close()


def open_context(browser, **kw):
    context = browser.new_context(base_url=WEB, locale="fa-IR", **kw)
    context.route(f"{BUILT_FOR}/**", lambda r: r.continue_(url=r.request.url.replace(BUILT_FOR, API)))
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    return context, page


def sign_in(page, phone):
    page.goto("/login")
    page.locator("input").fill(phone)
    page.locator("form button").first.click()
    expect(page.locator("input[autocomplete='one-time-code'], input[inputmode='numeric']").first).to_be_visible()
    page.locator("input").first.fill("12345")
    page.locator("form button").first.click()
    page.wait_for_url(lambda u: "/login" not in u)


def test_student_takes_an_exam(browser):
    context, page = open_context(browser, service_workers="block")
    sign_in(page, STUDENT)
    page.goto("/dashboard")
    page.get_by_role("button", name="افزودن").first.click()
    page.get_by_role("link", name="صفحه درس").first.click()
    page.get_by_role("button", name="آزمون سریع ۵ سؤالی").click()
    page.wait_for_url("**/exam/**")
    expect(page.locator(".opt").first).to_be_visible()
    for path in ["/dashboard", "/review", "/tutor", "/plan", "/groups", "/tickets", "/bale", "/settings",
                 "/courses/1", "/courses/1/questions", "/courses/1/tonight", "/courses/1/essays"]:
        page.goto(path)
        expect(page.locator("main h1, main .state").first).to_be_visible()
    assert page.errors == []
    context.close()


def test_admin_sections_open(browser):
    context, page = open_context(browser, service_workers="block")
    sign_in(page, ADMIN)
    page.goto("/admin")
    buttons = page.locator(".side button")
    expect(buttons.first).to_be_visible()
    for i in range(buttons.count()):
        buttons.nth(i).click()
        expect(page.locator("main")).not_to_contain_text("مشکلی پیش آمد")
    assert page.errors == []
    context.close()


def test_a_saved_course_opens_without_a_connection(browser):
    context, page = open_context(browser)
    sign_in(page, STUDENT)
    page.goto("/settings")
    page.get_by_role("button", name="ذخیره", exact=True).or_(page.get_by_role("button", name="به‌روزرسانی")).first.click()
    expect(page.get_by_role("status")).to_have_text("ذخیره شد")
    page.evaluate("navigator.serviceWorker.ready")
    context.set_offline(True)
    page.goto("/dashboard")  # any page falls back to the saved one
    expect(page.get_by_role("heading", name="مطالعه بدون اینترنت")).to_be_visible()
    page.locator(".opt").first.click()
    expect(page.locator(".opt.good").first).to_be_visible()
    context.close()
