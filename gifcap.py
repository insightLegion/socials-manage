#!/usr/bin/env python3
"""Record scroll/hover animations of a web page as social-media GIFs.

    ~/.venvs/gifs/bin/python gifcap.py shots/up-eci.json [--only NAME] [--out ~/Downloads/gifs]
    ~/.venvs/gifs/bin/python gifcap.py --selftest

A shot file is a JSON list of shots. One shot:
  {"name": "up-s1-enter", "url": "https://labs.s1d.me/up-eci",
   "vw": 1200, "vh": 675,            # viewport (css px); 1080x1080 square, 1080x1350 portrait, 430x932 phone
   "scale": 1,                        # deviceScaleFactor; shortcut: headless screencast still sends 1x frames, so 2 adds no sharpness
   "pre":  [{"scroll": "#basics"}, {"wait": 1500}],          # setup, not recorded
   "act":  [{"scroll": "#s1", "dur": 2500}, {"wait": 1500}],  # recorded
   "clip": [x, y, w, h] or "css selector",                   # optional crop (css px)
   "css": "body *{visibility:hidden!important}#map{visibility:visible!important}",  # optional, injected after load
   "init_js": "CanvasRenderingContext2D.prototype.fillText=function(){}",  # optional, runs before page scripts
   "fps": 15, "w": 1080, "max_mb": 8, "pingpong": false}
Actions: wait(ms) · scroll(target, dur ms; target = px | "#id" | "#id+0.5" | "bottom"; dur 0 = jump)
         · move([[x,y],...], dur) mouse path · hover(selector) · click(selector) · eval(js) · key(name)
Frames come from the CDP screencast (only painted frames, real timing), resampled to a steady fps.
"""
import argparse, asyncio, base64, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

SMOOTH = """async ([to, dur]) => {
  const y0 = scrollY, t0 = performance.now();
  const e = t => t < .5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2;   // ease in-out cubic
  await new Promise(r => { (function f(now) { const t = Math.min(1, (now - t0) / dur);
    scrollTo(0, y0 + (to - y0) * e(t)); t < 1 ? requestAnimationFrame(f) : r(); })(performance.now()); });
}"""
RESOLVE = """(t) => {
  if (typeof t === 'number') return t;
  if (t === 'bottom') return document.documentElement.scrollHeight - innerHeight;
  const [sel, frac] = t.split('+'); const el = document.querySelector(sel);
  if (!el) throw new Error('no element ' + sel);
  const r = el.getBoundingClientRect(); return Math.round(r.top + scrollY + (parseFloat(frac || 0) * r.height));
}"""

async def run_actions(pg, actions):
    for a in actions:
        if "wait" in a:
            await pg.wait_for_timeout(a["wait"])
        elif "scroll" in a:
            y = await pg.evaluate(RESOLVE, a["scroll"])
            y += a.get("dy", 0)
            if a.get("dur", 0) > 0:
                await pg.evaluate(SMOOTH, [y, a["dur"]])
            else:
                await pg.evaluate("y => scrollTo(0, y)", y)
        elif "move" in a:
            pts, dur = a["move"], a.get("dur", 1500)
            steps = max(2, int(dur / 1000 * 60))
            segs = list(zip(pts, pts[1:])) or [(pts[0], pts[0])]
            per = max(1, steps // len(segs))
            for (x0, y0), (x1, y1) in segs:
                for i in range(1, per + 1):
                    await pg.mouse.move(x0 + (x1 - x0) * i / per, y0 + (y1 - y0) * i / per)
                    await asyncio.sleep(dur / 1000 / (per * len(segs)))
        elif "hover" in a:
            await pg.hover(a["hover"], timeout=10000)
        elif "click" in a:
            await pg.click(a["click"], timeout=10000)
        elif "eval" in a:
            await pg.evaluate(a["eval"])
        elif "key" in a:
            await pg.keyboard.press(a["key"])

async def record(shot, tmp):
    from playwright.async_api import async_playwright
    vw, vh, sc = shot.get("vw", 1200), shot.get("vh", 675), shot.get("scale", 1)
    async with async_playwright() as p:
        b = await p.chromium.launch()   # no GL flags: they made screenshots hang on these pages
        ctx = await b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=sc,
                                  is_mobile=shot.get("mobile", False), has_touch=shot.get("mobile", False))
        if shot.get("init_js"):   # runs before page scripts, e.g. turn off canvas text drawing
            await ctx.add_init_script(shot["init_js"])
        pg = await ctx.new_page()
        await pg.goto(shot["url"], wait_until="load", timeout=90000)
        await pg.evaluate("document.fonts.ready")
        # snap turns eased scrolls into jumps; smooth-behavior fights our own easing
        await pg.add_style_tag(content="html{scroll-behavior:auto!important;scroll-snap-type:none!important}")
        if shot.get("css"):   # e.g. hide page text so only the effect shows
            await pg.add_style_tag(content=shot["css"])
        await pg.wait_for_timeout(shot.get("settle", 1500))
        await run_actions(pg, shot.get("pre", []))
        await pg.wait_for_timeout(400)   # let the last setup change paint, or frame 0 is stale
        clip = shot.get("clip")
        if isinstance(clip, str):
            bb = await pg.locator(clip).first.bounding_box()
            clip = [bb["x"], bb["y"], bb["width"], bb["height"]] if bb else None
        frames = []
        cdp = await ctx.new_cdp_session(pg)

        async def on_frame(ev):
            frames.append((ev["metadata"]["timestamp"], ev["data"]))
            try:
                await cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
            except Exception:
                pass
        cdp.on("Page.screencastFrame", lambda ev: asyncio.ensure_future(on_frame(ev)))
        await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92,
                                                "maxWidth": vw * sc, "maxHeight": vh * sc})
        t_start = time.time()
        await pg.wait_for_timeout(150)
        await run_actions(pg, shot["act"])
        await pg.wait_for_timeout(shot.get("tail", 400))
        t_end = time.time()
        await cdp.send("Page.stopScreencast")
        await b.close()
    if not frames:
        raise RuntimeError("no frames captured")
    return resample(frames, t_start, t_end, shot.get("fps", 15), tmp), clip

