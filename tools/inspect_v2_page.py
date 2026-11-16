"""Map the v2 page's DOM so a repair can target the exact blocks."""

from playwright.sync_api import sync_playwright
import time

URL = ("https://app.notion.com/p/collectiveinclusive/"
       "Life-OS-Re-architecture-v2-Operational-Schema-410c18ce5aab81ff8782eb32f70055e8")

JS = """
() => {
  const c = document.querySelector('.notion-page-content');
  const out = [];
  const walk = (el, depth) => {
    for (const k of el.children) {
      const t = (k.innerText || '').split('\\n').filter(Boolean).join(' | ');
      out.push({d: depth, tag: k.tagName,
                cls: (k.className || '').toString().slice(0, 44),
                len: t.length, text: t.slice(0, 160), kids: k.children.length});
      if (depth < 3 && k.children.length && k.children.length < 20) {
        out.push(...walk(k, depth + 1));
      }
    }
    return out;
  };
  walk(c, 0);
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
        rows = page.evaluate(JS)
        print("nodes:", len(rows))
        for r in rows:
            flag = ""
            if any(m in r["text"] for m in ("ZZTEST", "ExecutedNo", "Corrections, 2026",
                                            "This page was written", "database count")):
                flag = "  <<< POLLUTED"
            print(f"  d{r['d']} {r['tag']:7} {r['cls'][:30]:32} len={r['len']:<5} "
                  f"kids={r['kids']:<3} {r['text'][:80]}{flag}")


if __name__ == "__main__":
    main()
