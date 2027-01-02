"""Render the public homepage in the Light look: a dark page where the evidence is lit.

The lead is the newest story, large, with its drawing (publishing/lightart.py) or its reel. Below it every story is one row, and the
reader carries the light: a beam follows the pointer, or crosses the middle of a phone, and everything outside it is turned down.
When a headline holds a telling figure, the figure stands large beside it; it is only ever lifted from the headline next to it.

Everything is visible and readable with no JS. `/bio` (publishing/biopage.py) stays the link list Instagram opens. See docs/homepage-feed.md.
"""
import html
import re

from publishing.articlepage import make_slug
from publishing.lightart import art_for, svg
from publishing.parser import parse_article, prepare_for_publish, strip_inline
from publishing.sitestyle import BASE_CSS, footer, header, nice_date, share_tags, status_block, title_size

_FEED_OPEN = '<div class="feed"><i class="warm" aria-hidden="true"></i><i class="dark" aria-hidden="true"></i>\n'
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

  /* the lead: a dark stage one screen high. The drawing takes the top, the headline the floor. */
  .hero {{ padding: clamp(.8rem, 2vw, 1.8rem) var(--gutter) clamp(2.5rem, 5vw, 4rem); min-height: calc(100svh - 6rem); display: flex !important; flex-direction: column; justify-content: space-between; }}
  .hero .art {{ --tall: 40svh; }}
  .hero .art-note {{ margin-bottom: 0; }}
  .hero-body {{ margin-top: clamp(1.8rem, 4vw, 3.5rem); display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 21rem); gap: 1.4rem clamp(1.5rem, 3.5vw, 4rem); align-items: end; }}
  .hero h2 {{ max-width: 11em; }}
  .hero h2.t-l {{ font-size: clamp(3.1rem, min(8.2vw, 11.4svh), 8.4rem); line-height: .92; }}
  .hero h2.t-m {{ font-size: clamp(2.5rem, min(6.8vw, 9.6svh), 6.2rem); line-height: .95; }}
  .hero p.hook {{ font-size: clamp(1.1rem, 1.35vw, 1.25rem); line-height: 1.45; margin-bottom: 1rem; color: var(--mist); }}
  .go {{ display: inline-block; margin-top: 1.1rem; color: #FFFFFF; font-weight: 600; font-size: 1.15rem; text-decoration: underline; text-decoration-color: var(--lamp);
    text-decoration-thickness: 2px; text-underline-offset: .35em; transition: text-underline-offset 160ms var(--ease-out); }}
  .hero:hover .go {{ text-underline-offset: .2em; }}
  .hero.bare {{ justify-content: flex-end; }}
  .hero.with-media {{ display: grid !important; grid-template-columns: minmax(0, 1fr) minmax(0, 22rem); gap: clamp(1.5rem, 4vw, 4rem); align-items: center; }}
  .hero.with-media .hero-body {{ grid-template-columns: minmax(0, 1fr); margin: 0; }}
  .hero.with-media h2 {{ font-size: clamp(2.6rem, 5.8vw, 5.6rem); }}
  .hero-media-wrap {{ background: #000; overflow: hidden; aspect-ratio: 9 / 16; max-height: 82svh; }}
  .hero-media {{ display: block; width: 100%; height: 100%; object-fit: cover; }}
  /* with no drawing, the headline itself is what lights up, word by word */
  @media (prefers-reduced-motion: no-preference) {{
    .hero h2 .w {{ animation: word-lights 420ms var(--ease-out) backwards; animation-delay: calc(200ms + var(--n) * 90ms); }}
    @keyframes word-lights {{ from {{ color: var(--off); }} }}
    .hero .pool::before {{ animation: come-on 900ms var(--ease-out) 300ms backwards; }}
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
  .feed {{ position: relative; isolation: isolate; overflow: clip; background: var(--night); border-bottom: 1px solid var(--rule); }}
  a.story {{ position: relative; display: grid; grid-template-columns: minmax(0, 7fr) minmax(0, 5fr); column-gap: clamp(2rem, 6vw, 7rem); align-items: center;
    padding: clamp(2.6rem, 5.4vw, 5.6rem) var(--gutter); border-top: 1px solid var(--rule); }}
  a.story[hidden] {{ display: none; }}
  .story h3 {{ font-size: clamp(2.5rem, 5.2vw, 5.2rem); line-height: .95; }}
  .story h3.t-m {{ font-size: clamp(2.1rem, 4vw, 3.9rem); line-height: .98; }}
  .story h3.t-s {{ font-size: clamp(1.7rem, 2.7vw, 2.5rem); line-height: 1.04; }}
  .story p.hook {{ font-size: 1.08rem; line-height: 1.5; color: var(--mist); max-width: 36rem; margin: 1.2rem 0 1.1rem; }}
  .story .hook, .story .meta {{ position: relative; z-index: 2; }}   /* small text stays at full strength outside the light */
  /* nothing to draw: a quieter, shorter row, headline on the left and the rest on the right */
  .story.plain {{ grid-template-columns: minmax(0, 1fr); padding-block: clamp(1.9rem, 2.6vw, 2.6rem); }}
  .story.plain .words {{ display: grid; grid-template-columns: minmax(0, 7fr) minmax(0, 5fr); column-gap: clamp(2rem, 6vw, 7rem); grid-template-rows: auto 1fr; align-items: start; }}
  .story.plain h3 {{ grid-row: 1 / span 2; font-size: clamp(1.7rem, 2.9vw, 2.8rem); line-height: 1.02; }}
  .story.plain h3.t-s {{ font-size: clamp(1.5rem, 2.2vw, 2.1rem); line-height: 1.08; }}
  .story.plain p.hook {{ grid-column: 2; margin-top: .2rem; }}
  .story.plain .meta {{ grid-column: 2; }}
  .story .side {{ min-width: 0; }}
  .story .side .art {{ --tall: 19rem; }}
  .figure {{ display: block; font-weight: 800; letter-spacing: -.045em; line-height: .9; white-space: nowrap; container-type: inline-size; }}
  .figure b {{ font-weight: 800; display: block; font-size: 4.5rem; }}
  @supports (width: 1cqw) {{ .figure b {{ font-size: min(8rem, calc(100cqw / var(--w))); }} }}
  .figure small {{ display: block; font-size: clamp(1.4rem, 2.4vw, 2rem); letter-spacing: -.02em; margin-top: .25em; }}

  /* the beam. Two layers one screen high stay put while the stories pass: `warm` glows behind the words, `dark` lies over them and
     turns down everything outside the light. With a mouse the light follows the pointer; on a phone it is a band across the screen. */
  .warm, .dark {{ position: sticky; top: 0; display: block; height: 100vh; margin-bottom: -100vh; pointer-events: none; --mx: 32vw; --my: 46vh; }}
  .warm {{ z-index: -1; background: radial-gradient(ellipse 120vw 34vh at 50% 46%, rgba(255, 224, 138, .15), transparent); }}
  .dark {{ z-index: 1; mix-blend-mode: multiply; background: linear-gradient(#7E8492 6%, #FFFFFF 27%, #FFFFFF 64%, #7E8492 86%); }}
  @media (hover: hover) and (pointer: fine) {{
    .warm {{ background: radial-gradient(ellipse 44rem 24rem at var(--mx) var(--my), rgba(255, 224, 138, .22), rgba(255, 224, 138, .08) 50%, transparent); }}
    .dark {{ background: radial-gradient(ellipse max(78vw, 54rem) 27rem at var(--mx) var(--my), #FFFFFF 52%, #B0B5C0 78%, #7E8492); }}
  }}
  .feed .art .off, .feed .art .bed {{ stroke: var(--haze); }}   /* so that what is missing is still seen outside the light */
  a.story:focus-visible {{ outline-offset: -6px; }}
  @media (forced-colors: active) {{ .warm, .dark {{ display: none; }} }}

  @media (max-width: 52rem) {{
    .hero.with-media {{ grid-template-columns: 1fr; }} .hero-media-wrap {{ max-width: 24rem; }}
    .hero-body {{ grid-template-columns: minmax(0, 1fr); }}
    a.story, .story.plain .words {{ grid-template-columns: minmax(0, 1fr); row-gap: 1.6rem; }}
    .story.plain .words {{ display: block; }} .story.plain p.hook {{ margin-top: 1rem; }}
    .story .side {{ order: -1; max-width: 26rem; }}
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
  if (feed) {{
    /* a drawing plays once, when its story first comes into the light */
    if ('IntersectionObserver' in window) {{
      var stage = new IntersectionObserver(function(es) {{
        es.forEach(function(e) {{
          if (!e.isIntersecting) return;
          e.target.classList.remove('wait'); if (!e.target.dataset.seen) e.target.classList.add('play');
          stage.unobserve(e.target);
        }});
      }}, {{rootMargin: '0px 0px -34% 0px'}});
      var watch = function() {{
        feed.querySelectorAll('.side:not([data-watched])').forEach(function(d) {{
          d.dataset.watched = '1'; if (d.querySelector('.art')) {{ d.classList.add('wait'); stage.observe(d); }}
        }});
      }};
      watch(); new MutationObserver(watch).observe(feed, {{childList: true}});
    }}
    /* the light follows the pointer, a little behind it, and goes to whatever the keyboard reaches */
    if (matchMedia('(hover: hover) and (pointer: fine)').matches) {{
      var layers = feed.querySelectorAll('.warm, .dark'), x = innerWidth * .32, y = innerHeight * .46, tx = x, ty = y, moving = false;
      var still = matchMedia('(prefers-reduced-motion: reduce)').matches;
      var step = function() {{
        x += (tx - x) * (still ? 1 : .16); y += (ty - y) * (still ? 1 : .16);
        layers.forEach(function(l) {{ l.style.setProperty('--mx', x.toFixed(1) + 'px'); l.style.setProperty('--my', y.toFixed(1) + 'px'); }});
        moving = Math.abs(tx - x) + Math.abs(ty - y) > .5;
        if (moving) requestAnimationFrame(step);
      }};
      /* the layers sit at the feed's top until they stick, so the light's height in them changes as the page scrolls */
      var px = x, py = y, above = function() {{ return Math.max(0, feed.getBoundingClientRect().top); }};
      var go = function() {{ if (!moving) {{ moving = true; requestAnimationFrame(step); }} }};
      var aim = function(nx, ny) {{ px = nx; py = ny; tx = px; ty = py - above(); go(); }};
      var keep = function() {{ var t = py - above(); y += t - ty; ty = t; go(); }};
      addEventListener('scroll', keep, {{passive: true}}); addEventListener('resize', keep); keep();
      addEventListener('pointermove', function(e) {{ if (e.pointerType !== 'touch') aim(e.clientX, e.clientY); }}, {{passive: true}});
      feed.addEventListener('focusin', function(e) {{
        if (!e.target.matches(':focus-visible')) return;
        var r = e.target.getBoundingClientRect(); aim(r.left + r.width * .3, r.top + r.height / 2);
      }});
    }}
  }}

  /* opening a story carries its headline and drawing into it; coming back sets them down again */
  function carry(path) {{
    document.querySelectorAll('[data-carried]').forEach(function(n) {{ n.style.viewTransitionName = ''; n.removeAttribute('data-carried'); }});
    var from = path && [].find.call(document.querySelectorAll('a.story, a.hero'), function(a) {{ return a.pathname === path && !a.hidden; }});
    if (!from) return;
    var art = [].find.call(from.querySelectorAll('.art'), function(a) {{ return a.getBoundingClientRect().width; }});
    [[from.querySelector('h2, h3'), 'story-title'], [art, 'story-art']].forEach(function(p) {{
      if (p[0]) {{ p[0].style.viewTransitionName = p[1]; p[0].setAttribute('data-carried', ''); }}
    }});
  }}
  addEventListener('pageswap', function(e) {{ if (e.viewTransition && e.activation) carry(new URL(e.activation.entry.url).pathname); }});
  addEventListener('pagereveal', function(e) {{
    if (!e.viewTransition || !window.navigation || !navigation.activation || !navigation.activation.from) return;
    carry(new URL(navigation.activation.from.url).pathname);
    var hero = document.querySelector('.hero'), side = document.querySelector('.side [data-carried]');
    if (hero) hero.classList.remove('play');
    if (side) side.parentNode.dataset.seen = '1';   /* just read: its lights have already gone out */
    e.viewTransition.finished.then(function() {{ carry(null); }});
  }});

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
    words = _esc(article.title) if art else " ".join(f'<span class="w" style="--n:{n}">{_esc(w)}</span>' for n, w in enumerate(article.title.split()))
    kind = " with-media" if media else "" if art else " bare"
    return (
        f'<a class="hero play{kind}" href="/a/{slug}">{f"<div>{svg(art, head=True)}{note}</div>" if art else ""}'
        f'<div class="hero-body"><h2 class="{title_size(article.title)}{"" if art or media else " pool"}">{words}</h2>'
        f'<div><p class="hook">{_esc(_summary(article))}</p>'
        f'<p class="meta">{status_block(article.confidence_label, date)}</p>'
        f'<span class="go">Read the evidence</span></div>'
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
    title = article.title or article.hook   # one old story (319) has no headline of its own
    heading = f'<h3 class="{title_size(title)}">{_esc(title)}</h3>'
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
        return out(f'<div class="bar"><h2>Older stories, page {page}</h2><a class="backlink" href="/">Latest stories</a></div>' +
                   _FEED_OPEN + "\n".join(grid) + "\n</div>" + pager if grid else empty)
    if not items:
        return out(empty)
    hero_idx = _first_titled_index(items, contact_handle)
    hero_html = _hero_html(items[hero_idx], contact_handle)
    rest = items[:hero_idx] + items[hero_idx + 1:]
    grid = [g for g in (_story_html(i, contact_handle) for i in rest) if g]
    body = hero_html
    if grid:
        body += f'<div class="bar"><h2>Latest stories</h2>{_filters(rest, contact_handle)}</div>' + _FEED_OPEN + "\n".join(grid) + "\n</div>"
    return out(body + pager if body else empty)
