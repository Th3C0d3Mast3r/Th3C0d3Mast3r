"""Small SVG building blocks shared by every card."""

from xml.sax.saxutils import escape

from .config import C

SANS = "'Inter','SF Pro Display',-apple-system,BlinkMacSystemFont,'Segoe UI','Helvetica Neue',Arial,sans-serif"
MONO = "'JetBrains Mono','SF Mono',ui-monospace,Menlo,Consolas,'DejaVu Sans Mono','Liberation Mono',monospace"
CW = 0.6  # monospace advance per em; textLength pins it so layout is identical on every OS

# Entrance + utility animations. Cards always rest on their *finished* state,
# so viewers that don't animate (some mobile apps) still show everything.
BASE_STYLE = """
  .rise { animation: rise .9s cubic-bezier(.2,.8,.2,1) backwards; }
  @keyframes rise { from { opacity: 0; transform: translateY(10px); } }
  .pulse { transform-box: fill-box; transform-origin: center; animation: pulse 2s ease-out infinite; }
  @keyframes pulse { from { transform: scale(1); opacity: .8; } to { transform: scale(3.2); opacity: 0; } }
  .cur { animation: blink 1s steps(1) infinite; }
  @keyframes blink { 50% { opacity: 0; } }
"""


def mono_w(text, size):
    return len(text) * size * CW


def mono(x, y, text, size, fill, extra="", anchor="start"):
    """Monospace text with an exact width."""
    w = mono_w(text, size)
    if anchor == "middle":
        x -= w / 2
    elif anchor == "end":
        x -= w
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{MONO}" font-size="{size}" fill="{fill}" '
            f'textLength="{w:.1f}" lengthAdjust="spacingAndGlyphs" xml:space="preserve" {extra}>{escape(text)}</text>')


def sans(x, y, text, size, fill, weight=600, extra="", anchor="start"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{SANS}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" {extra}>{escape(text)}</text>')


def doc(w, h, body, label, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{escape(label)}" fill="none">\n<title>{escape(label)}</title>\n'
            f'<style>{BASE_STYLE}{style}</style>{body}\n</svg>\n')


def grow(attr, start, end, delay, dur):
    """Animate `attr` from start to end after `delay`; the element itself must already hold `end`."""
    total = delay + dur
    k = delay / total
    return (f'<animate attributeName="{attr}" values="{start:.1f};{start:.1f};{end:.1f}" keyTimes="0;{k:.3f};1" '
            f'dur="{total:.2f}s" fill="freeze" calcMode="spline" keySplines="0 0 1 1;.2 .8 .2 1"/>')


def discrete(points, total):
    """[(seconds, value)] -> (keyTimes, values) for a calcMode="discrete" loop of `total` seconds."""
    kt, vs, last = [], [], -1.0
    for t, v in sorted(points, key=lambda p: p[0]):
        k = round(max(0.0, min(t, total)) / total, 5)
        if k <= last:
            vs[-1] = v
            continue
        kt.append(k)
        vs.append(v)
        last = k
    if kt[0] != 0:
        kt.insert(0, 0.0)
        vs.insert(0, 0)
    return ";".join(f"{k:g}" for k in kt), ";".join(f"{v:g}" for v in vs)


def typing(start, n, cw, cps):
    """Clip-width keyframes that reveal n characters one by one."""
    return [(0, 0)] + [(start + i / cps, i * cw) for i in range(1, n + 1)]


def window(w, h, title, right="", uid="w"):
    """macOS-style card chrome with a slowly orbiting accent rim."""
    return f"""
  <defs>
    <linearGradient id="{uid}bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{C.surface}"/><stop offset="1" stop-color="{C.card}"/>
    </linearGradient>
    <linearGradient id="{uid}rim" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{w}" y2="{h}">
      <stop offset="0" stop-color="{C.accent}" stop-opacity=".85"/>
      <stop offset=".35" stop-color="{C.border}" stop-opacity=".9"/>
      <stop offset=".7" stop-color="{C.border}" stop-opacity=".9"/>
      <stop offset="1" stop-color="{C.accent}" stop-opacity=".35"/>
      <animateTransform attributeName="gradientTransform" type="rotate"
        values="0 {w / 2} {h / 2};360 {w / 2} {h / 2}" dur="14s" repeatCount="indefinite"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="url(#{uid}bg)" stroke="url(#{uid}rim)" stroke-width="1.5"/>
  <line x1="1" y1="46" x2="{w - 1}" y2="46" stroke="{C.border}"/>
  <circle cx="26" cy="23" r="6" fill="#ff5f57"/><circle cx="46" cy="23" r="6" fill="#febc2e"/><circle cx="66" cy="23" r="6" fill="#28c840"/>
  {mono(90, 28, title, 13, C.text_dim)}
  {mono(w - 22, 28, right, 12, C.text_faint, anchor="end") if right else ""}"""


def clip(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def wrap(text, width, lines):
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}" if cur else w
        else:
            out.append(cur)
            cur = w
            if len(out) == lines:
                break
    if len(out) < lines and cur:
        out.append(cur)
    if out and " ".join(out) != " ".join(words):
        out[-1] = clip(out[-1], width - 1) + ("" if out[-1].endswith("…") else "…")
    return [clip(o, width) for o in out]
