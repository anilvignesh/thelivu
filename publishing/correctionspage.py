"""Render the public /corrections page: every correction, newest first (CHARTER.md §6).

The log starts with stories published from 2 January 2027. Earlier stories were an alpha version, and some
were fixed or withdrawn without an entry, so the page says where it starts.

Same look as /sources. A story that has since been pulled keeps its entry, without a link.
"""
import html

from publishing.articlepage import _inline
from publishing.sitestyle import BASE_CSS, header

_PAGE = """<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Corrections &mdash; Thelivu</title>
<link rel="icon" type="image/png" href="/static/icon.png">
<meta name="description" content="Corrections Thelivu has made to stories published from 2 January 2027.">
<style>
{base_css}
  body {{ max-width: 56rem; margin: 0 auto; padding: 1.75rem 1.25rem 3.5rem; }}
  h1 {{ font-size: clamp(2rem, 6vw, 3.2rem); line-height: 1.05; margin-bottom: .75rem; }}
  .lede {{ font-size: 1.15rem; line-height: 1.55; color: var(--dim); max-width: 40rem; margin-bottom: 2.5rem; }}
  ul {{ list-style: none; }}
  li {{ border-top: 1px solid var(--line); padding: 1.1rem 0; }}
  li .when {{ font-family: var(--sans); }}
  h2 {{ font-size: 1.15rem; line-height: 1.25; margin: .2rem 0 .4rem; }}
  h2 a {{ text-decoration: none; }}
  li p {{ line-height: 1.55; max-width: 40rem; overflow-wrap: anywhere; }}
  li p a {{ color: var(--accent); }}
  @media (hover: hover) and (pointer: fine) {{ h2 a:hover {{ color: var(--accent); }} }}
  .back {{ display: inline-block; margin-top: 3rem; font: 700 .9rem var(--sans); color: var(--accent); }}
</style></head><body>
{header}
<h1>Corrections</h1>
<p class="lede">For stories published from 2 January 2027, we fix errors promptly, visibly, and on the story itself, and never quietly delete them. Every correction to those stories is listed here, newest first. Spotted an error? Tell us: {contact}.</p>
<ul>{entries}</ul>
<a class="back" href="/">&larr; Latest stories</a>
</body></html>
"""


def _entry(c):
    title = html.escape(c["headline"] or f'Story {c["run_id"]}')
    if c["live"]:
        title = f'<a href="/a/{html.escape(c["slug"] or str(c["run_id"]), quote=True)}">{title}</a>'
    return (f'<li><span class="when">{html.escape(str(c["corrected_at"])[:10])}</span>'
            f'<h2>{title}</h2><p>{_inline(c["note"])}</p></li>')


def render(corrections, contact):
    return _PAGE.format(base_css=BASE_CSS, header=header(), contact=html.escape(contact),
                        entries="".join(map(_entry, corrections)) or "<li>No corrections recorded yet.</li>")
