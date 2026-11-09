"""Repair the four table cells the typing touched.

Each affected cell is a contenteditable leaf whose text is the original cell
text plus what was typed. The original text is known (the page was read before
the edit), so the boundary between original and appended can be found by
walking the cell's text nodes. A real mouse drag selects the appended part, and
Backspace deletes it through Notion's own editor.

Two cells also lost their final character to an earlier stray Backspace, so
those characters are typed back afterwards.
"""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")

# the original text of each cell, where the appended text sits relative to it,
# and the character an earlier stray Backspace removed from the original
CELLS = [
    {"key": "ZZTESTMARKERZZ",
     "current": ("Trajectory holds Purpose, Vision-Statement, Value and "
                 "Identity-Statement rows (e.g. Sovereignty, key "
                 "identity:val-sovereignty, 20 child goals). Profile returned "
                 "only its 19 Draft Areas. Serves points at Profile Values that "
                 "do not exis"),
     "append_at": "end", "restore": "t"},
    {"key": "Every sampled goal",
     "current": ("Every sampled goal has Area, Serves, Summary and Key empty, "
                 "Priority Non"),
     "append_at": "end", "restore": "e"},
    {"key": "The 19 Draft Areas",
     "current": ("The 19 Draft Areas are 5 life domains, 8 ventures and 6 "
                 "strategic themes misfiled from Context. Trajectory.System "
                 "repeats the venture axis. The Area picker lists every "
                 "Profile row"),
     "append_at": "start", "restore": ""},
]

SELECT = """
(args) => {
  const [needle, original, where] = args;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let cell = null;
  while ((n = walker.nextNode())) {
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
  if (!cell) return {ok: false, why: 'cell not found'};

  const nodes = [];
  const w = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
  while ((n = w.nextNode())) nodes.push(n);
  let acc = '';
  const spans = [];
  for (const n of nodes) {
    spans.push({node: n, start: acc.length, end: acc.length + n.nodeValue.length});
    acc += n.nodeValue;
  }
  const idx = acc.indexOf(original);
  if (idx < 0) return {ok: false, why: 'original not found in cell', acc: acc.slice(0, 300)};

  const locate = (pos) => {
    for (const s of spans) {
      if (pos >= s.start && pos <= s.end) return {node: s.node, off: pos - s.start};
    }
    const last = spans[spans.length - 1];
    return {node: last.node, off: last.node.nodeValue.length};
  };
  let start, end;
  if (where === 'end') {
    start = locate(idx + original.length);
    end = locate(acc.length);
  } else {
    start = locate(0);
    end = locate(idx);
  }
  const range = document.createRange();
  range.setStart(start.node, start.off);
  range.setEnd(end.node, end.off);
  const sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
  const endPt = document.createRange();
  endPt.setStart(range.endContainer, range.endOffset);
  endPt.collapse(true);
  const startPt = document.createRange();
  startPt.setStart(range.startContainer, range.startOffset);
  startPt.collapse(true);
  const er = endPt.getBoundingClientRect();
  const sr = startPt.getBoundingClientRect();
  return {ok: true, selected: range.toString().slice(0, 60),
          len: range.toString().length,
          start: {x: sr.left + 1, y: sr.top + sr.height / 2},
          end: {x: er.left + 1, y: er.top + er.height / 2}};
}
"""

CELL_TEXT = """
(needle) => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while ((n = walker.nextNode())) {
    if (n.nodeValue && n.nodeValue.includes(needle)) {
      let el = n.parentElement;
      while (el && el !== document.body) {
        if (el.className && el.className.toString().includes('notion-table-cell-text')) {
          return (el.innerText || '');
        }
        el = el.parentElement;
      }
    }
  }
  return null;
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
            page.evaluate(CELL_TEXT, cell["key"])          # scroll the cell into view
            page.evaluate("() => window.scrollBy(0, 0)")
            page.evaluate(
                """(needle) => {
                     const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                     while ((n = w.nextNode())) {
                       if (n.nodeValue && n.nodeValue.includes(needle)) {
                         let el = n.parentElement;
                         while (el && el !== document.body) {
                           if (el.className && el.className.toString()
                               .includes('notion-table-cell-text')) {
                             el.scrollIntoView({block: 'center'});
                             return true;
                           }
                           el = el.parentElement;
                         }
                       }
                     }
                     return false;
                   }""", cell["key"])
            time.sleep(2)
            res = page.evaluate(SELECT, [cell["key"], cell["current"], cell["append_at"]])
            if not res.get("ok"):
                print(f"  {cell['key']!r}: {res.get('why')}")
                continue
            print(f"  {cell['key']!r}: {res['len']} chars appended -> {res['selected']!r}")
            page.mouse.move(res["end"]["x"], res["end"]["y"])
            page.mouse.down()
            page.mouse.move(res["start"]["x"], res["start"]["y"], steps=15)
            page.mouse.up()
            time.sleep(0.8)
            picked = page.evaluate("() => window.getSelection().toString().length")
            print(f"      drag selected {picked} chars")
            if picked:
                page.keyboard.press("Backspace")
                time.sleep(2.5)
            if cell["restore"]:
                # put back the character an earlier stray Backspace removed
                page.evaluate(
                    """(needle) => {
                         const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                         while ((n = w.nextNode())) {
                           if (n.nodeValue && n.nodeValue.includes(needle)) {
                             let el = n.parentElement;
                             while (el && el !== document.body) {
                               if (el.className && el.className.toString()
                                   .includes('notion-table-cell-text')) {
                                 el.click();
                                 return true;
                               }
                               el = el.parentElement;
                             }
                           }
                         }
                         return false;
                       }""", cell["current"][:40])
                time.sleep(1)
                page.keyboard.press("End")
                time.sleep(0.4)
                page.keyboard.type(cell["restore"], delay=40)
                time.sleep(1.5)
                print(f"      restored {cell['restore']!r}")

        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector(".notion-page-content", timeout=60000)
        time.sleep(6)
        txt = page.evaluate("document.body.innerText")
        for mark in ("ZZTESTMARKERZZ", "This page was written against the pre-migration",
                     "ExecutedNo", "Corrections, 2026-11-06"):
            print(f"  {mark!r} still present: {mark in txt}")
        for want in ("do not exist", "Priority None", "The 19 Draft Areas are 5 life domains"):
            print(f"  restored text present: {want!r} -> {want in txt}")


if __name__ == "__main__":
    main()
