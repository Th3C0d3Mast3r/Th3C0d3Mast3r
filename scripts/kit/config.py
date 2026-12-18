"""Loads profile.toml and exposes it to the rest of the kit.

    from kit.config import cfg, C, PATHS
    cfg["me"]["github"]      # raw settings
    C.accent                 # colours, plus derived ramps (C.heat, C.ramp)
"""

import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]

PATHS = SimpleNamespace(
    root=ROOT,
    config=ROOT / "profile.toml",
    readme=ROOT / "README.md",
    photos=ROOT / "assets" / "photos",
    cutouts=ROOT / "assets" / "photos" / ".cutouts",
    generated=ROOT / "assets" / "generated",
    dist=ROOT / "dist",                      # live cards, published to the `output` branch
    preview=ROOT / "preview.html",
    fonts=ROOT / "scripts" / "fonts",
    icons=ROOT / "scripts" / "icons.json",
)

SECTIONS = {"hero", "badges", "intro", "pinned", "active", "leetcode", "toolbox", "offline", "footer"}
COLOR_KEYS = ["accent", "accent_light", "accent_dark", "hot", "deep", "card", "surface", "border",
              "divider", "text", "text_dim", "text_faint", "online"]


class ConfigError(SystemExit):
    def __init__(self, msg):
        super().__init__(f"\n  profile.toml problem: {msg}\n")


def _load():
    try:
        with open(PATHS.config, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        raise ConfigError(f"can't find {PATHS.config}")
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"not valid TOML: {e}  (a missing quote or bracket?)")

    for key in ("me", "layout", "colors"):
        if key not in data:
            raise ConfigError(f"the [{key}] block is missing")
    if not data["me"].get("github"):
        raise ConfigError("[me] github = \"...\" is required")
    unknown = [s for s in data["layout"].get("order", []) if s not in SECTIONS]
    if unknown:
        raise ConfigError(f"[layout] order has unknown section(s) {unknown}. Valid: {sorted(SECTIONS)}")
    missing = [k for k in COLOR_KEYS if k not in data["colors"]]
    if missing:
        raise ConfigError(f"[colors] is missing {missing}")
    for k, v in data["colors"].items():
        if not (isinstance(v, str) and v.startswith("#") and len(v) == 7):
            raise ConfigError(f'[colors] {k} = "{v}" should look like "#ffd60a"')
    for i, s in enumerate(data.get("hero", {}).get("slides", []), 1):
        for f in ("photo", "caption", "word"):
            if f not in s:
                raise ConfigError(f"hero slide #{i} is missing `{f}`")
        if not (PATHS.photos / s["photo"]).exists():
            raise ConfigError(f'hero slide #{i}: assets/photos/{s["photo"]} does not exist')
    for i, t in enumerate(data.get("terminal", []), 1):
        if "cmd" not in t or "out" not in t:
            raise ConfigError(f"terminal line #{i} needs both `cmd` and `out`")
    return data


def mix(a, b, t):
    """Blend two hex colours: t=0 -> a, t=1 -> b."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def _colors(c):
    ns = SimpleNamespace(**c)
    # contribution-heatmap steps: empty -> accent
    ns.heat = [c["border"], mix(c["border"], c["accent"], .3), mix(c["border"], c["accent"], .55),
               mix(c["border"], c["accent"], .8), c["accent"]]
    # language bar: accent shades fading into space gray
    ns.ramp = [c["accent"], c["accent_dark"], mix(c["accent_dark"], c["text_faint"], .45),
               mix(c["text_dim"], c["border"], .2), c["text_faint"], mix(c["text_faint"], c["border"], .5), c["divider"]]
    ns.easy = mix(c["accent_light"], "#ffffff", .55)
    return ns


cfg = _load()
C = _colors(cfg["colors"])
USER = cfg["me"]["github"]
RAW = f"https://raw.githubusercontent.com/{USER}/{USER}/output"


def section_numbers():
    """{'pinned': '01', ...} in the order sections appear in [layout]."""
    titled = [s for s in cfg["layout"]["order"] if s in cfg.get("sections", {})]
    return {s: f"{i:02d}" for i, s in enumerate(titled, 1)}


if __name__ == "__main__":
    print("profile.toml looks good:", USER, file=sys.stderr)
