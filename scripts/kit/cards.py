"""Cards that only change when you edit profile.toml: terminal, toolbox, section headers, footer."""

import json
import re

from . import icons
from .config import PATHS, C, cfg
from .svg import SANS, discrete, doc, mono, mono_w, sans, typing, window
from xml.sax.saxutils import escape


def _write(name, svg):
    PATHS.generated.mkdir(parents=True, exist_ok=True)
    (PATHS.generated / name).write_text(svg, encoding="utf-8")


# ------------------------------------------------------------------ section header

def section(slug, number):
    s = cfg["sections"][slug]
    title, note = s["title"].upper(), s.get("note", "")
    W, H = 1200, 76
    x_line = 112 + len(title) * (22 * .70 + 3) + 22
    x_end = W - 28 - mono_w(note, 12) - 22
    body = f"""
  <defs><linearGradient id="ln" gradientUnits="userSpaceOnUse" x1="{x_line:.0f}" x2="{x_end:.0f}" y1="0" y2="0">
    <stop offset="0" stop-color="{C.accent}" stop-opacity=".9"/><stop offset=".3" stop-color="{C.divider}"/>
    <stop offset="1" stop-color="{C.divider}" stop-opacity=".15"/></linearGradient></defs>
  <rect x="1" y="6" width="{W - 2}" height="{H - 12}" rx="18" fill="{C.card}" stroke="{C.border}" stroke-width="1.5"/>
  <rect x="14" y="18" width="78" height="40" rx="11" fill="{C.surface}" stroke="{C.border}"/>
  {mono(53, 44.5, number, 19, C.accent, 'font-weight="700"', anchor="middle")}
  <text x="112" y="46.5" font-family="{SANS}" font-size="22" font-weight="800" letter-spacing="3" fill="{C.text}">{escape(title)}</text>
  <line x1="{x_line:.0f}" y1="38" x2="{x_end:.0f}" y2="38" stroke="url(#ln)" stroke-width="1.5"/>
  <circle r="3.2" cy="38" cx="{x_line:.0f}" fill="{C.accent}">
    <animate attributeName="cx" values="{x_line:.0f};{x_end:.0f}" dur="3.6s" repeatCount="indefinite" calcMode="spline" keyTimes="0;1" keySplines=".6 0 .4 1"/>
    <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.1;.85;1" dur="3.6s" repeatCount="indefinite"/></circle>
  {mono(W - 28, 43, note, 12, C.text_faint, anchor="end")}"""
    _write(f"section-{slug}.svg", doc(W, H, body, title))


# ------------------------------------------------------------------ terminal

def _spans(text):
    """'plain **yellow** plain' -> [(text, highlighted?)]"""
    parts = re.split(r"\*\*(.+?)\*\*", text)
    return [(p, i % 2 == 1) for i, p in enumerate(parts) if p]


def terminal():
    lines = cfg.get("terminal", [])
    size, cw = 14, 14 * .6
    W = 600
    H = max(220, 84 + len(lines) * 52 + 16)
    end_pause = 6.0
    t, y, parts = .6, 84, []
    x0 = 26 + 4 * cw
    max_chars = int((W - x0 - 20) / cw)

    timings = []
    for ln in lines:
        timings.append(t)
        t += len(ln["cmd"]) / 15 + .5 + .45
    cycle = t + end_pause
    end = cycle - .8

    for ln, t0 in zip(lines, timings):
        cmd = ln["cmd"][:max_chars - 2]
        n = len(cmd)
        pts = typing(t0, n, cw, 15) + [(end, 0)]
        kt, vals = discrete(pts, cycle)
        vk, vv = discrete([(0, 0), (t0 - .05, 1), (end, 0)], cycle)
        ck, cv = discrete([(0, 0), (t0 - .05, 1), (t0 + n / 15 + .4, 0)], cycle)
        cx = ";".join(f"{x0 + float(v):.1f}" for v in vals.split(";"))
        anim = f'calcMode="discrete" dur="{cycle:.2f}s" repeatCount="indefinite"'
        # resting state = fully typed, so non-animating viewers see the whole terminal
        parts.append(f"""
  <g><animate attributeName="opacity" {anim} keyTimes="{vk}" values="{vv}"/>
    {mono(26, y, "❯", size, C.accent)}{mono(26 + 2 * cw, y, "~", size, C.text_dim)}</g>
  <clipPath id="c{y}"><rect x="{x0:.1f}" y="{y - 16}" height="22" width="{n * cw:.1f}">
    <animate attributeName="width" {anim} keyTimes="{kt}" values="{vals}"/></rect></clipPath>
  <g clip-path="url(#c{y})">{mono(x0, y, cmd, size, C.text)}</g>
  <g opacity="0"><animate attributeName="opacity" {anim} keyTimes="{ck}" values="{cv}"/>
    <rect class="cur" y="{y - 13}" width="{cw * .6:.1f}" height="17" rx="1.5" fill="{C.accent}" x="{x0:.1f}">
    <animate attributeName="x" {anim} keyTimes="{kt}" values="{cx}"/></rect></g>""")
        y += 25
        out_t = t0 + n / 15 + .5
        x, spans, used = x0, [], 0
        for text, hi in _spans(ln["out"]):
            text = text[: max(0, max_chars - used)]
            used += len(text)
            spans.append(mono(x, y, text, size, C.accent if hi else C.text_dim, 'font-weight="700"' if hi else ""))
            x += len(text) * cw
        ok, ov = discrete([(0, 0), (out_t, 1), (end, 0)], cycle)
        parts.append(f'<g><animate attributeName="opacity" {anim} keyTimes="{ok}" values="{ov}"/>{"".join(spans)}</g>')
        y += 27
    ik, iv = discrete([(0, 0), (t, 1), (end, 0)], cycle)
    parts.append(f"""<g><animate attributeName="opacity" calcMode="discrete" dur="{cycle:.2f}s" repeatCount="indefinite" keyTimes="{ik}" values="{iv}"/>
    {mono(26, y, "❯", size, C.accent)}{mono(26 + 2 * cw, y, "~", size, C.text_dim)}
    <rect class="cur" x="{x0:.1f}" y="{y - 13}" width="{cw * .6:.1f}" height="17" rx="1.5" fill="{C.accent}"/></g>""")
    user = cfg["me"]["github"].lower()
    _write("terminal.svg", doc(W, H, window(W, H, f"{user}@github: ~", "zsh", "t") + "".join(parts), "whoami"))
    # the stats card sits next to this one and matches its height
    (PATHS.generated / "layout.json").write_text(json.dumps({"intro_height": H}), encoding="utf-8")


