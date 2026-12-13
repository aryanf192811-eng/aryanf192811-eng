"""Render every profile card (hero, activity, projects) in noir dark + daylight variants from live GitHub data.
Stdlib only. Run daily by .github/workflows/stats.yml.

Usage: GITHUB_TOKEN=... python scripts/stats.py <login>
       python scripts/stats.py --test
"""
import json, math, os, sys, textwrap, urllib.request
from datetime import date, datetime
from xml.sax.saxutils import escape

SKIP_LANGS = {"HTML", "CSS", "SCSS"}  # markup, not languages

# slug, title, label, description, facts
PROJECTS = [
    ("Aaraksha", "Aaraksha", "SIH 2026 FLAGSHIP",
     "AI travel planning, verified local tourism and offline SOS safety for Northeast India.",
     "145 endpoints · 4 portals"),
    ("LEVO", "LEVO", "LOGISTICS",
     "Fleet and logistics platform with a 9-rule atomic dispatch engine and AI weather-risk scoring.",
     "40+ REST endpoints"),
    ("pay360", "PeoplePay360", "ODOO 2026 · TOP 50 / 857",
     "Explainable HR and payroll engine with database-level contract integrity and a live what-if simulator.",
     "DB-enforced invariants"),
    ("codeverter", "CodeVerter", "LOCAL AI",
     "Converts code across 26 languages on a local LLM. No cloud calls, no API keys.",
     "Ollama · 26 languages"),
    ("groww-it", "Groww-It", "LIVE · GROWW-IT.COM",
     "Studio site for websites, local SEO and Google Ads. Astro on Cloudflare Workers, Playwright-tested.",
     "Astro · Workers"),
    ("clavical", "Clavicle Atlas", "LIVE · 3D",
     "Interactive 3D anatomy from real bilateral CT scans, with surface landmarks and a quiz engine.",
     "Three.js · CT meshes"),
]

THEMES = {  # noir by night, steel and gold by day; T is the active one while rendering
    "dark": dict(bg="#07080a", fg="#ece9e1", mute="#8c8a84", faint="#54534f", line="#1d1f24", cell="#101216",
                 steel="#1a1e25", accent="#f5c518", ink="#f5c518", sky0="#0d1016", sky1="#050506",
                 tl="#0c0e12", tr="#151920", troof="#222731", glass="#0a0b0e", mast="#2a2f38", stars=.12, beam=.32),
    "light": dict(bg="#f5f3ed", fg="#15171b", mute="#5f5d57", faint="#9b988f", line="#dcd8ce", cell="#e6e2d8",
                  steel="#b4bac4", accent="#d9a400", ink="#8a6600", sky0="#f8f6f0", sky1="#ebe7dc",
                  tl="#7d8490", tr="#9aa1ac", troof="#c3c8d0", glass="#4b515c", mast="#7d8490", stars=0, beam=.22),
}
T = THEMES["dark"]
SANS = "Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "'SF Mono','JetBrains Mono',Consolas,Menlo,monospace"
STYLE = ("<style>.f{opacity:0;animation:f .9s cubic-bezier(.2,.7,.2,1) forwards}"
         "@keyframes f{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}"
         ".p{animation:p 2.4s ease-in-out infinite}@keyframes p{50%{opacity:.25}}"
         ".k{animation:k 5s steps(1) infinite}@keyframes k{0%,100%{opacity:1}43%{opacity:.15}47%{opacity:1}71%{opacity:.3}}"
         ".r{opacity:0;animation:r .8s cubic-bezier(.2,.7,.2,1) forwards}@keyframes r{from{opacity:0;transform:translateY(-14px)}to{opacity:1;transform:none}}"
         ".beam{transform-box:view-box;animation:beam 9s ease-in-out infinite alternate}@keyframes beam{from{transform:rotate(-7deg)}to{transform:rotate(9deg)}}"
         "@media (prefers-reduced-motion:reduce){.f,.p,.r,.k,.beam{animation:none;opacity:1}}</style>")
