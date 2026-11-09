"""Append the grounded corrections to the v2 page, at the true end of it.

Notion virtualises long pages: the DOM only holds the blocks near the viewport,
so "the last block" is whatever happens to be rendered. The page has to be
scrolled to its end first - and the scroll lives on an inner
.notion-scroller.vertical container, not on the document.

The caret is then placed at the end of the last rendered paragraph (never
inside a table), a new block is opened, and the text is typed. The four table
cells that an earlier attempt touched are checked afterwards, because they are
what that attempt damaged.
"""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")

TEXT = """
## Corrections, 2026-11-06 (executed)

This document was written against the pre-migration workspace. What follows is what the live workspace is now, what was executed, and where this document's numbers were wrong.

### The database count

This document says "add Areas as a seventh database". That was wrong in both directions. The live workspace holds 8 Life-OS databases mounted under the Life-OS toggle - Profile, Synthesis, Trajectory, Logbook, Cadence, Context (now Atlas), plus two legacy vocabularies - and 6 retired databases parked under the Archive page (State, Days, Weeks, Months, Quarters, Years). The v1 pass retired six databases out of the live set, and that is the subtraction this count missed.

No existing database could host Areas. Activity Types is a habit vocabulary, Community duplicates the Atlas, Knowledge Categories is a subject vault, and Cadence is the time spine.

### What was executed

Areas was created and seeded with 13 rows - 5 domains and 8 ventures - and the 6 misfiled themes were folded into their parents. All 6,085 Area relations now point at Areas instead of Profile, and the 19 Profile Area rows were retired. Profile holds identity only.

Trajectory Type is now Goal, Project, Campaign, Task, Content, and the horizon is read from Cycle rather than from the type name. Cadence gained Year rows for 2029 to 2037 so the roadmap goals carry their horizon; 11 Goals still have none and are listed for the Chair.

The person-psychology lens fields in Profile and Atlas were dropped, measured at zero use on every row. Context YAML and Agent Card were retired as computed fields an agent cannot read through the connector. Trajectory End Date and Output URL, Synthesis Date and Capture Method, and Cadence Focus were renamed to Due, Link, Captured, Source and Planned Work. Synthesis Status became the pollable queue Raw, Distilled, Applied, Archived, and Synthesis Drives was created. Atlas gained Touch Every, and Next Touch became Reconnect By. The database named Context is now Atlas.

The Notes Management gap was worse than reported. The migration that copied it into Synthesis was run more than once and only ever wrote the page names, so 718 Synthesis rows existed for 275 source rows and 520 of them had no body at all. The bodies were moved as markdown, so headings, quotes and tables survive; 3 rows were created; 435 duplicates were removed; and 10 earlier revisions were kept and marked rather than deleted. Notes Management itself is parked under the Archive page.

### Corrected counts

Synthesis is 365 rows: 797 minus 435 duplicates, plus 3 created. Logbook Area covers 5,350 of 7,984 rows. Trajectory holds 1,071 rows, of which 44 are Goals, and 22 identity placeholders are kept as Dropped rows pointing at their Profile copies.

### Still open

The 13 Areas are Draft pending name confirmation. Logbook rows with an empty Area sit in the new Needs enrichment view. 11 Goals have no horizon. The views on each database were repaired where they filtered on options that no longer exist.
"""

SCROLL_TO_END = """
() => {
  const scrollers = [...document.querySelectorAll('.notion-scroller.vertical')]
    .filter(e => e.scrollHeight > e.clientHeight);
  if (!scrollers.length) return {ok: false};
  const sc = scrollers.sort((a, b) => b.scrollHeight - a.scrollHeight)[0];
  sc.scrollTop = sc.scrollHeight;
  return {ok: true, top: sc.scrollTop, max: sc.scrollHeight - sc.clientHeight};
}
"""

LAST_PARAGRAPH = """
() => {
  // the last rendered paragraph of the page content, with a point at its end
  const content = document.querySelector('.notion-page-content');
  const paras = [...content.querySelectorAll('[contenteditable=\"true\"]')]
    .filter(e => e.className.toString().includes('notion-paragraph') ||
                 e.getAttribute('data-content-id') !== null);
  const editable = [...content.querySelectorAll('[contenteditable=\"true\"]')];
  const target = editable[editable.length - 1];
  if (!target) return null;
  const w = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);
  let last = null, n;
  while ((n = w.nextNode())) if (n.nodeValue && n.nodeValue.length) last = n;
  const r = document.createRange();
  if (last) { r.setStart(last, last.nodeValue.length); }
  else { r.selectNodeContents(target); }
  r.collapse(true);
  const b = r.getBoundingClientRect();
  return {x: b.left + 1, y: b.top + b.height / 2,
          text: (target.innerText || '').slice(0, 80),
          tag: target.tagName, cls: (target.className || '').toString().slice(0, 60)};
}
"""

CELLS = """
() => {
  const out = [];
  for (const el of document.querySelectorAll('.notion-table-cell-text')) {
    const t = (el.innerText || '');
    if (t.includes('Serves points at Profile Values') ||
        t.includes('Every sampled goal has Area') ||
        t.includes('Draft Areas are 5 life')) out.push(t);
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

        # scroll to the true end of the page
        for _ in range(30):
            state = page.evaluate(SCROLL_TO_END)
            if not state.get("ok"):
                break
            time.sleep(0.8)
            if state["top"] >= state["max"] - 4:
                break
        time.sleep(3)
        point = page.evaluate(LAST_PARAGRAPH)
        print("last editable block:", point)
        if not point:
            print("no editable block found")
            return

        page.mouse.click(point["x"], point["y"])
        time.sleep(1)
        page.keyboard.press("End")
        time.sleep(0.5)
        page.keyboard.press("Enter")
        time.sleep(1.2)
        page.keyboard.type(TEXT, delay=1)
        time.sleep(5)

        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector(".notion-page-content", timeout=60000)
        time.sleep(6)
        txt = page.evaluate("document.body.innerText")
        print("corrections present:", "Corrections, 2026-11-06" in txt)
        print("no marker:", "ZZTESTMARKERZZ" not in txt)
        cells = page.evaluate(CELLS)
        print("cells checked:", len(cells))
        for c in cells:
            print("  ", repr(c[:90]))


if __name__ == "__main__":
    main()
