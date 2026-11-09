"""Restore the v2 page to its pre-edit version.

Typing into the page put text into four table cells. Notion's version history
holds the page as it was at 06:55 today, which is the state that was read into
_kernel/v2_schema_page.txt - so restoring that version is the exact repair.
"""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")
VERSION = "Today at 6:55 AM"

LEAVES = """
() => [...document.querySelectorAll('div,span,button')]
  .filter(e => e.children.length === 0)
  .map(e => (e.innerText || e.getAttribute('aria-label') || '').trim())
  .filter(t => t && t.length < 60)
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

        page.locator('[aria-label="Actions"]').first.click()
        time.sleep(2.5)
        page.get_by_text("Version history", exact=True).first.click()
        time.sleep(4)

        target = page.get_by_text(VERSION, exact=True)
        print("version entry found:", target.count())
        target.first.click()
        time.sleep(3)

        items = page.evaluate(LEAVES)
        print("panel now offers:", [t for t in dict.fromkeys(items) if t in
                                    ("Restore", "Begin restore", "Restore this version",
                                     "Confirm", "Cancel") or "restore" in t.lower()][:10])
        restore = page.get_by_text("Restore this version", exact=True)
        if restore.count() == 0:
            restore = page.get_by_text("Begin restore", exact=True)
        if restore.count() == 0:
            restore = page.get_by_text("Restore", exact=True)
        print("restore button:", restore.count())
        restore.first.click()
        time.sleep(3)

        # a confirmation step may follow
        for label in ("Restore", "Confirm", "Yes"):
            btn = page.get_by_text(label, exact=True)
            if btn.count():
                print("confirming with:", label)
                btn.last.click()
                time.sleep(4)
                break
        time.sleep(5)

        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector(".notion-page-content", timeout=60000)
        time.sleep(6)
        cells = page.evaluate(
            """() => {
                 const out = [];
                 for (const el of document.querySelectorAll('.notion-table-cell-text')) {
                   const t = (el.innerText || '');
                   if (t.includes('Serves points at Profile Values') ||
                       t.includes('Every sampled goal has Area') ||
                       t.includes('Draft Areas are 5 life')) out.push(t);
                 }
                 return out;
               }""")
        print("--- cells after the restore ---")
        for c in cells:
            print(repr(c[:400]))
        txt = page.evaluate("document.body.innerText")
        for mark in ("ZZTESTMARKERZZ", "Corrections, 2026-11-06",
                     "This page was written against the pre-migration", "ExecutedNo"):
            print(f"  {mark!r} present: {mark in txt}")


if __name__ == "__main__":
    main()
