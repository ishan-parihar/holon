"""Repair the four v2 table cells by sweeping the stray characters out.

Each cell holds its original text plus what was typed. The exact surplus is
computed by comparing the cell's text with the original, and the surplus is
removed with real Backspace / Delete key events - one per character - so
Notion's own editor performs the deletion. The character an earlier stray
Backspace removed from the original is typed back afterwards.
"""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")

CELLS = [
    {"needle": "Serves points at Profile Values",
     "original": ("Trajectory holds Purpose, Vision-Statement, Value and "
                  "Identity-Statement rows (e.g. Sovereignty, key "
                  "identity:val-sovereignty, 20 child goals). Profile returned "
                  "only its 19 Draft Areas. Serves points at Profile Values that "
                  "do not exist"),
     "where": "end"},
    {"needle": "Every sampled goal has Area",
     "original": ("Every sampled goal has Area, Serves, Summary and Key empty, "
                  "Priority None"),
     "where": "end"},
    {"needle": "Draft Areas are 5 life domains",
     "original": ("The 19 Draft Areas are 5 life domains, 8 ventures and 6 "
                  "strategic themes misfiled from Context. Trajectory.System "
                  "repeats the venture axis. The Area picker lists every "
                  "Profile row"),
     "where": "start"},
]

CELL = """
(needle) => {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while ((n = w.nextNode())) {
    if (n.nodeValue && n.nodeValue.includes(needle)) {
      let el = n.parentElement;
      while (el && el !== document.body) {
        if (el.className && el.className.toString().includes('notion-table-cell-text')) {
          el.scrollIntoView({block: 'center'});
          return {text: (el.innerText || ''),
                  first: firstPoint(el), last: lastPoint(el)};
        }
        el = el.parentElement;
      }
    }
  }
  return null;
  function firstPoint(el) {
    const w2 = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let t;
    while ((t = w2.nextNode())) {
      if (t.nodeValue && t.nodeValue.length) {
        const r = document.createRange();
        r.setStart(t, 0); r.collapse(true);
        const b = r.getBoundingClientRect();
        return {x: b.left + 1, y: b.top + b.height / 2};
      }
    }
    return null;
  }
  function lastPoint(el) {
    const w2 = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let t, last = null;
    while ((t = w2.nextNode())) {
      if (t.nodeValue && t.nodeValue.length) last = t;
    }
    if (!last) return null;
    const r = document.createRange();
    r.setStart(last, last.nodeValue.length); r.collapse(true);
    const b = r.getBoundingClientRect();
    return {x: b.left + 1, y: b.top + b.height / 2};
  }
}
"""


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp("http://127.0.0.1:9180")
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctx.new_page()
        page.set_viewport_size({"width": 1600, "height": 1400})
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_selector(".notion-page-content", timeout=60000)
        time.sleep(6)

        for cell in CELLS:
            info = page.evaluate(CELL, cell["needle"])
            if not info:
                print(f"  {cell['needle'][:28]!r}: cell not found")
                continue
            text = info["text"]
            original = cell["original"]
            if cell["where"] == "end":
                if not text.startswith(original[:40]):
                    print(f"  {cell['needle'][:28]!r}: unexpected cell start "
                          f"{text[:70]!r}")
                    continue
                # the original may have lost a trailing character
                keep = original
                while keep and not text.startswith(keep):
                    keep = keep[:-1]
                surplus = text[len(keep):]
                point = info["last"]
                key = "Backspace"
            else:
                if not text.endswith(original[-40:]):
                    print(f"  {cell['needle'][:28]!r}: unexpected cell end {text[-70:]!r}")
                    continue
                surplus = text[:len(text) - len(original)]
                point = info["first"]
                key = "Delete"
            print(f"  {cell['needle'][:28]!r}: surplus {len(surplus)} chars, "
                  f"removing with {key}")
            if point:
                page.mouse.click(point["x"], point["y"])
                time.sleep(0.8)
            if key == "Backspace":
                page.keyboard.press("End")
                time.sleep(0.4)
            for _ in range(len(surplus)):
                page.keyboard.press(key)
            time.sleep(1.5)
            # type back what the original lost
            lost = original[len(text) - len(surplus):] if key == "Backspace" else ""
            if lost:
                page.keyboard.press("End")
                time.sleep(0.3)
                page.keyboard.type(lost, delay=30)
                time.sleep(1.2)
                print(f"      restored {lost!r}")

        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector(".notion-page-content", timeout=60000)
        time.sleep(6)
        for cell in CELLS:
            got = page.evaluate(CELL, cell["needle"])
            now = got["text"] if got else ""
            print(f"  {cell['needle'][:28]!r} exact: {now == cell['original']}")
            if now != cell["original"]:
                print(f"      now: {now[:160]!r}")


if __name__ == "__main__":
    main()
