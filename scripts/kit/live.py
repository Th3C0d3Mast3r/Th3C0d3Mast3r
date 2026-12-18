"""Cards built from live data: GitHub stats, pinned repos, active repos, LeetCode.

They are written to dist/ and published to the `output` branch by the Action.
A source that fails leaves its last good card in place.
"""

import datetime as dt
import json
import math
import os
import random
import urllib.request
from xml.sax.saxutils import escape

from . import icons
from .config import PATHS, C, USER, cfg
from .svg import SANS, clip, doc, grow, mono, mono_w, window, wrap

NOW = dt.datetime.now(dt.timezone.utc)
TODAY = NOW.date()
PINNED_JSON = PATHS.generated / "pinned.json"   # README reads this to link the pinned cards


# ===================================================================== fetching

def _post(url, body, headers):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"User-Agent": f"{USER}-profile", "Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


GH_QUERY = """
query($login: String!, $since: DateTime!) {
  user(login: $login) {
    followers { totalCount }
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes { ... on Repository {
        name url description stargazerCount forkCount pushedAt isPrivate
        primaryLanguage { name }
        repositoryTopics(first: 4) { nodes { topic { name } } }
      } }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes { stargazerCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
    }
    year: contributionsCollection { contributionCalendar { weeks { contributionDays { date contributionCount } } } }
    recent: contributionsCollection(from: $since) {
      commitContributionsByRepository(maxRepositories: 12) {
        repository { name url isPrivate pushedAt primaryLanguage { name } }
        contributions(first: 100) { nodes { occurredAt commitCount } }
      }
    }
  }
}"""


