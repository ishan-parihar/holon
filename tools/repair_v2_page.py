"""Repair the v2 page: undo the edits that landed in the wrong place.

The typed text went into a table cell and into the last block, so the page now
carries a marker line and a few cells with text appended. Notion's undo is
per-page, but it only acts on the editor that has focus - so the caret is
placed in the polluted text first, then undo is pressed until the page reads
clean again.
"""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")
MARKS = ("ZZTESTMARKERZZ", "Corrections, 2026-11-06", "ExecutedNo",
         "This page was written against the pre-migration")

FIND = """
(marks) => {
  const out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    for (const m of marks) {
      if (n.nodeValue && n.nodeValue.includes(m)) {
        const el = n.parentElement;
        out.push({mark: m, text: n.nodeValue.slice(0, 120),
                  cls: (el.className || '').toString().slice(0, 60)});
        break;
      }
    }
  }
  return out;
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

        hits = page.evaluate(FIND, list(MARKS))
        print("polluted text nodes found:", len(hits))
        for h in hits:
            print(f"  {h['mark']!r}: {h['text'][:90]!r}")

        if not hits:
            print("nothing to repair")
            return

        # put the caret in the first polluted text node
        page.evaluate(
            """(marks) => {
              const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
              let n;
              while ((n = walker.nextNode())) {
                if (n.nodeValue && marks.some(m => n.nodeValue.includes(m))) {
                  const el = n.parentElement;
                  el.scrollIntoView({block: 'center'});
                  const range = document.createRange();
                  range.selectNodeContents(el);
                  const sel = window.getSelection();
                  sel.removeAllRanges();
                  sel.addRange(range);
                  el.click();
                  return true;
                }
              }
              return false;
            }""", list(MARKS))
        time.sleep(2)

        for i in range(12):
            page.keyboard.press("Control+z")
            time.sleep(1.2)
            left = page.evaluate(FIND, list(MARKS))
            if not left:
                print(f"clean after {i+1} undos")
                break
        time.sleep(2)
        left = page.evaluate(FIND, list(MARKS))
        print("remaining polluted nodes:", len(left))
        for h in left:
            print(f"  {h['mark']!r}: {h['text'][:90]!r}")


if __name__ == "__main__":
    main()
