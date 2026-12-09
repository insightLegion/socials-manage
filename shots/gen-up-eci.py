import json
URL = "https://labs.s1d.me/up-eci"
F = {"169": dict(vw=1200, vh=675), "11": dict(vw=1080, vh=1080), "45": dict(vw=1080, vh=1350),
     "phone": dict(vw=430, vh=932, scale=2, mobile=True, w=860)}
PLAT = {"169": "X, LinkedIn", "11": "Instagram feed, LinkedIn, X", "45": "Instagram feed, Facebook", "phone": "Instagram Stories, WhatsApp Status"}
BOX = {"169": (139.5, 81.5, 513, 499.5), "11": (37.8, 225.4, 633.6, 617.1), "45": (37.8, 360.5, 633.6, 617.1), "phone": (24.8, 61.7, 380.5, 370.6)}
MAPCLIP = {"phone": [0, 48, 430, 400]}
HD = dict(vw=1920, vh=1080)   # screencast frames are css-px size, so close-ups use a bigger viewport, not scale 2
SQ = [242, 60, 960, 960]       # map-only square crop at 1920x1080
BOOT = {"eval": "new Promise(r=>{const f=()=>document.getElementById('boot').classList.contains('hide')?r():setTimeout(f,100);f()})"}
NOSNAP = {"eval": "document.documentElement.style.scrollSnapType='none'"}   # mandatory snap turns the engine's smooth scroll into a jump
DRAW = {"eval": "dispatchEvent(new Event('s1d-boot-done'))"}               # restarts the page's map draw-in clock
RELOAD = {"eval": "(()=>{const b=document.getElementById('boot');b.classList.remove('hide','out');b.querySelectorAll('.o,.gr,.c').forEach(e=>e.style.opacity=0);setTimeout(()=>location.reload(),60)})()"}
BASE = [BOOT, NOSNAP]
J = lambda sel, w: [{"scroll": sel}, {"wait": w}]
TOUR_A = [(.069, .097), (.12, .30), (.31, .42), (.51, .50), (.70, .56), (.90, .68), (.82, .80), (.79, .93)]
TOUR_B = [(.31, .42), (.51, .50), (.70, .56), (.85, .64)]
TOUR_C = [(.20, .84), (.25, .66), (.45, .60), (.65, .70), (.82, .80)]
def pts(fmt, tour):
    x0, y0, w, h = BOX[fmt]; return [[round(x0 + u * w), round(y0 + v * h)] for u, v in tour]
shots = []
def S(name, fmt, note, pre, act, **kw):
    s = {"name": name, "url": URL, **F[fmt], "note": f"{note} ({PLAT[fmt]})", "pre": pre, "act": act}
    s.update(kw)
    if kw.get("clip") and "w" not in kw:
        s["w"] = min(1080, int(kw["clip"][2])) // 2 * 2
    shots.append(s)

def trans(fmt, a, b, name, note, warm=None):
    pre = BASE + (J(warm, 3500) if warm else []) + J(a, 4000)
    S(name, fmt, note, pre, [{"scroll": b, "dur": 1200}, {"wait": 3000 if b == "#s6" else 2800}])

MAPDRAW = lambda dur: [DRAW, {"scroll": "#s1", "dur": dur}, {"wait": 2400}]
PRE_BASICS = BASE + [{"wait": 3200}] + J("#basics", 3800)
PRE_BLANK = PRE_BASICS + [{"eval": "document.querySelectorAll('#basics > *').forEach(e=>e.style.visibility='hidden')"}, {"wait": 400}]   # map-only crops: no half-cut text

for f in ["169", "11", "45", "phone"]:
    S(f"up-s1-mapdraw-{f}", f, "Basics sheet slides away; the UP constituency map traces its outline, then fills grey beside the 2024 roll count", PRE_BASICS, MAPDRAW(1600))
S("up-s1-mapslide-169", "169", "The finished map slides in under the basics sheet and turns grey, constituency by constituency", PRE_BASICS, [{"scroll": "#s1", "dur": 1600}, {"wait": 2400}])
S("up-s1-mapdraw-slow-169", "169", "Slow version of the map draw-in: outline traces, grey fill wave, 2024 roll panel fades in", PRE_BASICS, MAPDRAW(3200))
S("up-s1-mapdraw-maponly-11", "11", "Map-only close-up of the draw-in, no text panel", PRE_BLANK, MAPDRAW(1600), clip=SQ, **HD)
S("up-s1-mapdraw-maponly-pp-11", "11", "Map-only draw-in as a forward-and-back loop", PRE_BLANK, MAPDRAW(1400), clip=SQ, pingpong=True, **HD)
S("up-s1-mapdraw-maponly-phone", "phone", "Map-only draw-in, phone render", PRE_BLANK, MAPDRAW(1600), clip=MAPCLIP["phone"], scale=1, w=860)   # scale 2 breaks clip: frames are css-px size

