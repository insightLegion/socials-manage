#!/usr/bin/env python3
"""Mention monitor for the s1d eci project. Runs on your LOCAL PC.

Pulls, for the last N days:
  - news mentions via Google News RSS (no login, no key, reliable)
  - X/twitter mentions via your OWN logged-in browser (optional, --x)
Writes a dated markdown report to reports/ with risk-flagged items on top,
and a drafts/replies-DATE.md stub for replies you write BY HAND.

It never posts anything. Posting and replying stay human.

Usage:
  python3 monitor.py                 # news only, last N days from watchlist.json
  python3 monitor.py --x             # also scrape X (needs a logged-in profile; see --x-profile)
  python3 monitor.py --days 7        # override the window
  python3 monitor.py --selftest      # offline parse check, no network

X scraping uses Playwright with a PERSISTENT profile so your login sticks:
  pip install playwright && python3 -m playwright install chromium
  first run with --x opens a window: log into x.com once, it is remembered.
"""
import argparse, datetime as dt, json, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (mention-monitor; personal reputation watch)"  # generic, no personal data

def load_cfg():
    return json.loads((HERE / "watchlist.json").read_text())

def within_days(pub: dt.datetime, days: int) -> bool:
    return (dt.datetime.now(dt.timezone.utc) - pub) <= dt.timedelta(days=days)

def parse_rss(xml_bytes: bytes):
    """Google News RSS -> list of {title, link, source, published(utc)}."""
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src = it.findtext("{http://www.google.com}source") or ""
        if not src:
            s = it.find("source")
            src = (s.text or "").strip() if s is not None else ""
        pub_raw = (it.findtext("pubDate") or "").strip()
        pub = None
        if pub_raw:
            try:
                pub = dt.datetime.strptime(pub_raw, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=dt.timezone.utc)
            except ValueError:
                pub = None
        out.append({"title": title, "link": link, "source": src, "published": pub})
    return out

