"""The README's images, from a running landsight with the demo search, in light and dark.

    uv run --with playwright --with pillow python tools/screenshots.py http://127.0.0.1:8812 [--chromium /usr/bin/chromium]

Two steps. First it captures the app: the whole page with one match open, and crops of the parts the README shows,
into tools/readme/build/. Then it renders tools/readme/layout.html, which sets those captures out as a banner and
feature panels in the app's own design, and saves each section as docs/img/<section>-<light|dark>.webp.
Uses an installed Chromium rather than downloading one.
"""

import argparse
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "tools" / "readme" / "build"
OUT = ROOT / "docs" / "img"
HERO = "4bb8728889f5"
POSTING = "5674b4725c58"
BLOCKED = "db40fe8b2891"
NO_SCROLLBARS = "addEventListener('DOMContentLoaded', () => document.head.insertAdjacentHTML('beforeend', '<style>::-webkit-scrollbar{display:none} .panel{scrollbar-width:none}</style>'))"


def settle(page, ms=900):
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(ms)


def open_card(page, jid, tab=None):
    page.click(f'.card[data-id="{jid}"]')
    if tab:
        page.keyboard.press(tab)
    settle(page)
    page.evaluate("document.getElementById('detail').scrollTop = 0; window.scrollTo(0, 0)")
    page.wait_for_timeout(200)


def captures(base):
    """name: (viewport width, steps that leave the page ready and return what to crop, or None for the whole page)."""
    def screen(p):
        p.set_viewport_size({"width": 1600, "height": 1250})
        p.goto(f"{base}/s/1"); settle(p); open_card(p, HERO)

    def card(p):
        p.goto(f"{base}/s/1"); settle(p)
        return p.locator(f'.card[data-id="{HERO}"]')

    def gates(p):
        p.goto(f"{base}/s/1"); settle(p); p.evaluate("S.showHidden = true; renderList(false)"); open_card(p, BLOCKED)
        return p.locator("#detail .sec", has_text="Dealbreakers")

    def quotes(p):
        p.goto(f"{base}/s/1"); settle(p); open_card(p, POSTING, "2")
        p.evaluate("""() => { const ul = [...document.querySelectorAll('#detail .posting ul')].find(u => u.querySelector('mark.y') && u.querySelector('mark.n'));
            const lis = [...ul.children], has = (i, c) => lis.slice(i, i + 5).some(li => li.querySelector(`mark.${c}`));
            const marked = i => lis.slice(i, i + 5).filter(li => li.querySelector('mark')).length;
            const starts = lis.map((_, i) => i).filter(i => has(i, 'y') && has(i, 'n'));
            const first = starts.sort((a, b) => marked(b) - marked(a))[0] ?? 0;
            lis.forEach((li, i) => { if (i < first || i > first + 4) li.style.display = 'none'; });
            ul.id = 'crop-quotes'; ul.style.margin = '0'; ul.style.width = '420px'; ul.style.padding = '4px 0 4px 18px'; }""")
        settle(p, 300)
        return p.locator("#crop-quotes")

    def pay(p):
        p.goto(f"{base}/s/1"); settle(p); open_card(p, HERO)
        sec = p.locator("#detail .sec", has=p.locator(".strip"))
        sec.evaluate("el => { el.style.width = '460px'; el.style.borderBottom = '0'; }")
        settle(p, 300)
        return sec

    def tune(p):
        p.goto(f"{base}/s/1"); settle(p); p.keyboard.press("t"); settle(p)
        p.evaluate("document.querySelectorAll('#tune .wt2').forEach((el, i) => { if (i > 3) el.style.display = 'none'; }); document.querySelectorAll('#tune .tp > h3, #tune .tp > p.sub ~ .wish2, #tune .tp > p.sub:last-of-type').forEach(el => el.style.display = 'none')")
        return p.locator("#tune .tp")

    def flags(p):
        p.goto(f"{base}/profile"); settle(p)
        box = p.locator(".box", has_text="Your flags")
        box.evaluate("el => el.querySelectorAll('p.hint, .add, #addwish').forEach(x => x.closest('p') ? x.closest('p').style.display = 'none' : x.style.display = 'none')")
        return box

    def work(p):
        p.goto(f"{base}/profile"); settle(p)
        return p.locator(".box", has_text="Where you can work")

    def cv(p):
        p.goto(f"{base}/profile"); settle(p)
        return p.locator(".file").first

    def results(p):
        p.goto(f"{base}/s/1"); settle(p)
        p.evaluate("""() => { const rows = document.getElementById('rows'); rows.style.gridTemplateColumns = 'repeat(2, minmax(0, 1fr))';
            rows.style.width = '820px'; rows.style.marginTop = '0'; rows.querySelectorAll('.card').forEach((c, i) => { c.classList.remove('sel'); if (i > 3) c.style.display = 'none'; }); }""")
        settle(p, 300)
        return p.locator("#rows")

    def sight(p):
        p.goto(f"{base}/s/1"); settle(p)
        p.evaluate("""() => { const w = document.createElement('div'); w.id = 'crop-sight'; w.style.width = '1180px'; w.style.padding = '18px';
            w.style.background = getComputedStyle(document.body).backgroundColor;
            const rows = document.getElementById('rows'); rows.style.gridTemplateColumns = 'repeat(3, minmax(0, 1fr))';
            const sight = document.getElementById('sight'); sight.before(w); w.append(sight, document.querySelector('.toolrow'), rows); renderList(false);
            rows.querySelectorAll('.card').forEach((c, i) => { c.classList.remove('sel'); if (i > 2) c.style.display = 'none'; });
            document.querySelector('.foot').style.display = 'none'; rows.querySelectorAll('.below').forEach(b => b.style.display = 'none'); }""")
        settle(p, 400)
        return p.locator("#crop-sight")

    def funnel(p):
        p.goto(f"{base}/funnel"); settle(p)
        return p.locator(".fstats")

    return {"screen": (1600, screen), "card": (1600, card), "gates": (1600, gates), "quotes": (1600, quotes),
            "pay": (1600, pay), "tune": (1600, tune), "funnel": (760, funnel), "flags": (1400, flags), "work": (1400, work),
            "cv": (1400, cv), "results": (1600, results), "sight": (1600, sight)}


