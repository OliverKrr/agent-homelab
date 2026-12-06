(function () {
  var T = window.TRIP, ACC = '#c2410c', TX = T.labels || {};
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // ---------- Gallery (PhotoSwipe; a simple lightbox as fallback) ----------
  var lb = document.getElementById('lb'), img = lb.querySelector('img'), cap = lb.querySelector('figcaption');
  var list = [], cur = 0, PS = null, psLoading = null;
  var dims = T.dims || {};
  function loadPS() {
    if (!psLoading) psLoading = import('./vendor/photoswipe/photoswipe.esm.min.js')
      .then(function (m) { PS = m.default; return PS; })
      .catch(function () { PS = false; return false; });
    return psLoading;
  }
  // Load PhotoSwipe in the background once the page is idle
  if ('requestIdleCallback' in window) requestIdleCallback(loadPS); else setTimeout(loadPS, 1500);

  // The back button (Android/browser) closes the gallery instead of leaving the page: push a
  // history entry on open and close on "popstate"; when closed with X, remove the entry again.
  // Returns a function to call on close.
  function backCloses(close) {
    var popped = false;
    history.pushState({ lb: 1 }, '');
    function onPop() { popped = true; window.removeEventListener('popstate', onPop); close(); }
    window.addEventListener('popstate', onPop);
    return function () {
      window.removeEventListener('popstate', onPop);
      if (!popped && history.state && history.state.lb) history.back();
    };
  }
  var lbDone = null;
  function hideLb() { lb.hidden = true; if (lbDone) { var d = lbDone; lbDone = null; d(); } }

  function show(i) {
    cur = (i + list.length) % list.length;
    img.src = 'photos/' + list[cur][0] + '.webp';
    cap.textContent = list[cur][1];
    if (lb.hidden) lbDone = backCloses(function () { lb.hidden = true; lbDone = null; });
    lb.hidden = false;
  }
  function openSimple(photos, i) { list = photos.filter(function (p) { return !p[2]; }); if (list.length) show(i || 0); }
  // photos: [[key, caption, videoUrl?], ...]
  function open(photos, i) {
    loadPS().then(function (P) {
      if (!P) { openSimple(photos, i); return; }
      var pswp = new P({
        dataSource: photos.map(function (ph) {
          var d = dims[ph[0]] || [1600, 1200];
          if (ph[2]) return {  // video: its own slide with the browser's player
            type: 'html', cap: ph[1],
            html: '<div class="pswp-video"><video src="' + esc(ph[2]) + '" poster="photos/' + esc(ph[0]) + '.webp" ' +
              'controls playsinline preload="metadata" style="aspect-ratio:' + d[0] + '/' + d[1] + '"></video></div>'
          };
          return { src: 'photos/' + ph[0] + '.webp', msrc: 'photos/' + ph[0] + '_t.webp', width: d[0], height: d[1], alt: ph[1], cap: ph[1] };
        }),
        index: i || 0, bgOpacity: 0.94, showHideAnimationType: 'fade', preload: [1, 2],
        closeTitle: TX.close, zoomTitle: TX.zoom, arrowPrevTitle: TX.prev, arrowNextTitle: TX.next,
        errorMsg: TX.image_error
      });
      pswp.on('uiRegister', function () {
        pswp.ui.registerElement({
          name: 'caption', order: 9, isButton: false, appendTo: 'root',
          onInit: function (el) {
            pswp.on('change', function () { el.textContent = pswp.currSlide.data.cap || ''; });
          }
        });
      });
      // Videos: the current one plays, all others pause (also on close)
      function syncVideos() {
        pswp.element.querySelectorAll('video').forEach(function (v) { v.pause(); });
        var v = pswp.currSlide && pswp.currSlide.container.querySelector('video');
        if (v) { var p = v.play(); if (p && p.catch) p.catch(function () {}); }
      }
      pswp.on('change', syncVideos);
      pswp.on('openingAnimationEnd', syncVideos);
      pswp.on('close', function () { pswp.element.querySelectorAll('video').forEach(function (v) { v.pause(); }); });
      // A tap or drag on the video controls is not a swipe or a close
      pswp.on('pointerDown', function (e) {
        var v = e.originalEvent.target.closest && e.originalEvent.target.closest('video');
        if (v) { var r = v.getBoundingClientRect(); if (e.originalEvent.clientY > r.bottom - 70) e.preventDefault(); }
      });
      pswp.on('tapAction', function (e) { if (e.originalEvent.target.closest && e.originalEvent.target.closest('video')) e.preventDefault(); });
      var done = backCloses(function () { pswp.close(); });
      pswp.on('destroy', done);
      pswp.init();
    });
  }
  Array.prototype.slice.call(document.querySelectorAll('.ph a')).forEach(function (a) {
    a.addEventListener('click', function (e) {
      e.preventDefault();
      var grid = Array.prototype.slice.call(a.closest('section').querySelectorAll('.ph a'));
      if (a.dataset.video && PS === false) { location.href = a.dataset.video; return; }  // no gallery: open the video directly
      open(grid.map(function (g) { return [g.dataset.key, g.dataset.cap, g.dataset.video]; }), grid.indexOf(a));
    });
  });
  lb.querySelector('.x').onclick = hideLb;
  lb.querySelector('.prev').onclick = function (e) { e.stopPropagation(); show(cur - 1); };
  lb.querySelector('.nextb').onclick = function (e) { e.stopPropagation(); show(cur + 1); };
  lb.addEventListener('click', function (e) { if (e.target === lb) hideLb(); });
  document.addEventListener('keydown', function (e) {
    if (lb.hidden) return;
    if (e.key === 'Escape') hideLb();
    if (e.key === 'ArrowLeft') show(cur - 1);
    if (e.key === 'ArrowRight') show(cur + 1);
  });

  // ---------- Map ----------
  var map = L.map('map', { scrollWheelZoom: false });
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(map);
  var ll = function (pts) { return pts.map(function (p) { return [p[1], p[0]]; }); };  // geom.json is [lon, lat]
  if (T.done.length) {
    L.polyline(ll(T.done), { color: '#fff', weight: 8, opacity: 0.8 }).addTo(map);
    L.polyline(ll(T.done), { color: ACC, weight: 4.5 }).addTo(map);
  }
  if (T.next.length) L.polyline(ll(T.next), { color: ACC, weight: 3.5, dashArray: '8 8' }).addTo(map);
  // Flights as great-circle arcs (blue, with a plane); a drive to the airport as a grey dotted line
  var BLUE = '#2563eb', far = [];
  function arc(a, b, n) {
    var r = Math.PI / 180, la1 = a[0] * r, lo1 = a[1] * r, la2 = b[0] * r, lo2 = b[1] * r;
    var d = 2 * Math.asin(Math.sqrt(Math.pow(Math.sin((la2 - la1) / 2), 2) +
      Math.cos(la1) * Math.cos(la2) * Math.pow(Math.sin((lo2 - lo1) / 2), 2)));
    if (d < 1e-6) return [a, b];
    var out = [];
    for (var i = 0; i <= n; i++) {
      var f = i / n, A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
      var x = A * Math.cos(la1) * Math.cos(lo1) + B * Math.cos(la2) * Math.cos(lo2);
      var y = A * Math.cos(la1) * Math.sin(lo1) + B * Math.cos(la2) * Math.sin(lo2);
      var z = A * Math.sin(la1) + B * Math.sin(la2);
      out.push([Math.atan2(z, Math.sqrt(x * x + y * y)) / r, Math.atan2(y, x) / r]);
    }
    return out;
  }
  (T.flights || []).forEach(function (f) {
    var planned = f.status === 'planned', tip = esc(f.label) + ' · ' + esc(f.dates) + (planned ? ' · ' + esc(TX.planned) : '');
    if (f.kind === 'car') {
      L.polyline([f.from, f.to], { color: '#6b7280', weight: 3, dashArray: '1 7', lineCap: 'round' }).bindTooltip(tip).addTo(map);
    } else {
      var pts = arc(f.from, f.to, 64);
      L.polyline(pts, { color: BLUE, weight: planned ? 2 : 3, opacity: planned ? 0.6 : 0.9, dashArray: planned ? '6 8' : '10 6' })
        .bindTooltip(tip, { sticky: true }).addTo(map);
      var mid = pts[32] || pts[0], nxt = pts[33] || pts[pts.length - 1];
      var ang = Math.atan2(nxt[0] - mid[0], nxt[1] - mid[1]) * -180 / Math.PI;
      L.marker(mid, { icon: L.divIcon({ className: 'plane', html: '<span style="transform:rotate(' + (ang + 45) + 'deg)">✈</span>', iconSize: [26, 26], iconAnchor: [13, 13] }) })
        .bindPopup('<b>' + esc(f.label) + '</b><br>' + esc(f.dates) + (planned ? ' · ' + esc(TX.planned) : '')).addTo(map);
    }
    far.push(f.from, f.to);
  });
  if (T.home) {
    L.circleMarker([T.home.lat, T.home.lon], { radius: 8, color: '#fff', weight: 3, fillColor: '#16a34a', fillOpacity: 1 })
      .bindPopup('<b>' + esc(T.home.name) + '</b>' + (T.home.dates ? '<br>' + esc(TX.start) + ' · ' + esc(T.home.dates) : ''))
      .bindTooltip(esc(TX.start), { direction: 'top', offset: [0, -6] }).addTo(map);
    far.push([T.home.lat, T.home.lon]);
  }

  var secPts = {}, all = [];
  function addPt(sec, p) { (secPts[sec] = secPts[sec] || []).push(p); all.push(p); }
  function secLink(sec) { return sec ? '<a href="#' + esc(sec) + '">' + esc(TX.to_section) + '</a>' : ''; }

  // Stops (overnight stays and stops without photos of their own)
  T.stops.forEach(function (s) {
    var done = s.status !== 'planned';
    var m = L.circleMarker([s.lat, s.lon], {
      radius: s.small ? 5 : 8, color: s.status === 'today' ? '#fff' : ACC, weight: s.status === 'today' ? 3 : 2,
      fillColor: done ? ACC : '#fff', fillOpacity: 1
    }).addTo(map);
    var label = s.status === 'today' ? ' · ' + esc(TX.today) : (s.status === 'planned' ? ' · ' + esc(TX.planned) : '');
    m.bindPopup('<b>' + esc(s.name) + '</b><br>' + esc(s.dates) + label + '<br>' + secLink(s.section));
    if (!s.small) m.bindTooltip(esc(s.name), { direction: 'top', offset: [0, -6] });
    addPt(s.section, [s.lat, s.lon]);
  });

  // Photo places: round thumbnails; points too close together merge into a stack with a count.
  function popupFor(name, dates, section, photos) {
    var el = document.createElement('div');
    el.className = 'pop';
    el.innerHTML = '<b>' + esc(name) + '</b><span>' + esc(dates) + '</span><div class="th">' + photos.map(function (ph, i) {
      return '<img src="photos/' + esc(ph[0]) + '_t.webp" data-i="' + i + '" alt="' + esc(ph[1]) + '">';
    }).join('') + '</div>' + secLink(section);
    el.querySelectorAll('img').forEach(function (t) {
      t.addEventListener('click', function () { open(photos, +t.dataset.i); });
    });
    return el;
  }
  var places = T.places.filter(function (p) { return p.photos.length; });
  places.forEach(function (p) { addPt(p.section, [p.lat, p.lon]); });
  var pinLayer = L.layerGroup().addTo(map);
  function pinIcon(group) {
    var k = group[0].photos[0][0], n = group.length;
    var html = (n > 1 ? '<img class="under" src="photos/' + esc(group[1].photos[0][0]) + '_t.webp" alt="">' : '') +
      '<img src="photos/' + esc(k) + '_t.webp" alt="">' + (n > 1 ? '<span class="cnt">' + n + '</span>' : '');
    return L.divIcon({ className: 'pin' + (n > 1 ? ' stack' : ''), html: html, iconSize: [40, 40], iconAnchor: [20, 20] });
  }
  function drawPins() {
    pinLayer.clearLayers();
    var groups = [];
    places.forEach(function (p) {
      var pt = map.latLngToLayerPoint([p.lat, p.lon]);
      var g = groups.find(function (g) { return g.pt.distanceTo(pt) < 46; });
      if (g) g.items.push(p); else groups.push({ pt: pt, items: [p] });
    });
    // Second pass: merge stacks whose centres come too close.
    var centre = function (g) {
      var n = g.items.length;
      return map.latLngToLayerPoint([g.items.reduce(function (a, p) { return a + p.lat; }, 0) / n,
        g.items.reduce(function (a, p) { return a + p.lon; }, 0) / n]);
    };
    for (var merged = true; merged;) {
      merged = false;
      for (var i = 0; i < groups.length && !merged; i++) for (var j = i + 1; j < groups.length && !merged; j++) {
        if (centre(groups[i]).distanceTo(centre(groups[j])) < 48) {
          groups[i].items = groups[i].items.concat(groups[j].items); groups.splice(j, 1); merged = true;
        }
      }
    }
    groups.forEach(function (g) {
      var it = g.items;
      var lat = it.reduce(function (a, p) { return a + p.lat; }, 0) / it.length;
      var lon = it.reduce(function (a, p) { return a + p.lon; }, 0) / it.length;
      var m = L.marker([lat, lon], { icon: pinIcon(it), riseOnHover: true }).addTo(pinLayer);
      if (it.length === 1) {
        var p = it[0];
        m.bindPopup(popupFor(p.name, p.dates, p.section, p.photos), { maxWidth: 300, minWidth: 250 });
        m.bindTooltip(esc(p.name), { direction: 'top', offset: [0, -20] });
      } else {
        m.bindTooltip(esc(String(TX.places_cluster).replace('{n}', it.length)), { direction: 'top', offset: [0, -20] });
        m.on('click', function () {
          var b = L.latLngBounds(it.map(function (p) { return [p.lat, p.lon]; }));
          var z = Math.min(map.getBoundsZoom(b.pad(0.5)), 16);
          if (z > map.getZoom()) map.flyToBounds(b.pad(0.5), { maxZoom: 16, duration: 0.6 });
          else { // practically on top of each other: all photos in one popup
            var photos = [].concat.apply([], it.map(function (p) { return p.photos; }));
            L.popup({ maxWidth: 300, minWidth: 250 }).setLatLng([lat, lon])
              .setContent(popupFor(it.map(function (p) { return p.name; }).join(', '), it[0].dates, it[0].section, photos)).openOn(map);
          }
        });
      }
    });
  }
  map.on('zoomend', drawPins);

  function fit(sec) {
    var pts = sec === 'all' ? all : sec === 'travel' ? all.concat(far) : (secPts[sec] || all);
    if (!pts.length) pts = ll(T.done.concat(T.next));
    if (!pts.length) map.setView([0, 0], 2);
    else if (pts.length === 1) map.setView(pts[0], 10);
    else map.fitBounds(pts, { padding: [30, 30], maxZoom: 13 });
    document.querySelectorAll('.mapbtns button').forEach(function (b) { b.classList.toggle('on', b.dataset.sec === sec); });
  }
  fit('all');
  drawPins();
  document.querySelectorAll('.mapbtns button').forEach(function (b) {
    b.addEventListener('click', function () { fit(b.dataset.sec); });
  });
  document.querySelectorAll('a.onmap').forEach(function (a) {
    a.addEventListener('click', function () { setTimeout(function () { fit(a.dataset.sec); }, 350); });
  });
  map.on('click', function () { map.scrollWheelZoom.enable(); });

  // Phone: one finger scrolls the page, two fingers zoom and pan the map.
  var coarse = window.matchMedia('(pointer: coarse)').matches;
  if (coarse) map.dragging.disable();

  // Full screen: the map fills the screen and can be used freely.
  var box = document.querySelector('.mapbox'), full = false, scrollY0 = 0;
  var FullCtl = L.Control.extend({
    options: { position: 'topright' },
    onAdd: function () {
      var b = L.DomUtil.create('button', 'fullbtn');
      b.type = 'button'; b.textContent = TX.fullscreen;
      L.DomEvent.disableClickPropagation(b);
      L.DomEvent.on(b, 'click', function () { setFull(!full); });
      this._b = b; return b;
    }
  });
  var fullCtl = new FullCtl().addTo(map);
  function setFull(on) {
    full = on;
    var keep = map.getBounds();
    if (on) { scrollY0 = window.scrollY; }
    box.classList.toggle('full', on);
    document.documentElement.classList.toggle('mapfull', on);
    fullCtl._b.textContent = on ? TX.fullscreen_close : TX.fullscreen;
    if (on) { map.dragging.enable(); map.scrollWheelZoom.enable(); }
    else { if (coarse) map.dragging.disable(); map.scrollWheelZoom.disable(); }
    setTimeout(function () { map.invalidateSize(); map.fitBounds(keep, { animate: false }); drawPins(); if (!on) window.scrollTo({ top: scrollY0, behavior: 'instant' }); }, 60);
  }
  document.addEventListener('keydown', function (e) { if (full && e.key === 'Escape' && lb.hidden) setFull(false); });

  // Highlight the current section in the top bar
  var navLinks = {};
  document.querySelectorAll('nav.top a[href^="#"]').forEach(function (a) { navLinks[a.getAttribute('href').slice(1)] = a; });
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        var a = navLinks[e.target.id];
        if (!a || !e.isIntersecting) return;
        Object.keys(navLinks).forEach(function (k) { navLinks[k].classList.remove('on'); });
        a.classList.add('on');
        // Scroll only the bar sideways; scrollIntoView dragged the whole page along on phones.
        var nav = a.parentNode;
        nav.scrollTo({ left: a.offsetLeft - (nav.clientWidth - a.offsetWidth) / 2, behavior: 'smooth' });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    document.querySelectorAll('main section[id], header#start').forEach(function (s) { io.observe(s); });
  }
})();

