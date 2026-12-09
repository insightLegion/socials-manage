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
# Order checked frame by frame: each part starts where the previous one ends.
# "name[a:b]" keeps that fraction of a part (the loops: only the forward half).
CHAINS = {
    "up-story-sq": ((1080, 1080), ["up-mapdraw", "up-zoom-part", "up-grey-to-red", "up-red-to-blue-scan",
                                   "up-blue-to-2027", "up-map-to-files"]),
    "up-story-169": ((1080, 608), ["up-mapdraw-169", "up-red-to-blue-scan-169"]),
    "eci-story-169": ((1080, 562), ["eci-india-to-bihar-3d", "eci-bihar-to-india-spread", "eci-orange-to-navy",
                                    "eci-hex-fly-loop[0:0.5]", "eci-hex-regroup"]),
    "eci-story-45": ((1080, 1350), ["eci-hero-booth-map", "eci-hero-paper-night", "eci-india-to-bihar-3d-45",
                                    "eci-orange-to-navy-45"]),
    "eci-story-sq": ((1080, 1080), ["eci-hero-paper-night-phone", "eci-india-to-bihar-3d-sq",
                                    "eci-orange-to-navy-sq"]),
    "eci-story-phone": ((860, 1120), ["eci-india-to-bihar-3d-phone", "eci-orange-to-navy-phone",
                                      "eci-hex-fly-phone[0:0.5]"]),
    "home-story-169": ((1080, 606), ["home-document-shatters", "home-letters-to-grid", "home-grid-to-path",
                                     "home-path-to-graph"]),
    "home-story-45": ((1080, 1350), ["home-document-shatters-45", "home-letters-to-grid-45",
                                     "home-path-to-graph-45"]),
    "home-story-phone": ((860, 1280), ["home-document-shatters-phone", "home-letters-to-grid-phone",
                                       "home-path-to-graph-phone"]),
    "home-story-sq": ((1080, 1080), ["home-document-shatters-sq", "home-letters-to-grid-sq"]),
}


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
        bg = frames[0].getpixel((2, 2))
        k = min(size[0] / frames[0].width, size[1] / frames[0].height)
        nw, nh = round(frames[0].width * k), round(frames[0].height * k)
        def fit(f):
            c = Image.new("RGB", size, bg)
            c.paste(f.resize((nw, nh), Image.LANCZOS), ((size[0] - nw) // 2, (size[1] - nh) // 2))
            return c
        frames = [fit(f) for f in frames]
    return frames


def trim(frames, keep_head=3, keep_tail=5, still=0.6):
    """Drop still frames at both ends, keeping a short hold."""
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
    assert len(trim(still)) == 3 + 2 + 5 - 1 + 1, len(trim(still))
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