def fetch_github(token):
    if not token:
        raise RuntimeError("no GITHUB_TOKEN set")
    days_back = int(cfg.get("active", {}).get("days", 30))
    since = (NOW - dt.timedelta(days=days_back)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    res = _post("https://api.github.com/graphql", {"query": GH_QUERY, "variables": {"login": USER, "since": since}},
                {"Authorization": f"bearer {token}"})
    if res.get("errors"):
        raise RuntimeError(res["errors"])
    u = res["data"]["user"]

    days = {d["date"]: d["contributionCount"] for w in u["year"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    cur, longest = _streaks(days)

    skip = set(cfg.get("stats", {}).get("skip_languages", []))
    langs, stars = {}, 0
    for r in u["repositories"]["nodes"]:
        stars += r["stargazerCount"]
        for e in r["languages"]["edges"]:
            if e["node"]["name"] not in skip:
                langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]

    pinned = [{
        "name": p["name"], "url": p["url"], "desc": p["description"] or "", "stars": p["stargazerCount"],
        "forks": p["forkCount"], "pushed": p["pushedAt"], "lang": (p["primaryLanguage"] or {}).get("name") or "",
        "topics": [t["topic"]["name"] for t in p["repositoryTopics"]["nodes"]],
    } for p in u["pinnedItems"]["nodes"] if p and not p.get("isPrivate")]

    active = []
    for c in u["recent"]["commitContributionsByRepository"]:
        r = c["repository"]
        if r["isPrivate"]:
            continue
        per_day = {}
        for n in c["contributions"]["nodes"]:
            per_day[n["occurredAt"][:10]] = per_day.get(n["occurredAt"][:10], 0) + n["commitCount"]
        active.append({"name": r["name"], "url": r["url"], "pushed": r["pushedAt"],
                       "lang": (r["primaryLanguage"] or {}).get("name") or "",
                       "commits": sum(per_day.values()), "days": per_day})
    active.sort(key=lambda a: (-a["commits"], a["pushed"]))

    return {"year_total": sum(v for k, v in days.items() if k.startswith(str(TODAY.year))),
            "streak": cur, "longest": longest, "stars": stars, "followers": u["followers"]["totalCount"],
            "repos": u["repositories"]["totalCount"], "langs": _top(langs), "pinned": pinned,
            "active": active[: int(cfg.get("active", {}).get("max_repos", 5))]}


def _streaks(days):
    longest = run = 0
    prev = None
    for d in sorted(k for k in days if k <= TODAY.isoformat()):
        date = dt.date.fromisoformat(d)
        run = (run + 1 if prev and (date - prev).days == 1 else 1) if days[d] > 0 else 0
        longest = max(longest, run)
        prev = date
    cur, day = 0, TODAY if days.get(TODAY.isoformat(), 0) > 0 else TODAY - dt.timedelta(days=1)
    while days.get(day.isoformat(), 0) > 0:
        cur, day = cur + 1, day - dt.timedelta(days=1)
    return cur, longest


def _top(sizes):
    n = int(cfg.get("stats", {}).get("top_languages", 5))
    total = sum(sizes.values()) or 1
    ranked = sorted(sizes.items(), key=lambda kv: -kv[1])
    out = [(k, v / total) for k, v in ranked[:n]]
    rest = sum(v for _, v in ranked[n:]) / total
    return out + ([("Other", rest)] if rest > 0.004 else [])


LC_QUERY = """
query($u: String!) {
  allQuestionsCount { difficulty count }
  matchedUser(username: $u) {
    profile { ranking }
    submitStatsGlobal { acSubmissionNum { difficulty count submissions } totalSubmissionNum { difficulty count submissions } }
    userCalendar { streak totalActiveDays submissionCalendar }
  }
  recentAcSubmissionList(username: $u, limit: 3) { title }
}"""


def fetch_leetcode(user):
    d = _post("https://leetcode.com/graphql", {"query": LC_QUERY, "variables": {"u": user}},
              {"Referer": f"https://leetcode.com/u/{user}/", "Origin": "https://leetcode.com",
               "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"})["data"]
    mu = d["matchedUser"]
    if not mu:
        raise RuntimeError(f"LeetCode user {user!r} not found")
    totals = {q["difficulty"]: q["count"] for q in d["allQuestionsCount"]}
    ac = {q["difficulty"]: q for q in mu["submitStatsGlobal"]["acSubmissionNum"]}
    tot = {q["difficulty"]: q for q in mu["submitStatsGlobal"]["totalSubmissionNum"]}
    cal = {dt.datetime.fromtimestamp(int(k), dt.timezone.utc).date().isoformat(): v
           for k, v in json.loads(mu["userCalendar"]["submissionCalendar"] or "{}").items()}
    keys = ("All", "Easy", "Medium", "Hard")
    return {"solved": {k: ac[k]["count"] for k in keys}, "total": {k: totals.get(k, 0) for k in keys},
            "ranking": mu["profile"]["ranking"], "streak": mu["userCalendar"]["streak"],
            "active_days": mu["userCalendar"]["totalActiveDays"],
            "acceptance": ac["All"]["submissions"] / max(1, tot["All"]["submissions"]) * 100,
            "calendar": cal, "recent": [r["title"] for r in d["recentAcSubmissionList"]][:3]}


def sample_data():
    """Made-up numbers for `build.py --preview`. Never published."""
    rnd = random.Random(3)

    def ago(h):
        return (NOW - dt.timedelta(hours=h)).isoformat()

    def spark(seed):
        r = random.Random(seed)
        return {(TODAY - dt.timedelta(days=i)).isoformat(): r.choice([0, 0, 1, 2, 4, 6]) for i in range(30)}
    g = {"year_total": 642, "streak": 9, "longest": 34, "stars": 57, "followers": 48, "repos": 31,
         "langs": [("JavaScript", .41), ("Java", .22), ("Python", .14), ("C", .09), ("PHP", .07), ("Other", .07)],
         "pinned": [
             {"name": "sample-pinned-repo", "url": "#", "desc": "Preview card: your real pins replace these when the Action runs.",
              "stars": 12, "forks": 3, "pushed": ago(5), "lang": "JavaScript", "topics": ["devops", "grafana", "docker"]},
             {"name": "another-sample", "url": "#", "desc": "Long descriptions wrap onto up to three lines and get an ellipsis when they run longer than the card can hold, like this one.",
              "stars": 4, "forks": 1, "pushed": ago(60), "lang": "Java", "topics": ["dsa"]},
             {"name": "third-sample", "url": "#", "desc": "Short one.", "stars": 0, "forks": 0, "pushed": ago(400), "lang": "Python", "topics": []},
             {"name": "fourth-sample", "url": "#", "desc": "Cards follow your pins, in the same order.", "stars": 7, "forks": 2,
              "pushed": ago(30), "lang": "C", "topics": ["systems"]}],
         "active": [{"name": n, "url": "#", "pushed": ago(h), "lang": l, "commits": c, "days": spark(i)}
                    for i, (n, h, l, c) in enumerate([("sample-active-repo", 2, "JavaScript", 46), ("another-repo", 20, "Java", 23),
                                                      ("third-repo", 120, "Python", 9), ("fourth", 300, "C", 3)])]}
    lc = {"solved": {"All": 214, "Easy": 102, "Medium": 96, "Hard": 16}, "total": {"All": 3400, "Easy": 860, "Medium": 1780, "Hard": 760},
          "ranking": 412345, "streak": 6, "active_days": 133, "acceptance": 61.4,
          "calendar": {(TODAY - dt.timedelta(days=i)).isoformat(): rnd.choice([0, 0, 0, 1, 2, 3, 6]) for i in range(365)},
          "recent": ["Two Sum", "LRU Cache", "Merge Intervals"]}
    return g, lc


# ===================================================================== helpers

def fmt(n):
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}"


def ago(iso):
    if not iso:
        return ""
    s = (NOW - dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    for unit, sec in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600), ("m", 60)):
        if s >= sec:
            return f"{int(s // sec)}{unit} ago"
    return "just now"


