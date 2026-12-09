# socials-manage

two things: draft posts for the eci project, and a mention monitor you run on your **local pc**.

## mention monitor

pulls news + x mentions of you, the team and the project for the last N days into a dated
markdown report, with a risk-flag pass (legal / privacy / complaint terms float to the top).
**it never posts anything.** collecting and drafting are automated; posting and replying stay yours.

```bash
python3 monitor.py              # news only (no login, works anywhere)
python3 monitor.py --x          # also scrape x with YOUR logged-in browser
python3 monitor.py --days 7     # change the window (default from watchlist.json)
python3 monitor.py --selftest   # offline check
```

edit `watchlist.json` for the names, queries and risk terms.
there (right now that query returns nothing — see below).

### x scraping (local pc only)
needs playwright and a one-time login:
```bash
pip install playwright && python3 -m playwright install chromium
python3 monitor.py --x          # a window opens: log into x.com once, it's remembered in .x-profile/
```
do this on your **own pc**, logged in as you, low volume. not on the team vps:
the vps shares the team public ip, and an automated x session from it risks the whole team's
accounts and ip. x scraping is fragile by nature (markup changes, rate limits) — treat gaps as normal.

## the pc ↔ vps bridge

the useful, safe shape: **collect on pc → sync reports up**.
- pc runs `monitor.py` (cron / task scheduler), writes `reports/` and `drafts/replies-*.md`
- push just the reports to the vps so you can read them anywhere, e.g.
  `rclone copy reports/ vps:~/temp-use/socials-manage/reports/`
- you read the report, write replies by hand in the drafts file, send them yourself.

auto-posting and auto-replying are deliberately **not** built: against x's rules, and on a live
electoral-data story an auto-reply bot is how a real account gets mass-reported and suspended.

## privacy
`reports/` and `drafts/replies-*.md` hold people's names and scraped posts. they are gitignored
so they never reach this public repo. only the code and `drafts/posts.md` (your own posts) are tracked.

## Compiled effect GIFs

`combine.py` joins the clean effect GIFs (from `gifcap.py`) into one full loop per page (up-eci, the-eci-project, home) and format (16:9, 1:1, 4:5, phone), in the order the sections scroll on labs.s1d.me. A part made in another format is letterboxed. At each join the last frame of one part is compared with the first frame of the next; if they differ, crossfade frames are generated. It writes a GIF (under 15 MB) and an MP4 for each loop, plus `index.json`.

```
~/.venvs/gifs/bin/python combine.py ~/Downloads/gifs/refined compiled           # all
~/.venvs/gifs/bin/python combine.py ~/Downloads/gifs/refined compiled --only eci-story-169
python3 -m http.server -d compiled 8000                                         # then open :8000
```

`compiled/index.html` shows the loops with GIF and MP4 downloads. It also converts in the browser (to MP4 or GIF, scale %, FPS, a target size as a % of the GIF).
