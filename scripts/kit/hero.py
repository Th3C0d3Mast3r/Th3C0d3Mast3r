"""The iPhone-lock-screen hero: backdrop -> giant word -> you (cut out).

Photos swap with a pixelate transition while the word behind you changes.
Everything it shows comes from [hero] and [colors] in profile.toml.
Needs: pillow, opencv-python-headless, fonttools (+ rembg for background removal).
"""

import base64
import hashlib
import io
import json
import random

from .config import C, PATHS, cfg

W, H = 1200, 620
STEP = 0.075               # seconds per pixelation step
LEVELS = [7, 14, 26, 44]   # block sizes, fine -> chunky
HEAD_Y = 205               # where the top of every head lands
CAP_TOP, CAP_H = 128, 232  # the giant word's box (heads overlap its lower part)
SUPER = 1.5                # photo resolution vs SVG units, crisp on retina
OUT = PATHS.generated / "hero.svg"
STAMP = PATHS.generated / ".hero-inputs"


# ------------------------------------------------------------------ change detection

def fingerprint():
    """Hash of everything the hero depends on; unchanged -> skip the slow rebuild."""
    h = hashlib.sha256()
    h.update(json.dumps([cfg.get("hero", {}), cfg["colors"]], sort_keys=True).encode())
    h.update(open(__file__, "rb").read())
    for s in cfg.get("hero", {}).get("slides", []):
        h.update((PATHS.photos / s["photo"]).read_bytes())
    return h.hexdigest()


def up_to_date():
    return OUT.exists() and STAMP.exists() and STAMP.read_text().strip() == fingerprint()


# ------------------------------------------------------------------ text -> paths

class PathText:
    def __init__(self, path):
        from fontTools.ttLib import TTFont
        self.f = TTFont(path)
        self.gs = self.f.getGlyphSet()
        self.cmap = self.f.getBestCmap()
        self.upm = self.f["head"].unitsPerEm
        self.cap = getattr(self.f["OS/2"], "sCapHeight", 0) or self.upm * 0.7

    def _glyph(self, ch):
        return self.cmap.get(ord(ch)) or self.cmap.get(ord(ch.upper())) or self.cmap[ord("?")]

    def width(self, text, size, tracking=0.0):
        s = size / self.upm
        return sum(self.gs[self._glyph(c)].width * s + tracking * size for c in text) - tracking * size

    def path(self, text, size, x=0, baseline=0, tracking=0.0):
        from fontTools.pens.svgPathPen import SVGPathPen
        from fontTools.pens.transformPen import TransformPen
        s = size / self.upm
        pen = SVGPathPen(self.gs)
        cx = 0.0
        for ch in text:
            g = self._glyph(ch)
            self.gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x + cx, baseline)))
            cx += self.gs[g].width * s + tracking * size
        return pen.getCommands()


# ------------------------------------------------------------------ photos

def cutout(photo):
    """RGBA array of the subject. Uses the photo as-is if it already has a transparent
    background, otherwise removes the background once and caches it in .cutouts/."""
    import numpy as np
    from PIL import Image
    src = PATHS.photos / photo
    im = Image.open(src)
    if im.mode in ("RGBA", "LA", "P"):
        rgba = np.array(im.convert("RGBA"))
        if (rgba[..., 3] < 10).mean() > 0.05:      # real transparency -> already a cutout
            return rgba
    cache = PATHS.cutouts / (src.stem + ".png")
    if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
        return np.array(Image.open(cache).convert("RGBA"))
    print(f"  removing background: {photo} (first time only)")
    try:
        from rembg import new_session, remove
    except ImportError:
        raise SystemExit("  needs rembg for background removal:  pip install rembg  "
                         "(or push and let the Action do it)")
    out = remove(im.convert("RGB"), session=new_session("isnet-general-use"))
    rgba = _clean(np.array(out.convert("RGBA")))
    PATHS.cutouts.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba).save(cache)
    return rgba


