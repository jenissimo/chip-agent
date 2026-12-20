"""Optional offline AudioWorklet parity check with local Chrome and Playwright."""
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pmusic.host import BUILD, ROOT, Player
from pmusic.__main__ import load


def main():
    score = load(ROOT / "examples/glass.pm")
    with sync_playwright() as api:
        browser = api.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body="<title>Audio test</title>"))
        page.goto("http://localhost/")
        pcm = page.evaluate("""async ([source, binary, song]) => {
            const ctx = new OfflineAudioContext(2, 48000, 48000)
            const wasm = await WebAssembly.compile(new Uint8Array(binary))
            const url = URL.createObjectURL(new Blob([source], {type:"text/javascript"}))
            await ctx.audioWorklet.addModule(url)
            const node = new AudioWorkletNode(ctx, "proc-music", {
                processorOptions:{wasm, score:new Uint8Array(song).buffer, seed:41, initialSfx:"pearl"},
                outputChannelCount:[2]
            })
            node.connect(ctx.destination)
            const result = await ctx.startRendering()
            const left = result.getChannelData(0), right = result.getChannelData(1)
            return Array.from(left, (v,i) => {
                if (right[i] !== v) throw Error("channel mismatch")
                return Math.round(v * 32768)
            })
        }""", [(ROOT / "web/pm-worklet.js").read_text(), list((BUILD / "web/pm.wasm").read_bytes()), list(score)])
        page.unroute("**/*")
        handler = partial(SimpleHTTPRequestHandler, directory=str(BUILD / "web"))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                page.set_default_timeout(4000)
                for name in ("glass", "lanterns"):
                    page.select_option("#score", name)
                    page.get_by_role("button", name="Start").click()
                    page.wait_for_function("!document.querySelector('button').disabled")
                    assert page.locator("#start").inner_text() == "Stop", page.locator("#start").inner_text()
                    page.locator("#effect").click()
                    page.get_by_role("button", name="Stop").click()
            finally:
                server.shutdown()
        browser.close()
    reference = b"".join(Player(score, 48000, 41).chunks(48000, [(0, "pearl")]))
    expected = list(memoryview(reference).cast("h")[::2])
    assert pcm == expected, (pcm[:16], expected[:16], next((i for i, v in enumerate(pcm) if v), None))
    print("AudioWorklet + pearl matched native PCM, 48000 stereo frames")


if __name__ == "__main__":
    main()
