#!/usr/bin/env python3
"""Profile cards for github.com/mystafe.

Draws the README's SVG cards (dark + light) into ../assets:
  overview  - contributions, streaks, repos, apps shipped
  contrib   - last-year contribution heatmap
  langs     - top languages across my own repos (needs a token that can see private repos)
  career    - career timeline (static data below)

Runs daily from .github/workflows/cards.yml. Only the standard library is used.
Env: GITHUB_TOKEN (required), STATS_TOKEN (optional, used for languages), PROFILE_USER (default mystafe).
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape

USER = os.environ.get("PROFILE_USER", "mystafe")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")
APPS_LIVE = 4  # VibeX, SineO, PrismaFX, MotiveX on the App Store

THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", text="#e6edf3", muted="#8b949e", track="#161b22",
                 heat=["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]),
    "light": dict(bg="#ffffff", border="#d0d7de", text="#1f2328", muted="#656d76", track="#eaeef2",
                  heat=["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]),
}
ACCENT_A, ACCENT_B = "#36BCF7", "#8B5CF6"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def gql(query, token, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def frame(w, h, t, inner, title=None):
    head = ""
    if title:
        head = (f'<text x="24" y="36" font-size="15" font-weight="600" fill="{t["text"]}">{escape(title)}</text>'
                f'<rect x="24" y="46" width="36" height="3" rx="1.5" fill="url(#acc)"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}" role="img">'
            f'<defs><linearGradient id="acc" x1="0" x2="1"><stop offset="0" stop-color="{ACCENT_A}"/>'
            f'<stop offset="1" stop-color="{ACCENT_B}"/></linearGradient></defs>'
            f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>'
            f'{head}{inner}</svg>')


def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today may still be empty
        i -= 1
    current = 0
    while i >= 0 and counts[i]:
        current += 1
        i -= 1
    return current, longest


def card_overview(t, s):
    items = [
        (f'{s["total"]:,}', "contributions", "in the last year"),
        (f'{s["current"]}', "day streak", "current"),
        (f'{s["longest"]}', "day streak", "longest this year"),
        (f'{s["repos"]}', "repositories", f'since {s["since"]}'),
        (f'{APPS_LIVE}', "apps", "live on the App Store"),
    ]
    w, h = 840, 150
    col = (w - 48) / len(items)
    parts = []
    for k, (num, label, sub) in enumerate(items):
        cx = 24 + col * k + col / 2
        if k:
            parts.append(f'<line x1="{24 + col * k:.0f}" y1="40" x2="{24 + col * k:.0f}" y2="{h - 40}" stroke="{t["border"]}"/>')
        parts.append(f'<text x="{cx:.0f}" y="76" text-anchor="middle" font-size="30" font-weight="700" fill="url(#acc)">{escape(num)}</text>')
        parts.append(f'<text x="{cx:.0f}" y="100" text-anchor="middle" font-size="13" font-weight="600" fill="{t["text"]}">{escape(label)}</text>')
        parts.append(f'<text x="{cx:.0f}" y="118" text-anchor="middle" font-size="11" fill="{t["muted"]}">{escape(sub)}</text>')
    return frame(w, h, t, "".join(parts))


def card_contrib(t, weeks, total):
    cell, gap = 11, 3
    w = 24 * 2 + len(weeks) * (cell + gap) - gap
    h = 72 + 7 * (cell + gap) + 18
    peak = max((d["contributionCount"] for wk in weeks for d in wk["contributionDays"]), default=1) or 1
    parts, last_month = [], None
    for x, wk in enumerate(weeks):
        for d in wk["contributionDays"]:
            y = dt.date.fromisoformat(d["date"]).weekday()  # Mon=0
            y = (y + 1) % 7  # Sun first, like GitHub
            c = d["contributionCount"]
            lvl = 0 if not c else min(4, 1 + int(3 * (c / peak) ** 0.5))
            parts.append(f'<rect x="{24 + x * (cell + gap)}" y="{72 + y * (cell + gap)}" width="{cell}" height="{cell}" rx="2.5" fill="{t["heat"][lvl]}"/>')
        first = dt.date.fromisoformat(wk["contributionDays"][0]["date"])
        if first.month != last_month and first.day <= 7:
            parts.append(f'<text x="{24 + x * (cell + gap)}" y="64" font-size="10" fill="{t["muted"]}">{first.strftime("%b")}</text>')
            last_month = first.month
    parts.append(f'<text x="{w - 24}" y="36" text-anchor="end" font-size="12" fill="{t["muted"]}">{total:,} contributions · last 12 months</text>')
    return frame(w, h, t, "".join(parts), "Activity")


def card_langs(t, langs):
    w, h = 840, 150
    total = sum(v for _, v, _ in langs) or 1
    x, bar = 24.0, []
    for name, size, color in langs:
        seg = (w - 48) * size / total
        bar.append(f'<rect x="{x:.1f}" y="66" width="{max(seg - 2, 1):.1f}" height="10" fill="{color}"/>')
        x += seg
    parts = [f'<clipPath id="bar"><rect x="24" y="66" width="{w - 48}" height="10" rx="5"/></clipPath>',
             f'<g clip-path="url(#bar)">{"".join(bar)}</g>']
    per_row = 4
    for k, (name, size, color) in enumerate(langs):
        cx = 24 + (k % per_row) * ((w - 48) / per_row)
        cy = 104 + (k // per_row) * 24
        parts.append(f'<circle cx="{cx + 5:.0f}" cy="{cy - 4}" r="5" fill="{color}"/>')
        parts.append(f'<text x="{cx + 16:.0f}" y="{cy}" font-size="12" fill="{t["text"]}">{escape(name)} '
                     f'<tspan fill="{t["muted"]}">{100 * size / total:.1f}%</tspan></text>')
    h = 104 + ((len(langs) - 1) // per_row) * 24 + 26
    return frame(w, h, t, "".join(parts), "Languages across my repos")


CAREER = [
    ("2014", "2019", "Teleperformance", "Technical Support Team Leader", "HP account · 30+ people · EMEA"),
    ("2019", "2020", "EASY Software", "Support Engineer", "Enterprise document software · SLAs"),
    ("2020", "2023", "Alterna CX", "Support & Implementation Analyst", "AI customer-experience platform · APIs"),
    ("2023", "2023", "Aloha Live", "Full Stack Developer", "First in-house dev · led a team of 4"),
    ("2024", "now", "Emirates NBD", "Product Engineer", "Lending & risk platform · Dubai"),
]


def card_career(t):
    w, h = 840, 250
    n = len(CAREER)
    step = (w - 48) / n
    y = 104
    x0, x1 = 24 + step / 2, w - 24 - step / 2
    # a rect, not a line: a zero-height bounding box breaks gradient strokes
    parts = [f'<rect x="{x0:.0f}" y="{y - 1.5}" width="{x1 - x0:.0f}" height="3" rx="1.5" fill="url(#acc)"/>']
    for k, (a, b, co, role, note) in enumerate(CAREER):
        cx = 24 + step * k + step / 2
        last = k == n - 1
        years = a if a == b else f"{a} – {b}"
        if last:
            parts.append(f'<circle cx="{cx:.0f}" cy="{y}" r="12" fill="{ACCENT_A}" opacity="0.25"/>')
        parts.append(f'<circle cx="{cx:.0f}" cy="{y}" r="7" fill="{t["bg"]}" stroke="{ACCENT_B if not last else ACCENT_A}" stroke-width="3"/>')
        parts.append(f'<text x="{cx:.0f}" y="{y - 20}" text-anchor="middle" font-size="12" font-weight="600" fill="{t["muted"]}">{escape(years)}</text>')
        parts.append(f'<text x="{cx:.0f}" y="{y + 34}" text-anchor="middle" font-size="14" font-weight="700" fill="{t["text"]}">{escape(co)}</text>')
        parts.extend(_wrap(cx, y + 54, role, 12, t["text"], 22))
        parts.extend(_wrap(cx, y + 92, note, 11, t["muted"], 26))
    return frame(w, h, t, "".join(parts), "From the support desk to product engineering")


def _wrap(cx, y, text, size, color, width):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        if len(cur) + len(wd) + 1 > width and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = f"{cur} {wd}".strip()
    lines.append(cur)
    return [f'<text x="{cx:.0f}" y="{y + i * (size + 4)}" text-anchor="middle" font-size="{size}" fill="{color}">{escape(l)}</text>'
            for i, l in enumerate(lines)]


Q_STATS = """query($u:String!){user(login:$u){createdAt
  repositories(ownerAffiliations:OWNER,isFork:false){totalCount}
  contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
Q_LANGS = """query($u:String!,$c:String){user(login:$u){repositories(ownerAffiliations:OWNER,isFork:false,first:100,after:$c){
  pageInfo{hasNextPage endCursor}
  nodes{languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}}}"""
SKIP_LANGS = {"HTML", "CSS", "SCSS", "Shell", "Dockerfile", "Makefile", "Batchfile", "PowerShell", "Procfile",
              "Ruby", "Objective-C", "Objective-C++", "C", "C++", "CMake", "Smarty", "EJS", "PLpgSQL", "Java", "ShaderLab", "HLSL", "GLSL"}


def write(name, svg):
    with open(os.path.join(OUT, name), "w") as f:
        f.write(svg)


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is required")
    os.makedirs(OUT, exist_ok=True)
    u = gql(Q_STATS, token, u=USER)["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [d for wk in cal["weeks"] for d in wk["contributionDays"]]
    cur, longest = streaks(days)
    ltoken = os.environ.get("STATS_TOKEN")
    state_path = os.path.join(OUT, "stats.json")
    repos = u["repositories"]["totalCount"]
    if not ltoken and os.path.exists(state_path):
        # the default Actions token only counts public repos; keep the last full count
        repos = max(repos, json.load(open(state_path)).get("repos", 0))
    s = dict(total=cal["totalContributions"], current=cur, longest=longest,
             repos=repos, since=u["createdAt"][:4])
    with open(state_path, "w") as f:
        json.dump(s, f)
    for mode, t in THEMES.items():
        write(f"overview-{mode}.svg", card_overview(t, s))
        write(f"contrib-{mode}.svg", card_contrib(t, cal["weeks"], cal["totalContributions"]))
        write(f"career-{mode}.svg", card_career(t))

    if ltoken:  # the default Actions token only sees public repos, so keep the last langs card without one
        sizes, colors, cursor = {}, {}, None
        while True:
            r = gql(Q_LANGS, ltoken, u=USER, c=cursor)["user"]["repositories"]
            for repo in r["nodes"]:
                for e in repo["languages"]["edges"]:
                    n = e["node"]["name"]
                    if n in SKIP_LANGS:
                        continue
                    sizes[n] = sizes.get(n, 0) + e["size"]
                    colors[n] = e["node"]["color"] or "#8b949e"
            if not r["pageInfo"]["hasNextPage"]:
                break
            cursor = r["pageInfo"]["endCursor"]
        top = sorted(sizes.items(), key=lambda kv: -kv[1])[:8]
        langs = [(n, v, colors[n]) for n, v in top]
        for mode, t in THEMES.items():
            write(f"langs-{mode}.svg", card_langs(t, langs))
    print(json.dumps(s))


if __name__ == "__main__":
    main()
