"""Shared look for the public pages: "Light", chosen by Vignesh on 2 January 2027 for Thelivu 1.0 (rules in engine/BRAND.md).

The evidence is lit and the rest is dark. Lamp yellow marks what is there; a hollow outline marks what is missing, and nothing else is
drawn hollow. Headers and the front page are Night for everyone; the text of a story is white paper in light mode and Night in dark.
Status is a word: filled = Confirmed, outlined = Developing or Contested. Fonts are same-origin subsets (SIL OFL), no third-party host.
"""
import html

STATUS_CLASS = {"confirmed": "confirmed", "developing": "developing", "contested": "contested"}


def status_block(label, date=""):
    """<span> status block + date, for the meta line of a story or an article."""
    cls = STATUS_CLASS.get((label or "").lower(), "developing")
    d = f'<span class="when">{html.escape(date)}</span>' if date else ""
    return f'<span class="status {cls}">{html.escape(label or "Developing")}</span>{d}'


def nice_date(stamp):
    """'14 December 2026' from a date, datetime or ISO text; anything else comes back as it was."""
    import datetime
    text = str(stamp or "")[:10]
    try:
        d = datetime.date.fromisoformat(text)
    except ValueError:
        return text
    return f"{d.day} {d:%B %Y}"


def title_size(title):
    """Class for a headline by length, so a 130-character one does not fill three screens."""
    n = len(title or "")
    return "t-s" if n > 95 else "t-m" if n > 55 else "t-l"


def header(links=()):
    """The bar on every page. `links`: extra (name, url) pairs after our own."""
    extra = "".join(f'<a href="{html.escape(u, quote=True)}" rel="noopener">{html.escape(n)}</a>' for n, u in links)
    return ('<header class="top"><a class="logo" href="/" aria-label="Thelivu, front page"><span class="ml" lang="ml">തെളിവ്</span>'
            f'<span class="en">Thelivu</span></a><nav><a href="/sources">Sources</a><a href="/corrections">Corrections</a>{extra}</nav></header>')


def footer(links=()):
    extra = "".join(f'<a href="{html.escape(u, quote=True)}" rel="noopener">{html.escape(n)}</a>' for n, u in links)
    return ('<footer class="foot"><p class="promise">Public records, explained, with the sources named.</p><nav><a href="/">All stories</a>'
            f'<a href="/sources">Sources</a><a href="/corrections">Corrections</a>{extra}<a href="/privacy">Privacy</a><a href="/terms">Terms</a></nav>'
            '<p class="sign" lang="ml" aria-hidden="true">തെളിവ്</p></footer>')


ICON = '<meta name="theme-color" content="#07080B"><link rel="icon" type="image/png" href="/static/icon.png"><link rel="apple-touch-icon" href="/static/icon.png">'


def share_tags(base_url, image="share/site.png"):
    """The icon, and the picture a shared link shows. Previews need an absolute address, so no base_url means no picture."""
    if not base_url:
        return ICON
    url = html.escape(f"{base_url.rstrip('/')}/{image}", quote=True)
    return (ICON + f'\n<meta property="og:image" content="{url}"><meta property="og:image:width" content="1200">'
            '<meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">')


