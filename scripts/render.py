#!/usr/bin/env python3
"""Render the nullptrz profile artwork into assets/*.svg.

Runs in GitHub Actions (.github/workflows/render.yml) every few hours so the
stats in the hero card stay fresh. Needs: pillow, fonttools, brotli and the
@fontsource/jetbrains-mono + @fontsource/caveat npm packages for the fonts.
"""
import base64, colorsys, datetime as dt, html, io, json, os, urllib.request
from pathlib import Path

USER = "nullptrz"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
FONTS = ROOT / "node_modules" / "@fontsource"
W = 985

DARK = dict(bg="#0d1117", panel="#161b22", border="#30363d", text="#e6edf3", muted="#8b949e",
            dim="#484f58", key="#ffa657", val="#a5d6ff", green="#7ee787", red="#ff7b72",
            purple="#d2a8ff", blue="#79c0ff", yellow="#e3b341", pink="#f778ba", tint="22")
LIGHT = dict(bg="#ffffff", panel="#f6f8fa", border="#d0d7de", text="#1f2328", muted="#57606a",
             dim="#afb8c1", key="#953800", val="#0a3069", green="#116329", red="#cf222e",
             purple="#8250df", blue="#0550ae", yellow="#9a6700", pink="#bf3989", tint="18")
PAPER = dict(paper="#fbf5e9", grid="#ece3cf", ink="#2d2a26", soft="#6f6559", accent="#b4541c",
             tape="#e8d9b0", stamp="#c0392b")


# ── helpers ────────────────────────────────────────────────────────────────
def esc(s):
    return html.escape(str(s), quote=True)


def font_face(family, file, text, weight=400):
    """Embed a subset of a woff2 font (only the glyphs we use) as a data URI."""
    path = FONTS / file
    if not path.exists():
        return ""
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
        font = TTFont(str(path))
        opts = subset.Options()
        opts.flavor = "woff2"
        sub = subset.Subsetter(opts)
        sub.populate(text=text)
        sub.subset(font)
        buf = io.BytesIO()
        font.flavor = "woff2"
        font.save(buf)
        data = buf.getvalue()
    except Exception:
        data = path.read_bytes()
    b64 = base64.b64encode(data).decode()
    return ("@font-face{font-family:'%s';font-weight:%d;"
            "src:url(data:font/woff2;base64,%s) format('woff2');}" % (family, weight, b64))


def svg(width, height, body, title, hand=False):
    import re
    chars = "".join(sorted(set(html.unescape("".join(re.findall(r">([^<>]+)<", body))))))
    if not chars.strip():
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
                'role="img" aria-label="%s"><title>%s</title>%s</svg>'
                % (width, height, width, height, esc(title), esc(title), body))
    css = font_face("JBM", "jetbrains-mono/files/jetbrains-mono-latin-400-normal.woff2", chars)
    css += font_face("JBM", "jetbrains-mono/files/jetbrains-mono-latin-700-normal.woff2", chars, 700)
    if hand:
        css += font_face("Hand", "caveat/files/caveat-latin-700-normal.woff2", chars, 700)
    css += (".m{font-family:'JBM',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}"
            ".h{font-family:'Hand','Segoe Print','Bradley Hand',cursive;font-weight:700}"
            ".b{font-weight:700}")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
            'role="img" aria-label="%s"><title>%s</title><style>%s</style>%s</svg>'
            % (width, height, width, height, esc(title), esc(title), css, body))


def window(p, h, title, body, cid):
    """A terminal window frame with traffic lights."""
    return f'''<defs><clipPath id="{cid}"><rect x="0.5" y="0.5" width="{W-1}" height="{h-1}" rx="12"/></clipPath></defs>
<rect x="0.5" y="0.5" width="{W-1}" height="{h-1}" rx="12" fill="{p['bg']}"/>
<g clip-path="url(#{cid})"><rect width="{W}" height="38" fill="{p['panel']}"/></g>
<line x1="0" y1="38.5" x2="{W}" y2="38.5" stroke="{p['border']}"/>
<rect x="0.5" y="0.5" width="{W-1}" height="{h-1}" rx="12" fill="none" stroke="{p['border']}"/>
<circle cx="22" cy="19.5" r="6" fill="#ff5f57"/><circle cx="42" cy="19.5" r="6" fill="#febc2e"/><circle cx="62" cy="19.5" r="6" fill="#28c840"/>
<text x="{W/2}" y="24" text-anchor="middle" class="m" font-size="12.5" fill="{p['muted']}">{esc(title)}</text>
{body}'''