def _clean(rgba):
    """Keep the main subject; drop stray background blobs the model left behind."""
    import cv2
    import numpy as np
    a = rgba[..., 3]
    n, lab, st, _ = cv2.connectedComponentsWithStats((a > 140).astype(np.uint8), 8)
    if n <= 1:
        return rgba
    big = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    keep = np.zeros_like(a)
    for i in range(1, n):
        if i == big or st[i, cv2.CC_STAT_AREA] > 0.08 * st[big, cv2.CC_STAT_AREA]:
            keep[lab == i] = 1
    k = max(3, int(min(a.shape) * 0.006)) | 1
    keep = cv2.GaussianBlur(cv2.dilate(keep, np.ones((k, k), np.uint8)).astype(np.float32), (k, k), 0)
    rgba[..., 3] = (a * np.clip(keep, 0, 1)).astype(np.uint8)
    return rgba


def _feather(rgba):
    """Soften edges where the original photo frame cut the subject off."""
    import numpy as np
    a = rgba[..., 3].astype(np.float32)
    n = max(6, int(min(a.shape) * 0.07))
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    if a[:, :3].max() > 40:
        a[:, :n] *= ramp[None, :]
    if a[:, -3:].max() > 40:
        a[:, -n:] *= ramp[::-1][None, :]
    rgba[..., 3] = a.astype(np.uint8)
    return rgba


def place(photo):
    """Scale so the head sits at HEAD_Y and the body reaches the bottom, centred on the head."""
    import cv2
    import numpy as np
    im = _feather(cutout(photo))
    ys, xs = np.where(im[..., 3] > 60)
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    sh, sw = im.shape[:2]
    scale = (H - HEAD_Y) / sh
    dw, dh = sw * scale, sh * scale
    top = im[: max(4, int(sh * 0.18))]
    hx = np.average(np.arange(sw), weights=top[..., 3].sum(0) + 1e-3)
    x = min(max(W / 2 - hx * scale, 40 - dw * 0.25), W - 40 - dw * 0.75)
    pw, ph = int(round(dw * SUPER)), int(round(dh * SUPER))
    big = cv2.resize(im, (pw, ph), interpolation=cv2.INTER_AREA if pw < sw else cv2.INTER_CUBIC)
    return big, (x, float(H - dh), dw, dh)