def defs():
    return ('<defs><filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" stitchTiles="stitch"/>'
            '<feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .05 0"/></filter>'
            f'<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{T["sky0"]}"/><stop offset="1" stop-color="{T["sky1"]}"/></linearGradient>'
            f'<linearGradient id="beamg" x1="1" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{T["accent"]}" stop-opacity="{T["beam"]}"/><stop offset="1" stop-color="{T["accent"]}" stop-opacity="0"/></linearGradient>'
            f'<radialGradient id="halo"><stop offset="0" stop-color="{T["accent"]}" stop-opacity=".16"/><stop offset="1" stop-color="{T["accent"]}" stop-opacity="0"/></radialGradient></defs>')


def gql(query, variables):
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": "bearer " + os.environ["GITHUB_TOKEN"]})
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]


def streaks(days):
    """days: [(iso_date, count)] ascending. Today with 0 doesn't break the current streak."""
    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    cur = 0
    for i, (_, c) in enumerate(reversed(days)):
        if c:
            cur += 1
        elif i:
            break
    return cur, longest


def ago(iso, today):
    d = (today - datetime.fromisoformat(iso.replace("Z", "+00:00")).date()).days
    return "today" if d < 1 else f"{d}d ago" if d < 14 else f"{d // 7}w ago" if d < 60 else ""  # stale dates read as abandoned; hide them


def collect(login):
    cal = "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}"
    repos = " ".join(f'r{i}:repository(owner:$u,name:"{p[0]}"){{pushedAt primaryLanguage{{name color}} defaultBranchRef{{target{{... on Commit{{history{{totalCount}}}}}}}}}}' for i, p in enumerate(PROJECTS))
    d = gql(f"""query($u:String!){{{repos} user(login:$u){{contributionsCollection{{contributionYears {cal}}}
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){{totalCount nodes{{languages(first:10,orderBy:{{field:SIZE,direction:DESC}}){{edges{{size node{{name color}}}}}}}}}}}}}}""", {"u": login})
    u = d["user"]
    total, alldays = 0, {}
    for y in u["contributionsCollection"]["contributionYears"]:
        cc = gql(f"query($u:String!,$a:DateTime,$b:DateTime){{user(login:$u){{contributionsCollection(from:$a,to:$b){{{cal}}}}}}}",
                 {"u": login, "a": f"{y}-01-01T00:00:00Z", "b": f"{y}-12-31T23:59:59Z"})["user"]["contributionsCollection"]["contributionCalendar"]
        total += cc["totalContributions"]
        for w in cc["weeks"]:
            for day in w["contributionDays"]:
                alldays[day["date"]] = day["contributionCount"]
    today = date.today()
    cur, longest = streaks(sorted((k, v) for k, v in alldays.items() if k <= today.isoformat()))
    langs = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n not in SKIP_LANGS:
                langs[n] = (langs.get(n, (0,))[0] + e["size"], e["node"]["color"] or "#888")
    year = u["contributionsCollection"]["contributionCalendar"]
    weeks = [[(x["date"], x["contributionCount"]) for x in w["contributionDays"]] for w in year["weeks"]]
    projects = []
    for i, p in enumerate(PROJECTS):
        r = d[f"r{i}"] or {}
        lang = r.get("primaryLanguage") or {"name": "", "color": "#888"}
        projects.append(dict(slug=p[0], title=p[1], label=p[2], desc=p[3], facts=p[4],
                             lang=lang["name"], color=lang["color"] or "#888",
                             updated=ago(r["pushedAt"], today) if r.get("pushedAt") else "",
                             commits=((r.get("defaultBranchRef") or {}).get("target") or {}).get("history", {}).get("totalCount", 0)))
    return dict(total=total, year=year["totalContributions"], cur=cur, longest=longest,
                repos=u["repositories"]["totalCount"], weeks=weeks, langs=langs, projects=projects, today=today)