# cover
for f in ["169", "45", "phone"]:
    S(f"up-s0-boot-{f}", f, "Page load: the s1d logo assembles, the cover lifts and the map outline draws itself", BASE + [{"wait": 500}], [RELOAD, {"wait": 6500}], max_mb=10)
S("up-s0-logo-clip-11", "11", "Close-up of the s1d logo assembling: chakra spins, saffron and green halves lock in (loop)",
  BASE + [{"wait": 3000}, {"eval": "(()=>{const st=document.createElement('style');st.textContent='.boot-logo{width:600px!important}';document.head.append(st);const b=document.getElementById('boot');b.classList.remove('hide','out');b.querySelectorAll('.o,.gr,.c').forEach(e=>e.style.opacity=0)})()"}, {"wait": 300}],
  [{"eval": "document.querySelector('header.mast nav a.dl').click()"}, {"wait": 1750}], clip=[220, 220, 640, 640], pingpong=True, tail=0)
S("up-s0-mapdraw-11", "11", "Cover: the 403-constituency outline traces north to south, then the reading highlights start", BASE + [{"wait": 3500}], [DRAW, {"wait": 4200}])
S("up-s0-highlighter-clip-11", "11", "Cover map close-up: coloured highlights visit one constituency after another", BASE + [{"wait": 4500}], [{"wait": 5000}], clip=[960, 110, 932, 910], **HD)

# basics
for f in ["169", "11", "45", "phone"]:
    S(f"up-basics-lines-{f}", f, "Cover gives way to 'Start here': four lines on democracy and the right to vote appear and highlight one by one",
      BASE + [{"wait": 3200}], [{"scroll": "#basics", "dur": 1000}, {"wait": 3600}])
S("up-basics-marks-clip-169", "169", "Close-up of the four basics lines and their highlighter marks",
  BASE + J("#basics", 4000) + [{"eval": "document.querySelector('#basics').classList.remove('on','seen')"}, {"wait": 1300}],
  [{"eval": "document.querySelector('#basics').classList.add('on')"}, {"wait": 3300}], clip=[8, 190, 795, 530], vw=1440, vh=810)

# stop to stop
T = {("#s1", "#s2"): ("s1-s2-part", "Map zooms to Lucknow Central and one roll part (one PDF) opens"),
     ("#s2", "#s3"): ("s2-s3-sirdraft", "From one part back to the state: the map turns red for the SIR draft and the count drops to 12,28,31,737"),
     ("#s3", "#s4"): ("s3-s4-sirfinal", "SIR draft to SIR final: a scan line sweeps west to east and the map turns blue"),
     ("#s4", "#s5"): ("s4-s5-roll2027", "SIR final to the 2027 draft roll: the change map redraws and the count rises"),
     ("#s5", "#s6"): ("s5-s6-files", "The map breaks into 403 tiles: four grids of the 1,612 files")}
PLAN = {"169": [("#s1", "#s2"), ("#s2", "#s3"), ("#s3", "#s4"), ("#s4", "#s5"), ("#s5", "#s6")],
        "11": [("#s1", "#s2"), ("#s2", "#s3"), ("#s3", "#s4"), ("#s5", "#s6")],
        "45": [("#s2", "#s3"), ("#s3", "#s4"), ("#s4", "#s5"), ("#s5", "#s6")],
        "phone": [("#s1", "#s2"), ("#s2", "#s3"), ("#s3", "#s4"), ("#s4", "#s5"), ("#s5", "#s6")]}
for f, pairs in PLAN.items():
    for a, b in pairs:
        k, note = T[(a, b)]
        trans(f, a, b, f"up-{k}-{f}", note, warm="#s1" if a == "#s2" else None)
S("up-s3-countup-clip-169", "169", "Close-up of the roll count ticking down from 15,36,26,796 to the SIR draft's 12,28,31,737",
  BASE + J("#s1", 3500) + J("#s2", 3000) + [{"eval": "document.querySelector('#s2 .col').style.visibility='hidden'"}, {"wait": 400}], [{"scroll": "#s3", "dur": 1000}, {"wait": 2800}], clip=[1450, 512, 466, 236], w=932, **HD)
S("up-s4-countup-clip-169", "169", "Close-up of the count, change bar and legend moving from SIR draft to SIR final",
  BASE + J("#s3", 4000) + [{"eval": "document.querySelectorAll('#s3 .when, #s3 h3, #s3 .col > p').forEach(e=>e.style.visibility='hidden')"}, {"wait": 400}], [{"scroll": "#s4", "dur": 1000}, {"wait": 2800}], clip=[1450, 484, 466, 286], w=932, **HD)
S("up-s3-s4-scan-maponly-pp-11", "11", "Map-only loop: red SIR draft map to blue SIR final and back, with the scan line",
  BASE + J("#s3", 4000), [{"scroll": "#s4", "dur": 1000}, {"wait": 2400}], clip=SQ, pingpong=True, **HD)

