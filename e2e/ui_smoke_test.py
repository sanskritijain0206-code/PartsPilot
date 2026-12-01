"""
End-to-end UI test: clicks through every main flow of PartsPilot in a real browser.

Covers sign-up/sign-in/sign-out (incl. token revocation), starting reviews from samples, live
progress, approving/editing/dropping findings, approving/rejecting/reopening a review, report
download, re-run, dashboard filters/search/delete, settings (rubric, password) and the 404 page.

Run (backend must be serving the built frontend on BASE, with a fresh database):
    pip install playwright && python -m playwright install chromium
    cd frontend && npm run build && cd ..
    make run-backend            # in another terminal
    python e2e/ui_smoke_test.py
Screenshots are written to e2e/shots/.
"""
import os
import re

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("PARTSPILOT_URL", "http://127.0.0.1:8000")
SHOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
CHROME = os.environ.get("CHROME_PATH")  # optional: use an installed Chrome instead of Playwright's Chromium
os.makedirs(SHOTS, exist_ok=True)
errors = []
EMAIL = f"e2e-{os.getpid()}@example.com"  # unique, so the test can run against an existing database

def shot(page, name):
    page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 860})
    page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))

    # 1. Protected route redirects to login
    page.goto(f"{BASE}/settings")
    expect(page).to_have_url(re.compile("/login"))
    shot(page, "01_login")

    # 2. Bad login shows error
    page.fill("#email", "nobody@example.com"); page.fill("#password", "wrongpass")
    page.click("button[type=submit]")
    expect(page.get_by_role("alert")).to_contain_text("Incorrect email or password")

    # 3. Sign up (with mismatched passwords first)
    page.click("text=Create an account")
    page.fill("#name", "Sanskriti Jain"); page.fill("#email", EMAIL)
    page.fill("#password", "partspilot123"); page.fill("#confirm", "different123")
    page.click("button[type=submit]")
    expect(page.get_by_role("alert")).to_contain_text("don't match")
    page.fill("#confirm", "partspilot123")
    shot(page, "02_signup")
    page.click("button[type=submit]")
    expect(page.get_by_text("Welcome back, Sanskriti")).to_be_visible()
    expect(page.get_by_text("No reviews yet")).to_be_visible()  # new account starts empty
    shot(page, "03_dashboard_empty")

    # 4. New review: invalid URL validation, then sample
    page.click("text=Start your first review")
    page.fill("#repo", "not a url"); page.click("text=Start review")
    expect(page.get_by_role("alert")).to_contain_text("GitHub repository URL")
    shot(page, "04_new_review")
    page.click("text=readme_claims_project")
    expect(page).to_have_url(re.compile(r"/reviews/[0-9a-f-]{36}"))
    page.wait_for_timeout(700)
    shot(page, "05_review_running")
    expect(page.get_by_text("Needs your review")).to_be_visible(timeout=90000)
    page.wait_for_timeout(500)
    shot(page, "06_review_findings")

    # 5. Moderate findings: approve one, drop one, edit one
    cards = page.locator("article")
    expect(cards).to_have_count(3)
    cards.nth(0).get_by_role("button", name="Approve").click()
    expect(cards.nth(0).get_by_text("Approved", exact=True)).to_be_visible()
    cards.nth(1).get_by_role("button", name="Drop").click()
    expect(cards.nth(1).get_by_text("Dropped")).to_be_visible()
    cards.nth(1).get_by_role("button", name="Undo").click()
    expect(cards.nth(1).get_by_text("Pending", exact=True)).to_be_visible()
    cards.nth(1).get_by_role("button", name="Drop").click()
    cards.nth(2).get_by_role("button", name="Edit").click()
    dialog = page.get_by_role("dialog")
    dialog.locator("input").first.fill("requirements.txt referenced in README is missing")
    dialog.locator("select").select_option("MEDIUM")
    dialog.get_by_role("button", name="Save & approve").click()
    expect(page.get_by_text("Edited & approved")).to_be_visible()
    expect(page.get_by_text("requirements.txt referenced in README is missing")).to_be_visible()
    cards.nth(0).get_by_role("button", name="Evidence").click()
    shot(page, "07_findings_moderated")

    # 6. Tabs
    for tab in ["Agent timeline", "Build & test logs", "BOM vs code", "GitHub issues", "Justification"]:
        page.get_by_role("tab", name=re.compile(tab)).click()
        page.wait_for_timeout(200)
        shot(page, "08_tab_" + tab.split()[0].lower())
    page.get_by_role("tab", name=re.compile("Build & test logs")).click()
    expect(page.get_by_text("2 passed")).to_be_visible()

    # 7. Approve review with verdict override + notes
    page.get_by_role("button", name="Approve review").click()
    dialog = page.get_by_role("dialog")
    dialog.locator("select").select_option("CONDITIONAL_PASS")
    dialog.locator("textarea").fill("Good start - please fix the README.")
    dialog.get_by_role("button", name="Approve").click()
    expect(page.get_by_text("Review approved.")).to_be_visible()
    expect(page.get_by_text("Conditional pass")).to_be_visible()
    publish = page.get_by_role("button", name="Publish to GitHub")
    expect(publish).to_be_disabled()  # sample projects can't be published
    shot(page, "09_approved")

    # 8. Report download
    with page.expect_download() as dl:
        page.get_by_role("button", name="Report").click()
    path = dl.value.path()
    text = open(path).read()
    assert "# PartsPilot Review Report" in text and "Good start" in text, text[:300]

    # 9. Reopen then reject
    page.get_by_role("button", name="Reopen").click()
    expect(page.get_by_text("Needs your review")).to_be_visible()
    page.get_by_role("button", name="Reject review").click()
    page.get_by_role("dialog").get_by_role("button", name="Reject review").click()
    expect(page.get_by_text("Rejected", exact=True)).to_be_visible()

    # 10. Second review (firmware sample) + re-run
    page.goto(f"{BASE}/reviews/new")
    page.click("text=bad_bom_arduino_project")
    expect(page.get_by_text("Needs your review")).to_be_visible(timeout=90000)
    page.get_by_role("tab", name=re.compile("BOM vs code")).click()
    expect(page.get_by_text("Pin mismatch").first).to_be_visible()
    shot(page, "10_bom")
    page.get_by_role("button", name="Re-run").click()
    page.get_by_role("dialog").get_by_role("button", name="Re-run").click()
    expect(page.get_by_text("Needs your review")).to_be_visible(timeout=90000)

    # 11. Dashboard list, filter, search
    page.click("nav >> text=Reviews")
    expect(page.locator("tbody tr")).to_have_count(2)
    page.get_by_role("button", name="Needs review").click()
    expect(page.locator("tbody tr")).to_have_count(1)
    page.get_by_role("button", name="All", exact=True).click()
    page.fill("input[aria-label='Search repositories']", "arduino")
    expect(page.locator("tbody tr")).to_have_count(1)
    page.fill("input[aria-label='Search repositories']", "")
    shot(page, "11_dashboard")

    # 12. Delete a review from the dashboard
    page.get_by_role("button", name=re.compile("Delete review of readme_claims")).click()
    page.get_by_role("dialog").get_by_role("button", name="Delete").click()
    expect(page.locator("tbody tr")).to_have_count(1)

    # 13. Settings: rubric, status, password
    page.click("nav >> text=Settings")
    page.fill("#rubric", "Every BOM part must be used in the firmware.")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Saved.")).to_be_visible()
    expect(page.get_by_text("Docker sandbox")).to_be_visible()
    page.fill("#cur", "partspilot123"); page.fill("#new", "newpassword1"); page.fill("#conf", "newpassword1")
    page.get_by_role("button", name="Change password").click()
    expect(page.get_by_text("Password changed.")).to_be_visible()
    # n8n integration: create an API key (shown once) and, if n8n is configured, send a test email
    page.get_by_role("button", name="Create key").click()
    expect(page.get_by_test_id("new-api-key")).to_contain_text("pp_")
    test_btn = page.get_by_role("button", name="Send test email")
    if test_btn.is_enabled():
        test_btn.click()
        expect(page.get_by_role("alert").filter(has_text="n8n")).to_be_visible()
    shot(page, "12_settings")

    # Rubric pre-fills new review form
    page.goto(f"{BASE}/reviews/new")
    page.click("text=More options")
    expect(page.locator("#rubric")).to_have_value("Every BOM part must be used in the firmware.")

    # 14. Sign out -> token revoked -> protected page redirects
    token = page.evaluate("localStorage.getItem('partspilot.token')")
    page.get_by_role("button", name="Sign out").click()
    page.get_by_role("dialog").get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(re.compile("/login"))
    r = page.request.get(f"{BASE}/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status == 401, "token should be revoked after sign out"
    page.goto(f"{BASE}/")
    expect(page).to_have_url(re.compile("/login"))

    # 15. Sign in with the new password, 404 page
    page.fill("#email", EMAIL); page.fill("#password", "newpassword1")
    page.click("button[type=submit]")
    expect(page.get_by_text("Welcome back, Sanskriti")).to_be_visible()
    page.goto(f"{BASE}/reviews/00000000-0000-0000-0000-000000000000")
    expect(page.get_by_text("Review not found")).to_be_visible()
    page.goto(f"{BASE}/nope")
    expect(page.get_by_text("Page not found")).to_be_visible()

    # 16. Mobile layout
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE}/")
    shot(page, "13_mobile")
    browser.close()

# The only expected browser errors are the deliberate wrong-password (401) and missing-review (404) checks
unexpected = [e for e in errors if "401" not in e and "404" not in e]
print("Unexpected browser errors:", unexpected or "none")
assert not unexpected
print("E2E OK")
