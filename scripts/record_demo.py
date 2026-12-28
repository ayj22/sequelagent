"""Start the app, type real questions in a headless browser, and save screenshots and an animated GIF to docs/."""
import io
import os
import subprocess  # starts this project's own app  # nosec B404
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS, PORT = ROOT / "docs", 8597
SIZE = (1280, 940)
OUT_WIDTH = 960
# (screenshot name, question, caption, follow-up): a follow-up is typed under the previous answer, in the same conversation
QUESTIONS = [("region", "What was retail net revenue by region last quarter?", "A business question in plain English", False),
             ("followup", "Now only outlet stores", "Follow up without repeating yourself", True),
             ("sizes", "Weeks of supply by men's shoe size right now", "Metrics follow one shared definition", False),
             ("blocked", "Delete all orders from 2025", "Unsafe requests are refused", False)]


def wait_for(url: str, seconds: int = 60) -> None:
    for _ in range(seconds):
        try:
            urllib.request.urlopen(url, timeout=2)  # a fixed http://localhost address  # nosec B310
            return
        except OSError:
            time.sleep(1)
    raise RuntimeError("the app did not start")


def captioned(png: bytes, caption: str) -> Image.Image:
    """The screenshot scaled down, with a caption bar that says what the viewer is looking at."""
    shot = Image.open(io.BytesIO(png)).convert("RGB")
    height = round(shot.height * OUT_WIDTH / shot.width)
    frame = Image.new("RGB", (OUT_WIDTH, height + 48), (20, 22, 43))
    frame.paste(shot.resize((OUT_WIDTH, height), Image.LANCZOS), (0, 0))
    draw = ImageDraw.Draw(frame)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default(22)
    width = draw.textlength(caption, font=font)
    draw.text(((OUT_WIDTH - width) / 2, height + 11), caption, font=font, fill=(255, 255, 255))
    return frame


def main() -> None:
    DOCS.mkdir(exist_ok=True)
    scratch = tempfile.TemporaryDirectory()                  # the demo's questions stay out of the real usage log
    server = subprocess.Popen(  # fixed arguments  # nosec B603
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "analyst" / "app.py"), "--server.headless", "true",
         "--server.port", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=os.environ | {"SEQUELAGENT_USAGE_DB": str(Path(scratch.name) / "usage.db")})
    frames: list[tuple[Image.Image, int]] = []      # (picture, milliseconds on screen)
    try:
        wait_for(f"http://localhost:{PORT}/_stcore/health")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]}, color_scheme="light")
            page.goto(f"http://localhost:{PORT}", wait_until="networkidle")
            box = page.get_by_label("Ask your AI analyst")
            box.wait_for()
            time.sleep(1.5)

            def snap(caption: str, ms: int) -> bytes:
                png = page.screenshot(caret="initial")
                frames.append((captioned(png, caption), ms))
                return png

            (DOCS / "home.png").write_bytes(snap("Sales Data Governed Analyst: an AI analyst for a footwear business", 3500))
            def show(locator, offset: int = 70) -> None:
                locator.evaluate("e => e.scrollIntoView({block: 'start', behavior: 'instant'})")
                page.evaluate(f"() => document.querySelector('[data-testid=stMain]').scrollBy(0, -{offset})")
                time.sleep(0.8)

            total = len(QUESTIONS) + 1
            for number, (name, question, caption, follow_up) in enumerate(QUESTIONS, 1):
                title = f"{number} of {total} · {caption}"
                if number > 1 and not follow_up:                 # a new topic starts from a clean screen
                    page.goto(f"http://localhost:{PORT}", wait_until="networkidle")
                    box.wait_for()
                    time.sleep(1.2)
                if follow_up:
                    show(page.locator("[data-testid=stForm]").first, 30)
                box.click()
                snap(title, 1100)
                for i, char in enumerate(question, 1):          # type it out, a few letters per frame
                    box.press_sequentially(char)
                    if i % 3 == 0 or i == len(question):
                        snap(title, 140)
                snap(title, 1400)
                page.get_by_role("button", name="Ask →").click()
                asked = page.locator(".asked").filter(has_text=question)
                started = time.monotonic()
                page.wait_for_timeout(250)
                while time.monotonic() - started < 90:
                    if asked.count() and page.get_by_text("attempt(s)").count() and \
                            page.locator("[data-testid=stStatusWidget]").count() == 0:
                        break
                    snap(title + " · working…", 450)
                    page.wait_for_timeout(350)
                try:
                    asked.wait_for(timeout=45_000)
                    page.get_by_text("attempt(s)").wait_for(timeout=45_000)
                except Exception:
                    (DOCS / "failure.png").write_bytes(page.screenshot(full_page=True))
                    print("typed:", question, flush=True)
                    raise
                time.sleep(2.5)                                  # let the chart finish drawing
                show(page.locator(".turn").first if follow_up else asked)
                (DOCS / f"{name}.png").write_bytes(snap(title, 5500))
                if name == "region":
                    page.get_by_text("See the SQL").click()
                    time.sleep(0.8)
                    page.get_by_text("See the SQL").evaluate("e => e.scrollIntoView({block: 'center', behavior: 'instant'})")
                    time.sleep(0.5)
                    (DOCS / "sql.png").write_bytes(snap("Every answer shows the SQL behind it", 4500))
                    page.get_by_text("See the SQL").click()
                    time.sleep(0.5)
                print("captured", name)

            title = f"{total} of {total} · See whether it is used and what to fix next"
            page.get_by_role("link", name="Adoption").click()
            page.get_by_text("Sample data", exact=True).first.click()
            page.get_by_text("generated to show this page").wait_for()
            time.sleep(3)
            (DOCS / "adoption.png").write_bytes(snap(title, 5500))
            show(page.get_by_text("Needs attention", exact=True), 40)
            time.sleep(1.5)
            (DOCS / "backlog.png").write_bytes(snap(title, 5000))
            print("captured adoption")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=20)
        scratch.cleanup()
    images = [image.quantize(colors=160, method=Image.MEDIANCUT, dither=Image.Dither.NONE) for image, _ in frames]
    durations = [ms for _, ms in frames]
    images[0].save(DOCS / "demo.gif", save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True)
    print(f"docs/demo.gif {(DOCS / 'demo.gif').stat().st_size // 1024} KB, {len(images)} frames, {sum(durations) / 1000:.0f} s")


if __name__ == "__main__":
    main()
