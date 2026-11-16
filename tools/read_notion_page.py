"""Read a Notion page through the user's signed-in BrowserOS neo browser.

Notion virtualises long pages and scrolls an inner `.notion-scroller.vertical`
container, so neither `document.scrollingElement` nor innerText alone returns
the whole page. This drives that scroller directly, accumulating the text of
every rendered block.

The browserclaw MCP server is not connected to this session and its own startup
fails on a database migration, but it does leave Chrome up with a DevTools
endpoint. Playwright drives that same browser over CDP, using the same signed-in
persistent profile - so the page is read exactly as the user sees it.
"""

import sys
import time

from playwright.sync_api import sync_playwright

URL = sys.argv[1]
OUT = sys.argv[2]
CDP = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:9178"

SCROLL_JS = """
() => {
  const scrollers = [...document.querySelectorAll('.notion-scroller.vertical')]
    .filter(e => e.scrollHeight > e.clientHeight);
  if (!scrollers.length) return {ok:false};
  const sc = scrollers.sort((a,b) => b.scrollHeight - a.scrollHeight)[0];
  const before = sc.scrollTop;
  sc.scrollTop = before + Math.max(300, sc.clientHeight * 0.9);
  return {ok:true, before, after: sc.scrollTop, max: sc.scrollHeight - sc.clientHeight};
}
"""


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(CDP)
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctx.new_page()
        try:
            page.set_viewport_size({"width": 1600, "height": 1400})
        except Exception:
            pass
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_selector(".notion-page-content", timeout=30000)
        except Exception as exc:  # noqa: BLE001
            print("selector wait failed:", exc)
        time.sleep(4)

        chunks = []
        seen = set()
        for step in range(200):
            text = page.evaluate("document.body ? document.body.innerText : ''")
            if text and text not in seen:
                seen.add(text)
                chunks.append(text)
            state = page.evaluate(SCROLL_JS)
            if not state.get("ok"):
                print("no scroller found")
                break
            time.sleep(0.45)
            if state["after"] >= state["max"] - 8 or state["after"] <= state["before"] + 2:
                time.sleep(1.2)
                text2 = page.evaluate("document.body ? document.body.innerText : ''")
                if text2 and text2 not in seen:
                    seen.add(text2)
                    chunks.append(text2)
                break

        title = page.title()
        url = page.url
        page.close()

    merged = []
    seen_lines = set()
    for chunk in chunks:
        for line in chunk.splitlines():
            key = line.strip()
            if key and key not in seen_lines:
                seen_lines.add(key)
                merged.append(line)
    body = "\n".join(merged)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(f"# URL: {url}\n# TITLE: {title}\n# CHUNKS: {len(chunks)}\n\n{body}")
    print(f"url={url}\ntitle={title}\nchars={len(body)}  chunks={len(chunks)}")


if __name__ == "__main__":
    main()
