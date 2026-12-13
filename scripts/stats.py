"""Render assets/stats-{dark,light}.svg from live GitHub data. Stdlib only.

Usage: GITHUB_TOKEN=... python scripts/stats.py <login>
       python scripts/stats.py --test
"""
import json, os, sys, urllib.request
from datetime import date

Q = """query($u:String!,$from:DateTime,$to:DateTime){user(login:$u){
  contributionsCollection(from:$from,to:$to){contributionYears contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}
  repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){totalCount nodes{languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}}}"""


SKIP_LANGS = {"HTML", "CSS", "SCSS"}  # markup, not languages


def gql(variables):
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": Q, "variables": variables}).encode(),
        headers={"Authorization": "bearer " + os.environ["GITHUB_TOKEN"]})
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]["user"]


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
        elif i:  # allow today to be empty
            break
    return cur, longest


def collect(login):
    u = gql({"u": login})
    years = u["contributionsCollection"]["contributionYears"]
    days, total = {}, 0
    for y in years:
        cc = gql({"u": login, "from": f"{y}-01-01T00:00:00Z", "to": f"{y}-12-31T23:59:59Z"})["contributionsCollection"]
        total += cc["contributionCalendar"]["totalContributions"]
        for w in cc["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    today = date.today().isoformat()
    days = sorted((k, v) for k, v in days.items() if k <= today)
    langs = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n in SKIP_LANGS:
                continue
            size, _ = langs.get(n, (0, None))
            langs[n] = (size + e["size"], e["node"]["color"] or "#888")
    year = u["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    cur, longest = streaks(days)
    return dict(total=total, year=year, cur=cur, longest=longest,
                repos=u["repositories"]["totalCount"], last=days[-26 * 7:], langs=langs)


def svg(s, dark):
    bg, fg, mute, line = ("#0d1117", "#e6edf3", "#8b949e", "#21262d") if dark else ("#ffffff", "#1f2328", "#59636e", "#d0d7de")
    W, H = 900, 300
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Segoe UI,Ubuntu,Helvetica,Arial,sans-serif">',
           '<defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="#a855f7"/><stop offset=".55" stop-color="#3b82f6"/><stop offset="1" stop-color="#14b8a6"/></linearGradient></defs>',
           '<style>.k{opacity:0;animation:up .7s ease-out forwards}@keyframes up{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}'
           '.c{opacity:0;animation:pop .4s ease-out forwards}@keyframes pop{to{opacity:1}}'
           '.b{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:grow 1s .6s ease-out forwards}@keyframes grow{to{transform:scaleX(1)}}'
           '@media (prefers-reduced-motion:reduce){.k,.c,.b{animation:none;opacity:1;transform:none}}</style>',
           f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="14" fill="{bg}" stroke="{line}"/>']
    # KPI row
    kpis = [(f"{s['total']:,}", "Total contributions"), (f"{s['year']:,}", "Last 12 months"),
            (f"{s['cur']} days", "Current streak"), (f"{s['longest']} days", "Longest streak"),
            (str(s["repos"]), "Public repos")]
    for i, (v, label) in enumerate(kpis):
        x = 30 + i * 172
        grad = ' fill="url(#g)"' if i == 0 else f' fill="{fg}"'
        out.append(f'<g class="k" style="animation-delay:{i*.12:.2f}s"><text x="{x}" y="62" font-size="30" font-weight="700"{grad}>{v}</text>'
                   f'<text x="{x}" y="84" font-size="13" fill="{mute}">{label}</text></g>')
    out.append(f'<line x1="30" x2="{W-30}" y1="106" y2="106" stroke="{line}"/>')
    # 26-week heatmap
    out.append(f'<text x="30" y="132" font-size="13" font-weight="600" fill="{fg}">Last 26 weeks</text>')
    peak = max((c for _, c in s["last"]), default=1) or 1
    first_dow = (date.fromisoformat(s["last"][0][0]).weekday() + 1) % 7 if s["last"] else 0
    for i, (_, c) in enumerate(s["last"]):
        slot = i + first_dow
        x, y = 30 + (slot // 7) * 17, 146 + (slot % 7) * 17
        op = 0.12 if not c else 0.35 + 0.65 * c / peak
        fill = line if not c else "url(#g)"
        out.append(f'<rect class="c" style="animation-delay:{.3 + slot*.004:.3f}s" x="{x}" y="{y}" width="13" height="13" rx="3" fill="{fill}" fill-opacity="{op if c else 1}"/>')
    # languages
    lx = 520
    out.append(f'<text x="{lx}" y="132" font-size="13" font-weight="600" fill="{fg}">Top languages</text>')
    top = sorted(s["langs"].items(), key=lambda kv: -kv[1][0])[:6]
    tot = sum(v[0] for _, v in top) or 1
    for i, (name, (size, color)) in enumerate(top):
        y = 150 + i * 22
        pct = size / tot
        out.append(f'<g class="k" style="animation-delay:{.4 + i*.08:.2f}s"><text x="{lx}" y="{y+11}" font-size="12" fill="{fg}">{name}</text>'
                   f'<rect x="{lx+95}" y="{y+2}" width="210" height="9" rx="4.5" fill="{line}"/>'
                   f'<rect class="b" x="{lx+95}" y="{y+2}" width="{max(4, 210*pct):.1f}" height="9" rx="4.5" fill="{color}"/>'
                   f'<text x="{W-30}" y="{y+11}" font-size="12" fill="{mute}" text-anchor="end">{pct:.0%}</text></g>')
    out.append(f'<text x="{W-30}" y="{H-12}" font-size="10" fill="{mute}" text-anchor="end">updated {date.today():%d %b %Y}</text></svg>')
    return "\n".join(out)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        assert streaks([("a", 1), ("b", 2), ("c", 0)]) == (2, 2)          # today empty keeps streak
        assert streaks([("a", 1), ("b", 0), ("c", 0)]) == (0, 1)
        assert streaks([("a", 1), ("b", 0), ("c", 3), ("d", 4)]) == (2, 2)
        demo = dict(total=2072, year=1900, cur=12, longest=40, repos=39,
                    last=[(f"2026-06-{(i%28)+1:02d}", i % 5) for i in range(182)], langs={"TypeScript": (5, "#3178c6"), "Python": (2, "#3572A5")})
        assert "2,072" in svg(demo, True) and "<svg" in svg(demo, False)
        print("ok")
        sys.exit()
    s = collect(sys.argv[1])
    os.makedirs("assets", exist_ok=True)
    for dark in (True, False):
        with open(f"assets/stats-{'dark' if dark else 'light'}.svg", "w", encoding="utf-8") as f:
            f.write(svg(s, dark))
    print(s["total"], s["year"], s["cur"], s["longest"])
