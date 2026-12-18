#!/usr/bin/env python3
"""Build the whole profile from profile.toml.

    python scripts/build.py              everything (live cards need a GITHUB_TOKEN env var)
    python scripts/build.py --preview    preview.html with sample data: open it in a browser
    python scripts/build.py --no-hero    skip the hero (the hourly Action uses this)
    python scripts/build.py --hero       force a hero rebuild even if nothing changed

Python 3.11+. The hero also needs:  pip install -r requirements.txt
"""

import base64
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kit import cards, hero, live, readme  # noqa: E402  (importing kit.config validates profile.toml)
from kit.config import PATHS, RAW  # noqa: E402


def preview():
    tmp = Path(tempfile.mkdtemp())
    g = live.build(sample=True, out_dir=tmp)
    html = readme.render(pins=[{"name": p["name"], "url": "#"} for p in g["pinned"]])

    def inline(m):
        src = m.group(1)
        if src.startswith(RAW):
            f = tmp / src[len(RAW) + 1:]
        elif src.startswith("./"):
            f = PATHS.root / src[2:]
        else:
            return m.group(0)
        if not f.exists():
            return m.group(0)
        return 'src="data:image/svg+xml;base64,' + base64.b64encode(f.read_bytes()).decode() + '"'

    body = re.sub(r'src="([^"]+)"', inline, html)
    # blank lines become paragraph breaks, like GitHub's markdown does
    body = re.sub(r"\n\s*\n", "\n<br/>\n", body)
    PATHS.preview.write_text(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>README preview</title>
<style>
body{{margin:0;background:#0d1117;color:#e6edf3;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}}
.bar{{position:sticky;top:0;z-index:2;background:#010409;border-bottom:1px solid #30363d;padding:10px 20px;font-size:13px;color:#8b949e;display:flex;gap:16px;align-items:center}}
.bar button{{background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:4px 10px;cursor:pointer}}
.wrap{{max-width:900px;margin:24px auto;border:1px solid #30363d;border-radius:6px;padding:32px}}
body.light{{background:#fff;color:#1f2328}} body.light .wrap{{border-color:#d0d7de}}
[align=center]{{text-align:center}} img{{max-width:100%;vertical-align:middle}} p{{margin:0 0 12px}}
</style></head><body>
<div class="bar"><b>README preview</b><span>sample numbers in the live cards, real ones after the Action runs</span>
<button onclick="document.body.classList.toggle('light')">toggle light mode</button></div>
<div class="wrap">{body}</div></body></html>""", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"preview: open {PATHS.preview}")


def main():
    args = set(sys.argv[1:])
    if "--no-hero" not in args:
        hero.build(force="--hero" in args)
    cards.build(readme.numbers())
    if "--preview" in args:
        preview()
        return
    live.build()
    readme.build()


if __name__ == "__main__":
    main()
