"""Render a published article as a self-hosted web page.

Telegraph was the article host until Indian ISPs made Telegram-owned domains
unreachable (t.me doesn't resolve, telegra.ph connection-resets — tested
2026-07-14). Articles are served from our own Railway domain instead, at
/a/<run_id>-<kebab-headline>, rendered per request from the approved draft in
pipeline_runs — see docs/article-hosting.md.

Consumes the same neutral blocks as every other renderer (publishing.parser);
palette mirrors the bio page and the slides. Self-contained HTML, mobile-first,
readable inside Instagram's in-app browser, except two same-origin self-hosted
GSAP files (see publishing/static/, served by the /static/ route in
fileserver.py) that add a reading-progress bar and scroll-reveal on the
illustrated slide figures interleaved through the piece — see render_article's
`slides` param. No third-party CDN. Progressive enhancement: every block and
figure is fully visible with no JS at all.
"""
import html
import re

from publishing.lightart import art_for, svg
from publishing.sitestyle import BASE_CSS, footer, header, nice_date, share_tags, status_block, title_size

_SLUG_MAX = 60


def make_slug(run_id, headline):
    """'<run_id>-<kebab-headline>' — the id prefix is what lookup uses, the
    words are for humans; cut at a word boundary, never mid-word."""
    kebab = re.sub(r"[^a-z0-9]+", "-", (headline or "").lower()).strip("-")
    if len(kebab) > _SLUG_MAX:
        kebab = kebab[:_SLUG_MAX].rsplit("-", 1)[0]
    return f"{run_id}-{kebab}" if kebab else str(run_id)