def capture(browser, base, only):
    BUILD.mkdir(parents=True, exist_ok=True)
    for name, (width, steps) in captures(base).items():
        if only and name not in only:
            continue
        for scheme in ("light", "dark"):
            ctx = browser.new_context(viewport={"width": width, "height": 1000}, device_scale_factor=2, color_scheme=scheme, reduced_motion="reduce")
            page = ctx.new_page()
            page.add_init_script(NO_SCROLLBARS)
            part = steps(page)
            if part is None:
                png = page.screenshot()
            else:
                part.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                png = part.screenshot()
            Image.open(io.BytesIO(png)).save(BUILD / f"{name}-{scheme}.png")
            ctx.close()
            print("captured", name, scheme)


def render(browser):
    OUT.mkdir(parents=True, exist_ok=True)
    layout = (ROOT / "tools" / "readme" / "layout.html").as_uri()
    for scheme in ("light", "dark"):
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1.5, color_scheme=scheme)
        page = ctx.new_page()
        page.goto(layout)
        settle(page, 600)
        for section in page.locator("section[id]").all():
            name = section.get_attribute("id")
            Image.open(io.BytesIO(section.screenshot())).convert("RGB").save(OUT / f"{name}-{scheme}.webp", quality=90, method=6)
            print("rendered", name, scheme)
        ctx.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", help="a running landsight with the demo search; leave out to only re-render the layout")
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    ap.add_argument("--only", nargs="*", help="captures to redo")
    args = ap.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        if args.base:
            capture(browser, args.base.rstrip("/"), args.only)
        render(browser)
        browser.close()


if __name__ == "__main__":
    main()
