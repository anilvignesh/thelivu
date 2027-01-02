"""The opening of the front page: what Thelivu is, in lights.

A first-time visitor sees the name made of small lights, and one line on what Thelivu does. As they scroll, the same lights gather into
a real finding and the missing ones go out. It is one screen that holds still while the page scrolls by; the lead story follows.

The head script decides before anything is drawn. `opening`: the full version. `returning`: this browser has seen it, so only the two
lines are shown and the lead story starts high on the screen. Neither (no script, reduced motion, or a screen too short for it): the same words and the finished
drawing, one under the other.

The finding is story 601, and its words and numbers must stay true to that story (CAG Report 5 of 2026). See docs/homepage-feed.md.
"""
from publishing.lightart import lamps, svg

FINDING = 601
FINDING_ART = lamps(100, 48, 20, tall=10)   # 48 of 100 were missing; LIT in the script below is the other 52

HEAD = """<script>
(function(h) {
  var seen = false; try { seen = localStorage.getItem('thelivu-opening') === 'seen'; } catch (e) {}
  if (seen) h.className += ' returning';
  else if (innerHeight >= (innerWidth < 600 ? 620 : 460) && !matchMedia('(prefers-reduced-motion: reduce)').matches && window.requestAnimationFrame) h.className += ' opening';
})(document.documentElement);
</script>"""


def opening_html(has_story=True):
    """`has_story`: whether the finding's own story is published, so that its link leads somewhere."""
    link = f'<a class="go" href="/a/{FINDING}">Read what the auditors found</a>' if has_story else ""
    return f"""<section class="open" aria-label="What Thelivu is"><div class="pin">
<canvas aria-hidden="true"></canvas>
<p class="name" lang="ml" aria-hidden="true">തെളിവ്</p>
<div class="step s1"><h1>Thelivu means evidence.</h1>
<p>We read audit reports, court orders and other public records, and explain what they say. Each story names its sources.</p>
<p class="more"><a class="skip" href="#stories">Go to the stories</a><a href="/about">Who makes Thelivu</a></p></div>
<div class="still">{svg(FINDING_ART, head=True)}</div>
<div class="step s2"><p class="say">A government computer said 14 Kerala rice mills held 1,24,587 tonnes of paddy.</p></div>
<div class="step s3"><p class="say">Auditors went and checked. 48% of it was not there.</p>
<p>Each light is 1% of the paddy. The source is the national auditor's Report No. 5 of 2026. It found a gap in the stock. It does not call it theft.</p>{link}</div>
</div></section>"""


CSS = """
  /* the opening */
  .open { padding: clamp(1rem, 3vw, 2.5rem) var(--gutter) clamp(2.5rem, 6vw, 5rem); border-bottom: 1px solid var(--rule); }
  .open canvas { display: none; }
  .open .name { font-family: 'Thelivu ml', 'Noto Sans Malayalam', var(--sans); font-weight: 800; color: var(--lamp); line-height: 1.25; white-space: nowrap;
    font-size: min(calc((100vw - 2 * var(--gutter)) * .262), 46svh); }
  .open h1, .open .say { font-weight: 800; letter-spacing: -.035em; line-height: .96; font-size: clamp(2.5rem, min(6vw, 10.5svh), 6.2rem); max-width: 15em; text-wrap: balance; }
  .open .say { font-size: clamp(2.1rem, min(4.7vw, 8.4svh), 4.9rem); max-width: 18em; }
  .open .step p:not(.say) { font-size: clamp(1.1rem, 1.5vw, 1.35rem); line-height: 1.45; color: var(--mist); max-width: 38rem; margin-top: 1.1rem; }
  .open .step .more { display: flex; flex-wrap: wrap; gap: 0 1.6rem; margin-top: .5rem; font-size: 1rem; }
  .open .more a { padding: .7rem 0; font-weight: 600; color: var(--mist); text-decoration-color: var(--lamp); }
  .open .more a:hover { color: #FFFFFF; }
  .open .still { margin: 3rem 0 1.5rem; }
  .open .still .art { --tall: 44svh; }
  .open .s3 { margin-top: 1rem; }
  html:not(.opening) .open .skip, .returning .open .step .more { display: none; }

  /* seen before: two lines, then the news */
  .returning .open { padding-block: clamp(.6rem, 1.4vw, 1.2rem) clamp(1.4rem, 2.6vw, 2.2rem); }
  .returning .open .name, .returning .open .still, .returning .open .s2, .returning .open .s3 { display: none; }
  .returning .open .s1 { display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem 1.6rem; }
  .returning .open h1 { font-size: clamp(1.4rem, 2.2vw, 1.9rem); letter-spacing: -.025em; }
  .returning .open .step p { font-size: 1.02rem; margin: 0; max-width: 46rem; }

  /* the first visit: one screen that holds still for three screens of scrolling */
  .opening header.top { position: absolute; inset: 0 0 auto; z-index: 3; background: none; }
  .opening .top .logo { visibility: hidden; }   /* the name fills the screen below */
  .opening .open { height: 340svh; padding: 0; }
  .opening .open .pin { position: sticky; top: 0; height: 100svh; overflow: hidden;
    background: radial-gradient(ellipse 75% 46% at 42% 34%, rgba(255, 224, 138, .13), transparent); }
  .opening .open canvas { display: block; position: absolute; inset: 0; width: 100%; height: 100%; }
  .opening .open .name, .opening .open .still { display: none; }
  .opening .open .step { position: absolute; left: var(--gutter); right: var(--gutter); bottom: clamp(1.4rem, 5svh, 3.4rem); margin: 0; opacity: 0; transform: translateY(14px);
    pointer-events: none; transition: opacity 140ms ease-in, transform 140ms ease-in; }
  .opening .open[data-step="1"] .s1, .opening .open[data-step="2"] .s2, .opening .open[data-step="3"] .s3 { opacity: 1; transform: none; pointer-events: auto;
    transition: opacity 420ms var(--ease-out) 120ms, transform 520ms var(--ease-out) 120ms; }
  @media (forced-colors: active) { .open .name { color: CanvasText; } }
"""

