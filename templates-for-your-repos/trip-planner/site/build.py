#!/usr/bin/env python3
"""Build the travel report as a static site.

Usage:   uv run --with pillow site/build.py [CONTENT] [OUT]
Default: CONTENT = personal/trip-report, OUT = CONTENT/dist

CONTENT holds content.json, geom.json (route geometry), photos/ (pNNN.jpg) and optionally
videos/ (*.mp4). Content and photos live in personal/ on purpose (gitignored); this script and
site/static/ are the versioned part. The output is plain HTML/CSS/JS with no server logic.
See site/README.md for the content format.
"""

import hashlib
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "personal" / "trip-report"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else SRC / "dist"
STATIC = Path(__file__).resolve().parent / "static"

E = html.escape

# Every visible UI string. content.json may override any of them under "labels".
LABELS = {
    "route_heading": "Our route",
    "map_hint": "Tap a photo pin to see its pictures · on a phone, use two fingers to zoom and pan"
    " · the solid line is the route so far, the dashed line what comes next",
    "map_all": "Whole route",
    "map_travel": "Getting there ✈",
    "on_map": "on the map",
    "highlights": "Highlights",
    "impressions": "Our impressions",
    "impression_one": "Our impression",
    "links_heading": "Links",
    "updated": "Updated",
    "map_credit": "Map ©",
    "osm_contributors": "OpenStreetMap contributors",
    "close": "Close",
    "prev": "Previous",
    "next": "Next",
    "zoom": "Zoom",
    "image_error": "The image could not be loaded.",
    "play_video": "Play video",
    "planned": "planned",
    "today": "today",
    "to_section": "to the section",
    "start": "Start",
    "places_cluster": "{n} places – tap to zoom in",
    "fullscreen": "⤢ Full screen",
    "fullscreen_close": "✕ Close",
    "read_aloud": "▶ Read aloud",
    "stop": "■ Stop",
    "read_this": "Read this impression aloud",
}

DIMS = {}  # key -> (width, height) of the large WebP, for the gallery
VDUR = {}  # video key -> duration "m:ss"
L = dict(LABELS)


def die(msg):
    sys.exit(f"build.py: {msg}")


def photo_grid(photos, videos=()):
    """Photos and videos in one grid. A video looks like a photo (thumbnail with a play symbol and
    its duration) and opens in the gallery; without JavaScript the link leads to the MP4 file."""
    items = []
    for key, cap in photos:
        w, h = DIMS.get(key, (1600, 1200))
        items.append(
            f'<figure class="ph"><a href="photos/{E(key)}.webp" data-key="{E(key)}" data-w="{w}" data-h="{h}" data-cap="{E(cap)}">'
            f'<img src="photos/{E(key)}_t.webp" alt="{E(cap)}" loading="lazy" decoding="async"></a>'
            f"<figcaption>{E(cap)}</figcaption></figure>"
        )
    for key, cap in videos:
        w, h = DIMS.get(key, (1280, 720))
        dur = VDUR.get(key, "")
        items.append(
            f'<figure class="ph vid"><a href="videos/{E(key)}.mp4" data-key="{E(key)}" data-video="videos/{E(key)}.mp4" '
            f'data-w="{w}" data-h="{h}" data-cap="{E(cap)}" aria-label="{E(L["play_video"])}: {E(cap)}">'
            f'<img src="photos/{E(key)}_t.webp" alt="{E(cap)}" loading="lazy" decoding="async">'
            f'<span class="play" aria-hidden="true"></span>'
            + (f'<span class="dur">{dur}</span>' if dur else "")
            + f"</a><figcaption>{E(cap)}</figcaption></figure>"
        )
    return f'<div class="grid">{"".join(items)}</div>' if items else ""


def video_durations(src):
    """Read video durations with ffprobe; without ffprobe the duration badge stays empty."""
    for mp4 in sorted(src.glob("*.mp4")):
        try:
            out = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    str(mp4),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            sec = round(float(out.stdout.strip()))
            VDUR[mp4.stem] = f"{sec // 60}:{sec % 60:02d}"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass


def web_photos(src, cache):
    """Turn every pNNN.jpg into WebP variants (large 1600 px, thumbnail 600 px) in the cache and fill
    DIMS. Only redone when the JPEG is newer. EXIF (including GPS) is not carried over: Pillow writes
    the WebP without it because no exif= argument is passed.
    A video's poster is a JPEG with the video's name (e.g. v001.jpg next to videos/v001.mp4)."""
    try:
        from PIL import Image
    except ImportError:
        die("Pillow is missing. Run: uv run --with pillow site/build.py ...")
    cache.mkdir(parents=True, exist_ok=True)
    if not src.is_dir():
        return
    for jpg in sorted(f for f in src.glob("*.jpg") if not f.stem.endswith("_t")):
        key = jpg.stem
        big, th = cache / f"{key}.webp", cache / f"{key}_t.webp"
        if not big.exists() or big.stat().st_mtime < jpg.stat().st_mtime:
            im = Image.open(jpg).convert("RGB")
            b = im.copy()
            b.thumbnail((1600, 1600))
            b.save(big, "WEBP", quality=78, method=5)
            t = im.copy()
            t.thumbnail((600, 600))
            t.save(th, "WEBP", quality=72, method=5)
        with Image.open(big) as im:
            DIMS[key] = im.size


