"""Exercise the downloadable Zoo offline and compare every master to native PCM."""
import hashlib
import wave
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = root / "build/zoo"
pcm = root / "build/zoo2-pcm"
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome",headless=True)
    page = browser.new_page(viewport={"width":1440,"height":940},offline=True)
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("console",lambda m: print(m.text[:240]) if m.type=="error" else None)
    page.goto((out/"index.html").as_uri())
    page.set_default_timeout(14000)
    def ready():
        page.wait_for_function("bank.length===t.voices.length+1 && !!fx")
    ready()
    for width,height in [(1440,940),(390,844),(1280,800)]:
        page.set_viewport_size({"width":width,"height":height})
        page.wait_for_timeout(150)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=str(out/f"preview-{width}.png"),full_page=True)
    for i in range(18):
        if i%2: page.locator("#sides button").last.click()
        else: page.locator(".track").nth(i//2).click()
        assert page.evaluate("index")==i
        ready()
        page.wait_for_function("playing && ctx.state==='running' && position()>.025")
        key,sha = page.evaluate("""async ()=>{
            const b=bank[0], l=b.getChannelData(0),r=b.getChannelData(b.numberOfChannels-1);
            const pcm=new Int16Array(2*b.length);
            for(let i=0;i<l.length;i++){
                pcm[i*2]=Math.round(l[i]*32768);pcm[i*2+1]=Math.round(r[i]*32768);
            }
            const digest=await crypto.subtle.digest("SHA-256",pcm);
            return [t.key,[...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('')];
        }""")
        with wave.open(str(pcm/(key+".wav"))) as f:
            assert sha == hashlib.sha256(f.readframes(f.getnframes())).hexdigest(), key
        print(key,"native PCM OK",flush=True)
        page.locator(".lane button").first.click()
        assert page.evaluate("muted===1 && !enabled(0) && !enabled(1) && enabled(2)")
        page.locator(".lane button").nth(1).click()
        assert page.evaluate("solo===0 && enabled(1) && !enabled(2)")
        page.click("#reset")
        page.click("#drums")
        assert page.evaluate("muted===rhythmMask() && !enabled(0) && bank.some((b,i)=>enabled(i))")
        page.click("#drums")
        page.click("#fx")
        if i==0:
            page.click("#switch")
            ready()
            assert page.evaluate("mode===8580")
        if i==2:
            page.screenshot(path=str(out/"genesis.png"),full_page=True)
    page.click("#play")
    page.click("#source")
    page.wait_for_selector("dialog[open] pre")
    page.click("#close")
    with page.expect_download() as dl:
        page.click("#save")
    with wave.open(str(dl.value.path())) as f:
        assert f.getframerate()==44100 and f.getnframes()==page.evaluate("t.frames")
    page.click("#live")
    page.wait_for_function("phase===0")
    page.locator("#states button").last.click()
    page.locator("#sounds button").nth(1).click()
    page.locator("#sounds button").first.click()
    page.wait_for_function("phase===2")
    page.screenshot(path=str(out/"fortress.png"))
    page.wait_for_function("phase===3")
    with page.expect_download() as dl:
        page.click("#bounce")
    dl.value.save_as(str(pcm/"session.wav"))
    with wave.open(str(pcm/"session.wav")) as f:
        assert f.getframerate()==48000 and f.getnframes()>=288000 and any(f.readframes(48000))
    page.click("#restart")
    page.wait_for_function("phase===0")
    page.click("#quit")
    browser.close()
    assert not errors,errors
    print("All offline checks passed")
