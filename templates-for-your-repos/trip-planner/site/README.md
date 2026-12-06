# Trip report site

A small static site for family and friends: the route on an interactive map (the part already
travelled as a solid line, the part still ahead dashed), a hero photo with key numbers, a section per
stage with text, photos, videos and the travellers' own impressions, highlights and a photo/video
gallery. No server code, no framework, no tracking: the only external requests are the
OpenStreetMap tiles.

## Layout

| Path | What | In git |
| --- | --- | --- |
| `site/build.py` | Builds `index.html` from the content folder | yes |
| `site/static/` | `style.css`, `app.js`, Leaflet 1.9.4 (BSD-2, `vendor/leaflet/LICENSE`), PhotoSwipe 5.4.4 (MIT, `vendor/photoswipe/LICENSE`) | yes |
| `personal/trip-report/content.json` | Texts, stops, places, captions | no (gitignored) |
| `personal/trip-report/geom.json` | Route geometry, `done` and `next` | no |
| `personal/trip-report/photos/` | `pNNN.jpg`, the originals you add | no |
| `personal/trip-report/videos/` | `*.mp4` (H.264), optional | no |
| `personal/trip-report/web/` | WebP cache the build writes | no |
| `personal/trip-report/dist/` | The finished site a web server delivers | no |

`example/trip-report/` holds a fictional trip with placeholder pictures that builds as is; copy it to
`personal/trip-report/` to start.

## Build

```sh
uv run --with pillow site/build.py [CONTENT] [OUT]
uv run --with pillow site/build.py example/trip-report /tmp/trip-dist   # try the example
```

`CONTENT` defaults to `personal/trip-report`, `OUT` to `CONTENT/dist`. Pillow is required (WebP
conversion); `ffprobe` (from ffmpeg) is optional and adds the duration badge to videos. The build
stops with a message when `content.json` or `geom.json` is missing.

The build never deletes `dist/` first: it mirrors files into it and replaces `index.html`
atomically, so the site stays reachable while it rebuilds. `style.css` and `app.js` are referenced
with a content hash (`?v=…`), so visitors get the new version after a change.

## content.json

Only `title`, `hero` and `sections` are required; everything else can be left out.

| Key | Example | What it does |
| --- | --- | --- |
| `lang` | `"en"` | `<html lang>` and the voice used by "Read aloud" (default `en`) |
| `brand` | `"Highlands 2026"` | Short name at the left of the top bar (default: `title`) |
| `title`, `subtitle` | `"A week in the Highlands"` | Hero heading and line below it |
| `updated` | `"16 May 2026, 21:30"` | Shown in the footer, as written |
| `hero` | `{"photo": "p003", "caption": "Portree"}` | Hero background photo and its small caption |
| `stats` | `[["7", "days"], ["900", "km"]]` | Number tiles under the hero (four fit a row) |
| `intro` | `"Seven days, one car …"` | Lead paragraph |
| `highlights` | `[["Quiraing", "a walk above the clouds"]]` | Highlights list |
| `home` | `{"name": "London", "lat": 51.5074, "lon": -0.1278, "dates": "12 May"}` | Green start marker; see privacy below |
| `flights` | `[{"from": [lat, lon], "to": [lat, lon], "label": "Flight out", "dates": "12 May", "status": "done"}]` | Great-circle arcs with a plane; `"status": "planned"` draws them faint, `"kind": "car"` draws a grey dotted line instead |
| `stops` | `[{"name": "Portree", "dates": "13–15 May", "lat": 57.41, "lon": -6.20, "section": "skye", "status": "done"}]` | Overnight stops; `status` is `done`, `today` or `planned`; `"small": true` for a minor stop without a tooltip |
| `places` | `[["Quiraing", "14 May", 57.63, -6.29, "skye", ["p004"]]]` | Photo pins: name, dates, lat, lon, section id, photo keys. Close pins merge into a stack |
| `captions` | `{"p004": "Quiraing at dawn"}` | Captions for place photos that appear in no section (others reuse the section caption) |
| `sections` | see below | One block per stage, in order |
| `labels` | `{"impressions": "Notes from the road"}` | Overrides any UI text, see below |

A section:

```json
{
  "id": "skye", "color": "#0f766e", "title": "Isle of Skye", "dates": "13–15 May",
  "text": ["Paragraphs; <b>simple HTML</b> is allowed because the content is your own."],
  "list": [["Stirling", "castle on the way south"]],
  "photos": [["p002", "Caption"]],
  "videos": [["v001", "Caption"]],
  "note": "A small italic note.",
  "impressions": [
    {"who": "Alex", "date": "14 May", "title": "Above the clouds", "text": "A quote.",
     "links": [["https://example.org/walk", "The walk", "12 km loop"]],
     "photos": [["p004", "Caption"]], "videos": [["v001", "Caption"]]}
  ],
  "links": [["https://example.org", "Label", "note"]],
  "nomap": true
}
```

