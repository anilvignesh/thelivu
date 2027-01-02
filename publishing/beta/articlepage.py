"""A story from before 1.0, in the design it had then (articlepage.py at 2faa2b4^). Same address, same live text.

The page around the story is frozen; the story itself is turned into HTML by the live publishing/articlepage.py, so fixes to
source links and the like reach the beta too.
"""
import html

from publishing.articlepage import _blocks_to_html, _inline, _reel_figure
from publishing.beta.style import BASE_CSS, BETA_BAR, header, status_block
from publishing.sitestyle import share_tags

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
  body {{ max-width: 40rem; margin: 0 auto; overflow-x: clip; padding: 0 1.25rem 3rem; line-height: 1.65; font-size: 1.08rem; }}
  h1 {{ font-size: clamp(1.7rem, 6vw, 2.3rem); line-height: 1.12; margin-bottom: 1.2rem; }}
  .meta {{ margin-top: .2rem; margin-bottom: 1.1rem; }}
  article > .meta {{ padding-bottom: 0; }}
  h2, h3, h4 {{ margin: 2rem 0 .6rem; line-height: 1.25; }}
  h2 {{ font-size: 1.3rem; }} h3 {{ font-size: 1.12rem; }} h4 {{ font-size: 1rem; }}
  p {{ margin-bottom: 1.1rem; }}
  ul {{ margin: 0 0 1.1rem 1.4rem; }}
  li {{ margin-bottom: .4rem; }}
  /* a quoted source: translucent panel, gold edge — the same panel the reels use for the record's own words */
  blockquote {{
    background: var(--panel); border: 1px solid color-mix(in srgb, var(--accent) 60%, transparent);
    padding: 1.1rem 1.2rem; margin: 1.8rem 0; font-style: normal;
  }}
  /* the view label on a contested-frame piece: outlined, no italics, must not read as a pull-quote */
  aside.callout {{
    border: 2px solid var(--alert); padding: .8rem 1rem; margin: 0 0 1.5rem;
    font-size: .95rem; line-height: 1.5;
  }}
  aside.callout b {{
    font-family: var(--sans); font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; color: var(--alert);
  }}
  /* a dated correction: same furniture as the view label, sits above the story it corrects */
  aside.correction {{
    border: 2px solid var(--accent); padding: .8rem 1rem; margin: 0 0 1.5rem;
    font-size: .95rem; line-height: 1.5;
  }}
  aside.correction b {{
    font-family: var(--sans); font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; color: var(--accent);
  }}
  aside.correction p {{ margin-bottom: .6rem; }}
  aside.correction a.log {{ font-family: var(--sans); font-size: .8rem; }}
  .sources {{ border-top: 1px solid var(--line); margin-top: 2rem; padding-top: .2rem; font-size: .95rem; line-height: 1.5; overflow-wrap: anywhere; }}
  .sources h2 {{ margin-top: 1rem; }}
  .sources ul {{ list-style: none; margin: 0 0 1.1rem; }}
  .sources li {{ padding: .6rem 0; margin: 0; border-bottom: 1px solid var(--line); }}
  .colophon {{ color: var(--dim); }}
  hr {{ border: none; border-top: 1px solid var(--line); margin: 2rem 0; }}
  article a {{ color: var(--accent); text-underline-offset: 3px; text-decoration-thickness: 1px; }}
  #reading-progress {{ position: fixed; top: 0; left: 0; height: 3px; width: 0%; background: var(--accent); z-index: 10; }}
  figure.reel-figure {{ margin: 0 auto 2rem; max-width: 22rem; }}
  figure.reel-figure video {{ display: block; width: 100%; max-height: 78vh; aspect-ratio: 9 / 16; background: var(--line); object-fit: cover; }}
  figure.reel-figure figcaption {{ font-family: var(--sans); font-size: .78rem; color: var(--dim); margin-top: .5rem; text-align: center; }}
  figure.slide-figure {{ margin: 2rem 0; }}
  figure.slide-figure img {{ display: block; width: 100%; }}
  figure.slide-figure figcaption {{ font-family: var(--sans); font-size: .78rem; color: var(--dim); margin-top: .5rem; }}
  footer {{ margin-top: 2.5rem; }}
  footer a {{ font-family: var(--sans); font-size: .85rem; font-weight: 600; color: var(--accent); text-decoration: none; border-bottom: 1.5px solid var(--accent); padding-bottom: .1rem; }}
</style>
</head>
<body>
{bar}
<div id="reading-progress"></div>
{header}
<article>
<p class="meta">{status}</p>
<h1>{title}</h1>
{body}
</article>
<footer><a href="/beta">&larr; all beta stories</a> &nbsp; <a href="/corrections">Corrections</a></footer>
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


def _corrections_html(corrections):
    """The dated note(s) saying what changed, newest first, above the story itself."""
    if not corrections:
        return ""
    notes = "".join(
        f'<p><b>Correction, {html.escape(str(c["corrected_at"])[:10])}</b><br>{_inline(c["note"])}</p>'
        for c in corrections)
    return f'<aside class="correction">{notes}<a class="log" href="/corrections">All corrections</a></aside>\n'


def render_article(article, published_at=None, slides=None, reel_id=None, corrections=None, run_id=None, base_url=""):
    """Same arguments as publishing.articlepage.render_article."""
    return _PAGE.format(
        bar=BETA_BAR,
        title=_inline(article.title),
        title_attr=html.escape(article.title, quote=True),
        hook_attr=html.escape(article.hook or "", quote=True),
        base_css=BASE_CSS,
        share=share_tags(base_url, f"share/{int(run_id)}.png" if run_id else "share/site.png"),
        header=header("Beta"),
        status=status_block(article.confidence_label, "Published " + (str(published_at)[:10] if published_at else "recently")),
        body=_corrections_html(corrections) + _reel_figure(reel_id, article.title) + _blocks_to_html(article.blocks, slides),
    )
