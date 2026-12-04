"""Record a captioned demo of Probe in demo mode (no key, no network calls).

Needs the dev-only tools Playwright and ffmpeg (not in requirements.txt):
    pip install playwright && python -m playwright install chromium
    python scripts/record_demo.py            # writes docs/demo/probe_demo.mp4 + screenshots
    python scripts/record_demo.py --shots    # screenshots only, fast check of every step
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "probe" / "app" / "streamlit_app.py"
OUT = ROOT / "docs" / "demo"
PORT = 8642
SIZE = {"width": 1440, "height": 900}
CAPTION_JS = """(text) => {
  let el = document.getElementById('probe-caption');
  if (!el) {
    el = document.createElement('div');
    el.id = 'probe-caption';
    el.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);'
      + 'z-index:99999;background:#18213A;color:#fff;padding:12px 22px;border-radius:6px;'
      + 'font:500 20px/1.35 system-ui,sans-serif;max-width:900px;text-align:center;'
      + 'box-shadow:0 4px 18px rgba(0,0,0,.25)';
    document.body.appendChild(el);
  }
  el.textContent = text;
  el.style.display = text ? 'block' : 'none';
}"""


def start_app() -> subprocess.Popen:
    """Start Streamlit headless in demo mode and wait until it is healthy."""
    env = {**os.environ, "DEMO_MODE": "true"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(APP), "--server.headless", "true",
         "--server.port", str(PORT), "--browser.gatherUsageStats", "false"],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://localhost:{PORT}/_stcore/health", timeout=1)
            return proc
        except OSError:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("Streamlit did not start")


class Demo:
    """Small helpers around a Playwright page for a paced, captioned walk-through."""

    def __init__(self, page, shots: Path, pace: float) -> None:
        self.page, self.shots, self.pace, self.n = page, shots, pace, 0

    def say(self, text: str, hold: float = 2.5) -> None:
        self.page.evaluate(CAPTION_JS, text)
        self.wait(hold)

    def wait(self, seconds: float = 1.0) -> None:
        self.page.wait_for_timeout(int(seconds * 1000 * self.pace))

    def settle(self) -> None:
        """Wait for Streamlit to finish its rerun."""
        self.page.wait_for_timeout(300)
        self.page.wait_for_function(
            "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60000
        )
        self.page.wait_for_timeout(200)

    def click(self, name: str, nth: int = 0) -> None:
        self.page.get_by_role("button", name=name, exact=True).nth(nth).click()
        self.settle()

    def shot(self, label: str) -> None:
        self.n += 1
        self.page.screenshot(path=str(self.shots / f"{self.n:02d}_{label}.png"), full_page=False)


def walk(d: Demo) -> None:
    """The demo script: every step, founder decisions included."""
    page = d.page
    page.goto(f"http://localhost:{PORT}/")
    page.get_by_role("button", name="Use sample assumptions").wait_for(timeout=60000)
    d.settle()
    d.say("Probe audits customer interviews. Every insight needs a verbatim quote.", 3.5)
    d.shot("setup")
    d.click("Use sample assumptions")
    d.say("Step 1. The founder writes the assumptions to test.", 2.5)
    d.click("Continue")

    d.say("Step 2. Probe checks the interview guide for bad questions.", 2.5)
    d.click("Use sample guide")
    d.click("Audit my guide")
    d.say("Probe flags leading, hypothetical, closed and compound questions.", 3)
    d.shot("guide_audit")
    for _ in range(3):
        d.click("Accept")
        d.wait(0.6)
    d.click("Reject")
    d.say("The founder accepts or rejects each rewrite.", 2)
    d.click("Continue to upload")

    d.say("Step 3. Load six synthetic interviews.", 2)
    d.click("Load sample data")
    d.shot("upload")
    d.wait(1.5)
    d.click("Continue to blind-first")

    d.say("Step 4. Blind first: the founder commits before Probe shows anything.", 3)
    page.get_by_label("Your top takeaways, one per line").fill(
        "Late payments eat hours every month\nMost use spreadsheets, not paid tools"
    )
    page.keyboard.press("Tab")
    d.settle()
    for i, mark in enumerate(["supported", "supported", "unclear", "supported"]):
        page.get_by_role("radiogroup").nth(i).get_by_text(mark, exact=True).click()
        d.settle()
    d.shot("blind_first")
    d.say("The analysis runs only after the lock.", 2)
    d.click("Lock and reveal")

    d.say("Step 5. Compare your reading with the evidence.", 3)
    d.shot("review_top")
    page.mouse.wheel(0, 700)
    d.say("Each insight shows the quote, the interview and the turn.", 3.5)
    d.shot("review_cards")
    page.mouse.wheel(0, -700)
    expander = page.get_by_text("Bulk dismiss weak evidence")
    if expander.count():
        d.say("Compliments and hypotheticals are weak evidence. Dismiss them in bulk.", 3)
        expander.first.click()
        d.settle()
        page.get_by_text("Yes, reject these").click()
        d.settle()
        d.click("Bulk dismiss")
    d.say("Accept the strong evidence. Items that need manual review can only be rejected.", 3)
    _resolve_all(d)
    d.shot("review_done")
    d.click("Continue to report")

    d.say("Step 6. The report exports only the insights the founder validated.", 3)
    d.shot("report")
    page.mouse.wheel(0, 900)
    d.say("No percentages. Every count is real.", 3)
    page.mouse.wheel(0, 900)
    d.wait(2)
    d.say("Probe proposes. You decide.", 3.5)
    d.shot("end")


def _resolve_all(d: Demo) -> None:
    """Decide every pending card: reject manual-review items with a reason, accept the rest."""
    page = d.page
    for _ in range(80):
        pending = page.locator('[class*="st-key-card-"]:not([class*="st-key-card-done-"])')
        if not pending.count():
            return
        card = pending.first
        card.scroll_into_view_if_needed()
        if card.get_by_text("needs manual review").count():
            card.get_by_label("One-line reason (needed to reject or edit)").fill(
                "Read these turns myself"
            )
            page.keyboard.press("Tab")
            d.settle()
            card.get_by_role("button", name="Reject", exact=True).click()
        else:
            card.get_by_role("button", name="Accept", exact=True).click()
        d.settle()
        d.wait(0.25)
    raise RuntimeError("could not resolve every insight")


def main(argv: list[str] | None = None) -> int:
    """Record the demo video (or only screenshots with --shots)."""
    from playwright.sync_api import ViewportSize, sync_playwright  # dev-only dependency

    ap = argparse.ArgumentParser(description="Record the Probe demo")
    ap.add_argument("--shots", action="store_true", help="screenshots only, no pacing or video")
    args = ap.parse_args(argv)
    shots = OUT / "screens"
    shots.mkdir(parents=True, exist_ok=True)
    video_dir = Path(tempfile.mkdtemp(prefix="probe-demo-"))
    proc = start_app()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            size: ViewportSize = {"width": SIZE["width"], "height": SIZE["height"]}
            ctx = browser.new_context(
                viewport=size,
                record_video_dir=None if args.shots else str(video_dir),
                record_video_size=size,
            )
            page = ctx.new_page()
            walk(Demo(page, shots, 0.05 if args.shots else 1.0))
            ctx.close()
            browser.close()
    finally:
        proc.terminate()
    if not args.shots:
        webm = next(video_dir.glob("*.webm"))
        mp4 = OUT / "probe_demo.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264",
             "-preset", "slow", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             str(mp4)],
            check=True,
        )  # fmt: skip
        print(f"video: {mp4} ({mp4.stat().st_size // 1024} KiB)")
    shutil.rmtree(video_dir, ignore_errors=True)
    print(f"screenshots: {shots}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