# hover
S("up-s1-hover-tour-169", "169", "Cursor crosses the 2024 map; the tooltip shows each constituency's four roll counts (loop)",
  BASE + J("#s1", 3800), [{"move": pts("169", TOUR_B), "dur": 3000}], pingpong=True)
S("up-s3-hover-tour-11", "11", "Cursor tours the red SIR draft map; tooltips per constituency (loop)",
  BASE + J("#s3", 4200), [{"move": pts("11", TOUR_A), "dur": 4000}], pingpong=True)
S("up-s4-hover-tour-45", "45", "Cursor tours the south and east of the SIR final map with tooltips",
  BASE + J("#s4", 4200), [{"move": pts("45", TOUR_C), "dur": 4500}])
S("up-s1-hover-tour-phone", "phone", "Phone: pointer crosses the 2024 map with the tooltip (loop)",
  BASE + J("#s1", 3800), [{"move": pts("phone", TOUR_B), "dur": 3000}], pingpong=True)
G169 = [[40, 200], [360, 260], [440, 300], [750, 230], [740, 450], [440, 500], [300, 470], [40, 430]]
S("up-s6-files-hover-169", "169", "Cursor runs over the four file grids; each tile shows its constituency's counts",
  BASE + J("#s6", 4500), [{"move": G169, "dur": 5000}])
G45 = [[40, 560], [320, 610], [400, 650], [670, 580], [670, 780], [400, 830], [40, 780]]
S("up-s6-files-hover-45", "45", "Cursor runs over the 1,612-file grids with tooltips",
  BASE + J("#s6", 4500), [{"move": G45, "dur": 4500}])

# timeline and nav
S("up-rail-click-169", "169", "Timeline clicks: 2024 to SIR draft to SIR final; the map recolours at each stop",
  BASE + J("#s1", 3800), [{"click": "#rail button[data-to='4']"}, {"wait": 3300}, {"click": "#rail button[data-to='5']"}, {"wait": 2800}], max_mb=10)
S("up-rail-click-11", "11", "Timeline click from 2024 to the 2027 draft roll: the map runs through every roll",
  BASE + J("#s1", 3800), [{"click": "#rail button[data-to='6']"}, {"wait": 4500}])
S("up-rail-back-45", "45", "Timeline click back from 2027 to 2024: the map rewinds through the rolls",
  BASE + J("#s5", 4500), [{"click": "#rail button[data-to='2']"}, {"wait": 4500}])
S("up-rail-click-phone", "phone", "Phone: timeline taps from SIR draft to SIR final to 2027",
  BASE + J("#s3", 4200), [{"click": "#rail button[data-to='5']"}, {"wait": 2800}, {"click": "#rail button[data-to='6']"}, {"wait": 2600}], max_mb=10)
S("up-nav-files-169", "169", "Menu click 'Files': the s1d logo spins in as a transition and opens the file table",
  BASE + J("#s1", 3800), [{"click": "header.mast nav a[href='#files']"}, {"wait": 2800}])
S("up-nav-method-45", "45", "Menu click 'Method': logo transition to how the rolls were read",
  BASE + J("#s3", 4000), [{"click": "header.mast nav a[href='#method']"}, {"wait": 2800}])
S("up-nav-download-phone", "phone", "Phone: Download button, logo transition, back to the cover with the download list",
  BASE + J("#s4", 4000), [{"click": "header.mast nav a.dl"}, {"wait": 3000}])

# flythroughs
S("up-flythrough-slow-169", "169", "Slow scroll through the whole story: cover, basics, 2024, one part, SIR draft, SIR final, 2027, files",
  BASE + [{"wait": 3500}], [{"scroll": "#s6", "dur": 8000}, {"wait": 1500}], fps=12, max_mb=15)
S("up-flythrough-fast-11", "11", "Fast scroll from the cover to the files grid",
  BASE + [{"wait": 3500}], [{"scroll": "#s6", "dur": 3500}, {"wait": 1800}])
S("up-s1-s5-rolls-45", "45", "Four rolls in one scroll: 2024, SIR draft, SIR final, 2027 draft",
  BASE + J("#s1", 3800), [{"scroll": "#s5", "dur": 5000}, {"wait": 1800}], max_mb=12)
S("up-flythrough-phone", "phone", "Phone: scroll through the stops from the 2024 roll to the files",
  BASE + J("#s1", 3800), [{"scroll": "#s6", "dur": 6000}, {"wait": 1200}], fps=12, max_mb=15)

DROP = {"up-s0-highlighter-clip-11", "up-s4-s5-roll2027-phone"}   # rejected in QC: mostly static / near-duplicate
shots = [s for s in shots if s["name"] not in DROP]
names = [s["name"] for s in shots]
assert len(names) == len(set(names)), "duplicate names"
json.dump(shots, open(__file__.rsplit("/", 1)[0] + "/up-eci.json", "w"), indent=1)
from collections import Counter
print(len(shots), Counter(s["name"].rsplit("-", 1)[1] for s in shots))
