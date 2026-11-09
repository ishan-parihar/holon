"""Check the Life-OS workspace in the signed-in browser: do the pages and
databases still exist, where did they go, and what is the integration's
connection state?"""

from playwright.sync_api import sync_playwright
import time

PAGES = {
    "LifeOS Home": "https://app.notion.com/p/collectiveinclusive/LifeOS",
    "Agent Spec": ("https://app.notion.com/p/collectiveinclusive/"
                   "Life-OS-Agent-Spec-410c18ce5aab81ff8782eb32f70055e8"),
}

JS = """
() => {
  const out = [];
  for (const el of document.querySelectorAll('.notion-page-content [contenteditable="true"], .notion-page-content [data-block-id]')) {
    const t = (el.innerText || '').trim();
    if (t && t.length < 200) out.push(t);
    if (out.length > 40) break;
  }
  return out;
}
"""


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp("http://127.0.0.1:9180")
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        for name, url in PAGES.items():
            page = ctx.new_page()
            page.set_viewport_size({"width": 1500, "height": 1200})
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            time.sleep(7)
            title = page.evaluate("() => document.title")
            has_content = page.evaluate(
                "() => !!document.querySelector('.notion-page-content')")
            print(f"--- {name}: {title!r} content={has_content}")
            if has_content:
                for t in page.evaluate(JS)[:14]:
                    print("     ", t[:100])
            page.close()


if __name__ == "__main__":
    main()
