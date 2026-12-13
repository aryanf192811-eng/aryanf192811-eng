"""Render every profile card (hero, activity, projects) in dark + light from live GitHub data.
Stdlib only. Run daily by .github/workflows/stats.yml.

Usage: GITHUB_TOKEN=... python scripts/stats.py <login>
       python scripts/stats.py --test
"""
import json, os, sys, textwrap, urllib.request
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

THEMES = {
    "dark":  dict(bg="#0b0b0c", fg="#f2f2f3", mute="#8b8d94", faint="#5c5f66", line="#232428", cell="#161719", accent="#8b9cff"),
    "light": dict(bg="#ffffff", fg="#111113", mute="#5d6068", faint="#9a9ca3", line="#e6e6e9", cell="#f0f0f2", accent="#4f5bd5"),
}
SANS = "Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
SERIF = "'Iowan Old Style','Palatino Linotype',Palatino,Georgia,serif"
MONO = "'SF Mono','JetBrains Mono',Consolas,Menlo,monospace"
STYLE = ("<style>.f{opacity:0;animation:f .9s cubic-bezier(.2,.7,.2,1) forwards}"
         "@keyframes f{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}"
         ".p{animation:p 2.4s ease-in-out infinite}@keyframes p{50%{opacity:.25}}"
         "@media (prefers-reduced-motion:reduce){.f,.p{animation:none;opacity:1}}</style>")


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
    repos = " ".join(f'r{i}:repository(owner:$u,name:"{p[0]}"){{pushedAt primaryLanguage{{name color}}}}' for i, p in enumerate(PROJECTS))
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
                             updated=ago(r["pushedAt"], today) if r.get("pushedAt") else ""))
    return dict(total=total, year=year["totalContributions"], cur=cur, longest=longest,
                repos=u["repositories"]["totalCount"], weeks=weeks, langs=langs, projects=projects, today=today)


