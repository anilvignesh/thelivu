"""Render the public homepage: flat blocks of colour, each led by the story's own figure or headline.

The lead fills a marigold panel, with its reel beside it when there is one. Every other story is a block in the grid below. When a
headline itself holds a telling figure ("1,24,587 tonnes", "₹2,033 crore"), that figure is set giant above the headline; it is only
ever lifted from the headline printed right under it, so a number never stands without its words.

This is the real homepage for organic/direct visitors and shared article links. `/bio` (publishing/biopage.py) keeps serving the
minimal link list Instagram's in-app browser opens from the bio tap. See docs/homepage-feed.md.

Everything is visible and readable with no JS; reel previews autoplay (muted, in place) only if IntersectionObserver is available.
"""
import html
import re

from publishing.articlepage import make_slug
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
  a.story, a.hero {{ display: block; text-decoration: none; }}
  .figure {{ display: block; font-family: var(--poster); font-weight: 900; line-height: .8; white-space: nowrap; letter-spacing: -.01em; --size: 7rem; font-size: 3.4rem; }}
  /* as large as the block allows: --w is the figure's own width in ems (see _figure_html) */
  @supports (width: 1cqw) {{ .hero-body, a.story {{ container-type: inline-size; }} .figure {{ font-size: min(var(--size), calc(100cqw / var(--w))); }} }}
  .figure small {{ font-size: .36em; word-spacing: .05em; margin-left: .18em; letter-spacing: 0; }}

  /* the lead */
  .hero {{ --chip: var(--ink); --chip-text: var(--gold); background: var(--gold); color: var(--ink); padding: clamp(1.5rem, 3.4vw, 3.25rem) var(--gutter) clamp(2rem, 4vw, 3.5rem); }}
  .hero .figure {{ --size: min(21rem, 40vh); margin-bottom: .2em; }}
  .hero h2 {{ max-width: 11em; }}
  .hero .figure + h2 {{ font-size: clamp(2.3rem, 5.6vw, 4.6rem); }}
  .hero p.hook {{ font-size: clamp(1.15rem, 1.7vw, 1.4rem); line-height: 1.4; max-width: 44rem; margin: 1.3rem 0 1.1rem; }}
  .go {{ display: inline-block; margin-top: 1.3rem; background: var(--ink); color: var(--gold); font-weight: 800; font-size: 1.1rem; padding: .85rem 1.35rem; }}
  .hero.with-media {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 23rem); gap: clamp(1.5rem, 3.5vw, 3.5rem); align-items: center; }}
  .hero.with-media h2 {{ font-size: clamp(2.6rem, 6vw, 5.4rem); }}
  .hero.with-media h2.t-s, .hero.with-media .figure + h2 {{ font-size: clamp(2.2rem, 4.2vw, 3.7rem); }}
  .hero-media-wrap {{ background: var(--ink); overflow: hidden; aspect-ratio: 9 / 14; }}
  .hero-media {{ display: block; width: 100%; height: 100%; object-fit: cover; }}

  /* the blocks */
  .bar {{ background: var(--ink); color: #FFFFFF; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: .75rem 2rem; padding: 1.1rem var(--gutter); }}
  .bar h2 {{ font-family: var(--poster); font-weight: 900; font-size: 2.1rem; line-height: 1; }}
  .filters {{ display: flex; gap: .5rem; flex-wrap: wrap; }}
  .filters[hidden] {{ display: none; }}
  .chip {{ font: 700 1rem var(--sans); min-height: 44px; padding: 0 .95rem; border: 2px solid #FFFFFF; background: transparent; color: #FFFFFF; cursor: pointer; }}
  .chip .n {{ margin-left: .4rem; font-weight: 400; }}
  .chip[aria-pressed="true"] {{ background: var(--gold); border-color: var(--gold); color: var(--ink); }}
  .feed {{ display: grid; background: var(--bg); }}
  a.story {{ --tile: var(--bg); background: var(--tile); color: var(--fg); padding: clamp(1.5rem, 2.4vw, 2.25rem) var(--gutter); display: flex; flex-direction: column;
    gap: 1rem; box-shadow: 0 0 0 1px var(--line); min-width: 0; }}
  a.story[hidden] {{ display: none; }}
  /* Two cycles, so that no block touches one of its own colour: three colours for one, two or four columns; white, ink, gold, ink for three. */
  @media (min-width: 46rem) {{ .feed {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
  @media (min-width: 72rem) and (max-width: 119.99rem) {{
    .feed {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
    .story:nth-child(2n) {{ --tile: var(--ink); --fig: var(--gold); --chip: #FFFFFF; --chip-text: var(--ink); color: #FFFFFF; }}
    .story:nth-child(4n + 3) {{ --tile: var(--gold); --chip: var(--ink); --chip-text: var(--gold); color: var(--ink); }}
  }}
  @media (min-width: 120rem) {{ .feed {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }} }}
  @media (max-width: 71.99rem), (min-width: 120rem) {{
    .story:nth-child(3n + 2) {{ --tile: var(--ink); --fig: var(--gold); --chip: #FFFFFF; --chip-text: var(--ink); color: #FFFFFF; }}
    .story:nth-child(3n) {{ --tile: var(--gold); --chip: var(--ink); --chip-text: var(--gold); color: var(--ink); }}
  }}
  .story .figure {{ color: var(--fig, inherit); }}
  .story h3 {{ font-family: var(--poster); font-weight: 900; font-size: 2.75rem; line-height: .95; word-spacing: .07em; }}
  .story h3.t-m {{ font-size: 2.35rem; }}
  .story h3.t-s, .story .figure + h3 {{ font-size: 1.95rem; line-height: 1; }}
  .story p.hook {{ font-size: 1.05rem; line-height: 1.45; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 5; overflow: hidden; }}
  .story .meta {{ margin-top: auto; }}
  @media (hover: hover) and (pointer: fine) {{
    a.story:hover h3, a.hero:hover h2 {{ text-decoration: underline; text-decoration-thickness: .06em; text-underline-offset: .1em; }}
  }}
  @media (max-width: 40rem) {{ .hero .figure {{ --w: var(--n) !important; --size: 11rem; }} .hero .figure small {{ display: block; margin: .3em 0 0; }} }}
  @media (max-width: 52rem) {{ .hero.with-media {{ grid-template-columns: 1fr; }} .hero-media-wrap {{ max-width: 26rem; }} }}

  .pager {{ display: flex; justify-content: center; gap: 1rem; padding: 2rem var(--gutter); }}
  .pager a, .backlink {{ display: inline-block; font-weight: 800; padding: .8rem 1.3rem; border: 2px solid currentColor; text-decoration: none; }}
  .pager a[hidden] {{ display: none; }}
  .backlink {{ padding: .5rem 1rem; }}
  .sentinel {{ height: 3rem; }}
  .sentinel.loading {{ background: linear-gradient(90deg, transparent, var(--accent), transparent) 0 50% / 40% 3px no-repeat; animation: sweep 1s linear infinite; }}
  @keyframes sweep {{ from {{ background-position: -40% 50%; }} to {{ background-position: 140% 50%; }} }}
  .end {{ text-align: center; padding: 2rem var(--gutter); font-weight: 700; }}
  .empty {{ padding: 4rem var(--gutter); font-size: 1.2rem; }}
</style>
</head>
<body>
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
    # widths in ems, measured on Archivo Poster; the small unit is set at .36em
    n = sum({",": .17, ".": .2, "%": .72, "₹": .5}.get(c, .44) for c in number)
    w = n + (len(unit) * .17 + .2 if unit else 0)
    # the headline underneath says the same number, so screen readers skip this one
    return f'<span class="figure" style="--w:{w:.2f};--n:{n:.2f}" aria-hidden="true">{_esc(number)}' + (f"<small>{_esc(unit)}</small>" if unit else "") + "</span>"


def _hero_html(item, contact_handle):
    parsed = _parsed(item, contact_handle)
    if not parsed:
        return ""
    article, slug, date = parsed
    media = ""
    if item.get("reel_id"):   # the moving reel only: older stills were cut from the blank opening frame
        media = ('<div class="hero-media-wrap"><video class="hero-media" muted loop playsinline autoplay preload="metadata">'
                 f'<source src="/reel/{item["reel_id"]}.mp4#t=0.1" type="video/mp4"></video></div>')
    return (
        f'<a class="hero{" with-media" if media else ""}" href="/a/{slug}">'
        f'<div class="hero-body">{_figure_html(article.title)}'
        f'<h2 class="poster {title_size(article.title)}">{_esc(article.title)}</h2>'
        f'<p class="hook">{_esc(_summary(article))}</p>'
        f'<p class="meta">{status_block(article.confidence_label, date)}</p>'
        f'<span class="go">Read the evidence</span>'
        f'</div>{media}</a>'
    )


def _story_html(item, contact_handle):
    """One block of the grid, or None on a
    parse failure (skipped, not fatal — see _parsed)."""
    parsed = _parsed(item, contact_handle)
    if not parsed:
        return None
    article, slug, date = parsed
    tier = _CONF_TIER.get(article.confidence_label.lower(), "standard")
    reel = '<span class="when">With video</span>' if item.get("reel_id") else ""   # a poster outlives its video
    meta = f'<p class="meta">{status_block(article.confidence_label, date)}{reel}</p>'
    heading = f'{_figure_html(article.title)}<h3 class="{title_size(article.title)}">{_esc(article.title)}</h3>'
    hook = f'<p class="hook">{_esc(_summary(article))}</p>' if tier != "compact" else ""

    status = _esc(article.confidence_label.lower(), True)
    return f'<a class="story {tier}" data-status="{status}" href="/a/{slug}">{heading}{hook}{meta}</a>'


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
    lead; the rest are blocks in the grid. beta_url: where the stories from before 1.0 live, once it has launched."""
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