def frame(w, h, body, rx=14):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{SANS}">{STYLE}{defs()}'
            f'<clipPath id="clip"><rect width="{w}" height="{h}" rx="{rx}"/></clipPath><g clip-path="url(#clip)">'
            f'<rect width="{w}" height="{h}" fill="url(#sky)"/>{body}<rect width="{w}" height="{h}" filter="url(#grain)"/></g>'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="{rx}" fill="none" stroke="{T["line"]}"/></svg>')


def label(x, y, text, anchor="start", fill=None, size=10.5):
    return (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="{size}" letter-spacing="1.6" '
            f'fill="{fill or T["mute"]}" text-anchor="{anchor}">{escape(text)}</text>')


def mix(a, b, f):
    """Blend hex colors a->b by f in [0,1]."""
    pa, pb = (int(a[i:i+2], 16) for i in (1, 3, 5)), (int(b[i:i+2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(pa, pb))


def iso(ox, oy, c):
    """Isometric projector: u runs up-right, v runs down-right, z is height in px."""
    return lambda u, v, z=0: f"{ox + (u + v) * c:.1f},{oy + (v - u) * c / 2 - z:.1f}"


def quad(P, a, b, cc, d, fill, extra=""):
    return f'<polygon points="{P(*a)} {P(*b)} {P(*cc)} {P(*d)}" fill="{fill}"{extra}/>'


def skyline(weeks, ox, oy, c, maxh):
    """The contribution calendar as a night city: one tower per day, rooftops lit by activity."""
    P = iso(ox, oy, c)
    peak = max((n for w in weeks for _, n in w), default=1) or 1
    cells = []
    for wi, w in enumerate(weeks):
        dow0 = (date.fromisoformat(w[0][0]).weekday() + 1) % 7
        cells += [(wi, dow0 + di, n) for di, (_, n) in enumerate(w)]
    last = cells[-1][:2] if cells else None
    out = []
    for u, v, n in sorted(cells, key=lambda k: (k[1] - k[0], k[1])):
        g = .12
        u0, u1, v0, v1 = u + g, u + 1 - g, v + g, v + 1 - g
        lvl = math.log1p(n) / math.log1p(peak)  # log: a few huge days would flatten the rest
        h = 3 + maxh * lvl if n else 0
        roof = mix(T["steel"], T["accent"], .2 + .8 * lvl) if n else T["cell"]
        f = quad(P, (u0, v0, h), (u1, v0, h), (u1, v1, h), (u0, v1, h), roof)
        if h:
            f = (quad(P, (u0, v0), (u0, v1), (u0, v1, h), (u0, v0, h), mix(T["steel"], "#000000", .35)) +
                 quad(P, (u0, v1), (u1, v1), (u1, v1, h), (u0, v1, h), mix(T["steel"], T["accent"], .12 * lvl)) + f)
        cls = "r p" if (u, v) == last and n else "r"
        out.append(f'<g class="{cls}" style="animation-delay:{.2 + u * .025:.2f}s">{f}</g>')
    return "".join(out)


def tower(x, y, floors, seed, c=11):
    """Isometric 3D office tower; floors from real commit count, windows lit pseudo-randomly per repo."""
    P = iso(x, y, c)
    a, fh = 2.0, 9
    H = floors * fh
    rnd = (seed * 2654435761) & 0xffffffff
    out = [f'<ellipse cx="{x + a*c:.0f}" cy="{y + a*c/2 + 4:.0f}" rx="{a*c*1.6:.0f}" ry="{a*c*.5:.0f}" fill="url(#halo)"/>',
           quad(P, (0, 0), (0, a), (0, a, H), (0, 0, H), T["tl"]),
           quad(P, (0, a), (a, a), (a, a, H), (0, a, H), T["tr"]),
           quad(P, (0, 0, H), (a, 0, H), (a, a, H), (0, a, H), T["troof"]),
           # antenna + beacon
           f'<line x1="{x + a*c:.0f}" y1="{y - H:.0f}" x2="{x + a*c:.0f}" y2="{y - H - 22:.0f}" stroke="{T["mast"]}" stroke-width="1.5"/>',
           f'<circle class="p" cx="{x + a*c:.0f}" cy="{y - H - 23:.0f}" r="2" fill="#ff4d4d"/>']
    for fl in range(floors):
        z1, z2 = fl * fh + 2.5, (fl + 1) * fh - 1.5
        for k in range(4):
            s1, s2 = k * a / 4 + .08, (k + 1) * a / 4 - .08
            for face in (0, 1):
                rnd = (rnd * 1103515245 + 12345) & 0x7fffffff
                lit = rnd % 100 < 38
                fill = T["accent"] if lit else T["glass"]
                op = f' fill-opacity="{.55 + (rnd % 45) / 100:.2f}"' if lit else ""
                cls = ' class="k"' if lit and rnd % 11 == 0 else ""
                pts = ((0, s1, z1), (0, s2, z1), (0, s2, z2), (0, s1, z2)) if face == 0 else ((s1, a, z1), (s2, a, z1), (s2, a, z2), (s1, a, z2))
                out.append(quad(P, *pts, fill, op + cls))
    return "".join(out)


def hero(s):
    W, H = 880, 420
    bx, by = 690, 204  # searchlight origin: on the city floor, behind the towers
    stars = "".join(f'<circle cx="{(i * 173) % W}" cy="{(i * 97) % 150 + 6}" r="{.6 + (i % 3) * .3:.1f}" fill="#fff" fill-opacity="{T['stars'] + (i % 4) * .06:.2f}"/>' for i in range(34)) if T["stars"] else ""
    b = [stars, f'<g class="beam" style="transform-origin:{bx}px {by}px"><polygon points="{bx-4},{by} {bx+4},{by} 470,-60 330,-60" fill="url(#beamg)"/>'
         f'<ellipse cx="400" cy="-30" rx="120" ry="40" fill="url(#halo)"/></g>',
         skyline(s["weeks"][-53:], ox=W - 40 - 60 * 6.6, oy=300, c=6.6, maxh=70),
         f'<g class="f"><rect x="40" y="36" width="352" height="26" rx="4" fill="{T["accent"]}" fill-opacity=".08" stroke="{T["accent"]}" stroke-opacity=".4"/>'
         f'<circle class="p" cx="56" cy="49" r="3.5" fill="{T["accent"]}"/>',
         label(68, 53, "SIGNAL ON · OPEN TO INTERNSHIPS & SDE ROLES", fill=T["ink"]), "</g>",
         f'<g class="f" style="animation-delay:.1s"><text x="38" y="130" font-size="52" font-weight="900" fill="{T["fg"]}" letter-spacing="1">GANPATI</text>'
         f'<text x="38" y="182" font-size="52" font-weight="900" fill="{T["fg"]}" letter-spacing="1">KUMAR</text>'
         f'<rect x="40" y="198" width="44" height="3" fill="{T["accent"]}"/>'
         + label(96, 203, "BACKEND SYSTEMS ENGINEER", fill=T["ink"], size=11.5) + "</g>",
         f'<g class="f" style="animation-delay:.25s" font-size="15" fill="{T["mute"]}">'
         f'<text x="40" y="240">PostgreSQL-first backends.</text>'
         f'<text x="40" y="262">Every state change explicit. Every transition</text>'
         f'<text x="40" y="284">on the record.</text></g>',
         label(W - 40, 288, f"{s['year']:,} CONTRIBUTIONS · 12 MONTHS", "end", T["fg"]),
         label(W - 40, 307, "EXPLORE THE CITY IN 3D ↗", "end", T["ink"]),
         f'<line x1="40" x2="{W-40}" y1="330" y2="330" stroke="{T["line"]}"/>']
    cols = [("STACK", "PostgreSQL · FastAPI · Node.js"), ("NOW", "Building Groww-It"),
            ("NEXT", "GATE CSE 2028"), ("CERTIFIED", "RHCSA · AWS Cloud")]
    cw = (W - 80) / len(cols)
    for i, (k, v) in enumerate(cols):
        x = 40 + i * cw + (20 if i else 0)
        if i:
            b.append(f'<line x1="{40 + i*cw:.0f}" x2="{40 + i*cw:.0f}" y1="350" y2="394" stroke="{T["line"]}"/>')
        b.append(f'<g class="f" style="animation-delay:{.5 + i*.08:.2f}s">{label(round(x), 364, k)}'
                 f'<text x="{x:.0f}" y="388" font-size="14" font-weight="600" fill="{T["fg"]}">{escape(v)}</text></g>')
    return frame(W, H, "".join(b))


def activity(s):
    W, H = 880, 262
    b = [label(40, 44, "NIGHT WATCH · LAST 12 MONTHS"),
         label(W - 40, 44, f"{s['year']:,} THIS YEAR · {s['cur']}-DAY STREAK · BEST {s['longest']}", "end", T["fg"])]
    counts = sorted(c for w in s["weeks"] for _, c in w if c)
    q = [counts[int(len(counts) * f)] for f in (.25, .5, .75)] if counts else [1, 2, 3]
    weeks = s["weeks"][-53:]
    step = (W - 80) / len(weeks)
    cell = step - 3.5
    for wi, w in enumerate(weeks):
        dow0 = (date.fromisoformat(w[0][0]).weekday() + 1) % 7
        for di, (_, c) in enumerate(w):
            x, y = 40 + wi * step, 66 + (dow0 + di) * step
            if not c:
                b.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="1.5" fill="{T["cell"]}"/>')
            else:
                op = .3 if c <= q[0] else .5 if c <= q[1] else .75 if c <= q[2] else 1
                b.append(f'<rect class="f" style="animation-delay:{wi*.012:.2f}s" x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="1.5" fill="{T["accent"]}" fill-opacity="{op}"/>')
    top = sorted(s["langs"].items(), key=lambda kv: -kv[1][0])[:6]
    tot = sum(v[0] for _, v in top) or 1
    y, x = 66 + 7 * step + 26, 40.0
    b.append(f'<clipPath id="bar"><rect x="40" y="{y:.0f}" width="{W-80}" height="6" rx="3"/></clipPath><g clip-path="url(#bar)">')
    for _, (size, color) in top:
        wpx = (W - 80) * size / tot
        b.append(f'<rect x="{x:.1f}" y="{y:.0f}" width="{wpx:.1f}" height="6" fill="{color}"/>')
        x += wpx
    b.append("</g>")
    lx = 40
    for name, (size, color) in top:
        b.append(f'<circle cx="{lx+4}" cy="{y+26:.0f}" r="3.5" fill="{color}"/><text x="{lx+13}" y="{y+30:.0f}" font-size="12" fill="{T["fg"]}">{escape(name)}'
                 f'<tspan fill="{T["mute"]}"> {size/tot:.0%}</tspan></text>')
        lx += 22 + 7.2 * len(name) + 30
    b.append(label(W - 40, H - 18, f"UPDATED {s['today']:%d %b %Y}".upper(), "end", T["faint"]))
    return frame(W, H, "".join(b))


def card(p, i):
    W, H = 430, 250
    floors = max(4, min(15, round(2.2 * math.log2(1 + p["commits"]))))
    tag = f"CASE {i:02d}" + (f" · {p['updated'].upper()}" if p["updated"] else "")
    b = [label(26, 38, tag, fill=T["ink"]),
         f'<text x="26" y="78" font-size="24" font-weight="900" fill="{T["fg"]}" letter-spacing=".6">{escape(p["title"].upper())}</text>',
         label(26, 100, p["label"])]
    for j, ln in enumerate(textwrap.wrap(p["desc"], 40)[:3]):
        b.append(f'<text x="26" y="{130 + j*19}" font-size="13" fill="{T["mute"]}">{escape(ln)}</text>')
    b.append(f'<line x1="26" x2="{W-26}" y1="200" y2="200" stroke="{T["line"]}"/>')
    foot = (p["lang"] + " · " if p["lang"] else "") + p["facts"]
    b.append(f'<circle cx="30" cy="221" r="3.5" fill="{p["color"]}"/>')
    b.append(f'<text x="40" y="225" font-family="{MONO}" font-size="11" fill="{T["mute"]}">{escape(foot)}</text>')
    if p["commits"]:
        b.append(label(W - 26, 225, f"{p['commits']:,} COMMIT" + ("S" if p["commits"] != 1 else ""), "end", T["fg"]))
    seed = sum(map(ord, p["slug"]))
    b.append(f'<g class="f" style="animation-delay:{.2 + i*.06:.2f}s">{tower(W - 92, 186, floors, seed)}</g>')
    return frame(W, H, f'<g class="f" style="animation-delay:{i*.06:.2f}s">{"".join(b)}</g>')


def write_all(s, out="assets"):
    os.makedirs(out, exist_ok=True)
    docs = os.path.join(os.path.dirname(out) or ".", "docs")
    os.makedirs(docs, exist_ok=True)
    with open(os.path.join(docs, "contrib.json"), "w", encoding="utf-8") as fh:
        json.dump({"total": s["total"], "year": s["year"], "cur": s["cur"], "longest": s["longest"],
                   "weeks": s["weeks"][-53:]}, fh, separators=(",", ":"))
    global T
    for name, T in THEMES.items():
        files = {"hero": hero(s), "activity": activity(s)}
        files.update({f"p-{p['slug'].lower()}": card(p, i + 1) for i, p in enumerate(s["projects"])})
        for f, svg in files.items():
            with open(f"{out}/{f}-{name}.svg", "w", encoding="utf-8") as fh:
                fh.write(svg)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        import xml.dom.minidom, tempfile
        assert streaks([("a", 1), ("b", 2), ("c", 0)]) == (2, 2)
        assert streaks([("a", 1), ("b", 0), ("c", 0)]) == (0, 1)
        assert streaks([("a", 1), ("b", 0), ("c", 3), ("d", 4)]) == (2, 2)
        assert ago("2026-12-10T00:00:00Z", date(2026, 12, 13)) == "3d ago"
        assert mix("#000000", "#ffffff", .5) == "#808080"
        demo = dict(total=2073, year=2072, cur=9, longest=24, repos=38, today=date(2026, 12, 13),
                    weeks=[[(f"2026-01-{(d % 28) + 1:02d}", (w * d) % 6) for d in range(7)] for w in range(53)],
                    langs={"TypeScript": (5, "#3178c6"), "Python": (2, "#3572A5")},
                    projects=[dict(slug=p[0], title=p[1], label=p[2], desc=p[3], facts=p[4], lang="TypeScript",
                                   color="#3178c6", updated="3d ago", commits=120) for p in PROJECTS])
        d = tempfile.mkdtemp()
        write_all(demo, os.path.join(d, "assets"))
        assert json.load(open(os.path.join(d, "docs", "contrib.json")))["total"] == 2073
        d = os.path.join(d, "assets")
        for f in os.listdir(d):
            xml.dom.minidom.parse(os.path.join(d, f))  # every card is well-formed XML
        assert len(os.listdir(d)) == len(THEMES) * (2 + len(PROJECTS))
        print("ok")
        sys.exit()
    s = collect(sys.argv[1])
    write_all(s)
    print(s["total"], s["year"], s["cur"], s["longest"], [(p["slug"], p["commits"]) for p in s["projects"]])