def frame(w, h, t, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{SANS}">{STYLE}'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="14" fill="{t["bg"]}" stroke="{t["line"]}"/>{body}</svg>')


def label(x, y, text, t, anchor="start", fill=None):
    return (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="10.5" letter-spacing="1.4" '
            f'fill="{fill or t["mute"]}" text-anchor="{anchor}">{escape(text)}</text>')


def schema(t):
    """Faint hairline ER sketch balancing the hero: users -> events <- roles."""
    tables = [("users", ["id", "email", "role_id"], 650, 76), ("roles", ["id", "name"], 770, 150), ("events", ["id", "user_id", "state"], 650, 166)]
    b = [f'<g class="f" style="animation-delay:.5s" font-family="{MONO}" font-size="10">']
    for name, cols, x, y in tables:
        h = 22 + 15 * len(cols)
        b.append(f'<rect x="{x}" y="{y}" width="92" height="{h}" rx="5" fill="none" stroke="{t["line"]}"/>'
                 f'<line x1="{x}" x2="{x+92}" y1="{y+20}" y2="{y+20}" stroke="{t["line"]}"/>'
                 f'<text x="{x+10}" y="{y+14}" fill="{t["mute"]}">{name}</text>')
        for k, c in enumerate(cols):
            b.append(f'<text x="{x+10}" y="{y+34+15*k}" fill="{t["faint"]}">{c}</text>')
    b.append(f'<path d="M696 143 V166" stroke="{t["accent"]}" stroke-opacity=".7" stroke-dasharray="2 3"/>'
             f'<path d="M742 120 H760 Q770 120 770 130 V150" fill="none" stroke="{t["accent"]}" stroke-opacity=".7" stroke-dasharray="2 3"/></g>')
    return "".join(b)


def hero(s, t):
    W, H = 880, 330
    b = [f'<g class="f"><circle class="p" cx="44" cy="44" r="3.5" fill="#3fb950"/>',
         label(56, 48, "AVAILABLE FOR INTERNSHIPS & SDE ROLES", t),
         label(W - 40, 48, "GANPATIKUMAR.ME ↗", t, "end"), "</g>",
         f'<g class="f" style="animation-delay:.1s"><text x="40" y="104" font-size="15" font-weight="600" fill="{t["fg"]}">Ganpati Kumar'
         f'<tspan fill="{t["mute"]}" font-weight="400">  —  Backend Systems Engineer</tspan></text></g>',
         f'<g class="f" style="animation-delay:.25s" font-family="{SERIF}" font-size="46" fill="{t["fg"]}" letter-spacing="-.6">'
         f'<text x="38" y="160">Backend systems where the</text>'
         f'<text x="38" y="212"><tspan font-style="italic" fill="{t["accent"]}">schema</tspan> is the source of truth.</text></g>',
         schema(t), f'<line x1="40" x2="{W-40}" y1="246" y2="246" stroke="{t["line"]}"/>']
    stats = [(f"{s['total']:,}", "CONTRIBUTIONS"), (str(s["repos"]), "PUBLIC REPOS"), ("4", "CERTIFICATIONS · RHCSA"), (f"{s['cur']}d", "CURRENT STREAK")]
    cw = (W - 80) / len(stats)
    for i, (v, k) in enumerate(stats):
        x = 40 + i * cw + (24 if i else 0)
        if i:
            b.append(f'<line x1="{40 + i*cw:.0f}" x2="{40 + i*cw:.0f}" y1="266" y2="302" stroke="{t["line"]}"/>')
        b.append(f'<g class="f" style="animation-delay:{.4 + i*.08:.2f}s"><text x="{x:.0f}" y="284" font-size="22" font-weight="600" '
                 f'fill="{t["fg"]}" letter-spacing="-.3">{escape(v)}</text>{label(round(x), 302, k, t)}</g>')
    return frame(W, H, t, "".join(b))


def activity(s, t):
    W, H = 880, 262
    b = [label(40, 44, "CONTRIBUTIONS — LAST 12 MONTHS", t),
         label(W - 40, 44, f"{s['year']:,} THIS YEAR · {s['cur']}-DAY STREAK · BEST {s['longest']}", t, "end", t["fg"])]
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
                b.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.5" fill="{t["cell"]}"/>')
            else:
                op = .3 if c <= q[0] else .5 if c <= q[1] else .75 if c <= q[2] else 1
                b.append(f'<rect class="f" style="animation-delay:{wi*.012:.2f}s" x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.5" fill="{t["accent"]}" fill-opacity="{op}"/>')
    # stacked language bar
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
        b.append(f'<circle cx="{lx+4}" cy="{y+26:.0f}" r="3.5" fill="{color}"/><text x="{lx+13}" y="{y+30:.0f}" font-size="12" fill="{t["fg"]}">{escape(name)}'
                 f'<tspan fill="{t["mute"]}"> {size/tot:.0%}</tspan></text>')
        lx += 22 + 7.2 * len(name) + 30
    b.append(label(W - 40, H - 18, f"UPDATED {s['today']:%d %b %Y}".upper(), t, "end", t["faint"]))
    return frame(W, H, t, "".join(b))


def card(p, i, t):
    W, H = 430, 214
    b = [label(28, 40, f"{i:02d}", t, fill=t["accent"]), label(W - 28, 40, p["label"], t, "end"),
         f'<text x="28" y="80" font-size="22" font-weight="600" fill="{t["fg"]}" letter-spacing="-.3">{escape(p["title"])}'
         f'<tspan fill="{t["faint"]}" font-weight="400"> ↗</tspan></text>']
    for j, ln in enumerate(textwrap.wrap(p["desc"], 52)[:3]):
        b.append(f'<text x="28" y="{108 + j*20}" font-size="13.5" fill="{t["mute"]}">{escape(ln)}</text>')
    b.append(f'<line x1="28" x2="{W-28}" y1="172" y2="172" stroke="{t["line"]}"/>')
    foot = (p["lang"] + " · " if p["lang"] else "") + p["facts"]
    b.append(f'<circle cx="32" cy="191" r="3.5" fill="{p["color"]}"/>')
    b.append(f'<text x="42" y="195" font-family="{MONO}" font-size="11" fill="{t["mute"]}">{escape(foot)}</text>')
    if p["updated"]:
        b.append(label(W - 28, 195, p["updated"].upper(), t, "end", t["faint"]))
    return frame(W, H, t, f'<g class="f" style="animation-delay:{i*.06:.2f}s">{"".join(b)}</g>')


def write_all(s, out="assets"):
    os.makedirs(out, exist_ok=True)
    for name, t in THEMES.items():
        files = {"hero": hero(s, t), "activity": activity(s, t)}
        files.update({f"p-{p['slug'].lower()}": card(p, i + 1, t) for i, p in enumerate(s["projects"])})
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
        demo = dict(total=2073, year=2072, cur=9, longest=24, repos=38, today=date(2026, 12, 13),
                    weeks=[[(f"2026-01-{(d % 28) + 1:02d}", (w * d) % 6) for d in range(7)] for w in range(53)],
                    langs={"TypeScript": (5, "#3178c6"), "Python": (2, "#3572A5")},
                    projects=[dict(slug=p[0], title=p[1], label=p[2], desc=p[3], facts=p[4], lang="TypeScript", color="#3178c6", updated="3d ago") for p in PROJECTS])
        d = tempfile.mkdtemp()
        write_all(demo, d)
        for f in os.listdir(d):
            xml.dom.minidom.parse(os.path.join(d, f))  # every card is well-formed XML
        assert len(os.listdir(d)) == 2 * (2 + len(PROJECTS))
        print("ok")
        sys.exit()
    s = collect(sys.argv[1])
    write_all(s)
    print(s["total"], s["year"], s["cur"], s["longest"], [p["updated"] for p in s["projects"]])
