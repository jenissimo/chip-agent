"""Check all Studio banks, preview, transpose, stop, looping and download offline."""
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(__file__).resolve().parents[1]/'build'
with sync_playwright() as api:
    browser = api.chromium.launch(channel="chrome",headless=True)
    page = browser.new_page(offline=True,viewport={"width":1280,"height":930})
    errors = []
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto((out/'Studio.html').as_uri())
    assert page.locator('.pad').count()==12
    page.locator('.pad').nth(1).click()
    page.wait_for_function('source && source.loop && source.loopStart > 0')
    page.locator('#transpose').press('ArrowRight')
    assert page.evaluate('source.playbackRate.value>1')
    with page.expect_download() as dl:
        page.click('#download')
    assert dl.value.path().read_bytes()[:4]==b'RIFF'
    page.click('#stop')
    assert page.evaluate('!source')
    page.click('[data-bank="1"]')
    assert page.locator('.pad').count()==21
    page.locator('.pad').nth(1).click()
    page.wait_for_function("current.name==='gtr_chord_sus'")
    page.screenshot(path=str(out/'studio-preview.png'),full_page=True)
    for i in range(2,5):
        page.click(f'[data-bank="{i}"]')
        assert page.locator('.pad').count()==9
        page.keyboard.press('1')
        page.wait_for_function('i=>source && current===data.banks[i].items[0]',arg=i)
        page.click('#demo')
        page.wait_for_function('i=>source && current===data.loops[i-2] && source.loop',arg=i)
    page.screenshot(path=str(out/'chip-agent.png'),full_page=True)
    for i in range(7):
        page.locator('#loops button').nth(i).click()
        page.wait_for_function('i=>source && current===data.loops[i] && source.loop',arg=i)
        page.keyboard.press("Space")
    assert not errors,errors
    browser.close()
    print('Studio playback passed')
