"""Connect the LifeOS integration to the v2 page so the API can edit it.

The page is not shared with the integration, so the API returns 404 for it and
the only writer is the browser UI - which is slow and error-prone for table
cells. Sharing the page turns the API into a reliable writer: the polluted
cells can be patched directly and the corrections section appended as blocks.
"""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")
LEAVES = """
() => [...document.querySelectorAll('div,span,button,input')]
  .filter(e => e.children.length === 0)
  .map(e => (e.innerText || e.getAttribute('aria-label') ||
             e.getAttribute('placeholder') || '').trim())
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
        page.get_by_text("More", exact=True).first.click()
        time.sleep(2.5)
        page.get_by_text("Connections", exact=True).first.click()
        time.sleep(5)

        print("panel items:", [t for t in dict.fromkeys(page.evaluate(LEAVES))][-20:])
        inputs = page.locator("input")
        print("inputs:", inputs.count())
        for i in range(inputs.count()):
            print("  ", i, inputs.nth(i).get_attribute("placeholder"),
                  inputs.nth(i).get_attribute("aria-label"))
        if inputs.count():
            box = inputs.nth(0)
            box.click()
            box.type("LifeOS", delay=60)
            time.sleep(4)
            items = [t for t in dict.fromkeys(page.evaluate(LEAVES))]
            print("after typing:", items[-18:])
            hit = page.get_by_text("LifeOS", exact=True)
            print("LifeOS hits:", hit.count())
            if hit.count():
                hit.last.click()
                time.sleep(4)
                print("after selecting:", [t for t in dict.fromkeys(page.evaluate(LEAVES))][-12:])


if __name__ == "__main__":
    main()
