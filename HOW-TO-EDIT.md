# How to edit this profile

**The rule:** edit `profile.toml` → commit → push. The **Build profile** Action rebuilds
`README.md` and every card in about a minute. Then run `git pull` so you have the bot's rebuilt files.

> Don't edit `README.md` or anything in `assets/generated/` by hand. Those are rebuilt on
> every run, so hand edits get overwritten.

---

## Recipes

### Change the words / captions in the hero
In `profile.toml`, edit any `[[hero.slides]]` block:
```toml
[[hero.slides]]
photo   = "koln.png"
caption = "KÖLN, DE  ·  EXPLORING TECH"   # small line on top
word    = "EXPLORER"                      # the giant word behind you
```

### Add a new photo to the hero
1. Drop the photo in `assets/photos/` (jpg or png, with its normal background is fine).
2. Add a block:
   ```toml
   [[hero.slides]]
   photo   = "my-new-photo.jpg"
   caption = "SOMEWHERE  ·  DOING SOMETHING"
   word    = "WHATEVER"
   ```
3. Push. The Action removes the background automatically (first time only, it caches the
   cutout in `assets/photos/.cutouts/`).

Best results: you're clearly separated from the background, head not cropped at the top.
To remove a photo, delete its block (and the file if you like). Reorder blocks to reorder slides.

### Change the colours
Edit `[colors]`. Everything follows: every card, the hero, badges, the Spotify bar.
When you change the accent, change all three shades together (`accent`, `accent_light`, `accent_dark`),
or the gradients will mix the old and new colours.

### Add / remove a skill in the toolbox
```toml
[toolbox]
tools = ["Git", "GitHub", "Kubernetes", "Rust"]   # just type the name
```
Logos come from [simpleicons.org](https://simpleicons.org) by name. If a logo is wrong or missing:
- `"Java:openjdk"`: use a specific simpleicons slug
- `"Photoshop:Ps"`: show a 1–2 letter tile instead

New row? Add a new line, e.g. `security = ["Wireshark", "Burp Suite", "Metasploit"]`.

### Reorder, hide or show sections
```toml
[layout]
order = ["hero", "badges", "intro", "pinned", "active", "leetcode", "toolbox", "offline", "footer"]
```
Move names around, or delete one to hide it. Section numbers (01, 02…) renumber themselves.
Rename a section header under `[sections]`.

### Change the pinned projects
Nothing to edit here: pin/unpin repos on your GitHub profile. Cards follow within the hour
(or run the Action manually: **Actions → Build profile → Run workflow**).

### Terminal card lines
```toml
[[terminal]]
cmd = "whoami"
out = "Devesh Acharya   aka **Th3C0d3Mast3r**"   # **stars** = yellow
```
Add, remove or reorder `[[terminal]]` blocks. The card grows to fit.

### Social buttons
Add a `[[badges.links]]` block with `label`, `logo` (a simpleicons slug) and `url`.

### LeetCode / Spotify / Holopin
Set the usernames in `[me]`. Set one to `""` to hide that card.

---

## Preview on your computer (optional)

Needs Python 3.11+.
```bash
pip install -r requirements.txt      # once (only needed for the hero)
python scripts/build.py --preview    # then open preview.html in your browser
```
The live cards in the preview use sample numbers; the real ones come from the Action.
Without the pip install, the preview still works; it just keeps the existing hero.

## Files at a glance
```
profile.toml              ← everything you edit
assets/photos/            ← hero photos (drop new ones here)
assets/generated/         ← built cards (don't edit)
README.md                 ← built page (don't edit)
scripts/build.py          ← one command builds it all
scripts/kit/              ← the code: hero.py, cards.py, live.py, readme.py, …
.github/workflows/build.yml
```

## One-time GitHub setup
0. Move the workflow into place (from the repo folder), then commit and push:
   ```powershell
   mkdir .github\workflows -Force; move setup\build.yml .github\workflows\build.yml; rmdir setup
   ```
1. **Settings → Actions → General → Workflow permissions → Read and write**, then save.
2. **Actions** tab → **Build profile** → **Run workflow** (first run builds the live cards).
3. Optional: a classic personal access token with `read:user` saved as the repo secret
   `PROFILE_TOKEN` lets the "currently committing" card see commits to org repos too.

## If something looks off
- **Card is blank or old:** GitHub caches images for a few minutes. Hard-refresh the page.
- **Action failed:** open the run log. A `profile.toml problem:` line says exactly what to fix.
- **LeetCode card didn't update:** LeetCode sometimes blocks requests; the last good card stays up
  and the next hourly run tries again.