def sync_dir(src, dst, keys=None):
    """Mirror src into dst (recursively) without removing dst first, so the site stays reachable
    while it builds. With keys, only the photos the page uses are copied."""
    dst.mkdir(parents=True, exist_ok=True)
    names = {
        f.name
        for f in src.iterdir()
        if (f.is_dir() and keys is None)
        or (
            f.is_file()
            and (keys is None or f.name.split(".")[0].removesuffix("_t") in keys)
        )
    }
    for f in dst.iterdir():
        if f.name not in names:
            shutil.rmtree(f) if f.is_dir() and not f.is_symlink() else f.unlink()
    for n in names:
        a, b = src / n, dst / n
        if a.is_dir():
            sync_dir(a, b)
        elif (
            not b.exists()
            or a.stat().st_mtime > b.stat().st_mtime
            or a.stat().st_size != b.stat().st_size
        ):
            shutil.copy2(a, b)


def link_list(links):
    """[[url, label, note]] -> list of outbound links. Only http(s) URLs are rendered."""
    items = []
    for ln in links or []:
        url, label, note = (list(ln) + ["", ""])[:3]
        if not str(url).startswith(("https://", "http://")):
            print(
                f"build.py: skipping link with a non-http URL: {url!r}", file=sys.stderr
            )
            continue
        items.append(
            f"<li><a href='{E(url)}' target='_blank' rel='noopener noreferrer'>{E(label or url)}</a>"
            + (f" <span>{E(note)}</span>" if note else "")
            + "</li>"
        )
    return "<ul class='links'>" + "".join(items) + "</ul>" if items else ""


def section(s):
    body = "".join(
        f"<p>{t}</p>" for t in s.get("text", [])
    )  # text may contain <b> etc. (own content)
    if s.get("list"):
        body += (
            "<ul class='next'>"
            + "".join(f"<li><b>{E(a)}</b> – {E(b)}</li>" for a, b in s["list"])
            + "</ul>"
        )
    body += photo_grid(s.get("photos", []), s.get("videos", []))
    if s.get("note"):
        body += f"<p class='note'>{E(s['note'])}</p>"
    imps = s.get("impressions", [])

    def quote(i):
        d, t = i.get("date", ""), i.get("title", "")
        head = " · ".join(x for x in (d, t) if x)
        say = ", ".join(x for x in (d, t) if x)  # read aloud as written
        h = f"<b class='qt'>{E(head)}</b>" if head else ""
        who = f"<cite>– {E(i['who'])}</cite>" if i.get("who") else ""
        return (
            f"<div class='entry'><blockquote data-say=\"{E(say)}\">{h}<p>{E(i['text'])}</p>{who}</blockquote>"
            f"{link_list(i.get('links'))}{photo_grid(i.get('photos', []), i.get('videos', []))}</div>"
        )

    if imps:
        body += f"<h3 class='imp-h'>{E(L['impressions'])}</h3>" + "".join(
            quote(i) for i in imps
        )
    if s.get("links"):
        body += f"<h3 class='imp-h'>{E(L['links_heading'])}</h3>" + link_list(
            s["links"]
        )
    sid = E(s["id"])
    return (
        f'<section id="{sid}" style="--c:{E(s.get("color", "#c2410c"))}">'
        f'<header class="band"><h2>{E(s["title"])}</h2><span>{E(s.get("dates", ""))}'
        + (
            ""
            if s.get("nomap")
            else f' · <a class="onmap" href="#map" data-sec="{sid}">{E(L["on_map"])}</a>'
        )
        + "</span></header>"
        f'<div class="body">{body}</div></section>'
    )


def load_json(path, what):
    if not path.is_file():
        die(f"{path} is missing ({what}). See site/README.md for the content layout.")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        die(f"{path} is not valid JSON: {e}")