def resample(frames, t0, t1, fps, tmp):
    """Screencast only sends painted frames: hold the last one at each tick for steady timing."""
    frames.sort(key=lambda f: f[0])
    n = max(2, int((t1 - t0) * fps))
    out, j = [], 0
    for k in range(n):
        t = t0 + k / fps
        while j + 1 < len(frames) and frames[j + 1][0] <= t:
            j += 1
        out.append(frames[j][1])
    for i, d in enumerate(out):
        (tmp / f"{i:05d}.jpg").write_bytes(base64.b64decode(d))
    return len(out)

def encode(tmp, n, shot, clip, dest):
    from PIL import Image
    sc = shot.get("scale", 1)
    k = Image.open(tmp / "00000.jpg").width / shot.get("vw", 1200)   # screencast may ignore scale: crop by real frame size
    pp = shot.get("pingpong", False)
    max_b = shot.get("max_mb", 8) * 1024 * 1024
    w0 = shot.get("w", min(1080, shot.get("vw", 1200) * sc))
    crop = ""
    if clip:
        x, y, w, h = [int(v * k) for v in clip]
        crop = f"crop={w - w % 2}:{h - h % 2}:{x}:{y},"
    # (fps, width, lossy): try best first, step down until it fits the size limit
    ladder = [(shot.get("fps", 15), w0, 0), (shot.get("fps", 15), w0, 60), (12, int(w0 * .85), 90),
              (10, int(w0 * .72), 120), (8, int(w0 * .6), 150)]
    src_fps = shot.get("fps", 15)
    for fps, w, lossy in ladder:
        rev = ",split[f][r];[r]reverse[rr];[f][rr]concat=n=2:v=1:a=0" if pp else ""   # play forward then back
        vf = (f"{crop}scale={w}:-2:flags=lanczos,fps={fps}{rev},split[a][b];"
              f"[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(src_fps), "-i", str(tmp / "%05d.jpg"),
                        "-filter_complex", vf, "-loop", "0", str(dest)], check=True)
        args = ["gifsicle", "-O3", "-b", str(dest)] + ([f"--lossy={lossy}"] if lossy else [])
        subprocess.run(args, check=True)
        if dest.stat().st_size <= max_b:
            return fps, w, lossy
    return fps, w, lossy   # shortcut: smallest rung may still exceed max_mb; shorten the shot if so

def run_shot(shot, outdir):
    dest = outdir / f"{shot['name']}.gif"
    with tempfile.TemporaryDirectory(dir=os.environ.get("GIFCAP_TMP")) as t:
        tmp = Path(t)
        n, clip = asyncio.run(record(shot, tmp))
        fps, w, lossy = encode(tmp, n, shot, clip, dest)
    mb = dest.stat().st_size / 1048576
    print(f"OK {shot['name']}: {n} frames, {fps}fps, w{w}, lossy{lossy}, {mb:.1f} MB", flush=True)
    return {"name": shot["name"], "file": dest.name, "mb": round(mb, 2), "fps": fps, "w": w,
            "url": shot["url"], "note": shot.get("note", "")}

def selftest():
    import tempfile as tf
    d = Path(tf.mkdtemp())
    frames = [(10.0, base64.b64encode(b"A").decode()), (10.5, base64.b64encode(b"B").decode())]
    n = resample(frames, 10.0, 11.0, 4, d)
    got = [(d / f"{i:05d}.jpg").read_bytes() for i in range(n)]
    assert got == [b"A", b"A", b"B", b"B"], got   # holds A until B is painted
    shutil.rmtree(d)
    print("selftest ok")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shots", nargs="?")
    ap.add_argument("--only")
    ap.add_argument("--out", default=str(Path.home() / "Downloads" / "gifs"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    shots = json.loads(Path(a.shots).read_text())
    outdir = Path(a.out).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    log = outdir / "index.jsonl"
    for s in shots:
        if a.only and s["name"] != a.only:
            continue
        try:
            rec = run_shot(s, outdir)
            old = log.read_text().splitlines() if log.exists() else []
            keep = [l for l in old if json.loads(l)["name"] != rec["name"]]   # a rerun replaces its line
            log.write_text("".join(l + "\n" for l in keep + [json.dumps(rec)]))
        except Exception as e:
            print(f"FAIL {s['name']}: {e}", file=sys.stderr, flush=True)

if __name__ == "__main__":
    main()
