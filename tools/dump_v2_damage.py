"""Dump the full text of every block the typing touched, so each can be restored."""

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
    if (!n.nodeValue) continue;
    for (const m of marks) {
      if (!n.nodeValue.includes(m)) continue;
      // the block is the nearest ancestor that holds this text and only it
      let el = n.parentElement;
      while (el && el !== document.body) {
        const t = (el.innerText || '');
        if (t.includes(m) && t.length < 4000) {
          out.push({mark: m,
                    tag: el.tagName,
                    cls: (el.className || '').toString().slice(0, 70),
                    role: el.getAttribute('role') || '',
                    text: t.slice(0, 1500)});
          break;
        }
        el = el.parentElement;
      }
      break;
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
        for h in page.evaluate(FIND, list(MARKS)):
            print("=" * 78)
            print(f"MARK {h['mark']!r} | {h['tag']} {h['cls']!r} role={h['role']}")
            print(h["text"][:1400])


if __name__ == "__main__":
    main()