def stamp():
    return "synced " + NOW.strftime("%H:%M UTC")


# ===================================================================== cards

def stats_card(g):
    W = 600
    try:
        H = json.loads((PATHS.generated / "layout.json").read_text())["intro_height"]
    except Exception:
        H = 360
    tiles = [(fmt(g["year_total"]), f"contributions in {TODAY.year}"), (f'{g["streak"]}d', "current streak"),
             (f'{g["longest"]}d', "longest streak"), (fmt(g["stars"]), "stars earned"),
             (fmt(g["repos"]), "public repos"), (fmt(g["followers"]), "followers")]
    out = []
    for i, (v, label) in enumerate(tiles):
        x, y = 26 + (i % 3) * 186, 66 + (i // 3) * 92
        hot = i == 1 and g["streak"] > 0
        out.append(f"""<g class="rise" style="animation-delay:{.1 + i * .08:.2f}s">
    <rect x="{x}" y="{y}" width="174" height="80" rx="14" fill="{C.deep}" fill-opacity=".55" stroke="{C.accent if hot else C.border}" stroke-opacity="{.7 if hot else 1}"/>
    <text x="{x + 16}" y="{y + 42}" font-family="{SANS}" font-size="30" font-weight="800" fill="{C.accent if hot or i == 0 else C.text}">{escape(v)}</text>
    {mono(x + 16, y + 64, label, 11.5, C.text_faint)}</g>""")
    y0, x, bw = H - 82, 26, W - 52
    bar, legend, lx = [], [], 26
    for i, (name, frac) in enumerate(g["langs"]):
        col = C.ramp[i % len(C.ramp)]
        w = max(2, frac * bw)
        bar.append(f'<rect x="{x:.1f}" y="{y0}" width="{w:.1f}" height="10" fill="{col}"/>')
        x += w
        item = f"{name} {frac * 100:.0f}%"
        if lx + mono_w(item, 11.5) + 20 < W - 20:
            legend.append(f'<circle cx="{lx + 4}" cy="{y0 + 37}" r="4" fill="{col}"/>' + mono(lx + 14, y0 + 41, item, 11.5, C.text_dim))
            lx += mono_w(item, 11.5) + 32
    body = window(W, H, "github --stats", stamp(), "s") + "".join(out) + f"""
  {mono(26, y0 - 12, "top languages", 11.5, C.text_faint)}
  <clipPath id="lb"><rect x="26" y="{y0}" width="{bw}" height="10" rx="5"/></clipPath>
  <g clip-path="url(#lb)">{''.join(bar)}</g>{''.join(legend)}"""
    return doc(W, H, body, "GitHub stats")


def pinned_card(p, i):
    W, H = 600, 230
    topics, tx = [], 26
    for name in p["topics"][:4]:
        w = mono_w(name, 11) + 20
        if tx + w > W - 26:
            break
        topics.append(f'<rect x="{tx:.1f}" y="152" width="{w:.1f}" height="24" rx="8" fill="{C.accent}" fill-opacity=".1" '
                      f'stroke="{C.accent}" stroke-opacity=".35"/>' + mono(tx + 10, 168, name, 11, C.accent))
        tx += w + 8
    meta, mx = [], 26
    if p["lang"]:
        meta.append(f'<circle cx="{mx + 5}" cy="{H - 30}" r="5" fill="{C.accent}"/>' + mono(mx + 16, H - 26, p["lang"], 12, C.text_dim))
        mx += mono_w(p["lang"], 12) + 40
    star = "M12 2l2.9 6.6 7.1.6-5.4 4.7 1.6 7L12 17.3 5.8 20.9l1.6-7L2 9.2l7.1-.6z"
    fork = "M6 3a3 3 0 0 1 1 5.83V10a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2V8.83a3 3 0 1 1 2 0V10a4 4 0 0 1-4 4h-2v1.17a3 3 0 1 1-2 0V14H9a4 4 0 0 1-4-4V8.83A3 3 0 0 1 6 3z"
    for glyph, n in ((star, p["stars"]), (fork, p["forks"])):
        meta.append(f'<path transform="translate({mx} {H - 39}) scale(.62)" d="{glyph}" fill="{C.text_faint}"/>' + mono(mx + 20, H - 26, str(n), 12, C.text_dim))
        mx += 20 + mono_w(str(n), 12) + 22
    body = f"""
  <defs>
    <linearGradient id="pb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{C.surface}"/><stop offset="1" stop-color="{C.card}"/></linearGradient>
    <linearGradient id="pr" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{W}" y2="{H}">
      <stop offset="0" stop-color="{C.accent}" stop-opacity=".8"/><stop offset=".4" stop-color="{C.border}"/><stop offset="1" stop-color="{C.border}"/>
      <animateTransform attributeName="gradientTransform" type="rotate" values="0 {W / 2} {H / 2};360 {W / 2} {H / 2}" dur="{11 + i}s" repeatCount="indefinite"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="18" fill="url(#pb)" stroke="url(#pr)" stroke-width="1.5"/>
  <rect x="1" y="30" width="4" height="44" rx="2" fill="{C.accent}"/>
  {mono(26, 34, f"pinned / 0{i + 1}", 11.5, C.text_faint)}
  <text x="26" y="66" font-family="{SANS}" font-size="25" font-weight="800" fill="{C.text}">{escape(clip(p["name"], 32))}</text>
  {mono(W - 24, 34, "updated " + ago(p["pushed"]), 11.5, C.text_faint, anchor="end")}
  {''.join(mono(26, 96 + k * 19, line, 13, C.text_dim) for k, line in enumerate(wrap(p["desc"] or "No description yet.", 64, 3)))}
  {''.join(topics)}{''.join(meta)}
  {mono(W - 24, H - 26, "open repo ↗", 12, C.accent, anchor="end")}"""
    return doc(W, H, body, f"{p['name']}: {p['desc']}")


def active_card(g):
    act, W, row = g["active"], 1200, 66
    H = 96 + max(1, len(act)) * row + 16
    days_back = int(cfg.get("active", {}).get("days", 30))
    out = [] if act else [mono(W / 2, 140, "quiet month. probably touching grass.", 15, C.text_dim, anchor="middle")]
    top = max([a["commits"] for a in act] + [1])
    for i, a in enumerate(act):
        y = 78 + i * row
        hot = a["pushed"] and (NOW - dt.datetime.fromisoformat(a["pushed"].replace("Z", "+00:00"))).total_seconds() < 86400
        vals = [a["days"].get((TODAY - dt.timedelta(days=29 - k)).isoformat(), 0) for k in range(30)]
        vmax = max(vals + [1])
        bars = "".join(
            f'<rect x="{760 + k * 9:.1f}" y="{y + 44 - (6 + 30 * v / vmax if v else 3):.1f}" width="6" height="{6 + 30 * v / vmax if v else 3:.1f}" '
            f'rx="2" fill="{C.accent if v else C.divider}" fill-opacity="{.35 + .65 * v / vmax if v else 1:.2f}"/>' for k, v in enumerate(vals))
        w = max(6, 260 * a["commits"] / top)
        dot_col = C.online if hot else C.divider
        dot = (f'<circle class="pulse" cx="{W - 46}" cy="{y + 22}" r="4.5" fill="{dot_col}"/>' if hot else "") + \
              f'<circle cx="{W - 46}" cy="{y + 22}" r="4.5" fill="{dot_col}"/>'
        meta = " · ".join(x for x in (a["lang"].lower(), "pushed " + ago(a["pushed"])) if x)
        out.append(f"""<g class="rise" style="animation-delay:{.15 + i * .1:.2f}s">
    {f'<line x1="26" y1="{y - 8}" x2="{W - 26}" y2="{y - 8}" stroke="{C.border}"/>' if i else ''}
    {mono(30, y + 28, f"{i + 1:02d}", 13, C.text_faint)}
    <text x="70" y="{y + 22}" font-family="{SANS}" font-size="19" font-weight="700" fill="{C.text}">{escape(clip(a["name"], 30))}</text>
    {mono(70, y + 44, clip(meta, 46), 11.5, C.text_faint)}
    <rect x="430" y="{y + 16}" width="260" height="8" rx="4" fill="{C.border}"/>
    <rect x="430" y="{y + 16}" width="{w:.1f}" height="8" rx="4" fill="{C.accent}">{grow("width", 0, w, .3 + i * .1, 1.1)}</rect>
    {mono(430, y + 44, f'{a["commits"]} commit{"s" if a["commits"] != 1 else ""} · {days_back}d', 11.5, C.text_dim)}
    {bars}{dot}{mono(W - 60, y + 46, "live" if hot else "idle", 10.5, C.online if hot else C.text_faint, anchor="end")}</g>""")
    body = window(W, H, f"git log --author=me --since={days_back}.days", "updated " + NOW.strftime("%d %b %H:%M UTC"), "a") + "".join(out)
    return doc(W, H, body, "repos I am actively committing to")


def leetcode_card(lc, user):
    W, H = 1200, 330
    s, t = lc["solved"], lc["total"]
    cx, cy, r = 150, 190, 92
    circ = 2 * math.pi * r
    end = circ * (1 - max(s["All"] / max(1, t["All"]), .015))
    bars = []
    for i, (k, col) in enumerate((("Easy", C.easy), ("Medium", C.accent), ("Hard", C.hot))):
        y, w = 112 + i * 66, max(6, 340 * s[k] / max(1, t[k]))
        bars.append(f"""<g class="rise" style="animation-delay:{.2 + i * .12:.2f}s">
    {mono(300, y, k.lower(), 13, C.text_dim)}{mono(640, y, f'{s[k]} / {t[k]}', 13, C.text, anchor="end")}
    <rect x="300" y="{y + 12}" width="340" height="10" rx="5" fill="{C.border}"/>
    <rect x="300" y="{y + 12}" width="{w:.1f}" height="10" rx="5" fill="{col}">{grow("width", 0, w, .4 + i * .15, 1.2)}</rect></g>""")
    weeks, cs, gp, hx, hy = 28, 13, 3.5, 700, 92
    start = TODAY - dt.timedelta(days=TODAY.weekday() + 1 + 7 * (weeks - 1))
    cells = []
    for wk in range(weeks):
        for d in range(7):
            day = start + dt.timedelta(days=wk * 7 + d)
            if day <= TODAY:
                n = lc["calendar"].get(day.isoformat(), 0)
                lvl = 0 if n == 0 else 1 if n < 2 else 2 if n < 4 else 3 if n < 7 else 4
                cells.append(f'<rect x="{hx + wk * (cs + gp):.1f}" y="{hy + d * (cs + gp):.1f}" width="{cs}" height="{cs}" rx="3" fill="{C.heat[lvl]}"/>')
    hw = weeks * (cs + gp) - gp
    ly = hy + 7 * (cs + gp) + 8
    legend = "".join(f'<rect x="{hx + hw - 5 * 17 + i * 17:.1f}" y="{ly}" width="12" height="12" rx="3" fill="{c}"/>' for i, c in enumerate(C.heat))
    chips = [("rank", f'#{lc["ranking"]:,}' if lc["ranking"] else "n/a"), ("streak", f'{lc["streak"]}d'),
             ("active", f'{lc["active_days"]}d'), ("acc", f'{lc["acceptance"]:.1f}%')]
    widths = [mono_w(a, 11) + mono_w(b, 13) + 30 for a, b in chips]
    gap, x, chip_svg = (hw - sum(widths)) / (len(chips) - 1), hx, []
    for (label, val), w in zip(chips, widths):
        chip_svg.append(f'<rect x="{x:.1f}" y="262" width="{w:.1f}" height="32" rx="10" fill="{C.deep}" fill-opacity=".55" stroke="{C.border}"/>'
                        + mono(x + 12, 282, label, 11, C.text_faint) + mono(x + 18 + mono_w(label, 11), 283, val, 13, C.accent, 'font-weight="700"'))
        x += w + gap
    recent = mono(300, 312, clip("last AC: " + " · ".join(lc["recent"]), 50), 11.5, C.text_faint) if lc["recent"] else ""
    body = window(W, H, f"leetcode --user {user}", stamp(), "l") + f"""
  <defs><linearGradient id="lcg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{C.accent_light}"/><stop offset="1" stop-color="{C.hot}"/></linearGradient></defs>
  {icons.draw("LeetCode", 26, 62, 20, C.accent)}{mono(56, 78, "problems solved", 13, C.text_dim)}
  <circle cx="{cx}" cy="{cy}" r="{r}" stroke="{C.border}" stroke-width="12"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" stroke="url(#lcg)" stroke-width="12" stroke-linecap="round" stroke-dasharray="{circ:.1f}"
    stroke-dashoffset="{end:.1f}" transform="rotate(-90 {cx} {cy})">{grow("stroke-dashoffset", circ, end, .3, 1.6)}</circle>
  <text x="{cx}" y="{cy + 8}" text-anchor="middle" font-family="{SANS}" font-size="50" font-weight="800" fill="{C.text}">{s["All"]}</text>
  {mono(cx, cy + 34, f'/ {t["All"]} solved', 12.5, C.text_faint, anchor="middle")}
  {''.join(bars)}{recent}
  {mono(hx, 78, f"submissions · last {weeks} weeks", 13, C.text_dim)}
  {''.join(cells)}{mono(hx + hw - 5 * 17 - 10, ly + 10, "less", 10.5, C.text_faint, anchor="end")}{legend}
  {''.join(chip_svg)}"""
    return doc(W, H, body, f"LeetCode: {s['All']} solved")


# ===================================================================== build

def build(sample=False, out_dir=None):
    """Fetch data and write the live cards. Returns the GitHub data (or None)."""
    out_dir = out_dir or PATHS.dist
    out_dir.mkdir(parents=True, exist_ok=True)
    lc_user = cfg["me"].get("leetcode", "")
    if sample:
        g, lc = sample_data()
    else:
        g = lc = None
        try:
            g = fetch_github(os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN"))
        except Exception as e:
            print(f"::warning::GitHub data unavailable ({e}); keeping the last published cards")
        if lc_user:
            try:
                lc = fetch_leetcode(lc_user)
            except Exception as e:
                print(f"::warning::LeetCode data unavailable ({e}); keeping the last published card")

    if g:
        (out_dir / "stats.svg").write_text(stats_card(g), encoding="utf-8")
        (out_dir / "active.svg").write_text(active_card(g), encoding="utf-8")
        for old in out_dir.glob("pinned-*.svg"):
            old.unlink()
        for i, p in enumerate(g["pinned"]):
            (out_dir / f"pinned-{i + 1}.svg").write_text(pinned_card(p, i), encoding="utf-8")
        if not sample:
            PINNED_JSON.write_text(json.dumps([{"name": p["name"], "url": p["url"]} for p in g["pinned"]], indent=1),
                                   encoding="utf-8")
        print(f"live: {len(g['pinned'])} pinned, {len(g['active'])} active repos")
    if lc:
        (out_dir / "leetcode.svg").write_text(leetcode_card(lc, lc_user), encoding="utf-8")
        print(f"live: leetcode {lc['solved']['All']} solved")
    return g