# ------------------------------------------------------------------ toolbox

def toolbox():
    groups = cfg.get("toolbox", {})
    W = 1200
    size, chip_h, gap = 13.5, 38, 10
    label_w = max([mono_w(g + " /", 13) for g in groups] + [80]) + 50
    rows, y, delay, count = [], 70, 0.0, 0
    for group, items in groups.items():
        x = label_w
        row = [mono(32, y + 24, group, 13, C.accent, 'font-weight="700"'),
               mono(32 + mono_w(group, 13) + 4, y + 24, "/", 13, C.text_faint)]
        for item in items:
            name = icons.name_of(item)
            w = 16 + 18 + 10 + mono_w(name, size) + 16
            if x + w > W - 30:
                x, y = label_w, y + chip_h + gap
            row.append(f"""<g class="rise" style="animation-delay:{delay:.2f}s">
      <rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{chip_h}" rx="11" fill="{C.surface}" stroke="{C.border}"/>
      {icons.draw(item, x + 15, y + 10, 18, C.accent)}
      {mono(x + 43, y + 24, name, size, C.text)}</g>""")
            x += w + gap
            delay += .035
            count += 1
        rows.append("".join(row))
        y += chip_h + gap + 8
    H = y + 18
    style = """
    .sweep { animation: sweep 7s ease-in-out infinite; }
    @keyframes sweep { 0% { transform: translateX(300px); } 60%,100% { transform: translateX(2200px); } }"""
    body = f"""
  <defs>
    <linearGradient id="tb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{C.card}"/><stop offset="1" stop-color="{C.deep}"/></linearGradient>
    <linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="{C.accent}" stop-opacity="0"/>
      <stop offset=".5" stop-color="{C.accent}" stop-opacity=".09"/><stop offset="1" stop-color="{C.accent}" stop-opacity="0"/></linearGradient>
    <clipPath id="tc"><rect width="{W}" height="{H}" rx="20"/></clipPath>
  </defs>
  <rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20" fill="url(#tb)" stroke="{C.border}" stroke-width="1.5"/>
  {mono(32, 40, "~/toolbox", 14, C.text_dim)}{mono(W - 32, 40, f"{count} tools · always learning", 12, C.text_faint, anchor="end")}
  <line x1="32" y1="54" x2="{W - 32}" y2="54" stroke="{C.border}"/>
  {''.join(rows)}
  <g clip-path="url(#tc)"><rect class="sweep" x="-700" y="0" width="300" height="{H}" fill="url(#sh)" transform="skewX(-18)"/></g>"""
    _write("toolbox.svg", doc(W, H, body, "toolbox", style))
    icons.save()


# ------------------------------------------------------------------ footer

def footer():
    f = cfg.get("footer", {})
    W, H = 1200, 200
    body = f"""
  <defs>
    <linearGradient id="fb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{C.surface}"/><stop offset="1" stop-color="{C.deep}"/></linearGradient>
    <linearGradient id="xp" x1="0" x2="1"><stop offset="0" stop-color="{C.accent_dark}"/><stop offset="1" stop-color="{C.accent_light}"/></linearGradient>
  </defs>
  <rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20" fill="url(#fb)" stroke="{C.border}" stroke-width="1.5"/>
  {mono(W / 2, 46, f"★  {f.get('badge', '')}  ★", 14, C.accent, 'font-weight="700"', anchor="middle")}
  {sans(W / 2, 92, f.get("message", ""), 24, C.text, 700, anchor="middle")}
  <rect x="{W / 2 - 260}" y="118" width="520" height="12" rx="6" fill="{C.border}"/>
  <rect x="{W / 2 - 260}" y="118" width="520" height="12" rx="6" fill="url(#xp)">
    <animate attributeName="width" values="0;520;520;0" keyTimes="0;.35;.92;1" dur="7s" repeatCount="indefinite" calcMode="spline" keySplines=".2 .8 .2 1;0 0 1 1;0 0 1 1"/>
  </rect>
  <g><animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;.33;.36;.92;1" dur="7s" repeatCount="indefinite"/>
    {mono(W / 2 + 274, 129, f.get("reward", ""), 13, C.accent, 'font-weight="700"')}</g>
  {mono(W / 2, 166, f.get("signoff", ""), 13, C.text_faint, anchor="middle")}"""
    _write("footer.svg", doc(W, H, body, f.get("message", "footer")))


def build(sections_used):
    """sections_used: {slug: '01', ...} for the section headers actually on the page."""
    for old in PATHS.generated.glob("section-*.svg"):
        old.unlink()
    for slug, number in sections_used.items():
        section(slug, number)
    terminal()
    toolbox()
    footer()
    print(f"cards: terminal, toolbox, footer, {len(sections_used)} section headers")
