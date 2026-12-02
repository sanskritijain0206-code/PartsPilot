"""
Records the full end-to-end demo video of PartsPilot (with on-screen captions).

Flow: sign in -> student submits via the n8n form -> review starts -> agent works live -> evidence-backed findings ->
reviewer approves / edits / drops -> BOM, logs, timeline, drafted GitHub issues,
justification -> approve review with verdict -> download report -> failure case
(repository that does not exist) -> dashboard -> settings (rubric, n8n API key) -> sign out.

Run with the app serving the built frontend on PARTSPILOT_URL (default http://127.0.0.1:8000):
    python e2e/record_full_demo.py      # writes e2e/demo_video_full/*.webm
"""
import os
import re
import shutil

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("PARTSPILOT_URL", "http://127.0.0.1:8000")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_video_full")
CHROME = os.environ.get("CHROME_PATH")
SIZE = {"width": 1280, "height": 760}

shutil.rmtree(OUT, ignore_errors=True)

CAPTION_JS = """(text) => {
  let el = document.getElementById('pp-demo-caption');
  if (!el) {
    el = document.createElement('div');
    el.id = 'pp-demo-caption';
    el.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:99999;' +
      'max-width:1100px;padding:12px 22px;border-radius:12px;background:rgba(5,10,30,.92);' +
      'border:1px solid rgba(0,229,255,.55);color:#fff;font:600 19px/1.35 system-ui,sans-serif;' +
      'text-align:center;box-shadow:0 8px 30px rgba(0,0,0,.5);pointer-events:none';
    document.body.appendChild(el);
  }
  el.textContent = text;
}"""


def caption(page, text, ms=2600):
    page.evaluate(CAPTION_JS, text)
    page.wait_for_timeout(ms)


def pause(page, ms=1200):
    page.wait_for_timeout(ms)


