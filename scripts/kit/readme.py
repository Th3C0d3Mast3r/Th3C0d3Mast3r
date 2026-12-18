"""Writes README.md from profile.toml. Each section below is one small function;
[layout] order decides which ones appear, and in what order."""

import json
from urllib.parse import quote
from xml.sax.saxutils import escape

from .config import PATHS, RAW, USER, cfg

GEN = "./assets/generated"


def enabled():
    """Sections from [layout] that have what they need to show."""
    me = cfg["me"]
    ok = {
        "hero": bool(cfg.get("hero", {}).get("slides")),
        "leetcode": bool(me.get("leetcode")),
        "offline": bool(me.get("spotify_uid") or me.get("holopin")),
        "toolbox": bool(cfg.get("toolbox")),
        "intro": True, "badges": True, "pinned": True, "active": True, "footer": True,
    }
    return [s for s in cfg["layout"]["order"] if ok[s]]


def numbers():
    """{'pinned': '01', ...} for sections with a header, in page order."""
    titled = [s for s in enabled() if s in cfg.get("sections", {})]
    return {s: f"{i:02d}" for i, s in enumerate(titled, 1)}


def header(slug):
    if slug not in cfg.get("sections", {}):
        return ""
    return f'<img src="{GEN}/section-{slug}.svg" alt="{escape(cfg["sections"][slug]["title"])}" width="100%" />\n'


def block(inner, slug=None):
    return f'<div align="center">\n\n{header(slug) if slug else ""}{inner}\n</div>\n'


# ------------------------------------------------------------------ sections

def hero():
    words = ", ".join(s["word"].lower() for s in cfg["hero"]["slides"])
    return block(f'<img src="{GEN}/hero.svg" alt="{escape(USER)}: {escape(words)}" width="100%" />\n')


def badges():
    b = cfg.get("badges", {})
    accent, surface = cfg["colors"]["accent"][1:], cfg["colors"]["surface"][1:]
    out = []
    for link in b.get("links", []):
        img = (f'https://img.shields.io/badge/{quote(link["label"].replace("-", "--"))}-{surface}'
               f'?style=for-the-badge&logo={quote(link.get("logo", ""))}&logoColor={accent}')
        out.append(f'<a href="{escape(link["url"])}"><img src="{img}" alt="{escape(link["label"])}" /></a>')
    if b.get("profile_views", True):
        out.append(f'<img src="https://komarev.com/ghpvc/?username={USER}&style=for-the-badge&color={accent}'
                   f'&labelColor={surface}&label=PROFILE%20VIEWS" alt="Profile views" />')
    return block("<p>\n" + "\n".join(out) + "\n</p>\n")


def intro():
    return block(f'<img src="{GEN}/terminal.svg" alt="whoami" width="49%" />\n'
                 f'<img src="{RAW}/stats.svg" alt="GitHub stats" width="49%" />\n')


def pinned(pins=None):
    if pins is None:
        try:
            pins = json.loads((PATHS.generated / "pinned.json").read_text(encoding="utf-8"))
        except Exception:
            pins = []
    if not pins:
        return block("<sub>your pinned repos show up here after the Action's first run</sub>\n", "pinned")
    cards = "\n".join(f'<a href="{escape(p["url"])}"><img src="{RAW}/pinned-{i}.svg" alt="{escape(p["name"])}" width="49%" /></a>'
                      for i, p in enumerate(pins, 1))
    return block(cards + "\n", "pinned")


def active():
    return block(f'<img src="{RAW}/active.svg" alt="Repos I am actively committing to" width="100%" />\n', "active")


def leetcode():
    u = cfg["me"]["leetcode"]
    return block(f'<a href="https://leetcode.com/u/{u}/"><img src="{RAW}/leetcode.svg" alt="LeetCode stats" width="100%" /></a>\n',
                 "leetcode")


def toolbox():
    names = ", ".join(i.partition(":")[0] for items in cfg["toolbox"].values() for i in items)
    return block(f'<img src="{GEN}/toolbox.svg" alt="{escape(names)}" width="100%" />\n', "toolbox")


def offline():
    me, c = cfg["me"], cfg["colors"]
    parts = []
    if me.get("spotify_uid"):
        parts.append(
            f'<a href="https://github.com/kittinan/spotify-github-profile"><img src="https://spotify-github-profile.kittinanx.com/api/view'
            f'?uid={me["spotify_uid"]}&cover_image=true&theme=spotify-embed&show_offline=true&background_color={c["surface"][1:]}'
            f'&interchange=false&profanity=false&bar_color={c["accent"][1:]}&bar_color_cover=false&mode=dark" '
            f'alt="Now playing on Spotify" width="60%" /></a>\n')
    if me.get("holopin"):
        h = me["holopin"]
        parts.append(f'<a href="https://holopin.io/@{h}"><img src="https://holopin.me/{h}" alt="@{h} Holopin badges" width="100%" /></a>\n')
        note = cfg.get("holopin", {}).get("note")
        if note:
            parts.append(f"<sub>⟡ {escape(note)} ⟡</sub>\n")
    return block("\n<br/>\n\n".join(parts), "offline")


def footer():
    msg = cfg.get("footer", {}).get("message", "")
    return block(f'<img src="{GEN}/footer.svg" alt="{escape(msg)}" width="100%" />\n')


SECTIONS = {"hero": hero, "badges": badges, "intro": intro, "pinned": pinned, "active": active,
            "leetcode": leetcode, "toolbox": toolbox, "offline": offline, "footer": footer}

BANNER = ("<!--\n  GENERATED FILE: don't edit README.md by hand, your changes would be overwritten.\n"
          "  Edit profile.toml instead (see HOW-TO-EDIT.md), commit and push.\n-->\n\n")


def render(pins=None):
    out = []
    for s in enabled():
        out.append(SECTIONS[s](pins) if s == "pinned" else SECTIONS[s]())
    return BANNER + "\n<br/>\n\n".join(out)


def build():
    PATHS.readme.write_text(render(), encoding="utf-8", newline="\n")
    print(f"readme: {', '.join(enabled())}")
