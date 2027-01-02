"""Render the public /about page: who makes Thelivu, how a story is made, where AI is used, how mistakes are fixed.

Every sentence has to stay true of the code. If articles start waiting for a person's tap (engine/distribution/sweep.py), reels stop waiting
for one (the live switch animate_autopost_off), or the source rules change (engine/distribution/gate.py), change the words here too. Vignesh agreed on 2 January 2027 to be named.
"""
from publishing.sitestyle import BASE_CSS, footer, header, share_tags
from shared.config import SLIDE_SERVER_BASE_URL

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>About Thelivu</title>
<meta name="description" content="Who makes Thelivu, how a story is made, where AI is used, and what happens when we get something wrong.">
{share}
<style>
{base_css}
  main.page ol {{ list-style: none; counter-reset: n; margin-bottom: 1rem; }}
  main.page li {{ counter-increment: n; position: relative; padding: 0 0 1.1rem 2.6rem; }}
  main.page li::before {{ content: counter(n); position: absolute; left: 0; font-weight: 800; }}
  main.page li b {{ display: block; }}
</style>
</head>
<body>
{header}
<div class="band"><h1 class="t-m">Thelivu means evidence.</h1>
<p class="lede">We read public records, such as audits, court papers and government data, and explain what they show. We look for stories that affect many people and have had little attention.</p></div>
<main class="page">

<h2>Who makes it</h2>
<p>Thelivu is one person, Vignesh, working with AI.</p>
<p>AI finds leads, reads documents, drafts stories and checks them. Some articles are published after an automated review, without a person reading them first. Each new story says which kind of check it had. Vignesh approves every reel before it goes out.</p>
<p>The voice in our reels is an AI copy of Vignesh's own voice.</p>

<h2>How a story is made</h2>
<ol>
<li><b>We start with a record or a lead.</b> A story no one has covered is a reason to look. It is never a reason to believe it.</li>
<li><b>We check it.</b> We separate what is proven, what is alleged and what we infer, and we label each one.</li>
<li><b>We name the sources.</b> A story with no sources is not published. A news story has to link to at least one, so you can read it yourself.</li>
<li><b>We say how sure we are.</b> Each story is marked Confirmed, Developing or Contested.</li>
</ol>

<h2>Where we stand</h2>
<p>We take a side, the side of ordinary people, and we tell you when we are arguing a view.</p>

<h2>When we get it wrong</h2>
<p>AI makes mistakes, and so do we. We fix the story, put a dated note on it, and list the change on our <a href="/corrections">corrections page</a>. This covers stories published from 2 January 2027. Earlier stories come from our test period, and we corrected some of them without a note.</p>
<p>Found a mistake? Tell us on Instagram: <a href="https://www.instagram.com/thelivu.reports" rel="noopener">thelivu.reports</a>.</p>

</main>
{footer}
</body>
</html>"""


def render():
    return _PAGE.format(base_css=BASE_CSS, share=share_tags(SLIDE_SERVER_BASE_URL), header=header(), footer=footer())