BASE_CSS = """
  @font-face { font-family: 'Schibsted'; src: url('/static/SchibstedGrotesk.woff2') format('woff2'); font-weight: 400 900; font-display: swap; }
  @font-face { font-family: 'Schibsted'; src: url('/static/SchibstedGrotesk-ext.woff2') format('woff2'); font-weight: 400 900; font-display: swap;
    unicode-range: U+0100-017F, U+20B9; }
  @font-face { font-family: 'Thelivu ml'; src: url('/static/Thelivu-ml.woff2') format('woff2'); font-weight: 800; font-display: swap; }
  :root {
    color-scheme: light dark;
    --night: #07080B; --lamp: #FFE08A; --mist: #C5C9D3; --haze: #9AA0AD; --off: #6B7489;
    --bg: #FFFFFF; --fg: #07080B; --dim: #4B505C; --line: #07080B; --rule: #C9CCD4; --link: #07080B;
    --sans: 'Schibsted', 'Anek Malayalam', 'Noto Sans Malayalam', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
    --gutter: clamp(1.1rem, 4vw, 4rem);
    --ease-out: cubic-bezier(.23, 1, .32, 1);
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg: #07080B; --fg: #E6E8EE; --dim: #9AA0AD; --line: #C5C9D3; --rule: #2B2F3A; --link: #FFE08A; }
  }
  /* Night for everyone, whatever the mode */
  .night, body.night { --bg: #07080B; --fg: #FFFFFF; --dim: #9AA0AD; --line: #C5C9D3; --rule: #2B2F3A; --link: #FFE08A; background: var(--night); color: #FFFFFF; }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html { background: var(--night); -webkit-text-size-adjust: 100%; }
  body { background: var(--bg); color: var(--fg); font-family: var(--sans); line-height: 1.5; text-rendering: optimizeLegibility;
    min-height: 100vh; display: flex; flex-direction: column; }
  h1, h2, h3, h4 { font-weight: 800; letter-spacing: -.03em; line-height: 1.02; text-wrap: balance; overflow-wrap: break-word; }
  p, li { text-wrap: pretty; overflow-wrap: break-word; }
  a { color: inherit; text-decoration-color: var(--link); text-decoration-thickness: 2px; text-underline-offset: .2em; }

  .t-l { font-size: clamp(3rem, 9vw, 7.6rem); letter-spacing: -.035em; line-height: .95; }
  .t-m { font-size: clamp(2.5rem, 6.9vw, 5.7rem); letter-spacing: -.035em; line-height: .97; }
  .t-s { font-size: clamp(2rem, 4.7vw, 3.9rem); line-height: 1; }

  header.top { background: var(--night); color: #FFFFFF; display: flex; flex-wrap: wrap; align-items: center;
    justify-content: space-between; gap: 0 1.5rem; padding: .9rem var(--gutter) .5rem; }
  .logo { display: flex; align-items: baseline; gap: .7rem; min-height: 44px; text-decoration: none; }
  .logo .ml { font-family: 'Thelivu ml', 'Noto Sans Malayalam', 'Manjari', 'Malayalam MN', 'Nirmala UI', var(--sans); font-weight: 800;
    font-size: clamp(2.6rem, 5vw, 3.4rem); line-height: 1.2; color: var(--lamp); }
  .logo .en { font-weight: 600; color: var(--mist); }
  header.top nav, .foot nav { display: flex; flex-wrap: wrap; gap: 0 1.4rem; font-weight: 600; color: var(--mist); }
  header.top nav a, .foot nav a { padding: .6rem 0; text-decoration-color: transparent; }
  header.top nav a:hover, .foot nav a:hover { color: #FFFFFF; text-decoration-color: var(--lamp); }
  header.top nav { gap: 0 clamp(.7rem, 3.4vw, 1.4rem); font-size: clamp(.88rem, 3.7vw, 1rem); }   /* four links on one line on a phone */
  .foot { margin-top: auto; background: var(--night); color: #FFFFFF; padding: clamp(3rem, 7vw, 6rem) var(--gutter) 2rem; }
  .foot .promise { font-weight: 800; font-size: clamp(1.9rem, 4.4vw, 3.4rem); line-height: 1; letter-spacing: -.03em; max-width: 13em;
    margin-bottom: 1.6rem; text-wrap: balance; }

  /* the name, as wide as the page: it lights up as you reach the end */
  .foot .sign { font-family: 'Thelivu ml', 'Noto Sans Malayalam', var(--sans); font-weight: 800; font-size: calc((100vw - 2 * var(--gutter)) * .262); line-height: 1.25;
    white-space: nowrap; color: var(--lamp); margin-top: clamp(1.5rem, 4vw, 3.5rem); user-select: none; }
  @supports (animation-timeline: view()) {
    @media (prefers-reduced-motion: no-preference) {
      .foot .sign { animation: name-lights linear both; animation-timeline: view(); animation-range: entry 30% entry 100%; }
      @keyframes name-lights { from { color: #16181F; } 60% { color: #3B3626; } to { color: var(--lamp); } }
    }
  }

  /* open a story and its headline and drawing travel with you */
  @media (prefers-reduced-motion: no-preference) {
    @view-transition { navigation: auto; }
    ::view-transition-group(story-title), ::view-transition-group(story-art) { animation-duration: 460ms; animation-timing-function: var(--ease-out); }
    /* the two headlines break differently, so only the new one is shown: it grows from where the old one stood */
    ::view-transition-old(story-title) { display: none; }
    ::view-transition-new(story-title) { animation: none; width: auto; height: 100%; }
    ::view-transition-old(root) { animation-duration: 120ms; }
    ::view-transition-new(root) { animation-duration: 300ms; }
  }

  /* the dark head of a page, then one column */
  .band { background: var(--night); color: #FFFFFF; padding: clamp(1.5rem, 4vw, 3.5rem) var(--gutter) clamp(2rem, 4.5vw, 4rem); }
  .band h1 { max-width: 14em; }
  .band .lede { font-size: 1.2rem; line-height: 1.5; max-width: 42rem; margin-top: 1.1rem; color: var(--mist); }
  /* one pool of light behind the first line of a headline that has no drawing */
  .pool { position: relative; isolation: isolate; }
  .pool::before { content: ''; position: absolute; z-index: -1; left: -14%; top: -1.1em; width: min(118%, 15em); height: 3.1em; pointer-events: none;
    background: radial-gradient(closest-side, rgba(255, 224, 138, .36), rgba(255, 224, 138, .13) 52%, transparent); }
  main.page { width: 100%; max-width: 46rem; margin: 0 auto; padding: 2.5rem var(--gutter) 4rem; font-size: 1.125rem; line-height: 1.65; }
  main.page h2 { font-size: clamp(1.6rem, 3.4vw, 2.1rem); line-height: 1.1; margin: 2.6rem 0 .8rem; }
  main.page > p, main.page > ul { margin-bottom: 1rem; }

  /* drawings: lit = there, hollow = missing */
  .art { display: block; width: min(100%, calc(var(--tall, 100vh) * var(--r))); height: auto; overflow: visible; }   /* --tall: the most height it may take */
  .art .on { fill: var(--lamp); filter: drop-shadow(0 0 14px rgba(255, 224, 138, .34)); }
  .art .off { fill: var(--night); stroke: var(--off); stroke-width: 2.5; }
  .art .bed { fill: none; stroke: var(--off); stroke-width: 2.5; opacity: 0; }
  .art .was { fill: var(--lamp); opacity: 0; }
  .art.small { display: none; }
  @media (max-width: 52rem) { .art.small { display: block; } .art.large { display: none; } }
  /* the one piece of theatre: every light comes on from left to right, then the missing ones go out. Without motion the drawing is simply
     there, in its final state. */
  @media (prefers-reduced-motion: no-preference) {
    .play .bed { animation: bed 1.3s linear; }
    .play .on path { animation: come-on 260ms var(--ease-out) backwards; animation-delay: calc(150ms + var(--x) * 800ms); }
    .play .was { animation: come-on 260ms var(--ease-out) backwards, go-out 340ms ease-in forwards;
      animation-delay: calc(150ms + var(--x) * 800ms), calc(1500ms + var(--i) * 1300ms); animation-fill-mode: both, forwards; }
    /* in a list the same thing, quicker. `wait`: not seen yet, so still dark (set by script, so a page without it shows the finished drawing) */
    .wait .on { opacity: 0; } .wait .bed { opacity: 1; }
    .side.play .bed { animation-duration: 900ms; }
    .side.play .on path { animation-delay: calc(60ms + var(--x) * 560ms); }
    .side.play .was { animation-delay: calc(60ms + var(--x) * 560ms), calc(1050ms + var(--i) * 620ms); }
    @keyframes bed { 0%, 90% { opacity: 1; } 100% { opacity: 0; } }
    @keyframes come-on { from { opacity: 0; } to { opacity: 1; } }
    @keyframes go-out { from { opacity: 1; } to { opacity: 0; } }
  }
  .art-note { color: var(--haze); font-size: .95rem; line-height: 1.45; max-width: 42rem; margin: 1rem 0 clamp(1.6rem, 3.4vw, 3rem); }
  .art:has(+ .art-note) { margin-bottom: 0 !important; }

  .meta { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem .8rem; }
  .status { font-size: .95rem; font-weight: 600; padding: .12rem .55rem; line-height: 1.35; border: 1.5px solid currentColor; }
  .status.confirmed { background: var(--mist); border-color: var(--mist); color: var(--night); }
  .when { font-size: .95rem; color: var(--haze); }
  .band .status, .night .status { color: var(--mist); }
  .band .status.confirmed, .night .status.confirmed { color: var(--night); }

  .logo { transition: opacity 160ms var(--ease-out); }
  ::selection { background: var(--lamp); color: var(--night); }
  html { accent-color: var(--link); caret-color: var(--link); scrollbar-color: var(--dim) var(--bg); }
  a:focus-visible, button:focus-visible { outline: 3px solid var(--link); outline-offset: 4px; }
  .top a:focus-visible, .band a:focus-visible, .foot a:focus-visible { outline-color: var(--lamp); }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition-duration: .01ms !important; animation-duration: .01ms !important; animation-delay: 0s !important; }
  }
  @media (forced-colors: active) { .art .on { fill: CanvasText; } .art .off { fill: Canvas; stroke: CanvasText; } .pool::before { display: none; } }
"""