def fetch_news(query: str, days: int):
    q = urllib.parse.quote(f"{query} when:{days}d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        items = parse_rss(r.read())
    return [i for i in items if i["published"] is None or within_days(i["published"], days)]

def fetch_x(queries, threads, days, profile_dir):
    """Scrape X search + reply threads with the user's logged-in profile. Fragile by nature."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  [x] playwright not installed; skipping. pip install playwright && playwright install chromium", file=sys.stderr)
        return []
    results = []
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(profile_dir, headless=False)
        page = ctx.new_page()
        targets = [("https://x.com/search?f=live&q=" +
                    urllib.parse.quote(f'{q} since:{since}'), f"search:{q}") for q in queries]
        targets += [(t, "thread") for t in threads if "REPLACE_WITH" not in t]
        for url, label in targets:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(3500)
                for _ in range(6):               # low volume, a few scrolls only
                    page.mouse.wheel(0, 3000)
                    page.wait_for_timeout(1500)
                for art in page.locator("article").all()[:40]:
                    txt = (art.inner_text() or "").strip()
                    if not txt:
                        continue
                    href = ""
                    links = art.locator("a[href*='/status/']")
                    if links.count():
                        href = "https://x.com" + (links.first.get_attribute("href") or "")
                    results.append({"query": label, "text": " ".join(txt.split())[:500], "link": href})
            except Exception as e:
                print(f"  [x] {label}: {e}", file=sys.stderr)
        ctx.close()
    # de-dupe by link/text
    seen, uniq = set(), []
    for r in results:
        k = r["link"] or r["text"]
        if k not in seen:
            seen.add(k); uniq.append(r)
    return uniq

def flag(text: str, risk_terms):
    low = text.lower()
    hits = [t for t in risk_terms if re.search(rf"\b{re.escape(t)}\b", low)]
    return hits

def write_report(news, xposts, cfg, days):
    today = dt.date.today().isoformat()
    risk = cfg["risk_terms"]
    news_risky = [(n, flag(n["title"], risk)) for n in news]
    x_risky = [(x, flag(x["text"], risk)) for x in xposts]
    n_flagged = sum(1 for _, h in news_risky + x_risky if h)

    L = [f"# mentions — {today}",
         f"\nwindow: last {days} days · news items: {len(news)} · x items: {len(xposts)} · **risk-flagged: {n_flagged}**\n"]

    flagged = [(n["title"], n["link"], n["source"], h, "news") for n, h in news_risky if h] + \
              [(x["text"], x["link"], x["query"], h, "x") for x, h in x_risky if h]
    if flagged:
        L.append("## ⚠ risk-flagged (read first)\n")
        for title, link, src, h, kind in flagged:
            L.append(f"- **[{','.join(h)}]** ({kind}/{src}) {title}\n  {link}")
        L.append("")

    L.append("## news\n")
    for n in sorted(news, key=lambda x: x["published"] or dt.datetime.min.replace(tzinfo=dt.timezone.utc), reverse=True):
        d = n["published"].date().isoformat() if n["published"] else "?"
        L.append(f"- `{d}` **{n['source']}** — {n['title']}\n  {n['link']}")
    if not news:
        L.append("_(none)_")

    L.append("\n## x / twitter\n")
    for x in xposts:
        L.append(f"- ({x['query']}) {x['text']}\n  {x['link']}")
    if not xposts:
        L.append("_(none — run with --x and a logged-in profile)_")

    out = HERE / "reports" / f"mentions-{today}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(L) + "\n")

    # a reply-draft stub: items worth a human reply. you fill the reply, you send it.
    draft = HERE / "drafts" / f"replies-{today}.md"
    draft.parent.mkdir(exist_ok=True)
    picks = [x for x, h in x_risky if h] + xposts[:5]
    dl = [f"# reply drafts — {today}  (WRITE BY HAND, SEND BY HAND)\n"]
    seen = set()
    for x in picks:
        if x["link"] in seen:
            continue
        seen.add(x["link"])
        dl += [f"## re: {x['text'][:120]}", f"{x['link']}", "", "> your reply: ", ""]
    draft.write_text("\n".join(dl) + "\n")
    return out, draft

SAMPLE_RSS = b"""<rss><channel><item><title>Teen makes voter rolls searchable</title>
<link>https://example.com/a</link><source url="x">BusinessToday</source>
<pubDate>Wed, 03 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"""

def selftest():
    items = parse_rss(SAMPLE_RSS)
    assert len(items) == 1 and items[0]["source"] == "BusinessToday", items
    assert items[0]["published"].year == 2026
    assert flag("ECI sends legal notice over leak", ["legal", "leak"]) == ["legal", "leak"]
    assert flag("nice work", ["legal"]) == []
    assert flag("first look, confirms plan", ["fir"]) == []
    print("selftest ok")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--x", action="store_true", help="also scrape X (needs a logged-in profile)")
    ap.add_argument("--days", type=int)
    ap.add_argument("--x-profile", default=str(HERE / ".x-profile"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    cfg = load_cfg()
    days = a.days or cfg["days"]
    news = []
    for q in cfg["news_queries"]:
        try:
            got = fetch_news(q, days)
            print(f"news '{q}': {len(got)}")
            news += got
            time.sleep(1.5)                       # polite
        except Exception as e:
            print(f"news '{q}': {e}", file=sys.stderr)
    # de-dupe news by link
    seen, uniq = set(), []
    for n in news:
        if n["link"] not in seen:
            seen.add(n["link"]); uniq.append(n)
    news = uniq
    xposts = fetch_x(cfg["x_queries"], cfg.get("x_reply_threads", []), days, a.x_profile) if a.x else []
    rpt, draft = write_report(news, xposts, cfg, days)
    print(f"\nreport: {rpt}\ndrafts: {draft}")

if __name__ == "__main__":
    main()
