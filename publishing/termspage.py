"""Render the public Terms of Service page — served at /terms.

Added 2026-09-07 alongside privacypage.py, same trigger (Google OAuth
verification prep) though ToS itself isn't a requirement for that specific
review — added because Anil asked for it directly. Same house style,
static content, no DB read.
"""
from publishing.sitestyle import BASE_CSS, footer, header, nice_date
from shared.config import CONTACT_HANDLE

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Terms of Service — Thelivu</title>
<link rel="icon" type="image/png" href="/static/icon.png">
<style>
{base_css}
  main.page ul {{ padding-left: 1.3rem; }}
  main.page li {{ margin-bottom: .5rem; }}
</style>
</head>
<body>
{header}
<div class="band"><h1 class="poster t-l">Terms</h1><p class="lede">Last updated {updated}.</p></div>
<main class="page">

<p>These terms cover use of Thelivu ("we", "the site") — an independent,
verification-first news publication. By reading or otherwise using this
site, you agree to them.</p>

<h2>What Thelivu is</h2>
<p>Thelivu publishes news articles, explainer videos, and illustrated
carousels, with editorial standards described in our published work
itself: attributed sourcing, transparent perspective, and public
corrections when we get something wrong.</p>

<h2>Using the site</h2>
<ul>
  <li>Content here is free to read. No account or payment is required.</li>
  <li>You may share links to our articles and quote us with attribution, as
      is standard practice for news content.</li>
  <li>Reproducing full articles, videos, or carousels elsewhere without
      permission is not authorized.</li>
</ul>

<h2>No warranty</h2>
<p>We report in good faith and correct errors publicly when found, but we
make no guarantee that every claim on this site is complete or free of
error at every moment — journalism is an ongoing process, not a finished
product. Check an article's "last updated" context and any published
corrections before treating a specific figure or claim as final.</p>

<h2>Third-party links and platforms</h2>
<p>Our content is distributed via our own site and via third-party
platforms (Instagram, YouTube, Telegram). Those platforms have their own
terms; we're not responsible for their availability or behavior.</p>

<h2>Changes</h2>
<p>We may update these terms as the site evolves. Material changes will
update the "last updated" date above.</p>

<h2>Contact</h2>
<p>Questions about these terms can be sent via {contact}.</p>

</main>
{footer}
</body>
</html>"""


def render():
    return _PAGE.format(contact=CONTACT_HANDLE, base_css=BASE_CSS, header=header(), footer=footer(), updated=nice_date("2026-09-07"))