// ---------- Read aloud (the device's own speech synthesis, no external service) ----------
(function () {
  var synth = window.speechSynthesis, T = window.TRIP, TX = T.labels || {};
  if (!synth || !window.SpeechSynthesisUtterance) return;
  var lang = String(T.lang || 'en'), base = lang.split(/[-_]/)[0].toLowerCase();
  var current = null, queue = [], timer = null;
  function voice() {
    var vs = synth.getVoices().filter(function (v) { return v.lang.toLowerCase().split(/[-_]/)[0] === base; });
    return vs.find(function (v) { return v.lang.toLowerCase().replace('_', '-') === lang.toLowerCase() && v.localService; }) ||
      vs.find(function (v) { return v.localService; }) || vs[0] || null;
  }
  var clean = function (t) { return t.replace(/\s+/g, ' ').trim(); };
  // A section's reading order as blocks; a short pause sits between blocks.
  function blocks(sec) {
    var b = [], band = sec.querySelector('.band');
    var dates = band.querySelector('span') ? band.querySelector('span').firstChild.textContent : '';
    b.push(band.querySelector('h2').textContent + '. ' + dates.replace(/·\s*$/, '').trim() + '.');
    sec.querySelectorAll('.body > p:not(.note)').forEach(function (p) { b.push(clean(p.textContent)); });
    sec.querySelectorAll('.body > ul.next li').forEach(function (li) {
      var k = li.querySelector('b');
      b.push(k ? k.textContent + ': ' + clean(li.textContent.slice(k.textContent.length).replace(/^\s*–\s*/, '')) : clean(li.textContent));
    });
    var qs = sec.querySelectorAll('.body blockquote');
    if (qs.length) b.push((qs.length === 1 ? TX.impression_one : TX.impressions) + '.');
    qs.forEach(function (q) {
      if (q.dataset.say) b.push(q.dataset.say + '.');
      b.push(clean(q.querySelector('p').textContent));
    });
    return b;
  }
  function stop() {
    synth.cancel(); queue = []; clearTimeout(timer);
    if (current) { current.textContent = current.dataset.label; current.classList.remove('on'); }
    current = null;
  }
  function next(btn) {
    if (current !== btn) return;
    if (!queue.length) { stop(); return; }
    var block = queue.shift(), v = voice();
    // Split into sentences: some browsers cut long utterances off after ~15 s.
    var sents = block.match(/[^.!?]+[.!?“"]*\s*/g) || [block];
    sents.forEach(function (t, i) {
      var u = new SpeechSynthesisUtterance(t.trim());
      u.lang = lang; if (v) u.voice = v;
      u.onerror = function () { if (current === btn) stop(); };
      if (i === sents.length - 1) u.onend = function () { timer = setTimeout(function () { next(btn); }, 650); };
      synth.speak(u);
    });
  }
  function speak(btn, getBlocks) {
    if (current === btn) { stop(); return; }
    stop();
    current = btn; btn.textContent = TX.stop; btn.classList.add('on');
    queue = getBlocks();
    next(btn);
  }
  document.querySelectorAll('main section[id]').forEach(function (sec) {
    var band = sec.querySelector('.band');
    if (!band) return;
    var b = document.createElement('button');
    b.className = 'speak'; b.type = 'button'; b.textContent = b.dataset.label = TX.read_aloud;
    b.addEventListener('click', function () { speak(b, function () { return blocks(sec); }); });
    band.appendChild(b);
  });
  // A single impression: its own small button reads only its date, title and text
  document.querySelectorAll('main .body blockquote').forEach(function (q) {
    var b = document.createElement('button');
    b.className = 'speak-q'; b.type = 'button'; b.textContent = b.dataset.label = TX.read_aloud;
    b.setAttribute('aria-label', TX.read_this);
    b.addEventListener('click', function () {
      speak(b, function () { return [(q.dataset.say ? q.dataset.say + '.' : ''), clean(q.querySelector('p').textContent)].filter(Boolean); });
    });
    q.insertBefore(b, q.firstChild);
  });
  window.addEventListener('pagehide', stop);
})();