`id` becomes the anchor and the map filter. `"nomap": true` (for example on a "What's next" section)
hides its map button and "on the map" link. `links` is a list of `[url, label, note]`; only `http(s)`
URLs are rendered, and they open in a new tab. Impression links sit right under the quote; section
links get their own heading.

### labels

All visible UI text is English by default. Override any key under `"labels"`; set `"lang"` to match.

| Key | Default |
| --- | --- |
| `route_heading` | Our route |
| `map_hint` | Tap a photo pin to see its pictures · on a phone, use two fingers to zoom and pan · the solid line is the route so far, the dashed line what comes next |
| `map_all` | Whole route |
| `map_travel` | Getting there ✈ (shown only with `flights` or `home`) |
| `on_map` | on the map |
| `highlights` | Highlights |
| `impressions` | Our impressions |
| `impression_one` | Our impression (read aloud before a single impression) |
| `links_heading` | Links |
| `updated` | Updated |
| `map_credit` | Map © |
| `osm_contributors` | OpenStreetMap contributors |
| `close`, `prev`, `next`, `zoom` | Close, Previous, Next, Zoom (gallery buttons) |
| `image_error` | The image could not be loaded. |
| `play_video` | Play video |
| `planned`, `today` | planned, today (stop and flight status) |
| `to_section` | to the section (map popups) |
| `start` | Start (home marker) |
| `places_cluster` | {n} places – tap to zoom in |
| `fullscreen`, `fullscreen_close` | ⤢ Full screen, ✕ Close |
| `read_aloud`, `stop` | ▶ Read aloud, ■ Stop |
| `read_this` | Read this impression aloud |

"Read aloud" uses the device's own speech synthesis with a voice for `lang`; an impression is read as
its date and title as written, then its text.

## geom.json

```json
{"done": [[-4.2247, 57.4778], [-4.4419, 57.3242]], "next": [[-5.1023, 56.6826], [-3.1883, 55.9533]]}
```

Note the order: **`[lon, lat]`** (GeoJSON order), unlike the `[lat, lon]` everywhere in
`content.json`. Straight segments between places work; for a line that follows the roads, export a
route from a routing service (OSRM, GraphHopper, a GPX from your navigation app) and keep every few
points. Move points from `next` to `done` as you travel.

## Photos and videos

- Photos: `photos/pNNN.jpg` (any size; the build makes a 1600 px WebP and a 600 px thumbnail). The
  key in `content.json` is the file name without `.jpg`.
- Videos: `videos/<key>.mp4` (H.264, so every browser plays it) plus a poster `photos/<key>.jpg` of
  the same name. The MP4 is copied unchanged, so shrink it first if needed
  (`ffmpeg -i in.mov -vf scale=-2:720 -c:v libx264 -crf 26 -an -movflags +faststart out.mp4`).
- Only photos the page references are copied into `dist/`.

## Privacy

- Content, photos and videos stay in `personal/`, which is gitignored, because they show people and
  carry names. Only the code is versioned.
- The WebP files carry no EXIF, so no GPS position or camera data leaves the originals. A video keeps
  its metadata: strip it with `ffmpeg … -map_metadata -1`.
- `home` is a city with its city-centre coordinates, never a district, a street or your real
  position.
- The page has `noindex, nofollow`, but treat it as semi-public: once a password is shared with
  family and friends, it gets passed on. Write nothing on it you would not show a stranger.
- No analytics, no web fonts, no CDN: apart from the map tiles from tile.openstreetmap.org, every file
  comes from your own server.

## Updating during the trip

1. Edit `content.json`: text, impressions, stop `status` (`done` / `today` / `planned`), `updated`.
2. Add new photos as `photos/pNNN.jpg` and reference them in a section or impression.
3. Move route points from `next` to `done` in `geom.json`.
4. Rebuild: `uv run --with pillow site/build.py`. If the web server delivers `dist/` directly, the
   change is live at once.

## Local preview

```sh
cd personal/trip-report/dist && python3 -m http.server 8765 --bind 127.0.0.1
```

Then open <http://127.0.0.1:8765/>. Opening `index.html` as a file does not work fully, because the
gallery is loaded as a JavaScript module.