def _inline(s):
    """Inline markdown → HTML, escaped first so markup in source text is inert."""
    s = html.escape(s, quote=False)
    # underscores and asterisks inside an address are part of it, not emphasis
    s = re.sub(r"https?://[^\s<]+", lambda m: re.sub(r"[*_](?=[*_]*[A-Za-z0-9/])", lambda c: {"*": "\x01", "_": "\x02"}[c.group()], m.group()), s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"__(.+?)__", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
    # s is already entity-escaped, so the captured URL is too (& is &amp;) —
    # valid inside href as-is; only quotes still need neutralising.
    # Bare addresses become links too: a source a reader cannot open is not a receipt. One pass over both forms, so an
    # address inside a markdown link is never linked twice. Trailing punctuation belongs to the sentence.
    def link(m):
        if m.group(2):
            return f'<a href="{m.group(2).replace(chr(34), "&quot;")}">{m.group(1)}</a>'
        url = m.group(3)
        tail = re.search(r"(?:&(?:gt|lt|quot);.*|[.,;:!?'\"*]+)$", url)
        end = tail.group(0) if tail else ""
        url = url[:len(url) - len(end)]
        if url.endswith(")") and url.count("(") < url.count(")"):
            url, end = url[:-1], ")" + end
        host = re.sub(r"^www\.", "", url.split("/")[2])
        return f'<a href="{url.replace(chr(34), "&quot;")}">{host}</a>{end}'
    return re.sub(r"\[([^\]]+?)\]\(([^)\s]+?)\)|(https?://(?:(?!,https?://)[^\s<])+)", link, s).replace("\x01", "*").replace("\x02", "_")


_SOURCES = re.compile(r"^[*_\s]*Sources?:[*_\s]*(?=\S)", re.IGNORECASE)
_COLOPHON = re.compile(r"\bDrafted with AI assistance\b")


def _split_sources(text):
    """Entries of a source list, cut at the semicolons that stand outside brackets and addresses."""
    out, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == ";" and not depth and text[i + 1:i + 2].isspace():
            out.append(text[start:i])
            start = i + 1
    return [s.strip() for s in out + [text[start:]] if s.strip()]


def _sources_html(text):
    """The footer's '*Sources: a; b; c. Drafted with AI assistance, ...*' as a headed list, then the standing line. Every
    word is kept; only the asterisks go, because the footer's outer italics turn each title inside it inside out."""
    body = _SOURCES.sub("", text, count=1)
    found = _COLOPHON.search(body)
    body, rest = (body[:found.start()], body[found.start():]) if found else (body, "")
    clean = lambda s: s.replace("*", "").strip()
    entries = [_inline(clean(e)) for e in _split_sources(clean(body))]
    listed = "".join(f"<li>{e}</li>" for e in entries) if len(entries) > 1 else ""
    return ('<section class="sources"><h2>Sources</h2>'
            + (f"<ul>{listed}</ul>" if listed else "".join(f"<p>{e}</p>" for e in entries))
            + (f'<p class="colophon">{_inline(clean(rest))}</p>' if clean(rest) else "") + "</section>")


# What the reader sees at the head of a callout. Fixed per kind so it reads as a
# label the site always uses, not as something this particular piece decided to
# say about itself.
_CALLOUT_TITLE = {"VIEW": "A view from the record — "}


def _slide_figure(slide):
    """One illustrated-carousel slide, interleaved into the article body as a
    scroll-reveal figure. `slide`: a row from
    shared.db.get_carousel_slides_for_run() — position, headline, image_url."""
    headline = slide.get("headline") or ""
    caption = f"<figcaption>{_inline(headline)}</figcaption>" if headline else ""
    return (
        f'<figure class="slide-figure" data-reveal>'
        f'<img src="{html.escape(slide["image_url"], quote=True)}" loading="lazy" '
        f'alt="{html.escape(headline, quote=True)}">{caption}</figure>'
    )


def _blocks_to_html(blocks, slides=None):
    out = []
    # Slides space out evenly through the piece rather than clumping at the
    # top — position 1 is the carousel's cover/hook slide, skipped here as
    # redundant with the article's own H1. Whatever's left over (a piece
    # shorter than expected) lands at the end rather than being dropped.
    remaining = [s for s in (slides or []) if s.get("position", 1) != 1]
    step = max(2, len(blocks) // (len(remaining) + 1)) if remaining else 0
    next_slide_at = step
    for i, b in enumerate(blocks):
        if b.type == "heading":
            lvl = min(max(b.level, 2), 4)  # the H1 slot belongs to the title
            out.append(f"<h{lvl}>{_inline(b.text)}</h{lvl}>")
        elif b.type == "blockquote":
            out.append(f"<blockquote><span>{_inline(b.text)}</span></blockquote>")
        elif b.type == "callout":
            # The shape-B view label. Deliberately not a blockquote: it is a
            # statement about the piece, and a reader skimming must register it
            # as furniture rather than as a nicely-set line from the story.
            out.append(f'<aside class="callout"><b>{_CALLOUT_TITLE.get(b.kind, b.kind)}</b>'
                       f"{_inline(b.text)}</aside>")
        elif b.type == "list":
            items = "".join(f"<li>{_inline(i)}</li>" for i in b.items)
            out.append(f"<ul>{items}</ul>")
        elif b.type == "rule":
            out.append("<hr>")
        elif b.type == "paragraph" and _SOURCES.match(b.text):
            out.append(_sources_html(b.text))
        else:
            out.append(f"<p>{_inline(b.text)}</p>")
        if remaining and i + 1 == next_slide_at:
            out.append(_slide_figure(remaining.pop(0)))
            next_slide_at += step
    for s in remaining:  # piece was shorter than the step math assumed
        out.append(_slide_figure(s))
    return "\n".join(out)


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title_attr}</title>
<meta property="og:type" content="article">
<meta property="og:site_name" content="Thelivu">
<meta property="og:title" content="{title_attr}">
<meta property="og:description" content="{hook_attr}">
{share}
<style>
{base_css}
  .band .meta {{ margin-top: clamp(1.2rem, 2.5vw, 2rem); }}
  .band .art {{ max-height: 34vh; margin-bottom: clamp(1.6rem, 3.4vw, 3rem); }}
  article {{ font-size: 1.125rem; line-height: 1.65; width: 100%; max-width: calc(38rem + 2 * var(--gutter)); margin: 0 auto; padding: clamp(2rem, 4vw, 3.5rem) var(--gutter) 3rem; }}
  article h2 {{ font-size: clamp(1.75rem, 3.6vw, 2.3rem); line-height: 1.08; margin: 3rem 0 1rem; }}
  article h3, article h4 {{ margin: 2rem 0 .6rem; line-height: 1.25; font-size: 1.3rem; letter-spacing: -.015em; }}
  article h4 {{ font-size: 1.15rem; }}
  article p {{ margin-bottom: 1.25rem; }}
  ul {{ margin: 0 0 1.2rem 1.3rem; }}
  li {{ margin-bottom: .5rem; }}
  /* a source's own words, lit like a line on a document: marker on white paper, lit text on Night */
  blockquote {{ font-size: 1.45rem; font-weight: 600; line-height: 1.5; letter-spacing: -.01em; margin: 2.2rem 0; }}
  blockquote span {{ background: var(--lamp); color: var(--night); padding: .08em .22em; box-decoration-break: clone; -webkit-box-decoration-break: clone; }}
  blockquote ::selection {{ background: var(--night); color: var(--lamp); }}
  blockquote a {{ text-decoration-color: var(--night); }}
  aside.callout, aside.correction {{ border: 3px solid var(--line); padding: 1rem 1.2rem; margin: 0 0 1.8rem; font-size: 1.05rem; line-height: 1.5; }}
  aside.correction p {{ margin-bottom: .6rem; }}
  .sources {{ border-top: 2px solid var(--line); margin-top: 3rem; font-size: 1.05rem; line-height: 1.5; overflow-wrap: anywhere; }}
  .sources h2 {{ margin-top: 1.5rem; }}
  .sources ul {{ list-style: none; margin: 0 0 1.5rem; }}
  .sources li {{ padding: .85rem 0; margin: 0; border-bottom: 1px solid var(--rule); }}
  .sources a {{ font-weight: 600; }}
  .colophon {{ color: var(--dim); }}
  hr {{ border: none; border-top: 1px solid var(--rule); margin: 2.5rem 0; }}
  #reading-progress {{ position: fixed; top: 0; left: 0; height: 4px; width: 0%; background: var(--lamp); z-index: 10; }}
  figure {{ margin: 2.5rem 0; }}
  figure img {{ display: block; width: 100%; }}
  figcaption {{ font-size: .95rem; color: var(--dim); margin-top: .5rem; }}
  figure.reel-figure {{ margin: 0 auto 2.5rem; max-width: 24rem; }}
  figure.reel-figure video {{ display: block; width: 100%; max-height: 80vh; aspect-ratio: 9 / 16; background: #000; object-fit: cover; }}
</style>
</head>
<body>
<div id="reading-progress"></div>
{header}
<div class="band">{art}{art_note}<h1 class="{size}">{title}</h1>
<p class="meta">{status}</p></div>
<article>
{body}
</article>
{footer}
<script>
(function() {{
  var bar = document.getElementById('reading-progress');
  function update() {{
    var h = document.documentElement, height = h.scrollHeight - h.clientHeight;
    bar.style.width = (height > 0 ? Math.min(100, (h.scrollTop / height) * 100) : 0) + '%';
  }}
  document.addEventListener('scroll', update, {{passive: true}});
  update();
}})();
</script>
<script src="/static/gsap.min.js"></script>
<script src="/static/ScrollTrigger.min.js"></script>
<script>
(function() {{
  if (!window.gsap || !window.ScrollTrigger) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  gsap.registerPlugin(ScrollTrigger);
  gsap.utils.toArray('[data-reveal]').forEach(function(el) {{
    gsap.fromTo(el, {{opacity: 0, y: 10}}, {{
      opacity: 1, y: 0, duration: .35, ease: 'power3.out',
      scrollTrigger: {{trigger: el, start: 'top 90%'}}
    }});
  }});
}})();
</script>
</body>
</html>
"""

_NOT_FOUND = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Thelivu</title>
<style>
  @font-face { font-family: 'Schibsted Grotesk'; src: url('/static/SchibstedGrotesk.woff2') format('woff2'); font-weight: 400 900; font-display: swap; }
  body { background: #07080B; color: #FFFFFF; font-family: 'Schibsted Grotesk', Arial, sans-serif; font-weight: 700; font-size: 1.3rem; padding: 4rem 1.5rem; }
  a { color: inherit; }
</style>
</head>
<body>
<p>No such story.</p>
<p><a href="/">&larr; all Thelivu stories</a></p>
</body>
</html>
"""


def _reel_figure(reel_id, title):
    """The story's own reel, playable in place. Only given when the MP4 still exists; no JS needed, tap to play."""
    if not reel_id:
        return ""
    return (
        f'<figure class="reel-figure"><video controls playsinline preload="metadata" '
        f'aria-label="{html.escape(title, quote=True)} (video)"><source src="/reel/{int(reel_id)}.mp4#t=0.1" type="video/mp4"></video>'
        f'<figcaption>The 90-second version</figcaption></figure>'
    )


def _corrections_html(corrections):
    """The dated note(s) saying what changed, newest first, above the story itself."""
    if not corrections:
        return ""
    notes = "".join(
        f'<p><b>Correction, {html.escape(nice_date(c["corrected_at"]))}</b><br>{_inline(c["note"])}</p>'
        for c in corrections)
    return f'<aside class="correction">{notes}<a class="log" href="/corrections">All corrections</a></aside>\n'


def render_article(article, published_at=None, slides=None, reel_id=None, corrections=None, run_id=None, base_url=""):
    """article: a publishing.parser.Article from the prepared draft.
    slides: rows from shared.db.get_carousel_slides_for_run(), or None/[] —
    woven into the body as scroll-reveal figures, see _blocks_to_html.
    corrections: this story's rows from shared.db.get_public_corrections().
    run_id, base_url: with both, a shared link shows the story's own picture."""
    date = ""
    if published_at:
        # both TIMESTAMP (postgres) and TEXT (sqlite) arrive stringifiable
        date = nice_date(published_at)
    art = art_for(run_id)
    return _PAGE.format(
        title=_inline(article.title),
        title_attr=html.escape(article.title, quote=True),
        hook_attr=html.escape(article.hook or "", quote=True),
        base_css=BASE_CSS,
        share=share_tags(base_url, f"share/{int(run_id)}.png" if run_id else "share/site.png"),
        header=header(),
        footer=footer(),
        size=title_size(article.title) + ("" if art else " pool"), art=svg(art) if art else "",
        art_note=f'<p class="art-note">{html.escape(art.note)}</p>' if art and art.note else "",
        status=status_block(article.confidence_label, "Published " + (date or "recently")),
        body=_corrections_html(corrections) + _reel_figure(reel_id, article.title) + _blocks_to_html(article.blocks, slides),
    )


def render_not_found():
    return _NOT_FOUND