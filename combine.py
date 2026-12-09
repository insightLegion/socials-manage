"""Join refined effect GIFs into one continuous GIF per page and format.

At each join (and the loop seam) the last frame of one part is compared with the first
frame of the next; if they differ, crossfade frames are generated between them.
Still holds at the joins are trimmed. Usage: python combine.py SRC_DIR OUT_DIR [--only NAME]
"""
import json, re, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

FPS = 15
MAX_MB = 15  # X limit
# Site order, checked on labs.s1d.me (up-eci, the-eci-project, home) section by section.
# Each step maps a format to a part; "*" is the part used when that format has no own take
# (it is letterboxed). "name[a:b]" keeps that fraction of a part.
FORMATS = {"169": (1080, 608), "sq": (1080, 1080), "45": (1080, 1350), "phone": (860, 1280)}
PAGES = {
    "up": [{"*": "up-boot[0.06:1]"},                                          # s0 logo boot (first frame is pre-reload)
           {"169": "up-mapdraw-169", "*": "up-mapdraw"},                      # s1 the roll UP voted on
           {"*": "up-zoom-part"},                                             # s2 one part at a time
           {"*": "up-grey-to-red"},                                           # s3 SIR draft
           {"169": "up-red-to-blue-scan-169", "*": "up-red-to-blue-scan"},    # s4 SIR final
           {"*": "up-blue-to-2027"},                                          # s5 roll for 2027
           {"*": "up-map-to-files"}],                                         # s6 1,612 files
    "eci": [{"*": "eci-boot[0.06:1]"},                                        # logo boot (first frame is pre-reload)
            {"*": "eci-hero-booth-map"},                                      # hero: 9 lakh booths
            {"sq": "eci-hero-paper-night-phone", "phone": "eci-hero-paper-night-phone", "*": "eci-hero-paper-night"},
            {"sq": "eci-india-to-bihar-3d-sq", "45": "eci-india-to-bihar-3d-45",
             "phone": "eci-india-to-bihar-3d-phone", "*": "eci-india-to-bihar-3d"},   # SIR: Bihar
            {"*": "eci-bihar-to-india-spread"},                               # SIR spreads to India
            {"sq": "eci-orange-to-navy-sq", "45": "eci-orange-to-navy-45",
             "phone": "eci-orange-to-navy-phone", "*": "eci-orange-to-navy"},  # draft vs final
            {"*": "eci-upbars"},                                              # change: UP bars
            {"45": "eci-lucknow-3d-45", "phone": "eci-lucknow-3d-phone", "*": "eci-lucknow-3d"},  # Lucknow
            {"phone": "eci-hex-fly-phone", "*": "eci-hex-fly-loop"},          # pile: hexagon map
            {"*": "eci-hex-regroup"}],                                        # pile: by roll
    "home": [{"*": "home-boot[0.06:1]"},                                      # logo boot, tender notice
             {"sq": "home-document-shatters-sq", "45": "home-document-shatters-45",
              "phone": "home-document-shatters-phone", "*": "home-document-shatters"},  # a1 scrape
             {"sq": "home-letters-to-grid-sq", "45": "home-letters-to-grid-45",
              "phone": "home-letters-to-grid-phone", "*": "home-letters-to-grid"},      # a2 data
             {"*": "home-grid-to-path"},                                      # a3 finding
             {"45": "home-path-to-graph-45", "phone": "home-path-to-graph-phone", "*": "home-path-to-graph"},  # a4 team
             {"*": "home-public"},                                            # a5 public
             {"*": "home-cards"}],                                            # a6 public records
}
CHAINS = {f"{pg}-story-{f}": (size, [step.get(f, step["*"]) for step in steps])
          for pg, steps in PAGES.items() for f, size in FORMATS.items()}


def diff(a, b):
    """Mean abs pixel difference (0-255) on small greyscale thumbnails."""
    t = lambda im: im.convert("L").resize((96, 96))
    return ImageStat.Stat(ImageChops.difference(t(a), t(b))).mean[0]


def load(src, part, size):
    """Frames of a part ("name" or "name[a:b]") resampled to FPS and letterboxed into size."""
    m = re.fullmatch(r"(.+?)(?:\[([\d.]+):([\d.]+)\])?", part)
    im = Image.open(src / f"{m[1]}.gif")
    frames, t, tick = [], 0.0, 0.0
    for i in range(im.n_frames):
        im.seek(i)
        f = im.convert("RGB")
        t += im.info.get("duration", 66) / 1000
        while tick < t:
            frames.append(f)
            tick += 1 / FPS
    if m[2]:
        frames = frames[int(len(frames) * float(m[2])):int(len(frames) * float(m[3]))]
    if frames[0].size != size:
        k = min(size[0] / frames[0].width, size[1] / frames[0].height)
        nw, nh = round(frames[0].width * k), round(frames[0].height * k)
        bw, bh = (size[0] - nw) // 2, (size[1] - nh) // 2
        done = {}
        def fit(f):
            if id(f) in done:  # resampling repeats the same frame object
                return done[id(f)]
            # bars: median colour of the outer 6 px, so the edge tone carries on and content at the edge does not smear
            r, c = f.resize((nw, nh), Image.LANCZOS), Image.new("RGB", size)
            soft = lambda im, wh: Image.new("RGB", wh, tuple(int(v) for v in ImageStat.Stat(im).median))
            if bw:
                c.paste(soft(r.crop((0, 0, 6, nh)), (bw, nh)), (0, bh))
                c.paste(soft(r.crop((nw - 6, 0, nw, nh)), (size[0] - bw - nw, nh)), (bw + nw, bh))
            if bh:
                c.paste(soft(r.crop((0, 0, nw, 6)), (nw, bh)), (bw, 0))
                c.paste(soft(r.crop((0, nh - 6, nw, nh)), (nw, size[1] - bh - nh)), (bw, bh + nh))
            c.paste(r, (bw, bh))
            done[id(f)] = c
            return c
        frames = [fit(f) for f in frames]
    return frames