def build():
    if not SRC.is_dir():
        die(
            f"content folder {SRC} does not exist. Pass it as the first argument, e.g. example/trip-report."
        )
    c = load_json(SRC / "content.json", "texts, stops, places")
    geom = load_json(
        SRC / "geom.json", 'route geometry: {"done": [[lon, lat], ...], "next": [...]}'
    )
    for k in ("title", "hero", "sections"):
        if k not in c:
            die(f'content.json has no "{k}"')
    L.update(c.get("labels", {}))
    OUT.mkdir(parents=True, exist_ok=True)
    sync_dir(STATIC, OUT / "static")
    web_photos(SRC / "photos", SRC / "web")
    used = {c["hero"]["photo"]}
    for sec in c["sections"]:
        used |= {k for k, _ in sec.get("photos", [])}
        used |= {k for k, _ in sec.get("videos", [])}
        for i in sec.get("impressions", []):
            used |= {k for k, _ in i.get("photos", [])}
            used |= {k for k, _ in i.get("videos", [])}
    for pl in c.get("places", []):
        used |= set(pl[5])
    missing = sorted(k for k in used if k not in DIMS)
    if missing:
        print(
            f"build.py: warning: no photos/<key>.jpg for {', '.join(missing)}",
            file=sys.stderr,
        )
    sync_dir(SRC / "web", OUT / "photos", used)
    if (SRC / "videos").is_dir():  # videos (MP4, H.264) are copied unchanged
        sync_dir(SRC / "videos", OUT / "videos")
        video_durations(SRC / "videos")

    def ver(f):
        return hashlib.sha1((STATIC / f).read_bytes()).hexdigest()[:8]

    nav = "".join(f'<a href="#{E(s["id"])}">{E(s["title"])}</a>' for s in c["sections"])
    stats = "".join(
        f'<div class="stat"><b>{E(a)}</b><span>{E(b)}</span></div>'
        for a, b in c.get("stats", [])
    )
    hl = "".join(f"<li><b>{E(a)}</b> – {E(b)}</li>" for a, b in c.get("highlights", []))
    caps = dict(c.get("captions", {}))
    for s in c["sections"]:
        caps.update({k: cap for k, cap in s.get("photos", [])})
        for i in s.get("impressions", []):
            caps.update({k: cap for k, cap in i.get("photos", [])})
    places = [
        {
            "name": n,
            "dates": d,
            "lat": la,
            "lon": lo,
            "section": sec,
            "photos": [[k, caps.get(k, n)] for k in ph],
        }
        for n, d, la, lo, sec, ph in c.get("places", [])
    ]
    flights, home = c.get("flights", []), c.get("home")
    data = {
        "stops": c.get("stops", []),
        "places": places,
        "done": geom.get("done", []),
        "next": geom.get("next", []),
        "flights": flights,
        "home": home,
        "dims": DIMS,
        "labels": L,
        "lang": c.get("lang", "en"),
    }
    hero = c["hero"]
    lang = E(c.get("lang", "en"))
    buttons = f'<button data-sec="all">{E(L["map_all"])}</button>'
    if flights or home:
        buttons += f'<button data-sec="travel">{E(L["map_travel"])}</button>'
    buttons += "".join(
        f'<button data-sec="{E(s["id"])}">{E(s["title"])}</button>'
        for s in c["sections"]
        if not s.get("nomap")
    )
    hl_block = (
        f'<section class="hl"><h2>{E(L["highlights"])}</h2><ul>{hl}</ul></section>'
        if hl
        else ""
    )
    stats_block = f'<div class="stats">{stats}</div>' if stats else ""

    page = f"""<!doctype html>
<html lang="{lang}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#c2410c">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90'%3E%F0%9F%9A%97%3C/text%3E%3C/svg%3E">
<title>{E(c["title"])}</title>
<link rel="stylesheet" href="static/vendor/leaflet/leaflet.css">
<link rel="stylesheet" href="static/vendor/photoswipe/photoswipe.css">
<link rel="stylesheet" href="static/style.css?v={ver("style.css")}">
</head><body>
<nav class="top"><a href="#start" class="brand">{E(c.get("brand", c["title"]))}</a>{nav}</nav>
<header id="start" class="hero" style="background-image:url('photos/{E(hero["photo"])}.webp')">
  <div class="hero-in"><h1>{E(c["title"])}</h1><p>{E(c.get("subtitle", ""))}</p></div>
  <small class="hero-cap">{E(hero.get("caption", ""))}</small>
</header>
<main>
<section class="intro">
  {stats_block}
  <p class="lead">{E(c.get("intro", ""))}</p>
</section>
<section class="mapwrap">
  <h2>{E(L["route_heading"])}</h2>
  <p class="hint">{E(L["map_hint"])}</p>
  <div class="mapbtns">{buttons}</div>
  <div class="mapbox"><div id="map"></div></div>
</section>
{hl_block}
{"".join(section(s) for s in c["sections"])}
</main>
<footer>{E(L["updated"])} {E(c.get("updated", ""))} · {E(L["map_credit"])} <a href="https://www.openstreetmap.org/copyright">{E(L["osm_contributors"])}</a></footer>
<div id="lb" hidden><button class="x" aria-label="{E(L["close"])}">×</button><button class="prev" aria-label="{E(L["prev"])}">‹</button><figure><img alt=""><figcaption></figcaption></figure><button class="nextb" aria-label="{E(L["next"])}">›</button></div>
<script>window.TRIP={json.dumps(data, ensure_ascii=False).replace("</", "<\\/")};</script>
<script src="static/vendor/leaflet/leaflet.js"></script>
<script src="static/app.js?v={ver("app.js")}"></script>
</body></html>"""
    tmp = OUT / ".index.html.tmp"
    tmp.write_text(page)
    tmp.replace(OUT / "index.html")  # atomic: a visitor never sees a half-written page
    print(
        f"built: {OUT / 'index.html'} ({len(used)} photos/videos referenced, {len(DIMS)} converted)"
    )


if __name__ == "__main__":
    build()
