"""Check the offline Pages bundle after running tools/pages.py."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(offline=True)
    page.set_default_timeout(5000)
    page.goto((root/"build/pages/index.html").as_uri())
    for width in (1440, 360):
        page.set_viewport_size({"width": width, "height": 850})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for song in ("Chrome Rush", "Rain Line", "Lockjaw"):
            page.get_by_role("button", name="Play " + song).click()
            page.wait_for_function("active && !active.paused && active.currentTime > 0.1")
            expect(page.get_by_role("button", name="Pause " + song)).to_be_visible()
            expect(page.get_by_role("button", name="Pause")).to_have_count(1)
        page.get_by_role("button", name="Pause").click()
    browser.close()
