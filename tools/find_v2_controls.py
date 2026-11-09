"""Find the controls on the v2 page: the page menu, and any Connections entry."""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")

JS = """
() => {
  const out = [];
  for (const b of document.querySelectorAll('button,[role="button"],[role="menuitem"]')) {
    const label = b.getAttribute('aria-label') || b.getAttribute('data-testid') ||
                  (b.innerText || '').trim().slice(0, 40);
    if (label) out.push(label);
  }
  return Array.from(new Set(out)).slice(0, 60);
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
        print("controls on the page:")
        for label in page.evaluate(JS):
            print("  ", label)


if __name__ == "__main__":
    main()
