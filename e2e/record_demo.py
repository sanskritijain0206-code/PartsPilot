"""
Records a short demo video of PartsPilot reviewing the bundled Arduino sample.

Used by .github/workflows/demo.yml to produce docs/demo.gif. Run locally with the app
serving the built frontend on PARTSPILOT_URL (default http://127.0.0.1:8000):
    python e2e/record_demo.py            # writes e2e/demo_video/*.webm
"""
import os
import re
import shutil

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("PARTSPILOT_URL", "http://127.0.0.1:8000")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_video")
CHROME = os.environ.get("CHROME_PATH")
SIZE = {"width": 1280, "height": 760}
SAMPLE = os.environ.get("DEMO_SAMPLE", "bad_bom_arduino_project")

shutil.rmtree(OUT, ignore_errors=True)


def pause(page, ms=1200):
    page.wait_for_timeout(ms)


def slow_type(page, selector, text):
    page.click(selector)
    page.type(selector, text, delay=35)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch()
    ctx = browser.new_context(viewport=SIZE, record_video_dir=OUT, record_video_size=SIZE)
    page = ctx.new_page()

    # Sign up
    page.goto(f"{BASE}/signup")
    pause(page, 800)
    slow_type(page, "#name", "Sanskriti Jain")
    slow_type(page, "#email", "demo@partspilot.dev")
    slow_type(page, "#password", "partspilot123")
    slow_type(page, "#confirm", "partspilot123")
    page.click("button[type=submit]")
    expect(page.get_by_text("Welcome back, Sanskriti")).to_be_visible()
    pause(page, 1500)

    # Start a review of the Arduino sample
    page.goto(f"{BASE}/reviews/new")
    pause(page, 1500)
    page.click(f"text={SAMPLE}")
    expect(page).to_have_url(re.compile(r"/reviews/[0-9a-f-]{36}"))

    # Watch the agent work, then show its findings
    expect(page.get_by_text("Needs your review")).to_be_visible(timeout=600_000)
    pause(page, 2500)
    page.mouse.wheel(0, 450)
    pause(page, 3000)

    # Open evidence on the first finding and approve it
    cards = page.locator("article")
    cards.nth(0).get_by_role("button", name="Evidence").click()
    pause(page, 2500)
    cards.nth(0).get_by_role("button", name="Approve").click()
    pause(page, 1500)

    # BOM vs code, build logs, agent timeline
    for tab in ["BOM vs code", "Build & test logs", "Agent timeline"]:
        page.get_by_role("tab", name=re.compile(re.escape(tab))).click()
        pause(page, 3000)

    page.mouse.wheel(0, -2000)
    pause(page, 1500)
    ctx.close()  # finalises the video file
    browser.close()

print("Video written to", OUT)
