# Publishing the report

The build writes a plain folder (`personal/trip-report/dist/`: `index.html`, `static/`, `photos/`,
`videos/`); any web server can serve it. On the home server, publish it through the reverse proxy
you already run, with a password, and change it only through your provisioning (an Ansible role or
your compose files), never by hand on the host.

## What the server needs

- **A read-only bind mount of the whole `dist/` folder** into the proxy container, e.g.
  `<space checkout>/personal/trip-report/dist:/srv/trip-report:ro`. The folder, not single files:
  the build replaces files inside it. The proxy's user must be able to read the path (the spaces
  home is `0750`; grant read access to that folder only, e.g. through a group the proxy is in).
- **A server block** for its own hostname with `root /srv/trip-report; index index.html;
  try_files $uri $uri/ =404;`. Every build is live at once; nothing to restart.
- **A password.** HTTP basic auth (`auth_basic` and an htpasswd file kept with the server's secrets,
  never in this repo) is the simplest. Once you share the password with family and friends, treat
  the site as semi-public: it travels further than you send it.
- **Headers:** `X-Robots-Tag: noindex, nofollow` (the page also sets the meta tag),
  `Cache-Control: private` so a CDN keeps no copy of the photos, and a Content-Security-Policy that
  allows the map tiles: `default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org;
  script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'`. A new external source on the
  page needs this policy changed too.
- **Reaching it:** behind a Cloudflare Tunnel, add a public hostname route to the proxy (see
  agent-homelab's `docs/lessons/network.md` for the DNS trap when the name already has a record).
  On the tailnet only, no public route is needed at all.

## Checks after publishing

- Without the password: `curl -s -o /dev/null -w '%{http_code}' https://<host>/` prints `401`, and
  so does a photo URL.
- With it: the page, a photo and `static/app.js` answer `200`, and the response carries the
  `X-Robots-Tag` and `Cache-Control` headers.
- The map shows tiles (the browser console shows no CSP refusal).

The space only rebuilds the content; the server block, the password and the DNS stay with whoever
runs the proxy.