def trim(frames, keep_head=15, keep_tail=15, still=0.6):
    """Shorten still holds at both ends to 1 s (a hold can be the effect, e.g. the boot logo)."""
    s = 0
    while s < len(frames) - 1 and diff(frames[s], frames[s + 1]) < still:
        s += 1
    e = len(frames) - 1
    while e > s and diff(frames[e], frames[e - 1]) < still:
        e -= 1
    return frames[max(0, s - keep_head):min(len(frames), e + 1 + keep_tail)]


def bridge(a, b):
    """Generated frames from a to b; none if they already match.

    Small jumps crossfade. Big jumps (other scene or scale) dip through the page
    background, so two different maps never show on top of each other."""
    d = diff(a, b)
    if d < 2:
        return [], d
    n = min(15, max(5, int(d / 2)))  # bigger jump, longer fade (0.33-1 s)
    if d < 12:
        return [Image.blend(a, b, (i + 1) / (n + 1)) for i in range(n)], d
    px = [a.getpixel((2, 2)), b.getpixel((2, 2))]
    bg = Image.new("RGB", a.size, tuple((x + y) // 2 for x, y in zip(*px)))
    h = n // 2 + 1
    return ([Image.blend(a, bg, (i + 1) / h) for i in range(h)] +
            [Image.blend(bg, b, (i + 1) / h) for i in range(h - 1)]), d


def encode(src, n, size, dest):
    for fps, w, lossy in [(15, size[0], 0), (15, size[0], 80), (12, int(size[0] * .8), 100),
                          (10, int(size[0] * .66), 130), (8, int(size[0] * .55), 160)]:
        vf = (f"fps={fps},scale={w}:-2:flags=lanczos,split[a][b];"
              f"[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{src}/%05d.png",
                        "-filter_complex", vf, "-loop", "0", str(dest)], check=True)
        subprocess.run(["gifsicle", "-O3", "-b", str(dest)] + ([f"--lossy={lossy}"] if lossy else []), check=True)
        mb = dest.stat().st_size / 1e6
        if mb <= MAX_MB:
            return mb, fps, w
    return mb, fps, w


def combine(name, size, parts, src, out):
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        n, prev, first, joins = 0, None, None, []
        def put(f):
            nonlocal n
            f.save(f"{tmp}/{n:05d}.png", compress_level=1)
            n += 1
        for p in parts:
            fr = trim(load(src, p, size))
            if prev is not None:
                gen, d = bridge(prev, fr[0])
                joins.append(f"{d:.0f}:{len(gen)}")
                for g in gen:
                    put(g)
            first = first or fr[0]
            for f in fr:
                put(f)
            prev = fr[-1]
        gen, d = bridge(prev, first)  # loop seam
        joins.append(f"seam {d:.0f}:{len(gen)}")
        for g in gen:
            put(g)
        mb, fps, w = encode(tmp, n, size, out / f"{name}.gif")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{tmp}/%05d.png",
                        "-c:v", "libx264", "-crf", "20", "-preset", "slow", "-pix_fmt", "yuv420p",
                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-movflags", "faststart",
                        str(out / f"{name}.mp4")], check=True)
    mp4 = (out / f"{name}.mp4").stat().st_size / 1e6
    row = {"name": name, "page": name.split("-")[0], "size": f"{size[0]}x{size[1]}", "seconds": round(n / FPS, 1),
           "gif_mb": round(mb, 2), "gif_width": w, "gif_fps": fps, "mp4_mb": round(mp4, 2), "parts": parts}
    idx = out / "index.json"
    rows = [r for r in (json.loads(idx.read_text()) if idx.exists() else []) if r["name"] != name] + [row]
    idx.write_text(json.dumps(sorted(rows, key=lambda r: r["name"]), indent=1))
    print(f"{name}: {n / FPS:.1f}s {mb:.2f}MB fps{fps} w{w} joins(diff:fade frames) {' '.join(joins)}", flush=True)


def selftest():
    a, b = Image.new("RGB", (8, 8), "black"), Image.new("RGB", (8, 8), "white")
    assert bridge(a, a)[0] == [] and len(bridge(a, b)[0]) == 15
    g = Image.new("RGB", (8, 8), (20, 20, 20)); assert len(bridge(a, g)[0]) == 11
    still = [a] * 10 + [b] + [b] * 10
    assert len(trim([a] * 30 + [b] * 30)) == 32, len(trim([a] * 30 + [b] * 30))
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest(); sys.exit()
    src, out = Path(sys.argv[1]).expanduser(), Path(sys.argv[2]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    for name, (size, parts) in CHAINS.items():
        if not only or only == name:
            combine(name, size, parts, src, out)