def pixelate(rgba, block):
    import cv2
    import numpy as np
    b = max(2, int(round(block * SUPER)))
    h, w = rgba.shape[:2]
    small = cv2.resize(rgba, (max(1, w // b), max(1, h // b)), interpolation=cv2.INTER_AREA)
    small[..., 3] = np.where(small[..., 3] > 110, 255, 0).astype(np.uint8)
    # upscale ourselves with hard edges so every browser shows real blocks
    return cv2.resize(small, (int(round(w / SUPER)), int(round(h / SUPER))), interpolation=cv2.INTER_NEAREST)


def b64(arr, lossless):
    from PIL import Image
    buf = io.BytesIO()
    if lossless:
        Image.fromarray(arr).save(buf, "WEBP", lossless=True, quality=100, method=6)
    else:
        Image.fromarray(arr).save(buf, "WEBP", quality=84, method=6, alpha_quality=90)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


# ------------------------------------------------------------------ chrome

def status_bar(font, text):
    d = font.path(text, 17, x=58, baseline=48)
    bars = "".join(f'<rect x="{1000 + i * 7}" y="{43 - i * 3}" width="4.5" height="{5 + i * 3}" rx="1.2" fill="{C.text}"/>'
                   for i in range(4))
    return f"""<path d="{d}" fill="{C.text}"/>
    <rect x="{W / 2 - 66}" y="20" width="132" height="38" rx="19" fill="#000" stroke="{C.border}" stroke-opacity=".6"/>
    <circle cx="{W / 2 + 40}" cy="39" r="6" fill="#0d0d12"/><circle cx="{W / 2 + 40}" cy="39" r="2.4" fill="#1b2340"/>
    {bars}
    <g transform="translate(1046 35)" stroke="{C.text}" stroke-width="2.3" stroke-linecap="round">
      <path d="M0 4.5a14 14 0 0 1 19 0"/><path d="M3.6 8.3a9 9 0 0 1 11.8 0"/></g>
    <circle cx="1055.5" cy="47" r="2" fill="{C.text}"/>
    <rect x="1080" y="36" width="44" height="15" rx="4.5" stroke="{C.text}" stroke-opacity=".5" stroke-width="1.4"/>
    <rect x="1126" y="40.5" width="2.6" height="6" rx="1.2" fill="{C.text}" fill-opacity=".5"/>
    <rect x="1082.5" y="38.5" height="10" rx="2.6" fill="{C.accent}" width="39">
      <animate attributeName="width" values="12;39;39;12" keyTimes="0;.8;.95;1" dur="9s" repeatCount="indefinite"/></rect>"""


def bottom(font, hint):
    def button(cx, glyph):
        return (f'<g transform="translate({cx} 540)"><circle r="31" fill="{C.surface}" fill-opacity=".82" '
                f'stroke="#fff" stroke-opacity=".08"/>{glyph}</g>')
    torch = button(96, f'<path d="M-6 -13h12l-2 9v15a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2v-15z" fill="{C.text}"/>'
                       f'<rect x="-1.4" y="-1" width="2.8" height="5" rx="1.4" fill="{C.surface}"/>')
    cam = button(W - 96, f'<path d="M-13 -6a3 3 0 0 1 3-3h4l2-3h8l2 3h4a3 3 0 0 1 3 3v13a3 3 0 0 1-3 3h-20a3 3 0 0 1-3-3z" '
                         f'fill="{C.text}"/><circle cy=".5" r="5" fill="{C.surface}"/><circle cy=".5" r="3" fill="{C.text}"/>')
    hw = font.width(hint, 13, tracking=0.16)
    d = font.path(hint, 13, x=W / 2 - hw / 2, baseline=584, tracking=0.16)
    return (torch + cam + f'<g class="hint"><path d="{d}" fill="{C.text}" fill-opacity=".75"/></g>'
            f'<rect x="{W / 2 - 74}" y="600" width="148" height="5.5" rx="2.75" fill="{C.text}" fill-opacity=".85"/>')


# ------------------------------------------------------------------ build

def build(force=False):
    hero = cfg.get("hero", {})
    slides = hero.get("slides", [])
    if not slides:
        print("hero: no slides in profile.toml, skipped")
        return
    if not force and up_to_date():
        print("hero: unchanged, skipped")
        return
    try:
        import cv2  # noqa: F401
        import fontTools  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        print("hero: skipped (pip install -r requirements.txt to build it locally; the Action builds it on push)")
        return

    anton = PathText(PATHS.fonts / "Anton-Regular.ttf")
    inter_sb = PathText(PATHS.fonts / "Inter-SemiBold.otf")
    inter_b = PathText(PATHS.fonts / "Inter-Bold.otf")
    slot = float(hero.get("seconds_per_photo", 4.4))
    total = slot * len(slides)
    k = len(LEVELS)

    words, captions, frames = [], [], []
    for i, s in enumerate(slides):
        word, cap = s["word"].upper(), s["caption"]
        # same cap height for every word (like a clock); shrink only when too wide
        size = CAP_H / (anton.cap / anton.upm)
        wpx = anton.width(word, size, 0.01)
        if wpx > W - 110:
            size *= (W - 110) / wpx
            wpx = anton.width(word, size, 0.01)
        cap_h = size * anton.cap / anton.upm
        base = CAP_TOP + CAP_H - (CAP_H - cap_h) / 2
        first = " first" if i == 0 else ""
        delay = f"animation-delay:{i * slot:.2f}s"
        words.append(f'<g class="w{first}" style="{delay}"><path d="{anton.path(word, size, W / 2 - wpx / 2, base, 0.01)}"/></g>')
        cw = inter_b.width(cap, 18, 0.12)
        captions.append(f'<g class="w{first}" style="{delay}"><path d="{inter_b.path(cap, 18, W / 2 - cw / 2, 110, 0.12)}"/></g>')

        big, (x, y, dw, dh) = place(s["photo"])
        s0, s1 = i * slot, (i + 1) * slot
        seq = [("sharp", big)] + [(lvl, pixelate(big, b)) for lvl, b in enumerate(LEVELS, 1)]
        for lvl, bmp in seq:
            if lvl == "sharp":
                spans = [(s0 + k * STEP, s1 - k * STEP)]
            else:   # chunky blocks first on the way in, last on the way out
                a_in, a_out = s0 + (k - lvl) * STEP, s1 - (k - lvl + 1) * STEP
                spans = [(a_in, a_in + STEP), (a_out, a_out + STEP)]
            pts = [(0, 0)] + [p for a, b in spans for p in ((a, 1), (b, 0))]
            from .svg import discrete
            kt, vals = discrete(pts, total)
            rest = 1 if (i == 0 and lvl == "sharp") else 0   # what non-animating viewers see
            frames.append(
                f'<image href="{b64(bmp, lossless=lvl != "sharp")}" x="{x:.1f}" y="{y:.1f}" width="{dw:.1f}" '
                f'height="{dh:.1f}" preserveAspectRatio="none" opacity="{rest}">'
                f'<animate attributeName="opacity" calcMode="discrete" dur="{total:.2f}s" repeatCount="indefinite" '
                f'keyTimes="{kt}" values="{vals}"/></image>')

    f, e = slot / total * 100, 0.45 / total * 100
    style = f"""
    .w {{ opacity: 0; }} .w.first {{ opacity: 1; }}
    .w, .w.first {{ animation: word {total:.2f}s cubic-bezier(.2,.8,.2,1) infinite both; }}
    @keyframes word {{
      0% {{ opacity: 0; transform: translateY(26px); }}
      {e:.3f}% {{ opacity: 1; transform: translateY(0); }}
      {f - e:.3f}% {{ opacity: 1; transform: translateY(0); }}
      {f:.3f}%, 100% {{ opacity: 0; transform: translateY(-26px); }}
    }}
    .glow {{ transform-box: fill-box; transform-origin: center; animation: breathe 7s ease-in-out infinite alternate; }}
    @keyframes breathe {{ from {{ opacity: .75; transform: scale(.94); }} to {{ opacity: 1; transform: scale(1.06); }} }}
    .tw {{ animation: tw 4s ease-in-out infinite; }}
    @keyframes tw {{ 50% {{ opacity: .1; }} }}
    .hint {{ animation: hint 2.4s ease-in-out infinite; }}
    @keyframes hint {{ 0%,100% {{ opacity: .55; transform: translateY(0); }} 50% {{ opacity: 1; transform: translateY(-4px); }} }}
    """

    rnd = random.Random(42)
    stars = []
    for _ in range(55):
        sx, sy = rnd.uniform(24, W - 24), rnd.uniform(70, H - 120)
        if abs(sx - W / 2) < 300 and sy > 200:
            continue
        col = C.accent if rnd.random() < .25 else "#ffffff"
        stars.append(f'<circle class="tw" cx="{sx:.0f}" cy="{sy:.0f}" r="{rnd.choice([.6, .8, 1.0, 1.3])}" fill="{col}" '
                     f'opacity=".6" style="animation-delay:{rnd.uniform(0, 4):.2f}s;animation-duration:{rnd.uniform(2.8, 6):.1f}s"/>')

    # bloom colour = accent, expressed as a colour matrix
    r, g, b = (int(C.accent[i:i + 2], 16) / 255 for i in (1, 3, 5))
    body = f"""
  <defs>
    <clipPath id="frame"><rect width="{W}" height="{H}" rx="34"/></clipPath>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{C.surface}"/><stop offset=".55" stop-color="{C.card}"/><stop offset="1" stop-color="{C.deep}"/></linearGradient>
    <radialGradient id="sun"><stop offset="0" stop-color="{C.accent}" stop-opacity=".30"/>
      <stop offset=".55" stop-color="{C.accent}" stop-opacity=".07"/><stop offset="1" stop-color="{C.accent}" stop-opacity="0"/></radialGradient>
    <radialGradient id="ash"><stop offset="0" stop-color="{C.text_dim}" stop-opacity=".12"/><stop offset="1" stop-color="{C.text_dim}" stop-opacity="0"/></radialGradient>
    <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="11" cy="11" r="1" fill="#fff" fill-opacity=".07"/></pattern>
    <radialGradient id="fade" cy=".42" r=".62"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
    <mask id="m"><rect width="{W}" height="{H}" fill="url(#fade)"/></mask>
    <linearGradient id="ink" x1="0" y1="{CAP_TOP}" x2="0" y2="{CAP_TOP + CAP_H}" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{C.accent_light}"/><stop offset=".55" stop-color="{C.accent}"/><stop offset="1" stop-color="{C.accent_dark}"/></linearGradient>
    <filter id="bloom" x="-10%" y="-30%" width="120%" height="160%">
      <feGaussianBlur stdDeviation="14" result="b"/>
      <feColorMatrix in="b" values="{r:.2f} 0 0 0 0  0 {g:.2f} 0 0 0  0 0 {b:.2f} 0 0  0 0 0 .55 0" result="g"/>
      <feMerge><feMergeNode in="g"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <filter id="lift" x="-20%" y="-10%" width="140%" height="130%">
      <feDropShadow dy="-2" stdDeviation="16" flood-color="#000" flood-opacity=".75"/></filter>
    <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-opacity="0"/><stop offset="1" stop-opacity=".7"/></linearGradient>
    <linearGradient id="rim" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{W}" y2="{H}">
      <stop offset="0" stop-color="{C.accent}" stop-opacity=".9"/><stop offset=".3" stop-color="{C.divider}" stop-opacity=".9"/>
      <stop offset=".7" stop-color="{C.divider}" stop-opacity=".9"/><stop offset="1" stop-color="{C.accent}" stop-opacity=".6"/>
      <animateTransform attributeName="gradientTransform" type="rotate" values="0 {W / 2} {H / 2};360 {W / 2} {H / 2}" dur="16s" repeatCount="indefinite"/></linearGradient>
  </defs>
  <g clip-path="url(#frame)">
    <rect width="{W}" height="{H}" fill="url(#bg)"/>
    <rect width="{W}" height="{H}" fill="url(#dots)" mask="url(#m)"/>
    <ellipse class="glow" cx="{W / 2}" cy="330" rx="470" ry="300" fill="url(#sun)"/>
    <ellipse cx="170" cy="120" rx="320" ry="220" fill="url(#ash)"/>
    <ellipse cx="1040" cy="470" rx="320" ry="220" fill="url(#ash)"/>
    {''.join(stars)}
    <g fill="{C.text}" fill-opacity=".92">{''.join(captions)}</g>
    <g fill="url(#ink)" filter="url(#bloom)">{''.join(words)}</g>
    <g filter="url(#lift)">{''.join(frames)}</g>
    <rect y="{H - 150}" width="{W}" height="150" fill="url(#floor)"/>
    {status_bar(inter_sb, hero.get("status_bar", cfg["me"]["github"]))}
    {bottom(inter_sb, hero.get("hint", "SCROLL DOWN TO UNLOCK"))}
  </g>
  <rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="34" stroke="url(#rim)" stroke-width="1.5"/>"""

    label = cfg["me"]["github"] + ": " + ", ".join(s["word"].lower() for s in slides)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="{label}" fill="none"><title>{label}</title><style>{style}</style>{body}</svg>\n')
    PATHS.generated.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg, encoding="utf-8")
    STAMP.write_text(fingerprint())
    print(f"hero: built, {len(svg) / 1024:.0f} KB, {len(slides)} photos, {total:.1f}s loop")
