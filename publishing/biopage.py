"""Render the public "link in bio" page.

Every slide footer says "Thelivu · link in bio" — this is that page: the
published Telegraph articles plus any pinned evergreen links (channel, about),
served by publishing/fileserver.py at / and /bio. Self-contained HTML (inline
CSS, same-origin fonts) because it opens inside Instagram's in-app browser.
"""
import html

from publishing.sitestyle import BASE_CSS, footer, header

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Thelivu</title>
<link rel="icon" type="image/png" href="/static/icon.png">
<style>
{base_css}
  .band .channel {{ display: inline-block; margin-top: 1rem; font-weight: 800; }}
  main ul {{ list-style: none; }}
  a.link {{ display: block; padding: 1.3rem var(--gutter); border-bottom: 2px solid var(--line); text-decoration: none;
    font-family: var(--poster); font-weight: 900; font-size: 1.75rem; line-height: 1; word-spacing: .07em; }}
  li.pinned a.link {{ background: var(--ink); color: var(--gold); border-color: var(--gold); }}
  .empty {{ padding: 3rem var(--gutter); }}
</style>
</head>
<body>
{header}
<div class="band"><h1 class="poster t-m">Read the evidence</h1>{channel_line}</div>
<main>
{body}
</main>
{footer}
</body>
</html>
"""


def render(links, channel_url=""):
    """links: rows from shared.db.list_bio_links() (already in page order).
    channel_url: the channel's public join link (config.CHANNEL_PUBLIC_URL) —
    part of the page template rather than a bio_links row, so the one permanent
    brand link can't be /dellink'ed or unpinned by accident. It renders as the
    header's second line, above the article list."""
    channel_line = ""
    if channel_url:
        channel_line = (
            f'\n  <a class="channel" href="{html.escape(channel_url, quote=True)}">'
            f'Join the Telegram channel &rarr;</a>'
        )
    items = []
    for link in links:
        cls = ' class="pinned"' if link.get("pinned") else ""
        items.append(
            f'<li{cls}><a class="link" href="{html.escape(link["url"], quote=True)}">'
            f'{html.escape(link["title"] or link["url"])}</a></li>'
        )
    if not items:
        body = '<p class="empty">First stories coming soon.</p>'
    else:
        body = "<ul>\n" + "\n".join(items) + "\n</ul>"
    return _PAGE.format(body=body, channel_line=channel_line, base_css=BASE_CSS, header=header(), footer=footer())
