"""Brand logos from simpleicons.org.

Toolbox items are written as "Name", "Name:slug" or "Name:Xy" (1-2 letter tile).
Logos are cached in scripts/icons.json; a logo not in the cache is fetched once
from the simple-icons CDN and saved (a miss is saved as "" so it isn't retried).
"""

import json
import re
import urllib.error
import urllib.request

from .config import PATHS
from .svg import mono

_cache = None
_dirty = False


def _load():
    global _cache
    if _cache is None:
        _cache = json.loads(PATHS.icons.read_text(encoding="utf-8")) if PATHS.icons.exists() else {}
    return _cache


def save():
    if _dirty:
        PATHS.icons.write_text(json.dumps(_load(), sort_keys=True), encoding="utf-8")


def slugify(name):
    """Simple Icons' own slug rules: 'Node.js' -> 'nodedotjs', 'C++' -> 'cplusplus'."""
    s = name.lower().replace("+", "plus").replace(".", "dot").replace("&", "and").replace("#", "sharp")
    return re.sub(r"[^a-z0-9]", "", s)


def path_for(slug):
    """SVG path data (24x24 box) for a slug, or '' when simple-icons doesn't have it."""
    global _dirty
    cache = _load()
    if slug in cache:
        return cache[slug]
    url = f"https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/{slug}.svg"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-kit"}), timeout=10) as r:
            m = re.search(r'<path d="([^"]+)"', r.read().decode())
            d = m.group(1) if m else ""
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return ""          # server trouble: try again next build
        d = ""                 # simple-icons has no such logo: remember that
    except Exception:
        return ""              # offline: letter tile for now, try again next build
    cache[slug] = d
    _dirty = True
    return d


def parse(item):
    """'Java:openjdk' -> ('Java', 'openjdk', None);  'Photoshop:Ps' -> ('Photoshop', None, 'Ps')."""
    name, _, spec = item.partition(":")
    name, spec = name.strip(), spec.strip()
    if spec and len(spec) <= 2:
        return name, None, spec
    return name, (spec or slugify(name)), None


def initials(name):
    caps = re.findall(r"[A-Z]", name)
    words = name.split()
    if len(words) > 1:
        return (words[0][0] + words[1][0]).upper()
    if len(caps) >= 2:
        return caps[0] + caps[1]
    return name[:2].capitalize()


def draw(item, x, y, size, fill):
    """Logo for a toolbox item at (x, y), `size` px square."""
    name, slug, tile = parse(item)
    d = path_for(slug) if slug else ""
    if d:
        s = size / 24
        return f'<path transform="translate({x:.1f} {y:.1f}) scale({s:.4f})" d="{d}" fill="{fill}"/>'
    label = tile or initials(name)
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="{size * .22:.1f}" '
            f'stroke="{fill}" stroke-width="1.4"/>'
            + mono(x + size / 2, y + size * .7, label, size * .5, fill, 'font-weight="700"', anchor="middle"))


def name_of(item):
    return parse(item)[0]
