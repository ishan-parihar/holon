"""Restore the three table cells to their original text.

Each affected cell now holds the original text plus fragments of the appended
text in unpredictable places (an earlier Backspace deleted characters inside the
original too). Selecting the whole cell and retyping the original removes every
fragment at once, so the only thing that can be wrong is the one line typed
back, which is checked afterwards.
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
                  "do not exist")},
    {"needle": "Every sampled goal has Area",
     "original": ("Every sampled goal has Area, Serves, Summary and Key empty, "
                  "Priority None")},
    {"needle": "Draft Areas are 5 life domains",
     "original": ("The 19 Draft Areas are 5 life domains, 8 ventures and 6 "
                  "strategic themes misfiled from Context. Trajectory.System "
                  "repeats the venture axis. The Area picker lists every "
                  "Profile row")},
]

FIND_CELL = """
(needle) => {
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let cell = null;
  while ((n = w.nextNode())) {
    if (n.nodeValue && n.nodeValue.includes(needle)) {
      let el = n.parentElement;
      while (el && el !== document.body) {
        if (el.className && el.className.toString().includes('notion-table-cell-text')) {
          cell = el;
          break;
        }
        el = el.parentElement;
      }
      break;
    }
  }
  if (!cell) return null;
  cell.scrollIntoView({block: 'center'});
  return cell;
}
"""

LAST_BLOCK = """
() => {
  const cell = arguments[0];
  const blocks = cell.querySelectorAll('.notion-block, [data-root="true"]');
  const last = blocks[blocks.length - 1] || cell;
  last.scrollIntoView({block: 'center'});
  const r = last.getBoundingClientRect();
  return {x: r.right - 12, y: r.top + r.height - 6};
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
            handle = page.evaluate_handle(FIND_CELL, cell["needle"])
            if not handle:
                print(f"  {cell['needle']!r}: cell not found")
                continue
            box = handle.as_element().bounding_box()
            page.mouse.click(box["x"] + 4, box["y"] + 4)
            time.sleep(0.8)
            # caret at the start of the cell
            page.keyboard.press("Home")
            time.sleep(0.5)
            # find the last block in the cell and extend the selection to it
            point = page.evaluate(
                """(el) => {
                     const blocks = el.querySelectorAll('.notion-block, [data-root="true"]');
                     const last = blocks[blocks.length - 1] || el;
                     const r = last.getBoundingClientRect();
                     return {x: r.right - 12, y: r.top + r.height - 6};
                   }""", handle)
            time.sleep(0.8)
            page.keyboard.down("Shift")
            page.mouse.click(point["x"], point["y"])
            page.keyboard.up("Shift")
            time.sleep(1)
            picked = page.evaluate("() => window.getSelection().toString()")
            print(f"  {cell['needle'][:30]!r}: selected {len(picked)} chars")
            if len(picked) < 10:
                print("      (nothing selected - skipped, cell untouched)")
                continue
            page.keyboard.type(cell["original"], delay=1)
            time.sleep(2.5)

        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector(".notion-page-content", timeout=60000)
        time.sleep(6)
        txt = page.evaluate("document.body.innerText")
        for cell in CELLS:
            print(f"  {cell['needle'][:28]!r} restored: {cell['original'] in txt}")
        for mark in ("ZZTESTMARKERZZ", "Corrections, 2026-11-06",
                     "This page was written against the pre-migration",
                     "ExecutedNo"):
            print(f"  {mark!r} gone: {mark not in txt}")


if __name__ == "__main__":
    main()