def write(name, content):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(content, encoding="utf-8")
    print("wrote", name, len(content) // 1024, "KB")


# ── data ───────────────────────────────────────────────────────────────────
def fetch_stats():
    stats = dict(created="2018-01-20T00:00:00Z", repos=11, stars=5, followers=18,
                 contributed=2, contributions=9800, days=sample_days())
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return stats
    query = """query($login:String!){user(login:$login){createdAt followers{totalCount}
      repositories(ownerAffiliations:OWNER,privacy:PUBLIC,first:100){totalCount nodes{stargazerCount}}
      repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,REPOSITORY,ISSUE]){totalCount}
      contributionsCollection{contributionCalendar{totalContributions
        weeks{contributionDays{contributionCount}}}}}}"""
    req = urllib.request.Request("https://api.github.com/graphql",
                                 data=json.dumps({"query": query, "variables": {"login": USER}}).encode(),
                                 headers={"Authorization": "bearer " + token,
                                          "Content-Type": "application/json"})
    try:
        u = json.load(urllib.request.urlopen(req, timeout=30))["data"]["user"]
        stats.update(created=u["createdAt"], followers=u["followers"]["totalCount"],
                     repos=u["repositories"]["totalCount"],
                     stars=sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
                     contributed=u["repositoriesContributedTo"]["totalCount"],
                     contributions=u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
                     days=[d["contributionCount"] for w in u["contributionsCollection"]["contributionCalendar"]["weeks"]
                           for d in w["contributionDays"]])
    except Exception as e:
        print("stats fallback:", e)
    return stats


def sample_days():
    """Offline stand-in for the contribution calendar (used without a token)."""
    import math, random
    rnd = random.Random(3)
    return [int(max(0, (8 + 60 * math.exp(-((i - 300) / 28) ** 2) + 18 * math.exp(-((i - 150) / 14) ** 2))
                    * rnd.uniform(0.2, 1.6) - (12 if rnd.random() < .2 else 0))) for i in range(371)]


def uptime(created):
    start = dt.date.fromisoformat(created[:10])
    today = dt.date.today()
    months = (today.year - start.year) * 12 + today.month - start.month
    if today.day < start.day:
        months -= 1
    anchor_y, anchor_m = start.year + (start.month - 1 + months) // 12, (start.month - 1 + months) % 12 + 1
    days = (today - dt.date(anchor_y, anchor_m, min(start.day, 28))).days
    y, m = divmod(months, 12)
    return f"{y} years, {m} months, {days} days"


def load_avatar():
    from PIL import Image
    local = os.environ.get("AVATAR")
    if local:
        return Image.open(local).convert("RGB")
    raw = urllib.request.urlopen(f"https://github.com/{USER}.png?size=400", timeout=30).read()
    return Image.open(io.BytesIO(raw)).convert("RGB")


# ── hero: ascii portrait + neofetch ────────────────────────────────────────
RAMP = " .'\x60^,:;Il!i~+_-?][}{1)(|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
COLS, ROWS, CW, LH = 64, 40, 6.0, 12.0


def portrait(p, dark):
    from PIL import Image, ImageEnhance, ImageOps
    im = load_avatar()
    w, h = im.size
    im = im.crop((int(w * 0.22), 0, int(w * 0.78), int(h * 0.70)))   # head and shoulders
    im = ImageEnhance.Contrast(im).enhance(1.45)
    small = im.resize((COLS, ROWS), Image.LANCZOS)
    gray = ImageOps.autocontrast(ImageOps.grayscale(small), cutoff=1)
    tinted = Image.new("RGB", small.size)
    for y in range(ROWS):
        for x in range(COLS):
            r, g, b = (c / 255 for c in small.getpixel((x, y)))
            hh, ss, vv = colorsys.rgb_to_hsv(r, g, b)
            vv = 0.40 + 0.60 * vv if dark else 0.08 + 0.50 * vv
            r, g, b = colorsys.hsv_to_rgb(hh, min(1, ss * 1.3), vv)
            tinted.putpixel((x, y), (int(r * 255), int(g * 255), int(b * 255)))
    q = tinted.quantize(24, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: 24 * 3]
    css = "".join(".p%d{fill:#%02x%02x%02x}" % (i, *pal[i * 3: i * 3 + 3]) for i in range(24))
    rows = []
    for y in range(ROWS):
        spans, run, cur = [], "", None
        for x in range(COLS):
            v = gray.getpixel((x, y)) / 255
            ch = " " if v < 0.06 else RAMP[min(len(RAMP) - 1, int((0.12 + 0.88 * v) * (len(RAMP) - 1)))]
            c = q.getpixel((x, y))
            if c != cur and run:
                spans.append(f'<tspan class="p{cur}">{esc(run)}</tspan>')
                run = ""
            cur = c
            run += ch
        spans.append(f'<tspan class="p{cur}">{esc(run)}</tspan>')
        rows.append(f'<text x="28" y="{66 + y * LH:.0f}" xml:space="preserve">{"".join(spans)}</text>')
    return f'<style>{css}</style><g class="m" font-size="10">{"".join(rows)}</g>'


def hero(p, dark, s):
    x0, y0, lh, width = 432, 70, 20.6, 62
    lines = []

    def kv(k, v, kc="key", vc="val"):
        dots = width - len(k) - len(str(v)) - 6
        lines.append([(". ", "dim"), (k, kc), (": ", "muted"), ("." * max(dots, 2) + " ", "dim"), (v, vc)])

    def header(t):
        lines.append([(t + " ", "text"), ("─" * (width - len(t) - 1), "dim")])

    header(f"ali@{USER}")
    kv("OS", "Arch Linux, WSL2, Windows")
    kv("Uptime", uptime(s["created"]))
    kv("Host", "Seastack, Maldives")
    kv("Kernel", "Software & AI Engineer")
    kv("Research", "PhD · verified AI modernisation")
    kv("Workflow", "fully agentic · zero token waste")
    lines.append([])
    kv("Languages.Programming", "C#, TypeScript, Dart, Elixir")
    kv("Languages.Frameworks", ".NET, SvelteKit, Flutter")
    kv("Languages.Real", "English, Dhivehi")
    lines.append([])
    kv("Motto", "build products that people love", vc="green")
    lines.append([])
    header("- Contact")
    kv("Web", "ahusun.dev")
    kv("GitHub", "@nullptrz · @seastackmv")
    kv("X", "@nullptrz")
    lines.append([])
    header("- GitHub Stats")
    a = f"{s['repos']} {{Contributed: {s['contributed']}}}"
    b = f"{s['stars']}"
    lines.append([(". ", "dim"), ("Repos", "key"), (": ", "muted"), ("." * (29 - len(a) - 9) + " ", "dim"),
                  (a, "val"), (" | ", "muted"), ("Stars", "key"), (": ", "muted"),
                  ("." * (width - 29 - len(b) - 11) + " ", "dim"), (b, "val")])
    c = f"{s['contributions']:,}"
    d = f"{s['followers']}"
    lines.append([(". ", "dim"), ("Contribs", "key"), (": ", "muted"), ("." * (29 - len(c) - 12) + " ", "dim"),
                  (c, "val"), (" | ", "muted"), ("Followers", "key"), (": ", "muted"),
                  ("." * (width - 29 - len(d) - 15) + " ", "dim"), (d, "val")])
    out = []
    for i, ln in enumerate(lines):
        spans = "".join(f'<tspan fill="{p[c]}">{esc(t)}</tspan>' for t, c in ln)
        out.append(f'<text x="{x0}" y="{y0 + i * lh:.1f}" xml:space="preserve">{spans}</text>')
    h = 66 + ROWS * LH + 14
    body = portrait(p, dark) + f'<g class="m" font-size="14">{"".join(out)}</g>'
    return svg(W, int(h), window(p, h, f"{USER}@seastack: ~ — neofetch", body, "hw"),
               "Ali Ahsan Saeed — neofetch-style profile card")


# ── now: taped paper note ──────────────────────────────────────────────────
def now():
    k, h = PAPER, 250
    items = [("shipping", "Seastack's foundation libraries for .NET and TypeScript"),
             ("researching", "a PhD on proving AI rewrites of legacy code correct"),
             ("practising", "fully agentic development: more product, fewer tokens"),
             ("building", "products that people love, from the Maldives")]
    rows = ""
    for i, (verb, rest) in enumerate(items):
        y = 116 + i * 30
        rows += (f'<path d="M58 {y-5} l8 0 m-3 -4 l4 4 l-4 4" stroke="{k["accent"]}" stroke-width="2" fill="none" stroke-linecap="round"/>'
                 f'<text x="78" y="{y}" class="m" font-size="15" fill="{k["ink"]}"><tspan class="b">{verb}</tspan> {esc(rest)}</text>')
    body = f'''<defs><filter id="sh" x="-5%" y="-5%" width="110%" height="120%"><feDropShadow dx="0" dy="3" stdDeviation="4" flood-opacity=".28"/></filter></defs>
<g transform="rotate(-0.6 492 125)">
<rect x="24" y="22" width="{W-48}" height="{h-44}" rx="4" fill="{k['paper']}" filter="url(#sh)"/>
<rect x="24" y="22" width="6" height="{h-44}" fill="{k['accent']}" opacity=".85"/>
<text x="54" y="72" class="h" font-size="38" fill="{k['ink']}">currently</text>
<path d="M54 82 q40 -6 80 0 t80 0" stroke="{k['accent']}" stroke-width="2.5" fill="none" stroke-linecap="round"/>
{rows}
<g transform="translate(838 128) rotate(-14)">
<circle r="58" fill="none" stroke="{k['stamp']}" stroke-width="3" opacity=".8"/>
<circle r="49" fill="none" stroke="{k['stamp']}" stroke-width="1.2" opacity=".8"/>
<text y="-8" text-anchor="middle" class="m b" font-size="15" fill="{k['stamp']}" opacity=".85">SHIPPING</text>
<text y="14" text-anchor="middle" class="m" font-size="11" fill="{k['stamp']}" opacity=".85">since 2018</text>
<text y="31" text-anchor="middle" class="m" font-size="10" fill="{k['stamp']}" opacity=".85">★ MV ★</text>
</g></g>
<rect x="60" y="8" width="110" height="30" fill="{k['tape']}" opacity=".85" transform="rotate(-6 115 23)"/>
<rect x="{W-170}" y="8" width="110" height="30" fill="{k['tape']}" opacity=".85" transform="rotate(5 {W-115} 23)"/>'''
    return svg(W, h, body, "Currently: shipping, researching, building", hand=True)


# ── agentic pipeline ───────────────────────────────────────────────────────
def agentic(p):
    h = 430

    def box(x, y, w, label, color, sub=None, bold=True):
        s = (f'<rect x="{x}" y="{y}" width="{w}" height="44" rx="8" fill="{color}{p["tint"]}" stroke="{color}" stroke-width="1.5"/>'
             f'<text x="{x+w/2}" y="{y+27}" text-anchor="middle" class="m{" b" if bold else ""}" font-size="14" fill="{color}">{esc(label)}</text>')
        if sub:
            s += f'<text x="{x+w/2}" y="{y+66}" text-anchor="middle" class="m" font-size="11.5" fill="{p["muted"]}">{esc(sub)}</text>'
        return s

    def arrow(x1, x2, y):
        return (f'<line x1="{x1}" y1="{y}" x2="{x2-7}" y2="{y}" stroke="{p["dim"]}" stroke-width="2"/>'
                f'<path d="M{x2-9} {y-5} L{x2} {y} L{x2-9} {y+5}z" fill="{p["dim"]}"/>')

    y = 92
    parts = [f'<text x="32" y="70" class="m" font-size="13" fill="{p["muted"]}"># humans own the why · agents own the how · machines check the work</text>',
             box(32, y, 104, "intent", p["key"], "you: why"),
             arrow(136, 166, y + 22),
             box(166, y, 104, "agents", p["purple"], "agents: how"),
             arrow(270, 300, y + 22)]
    gates = [("types", p["blue"]), ("tests", p["green"]), ("sim", p["yellow"]),
             ("mutate", p["red"]), ("proofs", p["pink"])]
    gx = 300
    for name, col in gates:
        parts.append(box(gx, y, 92, name, col, bold=False))
        gx += 100
    parts.append(f'<path d="M300 {y+56} v8 h492 v-8" stroke="{p["dim"]}" fill="none"/>'
                 f'<text x="546" y="{y+82}" text-anchor="middle" class="m" font-size="11.5" fill="{p["muted"]}">machines verify</text>')
    parts.append(arrow(792, 826, y + 22))
    parts.append(box(826, y, 126, "ship ✓", p["green"], "people: love it"))
    # token budget meter
    my = 222
    parts.append(f'<text x="32" y="{my}" class="m" font-size="13" fill="{p["text"]}">context budget</text>')
    for i in range(24):
        col = p["green"] if i < 14 else (p["yellow"] if i < 19 else p["dim"])
        op = "1" if i < 19 else ".5"
        parts.append(f'<rect x="{170 + i*16}" y="{my-12}" width="12" height="14" rx="2" fill="{col}" opacity="{op}"/>')
    parts.append(f'<text x="566" y="{my}" class="m" font-size="12.5" fill="{p["muted"]}">every token should buy signal</text>')
    rules = [("context is a budget", "lean prompts, tight scopes, no re-reading the world"),
             ("agents propose, machines verify", "the gate is evidence, not vibes"),
             ("deterministic rails", "durable workflows, idempotent effects, replays"),
             ("small diffs, hard gates", "reviewable in minutes, not hours"),
             ("humans own the why", "intent and taste stay with people")]
    cols = [p["key"], p["purple"], p["blue"], p["green"], p["pink"]]
    for i, (a, b) in enumerate(rules):
        ry = 270 + i * 30
        parts.append(f'<text x="32" y="{ry}" class="m" font-size="14">'
                     f'<tspan fill="{cols[i]}" class="b">0{i+1}</tspan><tspan fill="{p["text"]}" dx="14">{esc(a)}</tspan></text>'
                     f'<text x="372" y="{ry}" class="m" font-size="14" fill="{p["muted"]}">{esc(b)}</text>')
    parts.append(f'<text x="{W-32}" y="{h-18}" text-anchor="end" class="m" font-size="12" fill="{p["dim"]}">// agency &gt; intelligence</text>')
    return svg(W, h, window(p, h, "~/agentic — pipeline.sh", "".join(parts), "aw"),
               "Fully agentic engineering pipeline")


# ── seastack: periodic table of libraries ──────────────────────────────────
LIBS = [
    ("runtime", "blue", [("Wf", "Workflows", "durable workflows"), ("Re", "Reliability", "outbox · leases"),
                         ("Sv", "Supervision", "OTP-style trees"), ("Fr", "FlightRecorder", "wait-free rings")]),
    ("correctness", "green", [("Si", "Simulation", "deterministic sim"), ("Mu", "Mutator", "IL mutation tests"),
                              ("Dg", "Diagnostics", "SARIF · ANSI")]),
    ("data & access", "purple", [("Sq", "Sql", "injection-safe SQL"), ("Ru", "Rules", "CEL-like engine"),
                                 ("Au", "Auth", "Cedar + ReBAC"), ("Va", "Values", "typed wire codec")]),
    ("frontend & tools", "key", [("Ui", "ui-svelte", "Svelte 5 kit"), ("Tf", "tideform", "forms & wizards"),
                                 ("Sk", "stk", "Flutter CLI"), ("Ef", "efaas-react", "national SSO")]),
]


def seastack(p):
    tw, th, gap, x0, y0 = 108, 112, 10, 33, 96
    h = y0 + 2 * th + gap + 66
    parts = []
    lx = 32
    for name, col, _ in LIBS:
        c = p[col]
        parts.append(f'<rect x="{lx}" y="56" width="12" height="12" rx="3" fill="{c}"/>'
                     f'<text x="{lx+20}" y="66.5" class="m" font-size="12.5" fill="{p["text"]}">{esc(name)}</text>')
        lx += 40 + len(name) * 7.6
    tiles = [(t, col) for _, col, items in LIBS for t in items]
    order = tiles[:7] + [None] + tiles[7:]
    n = 0
    for idx, item in enumerate(order):
        x = x0 + (idx % 8) * (tw + gap)
        y = y0 + (idx // 8) * (th + gap)
        if item is None:
            parts.append(f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="8" fill="none" stroke="{p["dim"]}" stroke-dasharray="4 4"/>'
                         f'<text x="{x+10}" y="{y+20}" class="m" font-size="10.5" fill="{p["muted"]}">#</text>'
                         f'<text x="{x+10}" y="{y+56}" class="m b" font-size="26" fill="{p["muted"]}">Sy</text>'
                         f'<text x="{x+10}" y="{y+78}" class="m" font-size="11" fill="{p["muted"]}">Seastack.Name</text>'
                         f'<text x="{x+10}" y="{y+96}" class="m" font-size="9.5" fill="{p["dim"]}">what it does</text>')
            continue
        n += 1
        (sym, name, desc), col = item
        c = p[col]
        parts.append(f'<rect x="{x}" y="{y}" width="{tw}" height="{th}" rx="8" fill="{c}{p["tint"]}" stroke="{c}" stroke-width="1.3"/>'
                     f'<text x="{x+10}" y="{y+20}" class="m" font-size="10.5" fill="{c}">{n}</text>'
                     f'<text x="{x+10}" y="{y+56}" class="m b" font-size="28" fill="{c}">{sym}</text>'
                     f'<text x="{x+10}" y="{y+78}" class="m" font-size="{11 if len(name) < 13 else 9.6}" fill="{p["text"]}">{esc(name)}</text>'
                     f'<text x="{x+10}" y="{y+96}" class="m" font-size="8.8" fill="{p["muted"]}">{esc(desc)}</text>')
    parts.append(f'<text x="32" y="{h-22}" class="m" font-size="12.5" fill="{p["muted"]}">15 libraries · .NET + TypeScript · '
                 f'<tspan fill="{p["text"]}">github.com/seastackmv</tspan> · private for now</text>')
    return svg(W, h, window(p, h, "~/seastack — periodic table of libraries", "".join(parts), "sw"),
               "Seastack foundation libraries")


# ── research: graph-paper sketch (deliberately high level) ─────────────────
def research():
    k, h = PAPER, 360
    split = 640
    code_old = [44, 30, 52, 22, 40, 34, 48]
    code_new = [36, 50, 28, 44, 32, 46, 24]
    old = "".join(f'<line x1="70" y1="{150+i*16}" x2="{70+wid*1.6:.0f}" y2="{150+i*16}" stroke="{k["soft"]}" stroke-width="3" stroke-linecap="round" stroke-dasharray="{6 if i%3 else 2} 5"/>' for i, wid in enumerate(code_old))
    new = "".join(f'<line x1="{430}" y1="{150+i*16}" x2="{430+wid*1.6:.0f}" y2="{150+i*16}" stroke="{k["accent"]}" stroke-width="3" stroke-linecap="round"/>' for i, wid in enumerate(code_new))
    qs = [("A", "What did the old system promise?", "nobody ever wrote it down"),
          ("B", "Did the rewrite keep that promise?", "every caller, every edge case"),
          ("C", "Can we prove it, not just test it?", "machine-checked, human-readable")]
    qy = ""
    for i, (l, q, n) in enumerate(qs):
        y = 108 + i * 72
        qy += (f'<circle cx="{split+34}" cy="{y-5}" r="12" fill="none" stroke="{k["accent"]}" stroke-width="1.6"/>'
               f'<text x="{split+34}" y="{y}" text-anchor="middle" class="m" font-size="12" fill="{k["accent"]}">{l}</text>'
               f'<text x="{split+56}" y="{y}" class="m b" font-size="13" fill="{k["ink"]}">{esc(q)}</text>'
               f'<text x="{split+56}" y="{y+22}" class="h" font-size="19" fill="{k["accent"]}">{esc(n)}</text>')
        if i < 2:
            qy += f'<line x1="{split+24}" y1="{y+40}" x2="{W-30}" y2="{y+40}" stroke="{k["grid"]}" stroke-width="1.5"/>'
    body = f'''<defs><pattern id="g" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0H0V16" fill="none" stroke="{k['grid']}" stroke-width="1"/></pattern>
<marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{k['accent']}"/></marker></defs>
<rect x="0.5" y="0.5" width="{W-1}" height="{h-1}" rx="10" fill="{k['paper']}" stroke="{k['grid']}"/>
<rect x="1" y="1" width="{split-1}" height="{h-2}" rx="10" fill="url(#g)"/>
<line x1="{split}" y1="0" x2="{split}" y2="{h}" stroke="{k['soft']}" stroke-width="1.2" opacity=".5"/>
<text x="34" y="46" class="m b" font-size="12" letter-spacing="2" fill="{k['soft']}">PHD RESEARCH · IN PROGRESS</text>
<rect x="52" y="122" width="170" height="134" rx="6" fill="{k['paper']}" stroke="{k['ink']}" stroke-width="2"/>
<text x="137" y="112" text-anchor="middle" class="m b" font-size="13" fill="{k['ink']}">legacy system</text>
{old}
<rect x="412" y="122" width="170" height="134" rx="6" fill="{k['paper']}" stroke="{k['accent']}" stroke-width="2"/>
<text x="497" y="112" text-anchor="middle" class="m b" font-size="13" fill="{k['accent']}">agent rewrite</text>
{new}
<path d="M226 150 C 290 96, 346 96, 406 150" stroke="{k['accent']}" stroke-width="2" fill="none" stroke-dasharray="7 6" marker-end="url(#ah)"/>
<text x="316" y="92" text-anchor="middle" class="h" font-size="20" fill="{k['accent']}">rewritten in minutes</text>
<text x="317" y="205" text-anchor="middle" class="m b" font-size="34" fill="{k['ink']}">≟</text>
<text x="137" y="284" text-anchor="middle" class="h" font-size="18" fill="{k['soft']}">no spec · no docs · decades old</text>
<text x="34" y="326" class="m" font-size="14" fill="{k['ink']}">internals may change. behaviour is conserved. <tspan class="b" fill="{k['accent']}">Δ = 0</tspan></text>
<text x="{split+24}" y="54" class="m b" font-size="12" letter-spacing="2" fill="{k['soft']}">THE QUESTIONS</text>
{qy}
<text x="{W-30}" y="{h-22}" text-anchor="end" class="h" font-size="18" fill="{k['soft']}">papers soon →</text>'''
    return svg(W, h, body, "Research: proving AI rewrites of legacy code correct", hand=True)


# ── stack: language chips ──────────────────────────────────────────────────
STACK = [
    ("LANGUAGES", [("C#", "#178600"), ("TypeScript", "#3178c6"), ("Dart", "#00b4ab"), ("Elixir", "#a26fc4"),
                   ("Rust", "#dea584"), ("Swift", "#f05138"), ("Python", "#3572a5")]),
    ("FRAMEWORKS", [(".NET", "#7c5cff"), ("SvelteKit", "#ff3e00"), ("Astro", "#ff5d01"), ("React", "#61dafb"),
                    ("Flutter", "#02569b"), ("Tailwind", "#38bdf8")]),
    ("DATA & CORRECTNESS", [("PostgreSQL", "#336791"), ("Roslyn", "#9b4f96"), ("Cedar", "#e3b341"),
                            ("SARIF", "#8b949e"), ("Mutation testing", "#ff7b72")]),
    ("ENVIRONMENT", [("Arch Linux", "#1793d1"), ("WSL2", "#0078d4"), ("fish", "#4aae47"),
                     ("starship", "#dd0b78"), ("GitHub Actions", "#2088ff"), ("Cloudflare", "#f38020")]),
]


def stack(p):
    cw, pad, top = (W - 64 - 16) / 2, 16, 56
    cells, heights = [], []
    for label, chips in STACK:
        rows, x, row = [], 0, []
        for name, col in chips:
            w = 30 + len(name) * 7.8
            if x + w > cw - 2 * pad and row:
                rows.append(row)
                row, x = [], 0
            row.append((name, col, w))
            x += w + 8
        rows.append(row)
        cells.append((label, rows))
        heights.append(52 + len(rows) * 38)
    ch = max(heights)
    h = top + 2 * ch + 16 + 46
    parts = []
    for i, (label, rows) in enumerate(cells):
        cx = 32 + (i % 2) * (cw + 16)
        cy = top + (i // 2) * (ch + 16)
        parts.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="8" fill="{p["panel"]}" stroke="{p["border"]}"/>'
                     f'<text x="{cx + cw/2}" y="{cy+30}" text-anchor="middle" class="m b" font-size="12.5" letter-spacing="2.5" fill="{p["text"]}">{esc(label)}</text>')
        for r, row in enumerate(rows):
            total = sum(w for _, _, w in row) + 8 * (len(row) - 1)
            x = cx + (cw - total) / 2
            y = cy + 46 + r * 38
            for name, col, w in row:
                parts.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="28" rx="6" fill="{col}{p["tint"]}" stroke="{col}" stroke-opacity=".55"/>'
                             f'<circle cx="{x+13:.1f}" cy="{y+14}" r="4.5" fill="{col}"/>'
                             f'<text x="{x+23:.1f}" y="{y+18.5}" class="m" font-size="13" fill="{p["text"]}">{esc(name)}</text>')
                x += w + 8
    parts.append(f'<text x="{W/2}" y="{h-20}" text-anchor="middle" class="m" font-size="12.5" fill="{p["muted"]}">tools are instruments · people loving the product is the objective</text>')
    return svg(W, int(h), window(p, h, "~/stack — ls --color", "".join(parts), "kw"), "Tech stack")


# ── divider: fading hairline with a small motif ────────────────────────────
def divider():
    h, c = 30, W / 2
    body = (f'<defs><linearGradient id="hl" x1="0" x2="1">'
            f'<stop offset="0" stop-color="#d2a8ff" stop-opacity="0"/><stop offset=".3" stop-color="#d2a8ff"/>'
            f'<stop offset=".5" stop-color="#79c0ff"/><stop offset=".7" stop-color="#7ee787"/>'
            f'<stop offset="1" stop-color="#7ee787" stop-opacity="0"/></linearGradient></defs>'
            f'<line x1="40" y1="15" x2="{c-34}" y2="15" stroke="url(#hl)" stroke-width="1.2"/>'
            f'<line x1="{c+34}" y1="15" x2="{W-40}" y2="15" stroke="url(#hl)" stroke-width="1.2"/>'
            f'<path d="M{c} 7 L{c+8} 15 L{c} 23 L{c-8} 15z" fill="none" stroke="#79c0ff" stroke-width="1.4"/>'
            f'<path d="M{c} 11 L{c+4} 15 L{c} 19 L{c-4} 15z" fill="#79c0ff"/>'
            f'<circle cx="{c-22}" cy="15" r="2.2" fill="#d2a8ff"/><circle cx="{c+22}" cy="15" r="2.2" fill="#7ee787"/>')
    return svg(W, h, body, "divider")


# ── banner: night ocean + waveform of the last year of contributions ───────
def banner(days):
    import math, random
    h, horizon = 300, 214
    rnd = random.Random(7)
    stars = "".join(f'<circle cx="{rnd.uniform(0, W):.1f}" cy="{rnd.uniform(6, 170):.1f}" r="{rnd.choice([0.6, 0.8, 1.1, 1.4])}" '
                    f'fill="#e6edf3" opacity="{rnd.uniform(.25, .9):.2f}"/>' for _ in range(120))
    n = len(days)
    step = (W - 60) / max(n, 1)
    peak = max(max(days), 1)
    bars = refl = ""
    for i, v in enumerate(days):
        x = 30 + i * step
        hgt = 3 + 74 * (math.log1p(v) / math.log1p(peak))
        bars += f'<rect x="{x:.1f}" y="{horizon - hgt:.1f}" width="{step*0.62:.2f}" height="{hgt:.1f}" rx="0.8"/>'
        refl += f'<rect x="{x:.1f}" y="{horizon + 3}" width="{step*0.62:.2f}" height="{hgt*0.45:.1f}" rx="0.8"/>'
    body = f'''<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#03060f"/><stop offset=".68" stop-color="#0a1a33"/><stop offset="1" stop-color="#061226"/></linearGradient>
<linearGradient id="wave" x1="30" x2="{W-30}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#d2a8ff"/><stop offset=".35" stop-color="#79c0ff"/><stop offset=".65" stop-color="#56d4dd"/><stop offset=".85" stop-color="#7ee787"/><stop offset="1" stop-color="#ffa657"/></linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<mask id="rm"><rect x="0" y="{horizon}" width="{W}" height="{h-horizon}" fill="url(#fade)"/></mask>
<radialGradient id="moon" cx=".5" cy=".5" r=".5"><stop offset=".55" stop-color="#f2efe4"/><stop offset=".62" stop-color="#f2efe4" stop-opacity=".25"/><stop offset="1" stop-color="#f2efe4" stop-opacity="0"/></radialGradient>
<clipPath id="bc"><rect width="{W}" height="{h}" rx="12"/></clipPath></defs>
<g clip-path="url(#bc)">
<rect width="{W}" height="{h}" fill="url(#sky)"/>
{stars}
<circle cx="{W-110}" cy="62" r="46" fill="url(#moon)"/>
<rect x="0" y="{horizon}" width="{W}" height="{h-horizon}" fill="#061226" opacity=".9"/>
<g fill="url(#wave)">{bars}</g>
<g fill="url(#wave)" mask="url(#rm)">{refl}</g>
<line x1="0" y1="{horizon+1.5}" x2="{W}" y2="{horizon+1.5}" stroke="#79c0ff" stroke-opacity=".35"/>
<text x="{W/2}" y="92" text-anchor="middle" class="m b" font-size="40" letter-spacing="9" fill="#e6edf3">ALI AHSAN SAEED</text>
<text x="{W/2}" y="124" text-anchor="middle" class="m" font-size="14" letter-spacing="3" fill="#8b949e">software · agentic systems · verification research</text>
<text x="{W-24}" y="{h-16}" text-anchor="end" class="m" font-size="10.5" fill="#8b949e">{n} days of contributions · redrawn every 6h</text>
<text x="24" y="{h-16}" class="m" font-size="10.5" fill="#8b949e">built in the maldives</text>
</g>'''
    return svg(W, h, body, "Ali Ahsan Saeed: a waveform of the last year of contributions")


# ── link chips ─────────────────────────────────────────────────────────────
ICONS = {
    "web": '<circle cx="18" cy="18" r="7.5" fill="none" stroke="{c}" stroke-width="1.6"/><ellipse cx="18" cy="18" rx="3.2" ry="7.5" fill="none" stroke="{c}" stroke-width="1.3"/><line x1="10.5" y1="18" x2="25.5" y2="18" stroke="{c}" stroke-width="1.3"/>',
    "wave": '<path d="M9 15 q2.25 -3 4.5 0 t4.5 0 t4.5 0 t4.5 0 M9 21 q2.25 -3 4.5 0 t4.5 0 t4.5 0 t4.5 0" fill="none" stroke="{c}" stroke-width="1.7" stroke-linecap="round"/>',
    "x": '<path d="M11 11 L25 25 M25 11 L11 25" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "camera": '<rect x="9.5" y="13" width="17" height="12" rx="2.5" fill="none" stroke="{c}" stroke-width="1.6"/><circle cx="18" cy="19" r="3.4" fill="none" stroke="{c}" stroke-width="1.6"/><rect x="14" y="10.5" width="8" height="3" rx="1" fill="{c}"/>',
}
CHIPS = [("web", "ahusun.dev", "#79c0ff"), ("wave", "seastack", "#56d4dd"),
         ("x", "@nullptrz", "#e6edf3"), ("camera", "maldives", "#ffa657")]


def chip(icon, label, color):
    w = int(52 + len(label) * 8.4)
    body = (f'<rect x="0.5" y="0.5" width="{w-1}" height="35" rx="10" fill="#161b22" stroke="#30363d"/>'
            f'<rect x="4" y="4" width="28" height="28" rx="7" fill="{color}22"/>'
            + ICONS[icon].replace("{c}", color) +
            f'<text x="42" y="23" class="m" font-size="14" fill="#e6edf3">{esc(label)}</text>')
    return svg(w, 36, body, label)


def main():
    s = fetch_stats()
    print("stats:", {k: v for k, v in s.items() if k != "days"}, "days:", len(s["days"]))
    for mode, pal in (("dark", DARK), ("light", LIGHT)):
        write(f"hero-{mode}.svg", hero(pal, mode == "dark", s))
        write(f"agentic-{mode}.svg", agentic(pal))
        write(f"seastack-{mode}.svg", seastack(pal))
        write(f"stack-{mode}.svg", stack(pal))
    write("banner.svg", banner(s["days"]))
    for icon, label, color in CHIPS:
        write(f"chip-{icon}.svg", chip(icon, label, color))
    write("now.svg", now())
    write("research.svg", research())
    write("divider.svg", divider())


if __name__ == "__main__":
    main()
