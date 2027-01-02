"""Render the public homepage in the Light look: a dark page where the evidence is lit.

The lead is the newest story, large, with its drawing (publishing/lightart.py) or its reel. Below it every story is one row, and the
light moves down the page with the reader: the row under the pointer, or in the middle of a phone, is lit and the others wait in grey.
When a headline holds a telling figure, the figure stands large beside it; it is only ever lifted from the headline next to it.

Everything is visible and readable with no JS. `/bio` (publishing/biopage.py) stays the link list Instagram opens. See docs/homepage-feed.md.
"""
import html
import re

from publishing.articlepage import make_slug
from publishing.lightart import art_for, svg
from publishing.parser import parse_article, prepare_for_publish, strip_inline
from publishing.sitestyle import BASE_CSS, footer, header, nice_date, share_tags, status_block, title_size

_CONF_TIER = {"confirmed": "feature", "developing": "standard", "contested": "compact"}


def _esc(s, quote=False):
    return html.escape(s or "", quote=quote)


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Thelivu</title>
<meta property="og:type" content="website">
<meta property="og:site_name" content="Thelivu">
<meta property="og:title" content="Thelivu">
<meta property="og:description" content="Public records, explained, with the sources named.">
{share}
<style>
{base_css}
  a.story, a.hero {{ display: block; text-decoration: none; color: inherit; }}

  /* the lead */
  .hero {{ padding: clamp(1rem, 2.4vw, 2rem) var(--gutter) clamp(3rem, 6vw, 5.5rem); }}
  .hero .art {{ max-height: 46vh; margin-bottom: clamp(1.6rem, 3.4vw, 3rem); }}
  .hero .art.on-side {{ margin: 0; }}
  .hero h2 {{ max-width: 13em; }}
  .hero p.hook {{ font-size: clamp(1.15rem, 1.7vw, 1.4rem); line-height: 1.45; max-width: 42rem; margin: 1.4rem 0 1.2rem; color: var(--mist); }}
  .go {{ display: inline-block; margin-top: 1.5rem; color: #FFFFFF; font-weight: 600; font-size: 1.15rem; text-decoration: underline; text-decoration-color: var(--lamp);
    text-decoration-thickness: 2px; text-underline-offset: .35em; }}
  .hero.with-media {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 22rem); gap: clamp(1.5rem, 4vw, 4rem); align-items: center; }}
  .hero.with-media h2 {{ font-size: clamp(2.4rem, 5.4vw, 4.8rem); }}
  .hero-media-wrap {{ background: #000; overflow: hidden; aspect-ratio: 9 / 16; }}
  .hero-media {{ display: block; width: 100%; height: 100%; object-fit: cover; }}
  /* the lights that are missing start lit, then go out one after another; without motion they are simply out */
  @media (prefers-reduced-motion: no-preference) {{
    .hero .art .off {{ animation: go-out 420ms var(--ease-out) backwards; animation-delay: calc(500ms + var(--i) * 30ms); }}
    @keyframes go-out {{ from {{ fill: var(--lamp); stroke: var(--lamp); }} }}
  }}

  /* the rows */
  .bar {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .75rem 2rem; padding: 1.1rem var(--gutter); }}
  .bar h2 {{ font-size: clamp(1.5rem, 2.6vw, 2rem); }}
  .filters {{ display: flex; gap: .3rem 1.4rem; flex-wrap: wrap; }}
  .filters[hidden] {{ display: none; }}
  .chip {{ font: 600 1rem var(--sans); min-height: 44px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--haze); cursor: pointer; }}
  .chip .n {{ margin-left: .35rem; font-weight: 400; }}
  .chip:hover {{ color: #FFFFFF; }}
  .chip[aria-pressed="true"] {{ color: #FFFFFF; border-bottom-color: var(--lamp); }}
  .feed {{ border-bottom: 1px solid var(--rule); }}
  a.story {{ position: relative; display: grid; grid-template-columns: minmax(0, 7fr) minmax(0, 4fr); column-gap: clamp(2rem, 6vw, 7rem); align-items: center;
    padding: clamp(2rem, 3.6vw, 3.4rem) var(--gutter); border-top: 1px solid var(--rule); overflow: hidden; }}
  a.story[hidden] {{ display: none; }}
  .story > * {{ position: relative; }}
  .story h3 {{ font-size: clamp(2.1rem, 3.9vw, 3.6rem); line-height: 1; }}
  .story h3.t-m {{ font-size: clamp(1.9rem, 3.3vw, 3rem); }}
  .story h3.t-s {{ font-size: clamp(1.6rem, 2.5vw, 2.25rem); line-height: 1.06; }}
  .story p.hook {{ font-size: 1.08rem; line-height: 1.5; color: var(--mist); max-width: 38rem; margin: 1rem 0 1.1rem; }}
  .story.plain {{ grid-template-columns: minmax(0, 1fr); padding-block: clamp(1.8rem, 2.8vw, 2.6rem); }}   /* nothing to draw: the headline takes the full width */
  .story.plain h3 {{ max-width: 24em; }}
  .story .side {{ min-width: 0; }}
  .story .side .art {{ max-height: 15rem; }}
  .figure {{ display: block; font-weight: 800; letter-spacing: -.045em; line-height: .9; white-space: nowrap; container-type: inline-size; }}
  .figure b {{ font-weight: 800; display: block; font-size: 4.5rem; }}
  @supports (width: 1cqw) {{ .figure b {{ font-size: min(8rem, calc(100cqw / var(--w))); }} }}
  .figure small {{ display: block; font-size: clamp(1.4rem, 2.4vw, 2rem); letter-spacing: -.02em; margin-top: .25em; }}

  /* the lamp: lit rows are white with a pool of light, the others wait in grey */
  a.story::before {{ content: ''; position: absolute; left: -12%; top: 50%; width: min(64rem, 92%); height: 26rem; margin-top: -13rem; opacity: 0; transition: opacity 420ms var(--ease-out);
    background: radial-gradient(closest-side, rgba(255, 224, 138, .2), rgba(255, 224, 138, .07) 55%, transparent); pointer-events: none; }}
  .lamp .story h3, .lamp .figure {{ color: var(--haze); transition: color 320ms var(--ease-out); }}
  .lamp .story .art .on {{ opacity: .42; transition: opacity 320ms var(--ease-out); }}
  .lamp .story.lit h3, .lamp .story.lit .figure, .story:focus-visible h3, .lamp .story:focus-visible .figure {{ color: #FFFFFF; }}
  .lamp .story.lit .art .on, .lamp .story:focus-visible .art .on {{ opacity: 1; }}
  .lamp .story.lit::before, .story:focus-visible::before {{ opacity: 1; }}
  a.story:focus-visible {{ outline-offset: -6px; }}
  @media (forced-colors: active) {{ .lamp .story h3, .lamp .figure {{ color: CanvasText; }} a.story::before {{ display: none; }} }}

  @media (max-width: 52rem) {{
    .hero.with-media {{ grid-template-columns: 1fr; }} .hero-media-wrap {{ max-width: 24rem; }}
    a.story {{ grid-template-columns: minmax(0, 1fr); row-gap: 1.6rem; }}
    .story .side {{ order: -1; max-width: 22rem; }}
    .figure b {{ font-size: clamp(3.4rem, 17vw, 5.5rem) !important; }}
  }}

  .pager {{ display: flex; justify-content: center; gap: 2rem; padding: 2rem var(--gutter); }}
  .pager a, .backlink {{ display: inline-block; font-weight: 600; padding: .8rem 0; }}
  .pager a[hidden] {{ display: none; }}
  .sentinel {{ height: 3rem; }}
  .sentinel.loading {{ background: linear-gradient(90deg, transparent, var(--lamp), transparent) 0 50% / 40% 2px no-repeat; animation: sweep 1s linear infinite; }}
  @keyframes sweep {{ from {{ background-position: -40% 50%; }} to {{ background-position: 140% 50%; }} }}
  .end {{ text-align: center; padding: 2rem var(--gutter); color: var(--haze); }}
  .empty {{ padding: 4rem var(--gutter); font-size: 1.2rem; }}
</style>
</head>
<body class="night">
{masthead}
{body}
{footer}
<script>
(function() {{
  var feed = document.querySelector('.feed'), nextLink = document.querySelector('.pager a[rel=next]');
  var fl = document.querySelector('.filters');
  function applyFilter(st) {{
    var on = fl && fl.querySelector('.chip[aria-pressed=true]');
    st.hidden = !!on && on.dataset.f !== 'all' && st.dataset.status !== on.dataset.f;
  }}
  function recount() {{
    if (!fl) return;
    var all = document.querySelectorAll('.feed .story');
    fl.querySelectorAll('.chip').forEach(function(c) {{
      var n = c.dataset.f === 'all' ? all.length : document.querySelectorAll('.feed .story[data-status="' + c.dataset.f + '"]').length;
      c.querySelector('.n').textContent = n;
    }});
  }}
  /* infinite scroll: each page is still a real /?page=N URL (crawlers, no-JS), this just fetches the next one early */
  if (feed && nextLink && 'IntersectionObserver' in window && window.fetch) {{
    var pager = nextLink.closest('.pager'), busy = false;
    var sentinel = document.createElement('div'); sentinel.className = 'sentinel'; sentinel.setAttribute('aria-hidden', 'true');
    pager.parentNode.insertBefore(sentinel, pager);
    nextLink.hidden = true;  // hide only the Older link; Newer stays so a deep link can always get back
    var more = new IntersectionObserver(function(es) {{ if (es[0].isIntersecting) loadMore(); }}, {{rootMargin: '0px 0px 900px 0px'}});
    function done() {{
      more.disconnect(); sentinel.className = 'end'; sentinel.removeAttribute('aria-hidden'); sentinel.textContent = 'You are up to date';
    }}
    function loadMore() {{
      if (busy || !nextLink) return;
      busy = true; sentinel.className = 'sentinel loading';
      fetch(nextLink.getAttribute('href'), {{credentials: 'same-origin'}}).then(function(r) {{
        if (!r.ok) throw 0; return r.text();
      }}).then(function(t) {{
        var d = new DOMParser().parseFromString(t, 'text/html');
        d.querySelectorAll('.feed .story').forEach(function(n) {{
          n = document.importNode(n, true); applyFilter(n); feed.appendChild(n);
        }});
        recount();
        nextLink = d.querySelector('.pager a[rel=next]');
        if (!nextLink) done();
      }}).catch(function() {{ nextLink.hidden = false; more.disconnect(); }})
        .then(function() {{
          busy = false;
          if (nextLink) {{ sentinel.className = 'sentinel'; more.unobserve(sentinel); more.observe(sentinel); }}  // re-arm: fires again if still in range
        }});
    }}
    more.observe(sentinel);
  }}

  if (fl) {{
    fl.hidden = false;
    fl.addEventListener('click', function(ev) {{
      var b = ev.target.closest('.chip'); if (!b) return;
      fl.querySelectorAll('.chip').forEach(function(c) {{ c.setAttribute('aria-pressed', c === b ? 'true' : 'false'); }});
      document.querySelectorAll('.feed .story').forEach(function(st) {{
        applyFilter(st);
      }});
    }});
  }}
  /* carry the lamp: to the row under the pointer, else to the row nearest the middle of the screen */
  if (feed) {{
    document.body.classList.add('lamp');
    var held = null, queued = false;
    var light = function(st) {{ var was = feed.querySelector('.lit'); if (was !== st) {{ if (was) was.classList.remove('lit'); if (st) st.classList.add('lit'); }} }};
    var nearest = function() {{
      queued = false;
      if (held && held.isConnected && !held.hidden) return light(held);
      var mid = innerHeight / 2, best = null, gap = 1e9;
      feed.querySelectorAll('.story:not([hidden])').forEach(function(st) {{
        var r = st.getBoundingClientRect(), d = r.top > mid ? r.top - mid : r.bottom < mid ? mid - r.bottom : 0;
        if (d < gap) {{ gap = d; best = st; }}
      }});
      /* one light at a time: while the lead's drawing still holds the middle of the screen, no row is lit */
      var lead = document.querySelector('.hero');
      light(lead && lead.getBoundingClientRect().bottom > mid ? null : best);
    }};
    var soon = function() {{ if (!queued) {{ queued = true; requestAnimationFrame(nearest); }} }};
    addEventListener('scroll', soon, {{passive: true}}); addEventListener('resize', soon);
    if (matchMedia('(hover: hover)').matches) {{
      feed.addEventListener('pointerover', function(e) {{ held = e.target.closest('.story'); soon(); }});
      feed.addEventListener('pointerleave', function() {{ held = null; soon(); }});
    }}
    if (fl) fl.addEventListener('click', soon);
    nearest();
  }}

  var vids = document.querySelectorAll('video.hero-media');
  if (!vids.length || !('IntersectionObserver' in window)) return;
  var io = new IntersectionObserver(function(entries) {{
    entries.forEach(function(e) {{
      if (e.isIntersecting) {{ e.target.play().catch(function() {{}}); }}
      else {{ e.target.pause(); }}
    }});
  }}, {{threshold: .5}});
  vids.forEach(function(v) {{ io.observe(v); }});
}})();
</script>
</body>
</html>
"""


def _parsed(item, contact_handle):
    """(article, slug, date) for a feed row, or None if the draft couldn't be
    parsed — skipped, not fatal; one bad row must not break the homepage."""
    try:
        article = parse_article(prepare_for_publish(item["draft_text"], contact_handle))
    except Exception:
        return None
    slug = item.get("slug") or make_slug(item["id"], article.title)
    stamp = item.get("published_at") or item.get("updated_at")
    date = nice_date(stamp)
    return article, slug, date or "recently"


_NUMBER = re.compile(r"(?P<rs>₹\s?)?(?P<n>\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)(?P<dec>\.\d+)?(?P<pct>\s?%|\s+per\s?cent\b)?"
                     r"(?P<unit>(?:[-\s]+(?:lakh|crore|tonnes?|million|billion)\b)*)", re.IGNORECASE)
# What, standing before or after a number, means it is not the whole amount: a range or list, a unit we do not draw, another currency.
_NOT_BEFORE = re.compile(r"(?:[\w.,/–−$€£¥-]|[$€£¥−]\s*|\d\s*(?:%|lakh|crore)?\s*(?:[-–—/]|to|or|and)\s*|\b(?:Rs\.?|INR|USD|AED|EUR|GBP|dollars?|minus|sections?|articles?|rules?|clauses?|nos?\.?)\s*)$", re.IGNORECASE)
_NOT_AFTER = re.compile(r"[\w/–]|[,.]\d|\s*(?:[-–—/]|to|or|and)\s*₹?\s?\d|[-\s]+(?:crs?|lakhs|crores|lacs?|bn|mn|trillion|thousand|hundred|k|m|b|l|tn|trn|tln|arab|hazar)\b|[-\s(]+(?:\w+[-\s]+)?(?:lakh|crore|million|billion)\b|\s*[^\x00-\u024f\u2000-\u206f]", re.IGNORECASE)


def key_figure(title):
    """(number, unit) for the headline's telling figure, or None. Telling means money, a share, a lakh or crore, or a count with
    a comma in it. The first one wins. Anything doubtful gives None: no figure is better than a wrong one in giant type."""
    title = title or ""
    for m in _NUMBER.finditer(title):
        if _NOT_BEFORE.search(title[:m.start()]) or _NOT_AFTER.match(title[m.end():]):
            continue
        unit = re.sub(r"[-\s]+", " ", m["unit"]).strip()
        if m["rs"] or m["pct"] or unit or "," in m["n"]:
            return ("₹" if m["rs"] else "") + m["n"] + (m["dec"] or "") + ("%" if m["pct"] else ""), unit
    return None


_SENTENCE_END = re.compile(r"(?<![\s.(][A-Za-z])(?<!\b(?:Rs|Dr|Mr|Ms|No|St|Sr|Jr|vs|Co|Lt))(?<!\b(?:Mrs|Adv|Nos|Ltd|Smt|Gen|Col|Art|Sec))(?<!\bProf)[.!?][\"”’]?(?=\s|$)", re.IGNORECASE)


def _summary(article):
    """The story's own opening: whole sentences, at least 90 characters of them. The hook, often just the first subheading, is the fallback."""
    for b in article.blocks:
        text = strip_inline(b.text) if b.type == "paragraph" else ""
        if not text or b.text.lstrip().startswith("*") or text.startswith("Confidence:"):
            continue
        end = _SENTENCE_END.search(text, 90)
        return text[:end.end()] if end else text
    return article.hook


def _figure_html(title):
    found = key_figure(title)
    if not found:
        return ""
    number, unit = found
    # width in ems, measured on Schibsted Grotesk 800 at the page's letter spacing
    w = sum({",": .24, ".": .24, "%": .86, "₹": .6}.get(c, .58) for c in number)
    # the headline beside it says the same number, so screen readers skip this one
    return f'<span class="figure" aria-hidden="true"><b style="--w:{w:.2f}">{_esc(number)}</b>' + (f"<small>{_esc(unit)}</small>" if unit else "") + "</span>"


def _hero_html(item, contact_handle):
    parsed = _parsed(item, contact_handle)
    if not parsed:
        return ""
    article, slug, date = parsed
    media = ""
    if item.get("reel_id"):   # the moving reel only: older stills were cut from the blank opening frame
        media = ('<div class="hero-media-wrap"><video class="hero-media" muted loop playsinline autoplay preload="metadata">'
                 f'<source src="/reel/{item["reel_id"]}.mp4#t=0.1" type="video/mp4"></video></div>')
    art = None if media else art_for(item.get("id"))
    note = f'<p class="art-note">{_esc(art.note)}</p>' if art and art.note else ""
    return (
        f'<a class="hero{" with-media" if media else ""}" href="/a/{slug}">{svg(art) + note if art else ""}'
        f'<div class="hero-body"><h2 class="{title_size(article.title)}{"" if art or media else " pool"}">{_esc(article.title)}</h2>'
        f'<p class="hook">{_esc(_summary(article))}</p>'
        f'<p class="meta">{status_block(article.confidence_label, date)}</p>'
        f'<span class="go">Read the evidence</span>'
        f'</div>{media}</a>'
    )


def _story_html(item, contact_handle):
    """One row of the list, or None on a
    parse failure (skipped, not fatal — see _parsed)."""
    parsed = _parsed(item, contact_handle)
    if not parsed:
        return None
    article, slug, date = parsed
    tier = _CONF_TIER.get(article.confidence_label.lower(), "standard")
    reel = '<span class="when">With video</span>' if item.get("reel_id") else ""   # a poster outlives its video
    meta = f'<p class="meta">{status_block(article.confidence_label, date)}{reel}</p>'
    heading = f'<h3 class="{title_size(article.title)}">{_esc(article.title)}</h3>'
    hook = f'<p class="hook">{_esc(_summary(article))}</p>' if tier != "compact" else ""
    art = art_for(item.get("id"))
    side = svg(art) if art else _figure_html(article.title)

    status = _esc(article.confidence_label.lower(), True)
    return (f'<a class="story {tier}{"" if side else " plain"}" data-status="{status}" href="/a/{slug}"><div class="words">{heading}{hook}{meta}</div>'
            + (f'<div class="side">{side}</div>' if side else "") + '</a>')


def _first_titled_index(items, contact_handle):
    """Index of the first item whose draft parses to a non-empty title, or 0.
    A blank title is easy to shrug off in a dense compact row but not as the
    single full-bleed hero headline on the page — a draft with no heading at
    all (parse_article's own fallback has nothing to promote, e.g. run #207,
    see docs/homepage-feed.md) should drop to a lower tier instead, not sit in
    the hero blank. Falls back to 0 if nothing in the batch has a title —
    still shows a hero (with an empty headline) rather than none at all."""
    for i, it in enumerate(items):
        parsed = _parsed(it, contact_handle)
        if parsed and parsed[0].title:
            return i
    return 0


def _pager(page, has_more):
    links = []
    if page > 1:
        links.append(f'<a href="{"/" if page == 2 else f"/?page={page - 1}"}">&larr; Newer</a>')
    if has_more:
        links.append(f'<a rel="next" href="/?page={page + 1}">Older stories &rarr;</a>')
    return f'<nav class="pager">{" ".join(links)}</nav>' if links else ""


def _filters(items, contact_handle):
    """Status filter chips with counts; works only with JS, hidden otherwise (the grid is fully visible without it)."""
    counts = {}
    for it in items:
        p = _parsed(it, contact_handle)
        if p:
            k = p[0].confidence_label.lower()
            counts[k] = counts.get(k, 0) + 1
    if len(counts) < 2:
        return ""
    chips = [f'<button class="chip" type="button" data-f="all" aria-pressed="true">All<span class="n">{sum(counts.values())}</span></button>']
    for k in ("confirmed", "developing", "contested"):
        if k in counts:
            chips.append(f'<button class="chip" type="button" data-f="{k}" aria-pressed="false">{k.title()}<span class="n">{counts[k]}</span></button>')
    return '<div class="filters" role="group" aria-label="Filter by status" hidden>' + "".join(chips) + '</div>'


def render_feed(items, contact_handle, channel_url="", page=1, has_more=False, socials=(), base_url="", beta_url=""):
    """items: rows from shared.db.get_feed_items(), newest first. The newest one with a usable title is the
    lead; the rest are rows below it. beta_url: where the stories from before 1.0 live, once it has launched."""
    beta = f'<div class="bar"><h2>Before 1.0</h2><a class="backlink" href="{_esc(beta_url, True)}">Our first stories, in the beta</a></div>' if beta_url else ""

    def out(body):
        return _PAGE.format(base_css=BASE_CSS, share=share_tags(base_url), masthead=header(socials), footer=footer([*socials, ("Link in bio", "/bio")]), body=body + beta)

    pager = _pager(page, has_more)
    empty = '<p class="empty">First stories coming soon.</p>'
    if page > 1:  # later pages are just the grid, no lead
        grid = [g for g in (_story_html(i, contact_handle) for i in items) if g]
        return out(f'<div class="bar"><h2>Older stories, page {page}</h2><a class="backlink" href="/">Latest stories</a></div>'
                   '<div class="feed">\n' + "\n".join(grid) + "\n</div>" + pager if grid else empty)
    if not items:
        return out(empty)
    hero_idx = _first_titled_index(items, contact_handle)
    hero_html = _hero_html(items[hero_idx], contact_handle)
    rest = items[:hero_idx] + items[hero_idx + 1:]
    grid = [g for g in (_story_html(i, contact_handle) for i in rest) if g]
    body = hero_html
    if grid:
        body += f'<div class="bar"><h2>Latest stories</h2>{_filters(rest, contact_handle)}</div><div class="feed">\n' + "\n".join(grid) + "\n</div>"
    return out(body + pager if body else empty)
