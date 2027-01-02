"""Render the public privacy policy page — served at /privacy.

Added 2026-09-07, purpose-built as the publicly-reachable privacy policy
Google requires before it will review the YouTube Data API `youtube.upload`
scope for "In production" status (see docs/HANDOFF.md §4a). Static content —
this describes data practices, not per-request data, so unlike the other
pages here it doesn't need a DB read. Same house style as biopage.py.
"""
from publishing.sitestyle import BASE_CSS, footer, header, nice_date
from shared.config import CONTACT_HANDLE

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Privacy Policy — Thelivu</title>
<link rel="icon" type="image/png" href="/static/icon.png">
<style>
{base_css}
  main.page ul {{ padding-left: 1.3rem; }}
  main.page li {{ margin-bottom: .5rem; }}
</style>
</head>
<body>
{header}
<div class="band"><h1 class="t-m">Privacy</h1><p class="lede">Last updated {updated}.</p></div>
<main class="page">

<p>Thelivu ("we", "the site") is an independent, verification-first news
publication. This page describes what data we collect, how we use it, and
what happens to it — plainly, because that is the same standard we hold
everyone else to.</p>

<h2>What we collect from readers</h2>
<p>Thelivu does not require an account to read anything published here.
We do not run analytics or advertising trackers, and we do not build reader
profiles. Our web server keeps standard access logs (IP address, requested
page, timestamp, user agent) for operational purposes — diagnosing outages
and abuse — and these are not sold, shared, or used for profiling. They are
retained only as long as needed for that purpose.</p>
<p>Your browser keeps one note on your own device: that you have seen the
opening of our front page, so that it is shorter next time. It is never
sent to us.</p>

<h2>What our YouTube integration does</h2>
<p>Thelivu cross-posts video content we produce (news explainer reels) to
our own YouTube channel via the YouTube Data API. This integration:</p>
<ul>
  <li>Uploads video files we create to the Thelivu YouTube channel only —
      it does not access, read, or modify any other YouTube channel or
      account, and it is never used on a viewer's or a third party's
      behalf.</li>
  <li>Uses the <code>youtube.upload</code> scope to publish our own videos,
      and <code>youtube.readonly</code> solely to read back basic
      performance statistics (views, likes) on videos we ourselves
      uploaded, for our own editorial reporting.</li>
  <li>Stores only an OAuth refresh token for the Thelivu channel's own
      Google account, held as an encrypted environment variable on our
      hosting provider (Railway) — never in application code, never
      committed to source control, and never exposed to any page a reader
      can reach.</li>
  <li>Does not collect, store, or process any data belonging to viewers of
      our YouTube videos, or to any Google account other than the single
      Thelivu channel account that authorized this integration.</li>
</ul>

<h2>Third parties</h2>
<p>We use standard infrastructure providers (hosting, our LLM/AI providers
for research and drafting assistance, image generation, and distribution
APIs for Telegram/Instagram/YouTube) strictly to operate the publication.
None of these relationships involve selling reader data, because we do not
collect reader data to sell in the first place.</p>

<h2>Corrections and editorial practice</h2>
<p>Thelivu publishes transparent-perspective journalism and issues public
corrections when we get something wrong. That practice is described in our
published articles themselves, not this policy — this page is specifically
about data handling, not editorial standards.</p>

<h2>Contact</h2>
<p>Questions about this policy, or a request relating to data we hold about
you, can be sent via {contact}.</p>

<h2>Changes to this policy</h2>
<p>If our data practices change materially, this page will be updated and
the "last updated" date above will change accordingly.</p>

</main>
{footer}
</body>
</html>"""


def render():
    return _PAGE.format(contact=CONTACT_HANDLE, base_css=BASE_CSS, header=header(), footer=footer(), updated=nice_date("2027-01-02"))