JS = """
(function() {
  var root = document.documentElement, open = document.querySelector('.open');
  if (!open) return;
  addEventListener('pagehide', function() { try { localStorage.setItem('thelivu-opening', 'seen'); } catch (e) {} });
  if (!root.classList.contains('opening')) return;
  var cv = open.querySelector('canvas'), cx = cv.getContext && cv.getContext('2d');
  if (!cx) { root.classList.remove('opening'); return; }
  open.dataset.step = '1';

  var LAMP = '#FFE08A', NIGHT = '#07080B', OFF = '#6B7489', DIM = '#1C1F27', LIT = 52, TAU = Math.PI * 2;
  var W, H, dots = [], lamps = [], R, size, born = 0, at = 0, want = 0, busy = false, mx = -999, my = -999;
  var clamp = function(v) { return v < 0 ? 0 : v > 1 ? 1 : v; };
  var ease = function(t) { return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };

  /* The name is drawn once, out of sight, and a light is put wherever the letters are. Each light also gets a place in one of the
     100 lamps of the finding, taken from left to right so that no light has far to go. */
  function build() {
    var css = getComputedStyle(open.querySelector('.s1')), left = parseFloat(css.left), dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = cv.clientWidth; H = cv.clientHeight; cv.width = W * dpr; cv.height = H * dpr; cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var tall = 0; open.querySelectorAll('.step').forEach(function(s) { tall = Math.max(tall, s.offsetHeight); });
    var top = document.querySelector('header.top').offsetHeight + 16, room = Math.max(120, H - top - tall - H * .05 - 48), wide = W - 2 * left;
    var g = document.createElement('canvas'), gx = g.getContext('2d', {willReadFrequently: true}), face = "800 200px 'Thelivu ml', 'Noto Sans Malayalam', sans-serif";
    gx.font = face; var m = gx.measureText('തെളിവ്'), up = m.actualBoundingBoxAscent, down = m.actualBoundingBoxDescent, w = m.actualBoundingBoxRight + m.actualBoundingBoxLeft;
    var k = Math.min(wide / w, room / (up + down));
    g.width = Math.ceil(w * k); g.height = Math.ceil((up + down) * k);
    gx.font = face; gx.scale(k, k); gx.fillText('തെളിവ്', m.actualBoundingBoxLeft, up);
    var px = gx.getImageData(0, 0, g.width, g.height).data, gap = Math.max(4.6, Math.min(15, g.width / 92)), y0 = top + (room - g.height) / 2;
    size = gap * .41; dots = [];
    for (var y = gap / 2; y < g.height; y += gap) for (var x = gap / 2; x < g.width; x += gap)
      if (px[((y | 0) * g.width + (x | 0)) * 4 + 3] > 120) dots.push({x: left + x, y: y0 + y, f: x / g.width});
    dots.sort(function(a, b) { return a.x - b.x || a.y - b.y; });

    var cols = W < 832 ? 10 : 20, rows = 100 / cols, cell = Math.min(wide / cols, room / rows), ly = top + (room - cell * rows) / 2;
    R = cell * .39; lamps = [];
    for (var i = 0; i < 100; i++) lamps.push({x: left + (i % cols + .5) * cell - cell * .1, y: ly + ((i / cols | 0) + .5) * cell, c: i % cols / cols, i: i, n: 0});
    var order = lamps.slice().sort(function(a, b) { return a.x - b.x || a.y - b.y; });
    dots.forEach(function(d, j) { d.l = order[Math.min(99, j * 100 / dots.length | 0)]; d.k = d.l.n++; });
    dots.forEach(function(d, j) {
      var r = R * .8 * Math.sqrt((d.k + .5) / d.l.n), a = d.k * 2.39996;
      d.tx = d.l.x + r * Math.cos(a); d.ty = d.l.y + r * Math.sin(a); d.bend = (j * 7 % 11 / 10 - .5) * 90;
    });
  }

  function draw(now) {
    var on = clamp((now - born - 250) / 1300), m = clamp((at - .13) / .4), out = clamp((at - .62) / .24) * 48;
    cx.clearRect(0, 0, W, H);
    var groups = [[], [], [], [], []];
    if (m < 1) dots.forEach(function(d) {
      var t = ease(clamp((m - d.l.c * .35) / .65)), lit = m > 0 ? 1 : clamp((on * 1.2 - d.f) / .2), r = size, x = d.x, y = d.y;
      if (t > 0) { var s = Math.sin(Math.PI * t); x += (d.tx - d.x) * t; y += (d.ty - d.y) * t + d.bend * s; r += (Math.min(size, R * .8 / Math.sqrt(d.l.n)) - size) * t; }
      else if (lit === 1) {   /* under the pointer the lights swell */
        var dx = x - mx, dy = y - my, near = 1 - Math.sqrt(dx * dx + dy * dy) / 120;
        if (near > 0) { r *= 1 + near * .5; x += dx * near * .12; y += dy * near * .12; }
      }
      groups[Math.round(lit * 4)].push(x, y, r);
    });
    groups.forEach(function(g, n) {
      if (!g.length) return;
      cx.beginPath(); for (var i = 0; i < g.length; i += 3) { cx.moveTo(g[i] + g[i + 2], g[i + 1]); cx.arc(g[i], g[i + 1], g[i + 2], 0, TAU); }
      cx.globalAlpha = 1; cx.fillStyle = DIM; if (n < 4) cx.fill();
      if (n) { cx.globalAlpha = n / 4; cx.fillStyle = LAMP; cx.fill(); }
    });
    if (m > .5) lamps.forEach(function(l) {
      var full = clamp((clamp((m - l.c * .35) / .65) - .86) / .14), gone = l.i < LIT ? 0 : clamp(out - (l.i - LIT));
      if (!full) return;
      cx.beginPath(); cx.arc(l.x, l.y, R, 0, TAU);
      if (gone) { cx.globalAlpha = gone; cx.fillStyle = NIGHT; cx.fill(); cx.strokeStyle = OFF; cx.lineWidth = Math.max(1.2, R * .09); cx.stroke(); }
      if (gone < 1) { cx.globalAlpha = full * (1 - gone); cx.fillStyle = LAMP; if (m === 1) { cx.shadowColor = 'rgba(255, 224, 138, .5)'; cx.shadowBlur = R * .7; } cx.fill(); cx.shadowBlur = 0; }
    });
    cx.globalAlpha = 1;
    return on < 1;
  }

  function where() { var b = open.getBoundingClientRect(); return clamp(-b.top / (b.height - innerHeight)); }
  function tick(now) {
    want = where(); at += (want - at) * .22; if (Math.abs(want - at) < .0006) at = want;
    open.dataset.step = at < .18 ? 1 : at < .62 ? 2 : 3;
    var lighting = draw(now);
    busy = lighting || at !== want; if (busy) requestAnimationFrame(tick);
  }
  function wake() { if (!busy && dots.length) { busy = true; requestAnimationFrame(tick); } }
  function start() { build(); wake(); }
  addEventListener('scroll', function() { if (open.getBoundingClientRect().bottom > -innerHeight) wake(); }, {passive: true});
  var wasW = innerWidth, wasH = innerHeight;
  addEventListener('resize', function() {   /* a phone's address bar sliding away is not a new size */
    if (innerWidth === wasW && matchMedia('(pointer: coarse)').matches && Math.abs(innerHeight - wasH) < 130) return wake();
    wasW = innerWidth; wasH = innerHeight; start();
  });
  open.addEventListener('pointermove', function(e) { if (e.pointerType === 'mouse' && at < .13) { mx = e.clientX; my = e.clientY; wake(); } }, {passive: true});
  open.addEventListener('pointerleave', function() { mx = my = -999; wake(); });
  open.querySelectorAll('a').forEach(function(a) {   /* reached with the keyboard: show the step it belongs to */
    a.addEventListener('focus', function() {
      if (a.matches(':focus-visible')) scrollTo(0, open.offsetTop + (a.closest('.s3') ? open.offsetHeight - innerHeight : 0));
    });
  });
  var begin = function() { born = performance.now(); start(); };
  if (document.fonts && document.fonts.load) Promise.race([document.fonts.load("800 200px 'Thelivu ml'", 'തെളിവ്'), new Promise(function(r) { setTimeout(r, 1500); })]).then(begin, begin);
  else begin();
})();
"""