def slow_type(page, selector, text):
    page.click(selector)
    page.type(selector, text, delay=30)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch()
    ctx = browser.new_context(viewport=SIZE, record_video_dir=OUT, record_video_size=SIZE, accept_downloads=True)
    page = ctx.new_page()

    N8N = os.environ.get("N8N_URL", "http://127.0.0.1:5678")
    EMAIL = os.environ.get("DEMO_EMAIL", "reviewer@looplab.dev")
    PASSWORD = os.environ.get("DEMO_PASSWORD", "partspilot123")

    # 1. Intro + sign in (the reviewer account and its n8n API key were created before recording)
    page.goto(f"{BASE}/login")
    caption(page, "PartsPilot: an agentic AI that reviews hardware & software project submissions", 3500)
    caption(page, "Reviewer signs in (bcrypt-hashed passwords, JWT sessions)", 1000)
    slow_type(page, "#email", EMAIL)
    slow_type(page, "#password", PASSWORD)
    page.click("button[type=submit]")
    expect(page.get_by_text("Welcome back")).to_be_visible()
    caption(page, "The reviewer's dashboard: no submissions yet", 2500)

    # 2. Student submits through the n8n intake form
    page.goto(f"{N8N}/form/partspilot-submit")
    caption(page, "Student side: projects are submitted through an n8n form (workflow export: n8n/workflows/)", 3000)
    inputs = page.locator("input:visible")
    vals = ["Aarav Mehta", "aarav.student@example.com", "sample://bad_bom_arduino_project"]
    for i, v in enumerate(vals):
        inputs.nth(i).click()
        inputs.nth(i).type(v, delay=30)
    caption(page, "The repository link goes in (a bundled firmware project with seeded faults)", 1500)
    page.get_by_role("button", name=re.compile("submit", re.I)).first.click()
    page.get_by_text(re.compile("Thanks", re.I)).first.wait_for(timeout=30_000)
    caption(page, "n8n calls the PartsPilot API with its API key and the agent starts immediately", 3200)

    # 3. Reviewer sees the n8n submission
    page.goto(f"{BASE}/")
    caption(page, "Back in PartsPilot: the submission arrived via n8n", 2500)
    page.locator("tbody tr a").first.click()
    expect(page).to_have_url(re.compile(r"/reviews/[0-9a-f-]{36}"))

    # 3. Agent working live
    caption(page, "The LangGraph agent works on its own: clone → inventory → plan → extract README claims", 3500)
    page.get_by_role("tab", name=re.compile("Agent timeline")).click()
    caption(page, "It builds the firmware in a locked-down Docker sandbox (no network, non-root, read-only, CPU/RAM limits)", 4000)
    expect(page.get_by_text("Needs your review")).to_be_visible(timeout=600_000)
    caption(page, "Review drafted. Verdict: FAIL with 2 high-severity verified problems; the build itself succeeded", 3500)

    # 4. Findings with evidence
    page.get_by_role("tab", name=re.compile("Findings")).click()
    page.mouse.wheel(0, 420)
    caption(page, "Every finding is labelled Verified (backed by a log, test or code reference) or Suggested", 3500)
    cards = page.locator("article")
    cards.nth(0).get_by_role("button", name="Evidence").click()
    caption(page, "Evidence: code search found no use of the BMP280 sensor the README promises", 3200)

    # 5. Human in the loop: approve, edit, drop
    caption(page, "Human approval gate: the reviewer approves, edits or drops each finding", 1500)
    cards.nth(0).get_by_role("button", name="Approve").click()
    pause(page, 1200)
    cards.nth(1).get_by_role("button", name="Approve").click()
    pause(page, 1000)
    cards.nth(2).get_by_role("button", name="Edit").click()
    dialog = page.get_by_role("dialog")
    caption(page, "Editing a finding: the reviewer adjusts severity and adds a note for the student", 1500)
    dialog.locator("select").select_option("MEDIUM")
    dialog.locator("input").last.fill("Please fix this before the final demo.")
    pause(page, 1000)
    dialog.get_by_role("button", name="Save & approve").click()
    pause(page, 1200)
    if cards.count() > 3:
        cards.nth(3).scroll_into_view_if_needed()
        cards.nth(3).get_by_role("button", name="Drop").click()
        caption(page, "Dropped findings will never be posted", 2200)

    # 6. Other tabs
    page.mouse.wheel(0, -2000)
    page.get_by_role("tab", name=re.compile("BOM vs code")).click()
    caption(page, "BOM vs code, both directions: unused BMP280, unlisted Servo, and pin 9 documented vs pin 5 in firmware", 4200)
    page.get_by_role("tab", name=re.compile("Build & test logs")).click()
    caption(page, "Real sandbox build logs: PlatformIO compiled the firmware offline", 3200)
    page.get_by_role("tab", name=re.compile("Agent timeline")).click()
    caption(page, "Full decision trail: every step, tool call, retry and diagnosis is logged", 3200)
    page.get_by_role("tab", name=re.compile("GitHub issues")).click()
    caption(page, "Each approved finding becomes a drafted GitHub issue; nothing is posted without approval", 3500)
    page.get_by_role("tab", name=re.compile("Justification")).click()
    caption(page, "The agent writes a justification note for its verdict", 3000)

    # 7. Approve the review with verdict override
    page.mouse.wheel(0, -2000)
    page.get_by_role("button", name="Approve review").click()
    dialog = page.get_by_role("dialog")
    caption(page, "The reviewer makes the final call and can override the verdict", 1500)
    dialog.locator("textarea").fill("Please update BOM.csv and fix the motor pin in the README.")
    pause(page, 800)
    dialog.get_by_role("button", name="Approve").click()
    expect(page.get_by_text("Review approved.")).to_be_visible()
    caption(page, "Approved. For a real repository, Publish posts the approved issues to GitHub and n8n emails the student", 3800)
    with page.expect_download():
        page.get_by_role("button", name="Report").click()
    caption(page, "A Markdown review report can be downloaded at any time", 2800)

    # 8. Failure case
    page.goto(f"{BASE}/reviews/new")
    caption(page, "Reviewers can also paste a link directly. Guardrail: invalid input is rejected", 1200)
    slow_type(page, "#repo", "not a url")
    page.click("text=Start review")
    expect(page.get_by_role("alert")).to_be_visible()
    pause(page, 1800)
    page.fill("#repo", "")
    caption(page, "Failure case: a repository that does not exist", 1200)
    slow_type(page, "#repo", "https://github.com/octocat/this-repo-does-not-exist")
    page.click("text=Start review")
    expect(page).to_have_url(re.compile(r"/reviews/[0-9a-f-]{36}"))
    page.get_by_text("Failed", exact=True).first.wait_for(timeout=120_000)
    pause(page, 1500)
    caption(page, "Handled cleanly: clear error, review marked failed, and it can be re-run", 3500)

    # 9. Dashboard and settings
    page.click("nav >> text=Reviews")
    page.locator("tbody tr").first.wait_for(timeout=30_000)
    pause(page, 800)
    caption(page, "Dashboard: every review with its status, verdict and source (UI or n8n); filter and search", 3500)
    page.click("nav >> text=Settings")
    caption(page, "Settings: the reviewer's rubric is stored as memory for future reviews", 1200)
    page.fill("#rubric", "Every BOM part must be used in the firmware.")
    page.get_by_role("button", name="Save", exact=True).click()
    pause(page, 1200)
    page.get_by_text("n8n integration").first.scroll_into_view_if_needed()
    caption(page, "n8n integration: notifications on, API keys for the intake form, Gmail emails to students", 3500)
    page.mouse.wheel(0, -3000)
    caption(page, "System status: Docker sandbox, runner images, LLM and GitHub configuration", 3000)

    # 10. Sign out
    page.get_by_role("button", name="Sign out").click()
    page.get_by_role("dialog").get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(re.compile("/login"))
    caption(page, "Signed out: the token is revoked on the server. Thanks for watching!", 3500)

    ctx.close()
    browser.close()

print("Video written to", OUT)
