"""Shared look for the public pages: the bold system Vignesh chose on 2 January 2027 (docs in engine/BRAND.md).

Flat fields of marigold, ink and white, edge to edge. Archivo Poster (Archivo at its narrowest and heaviest) for headlines, Archivo
for everything else we say, Charter only for a source's own words. Red always means missing, late or lost, and nothing else, so no
status or link is ever red. Status is a word in a box: filled = Confirmed, outlined = Developing, dashed = Contested.
Motion is press feedback only. Fonts are same-origin subsets in publishing/static/ (SIL OFL), no third-party host.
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
            f'<span>Thelivu</span></a><nav><a href="/sources">Sources</a><a href="/corrections">Corrections</a>{extra}</nav></header>')


def footer(links=()):
    extra = "".join(f'<a href="{html.escape(u, quote=True)}" rel="noopener">{html.escape(n)}</a>' for n, u in links)
    return ('<footer class="foot"><p class="promise">Public records, explained, with the sources named.</p><nav><a href="/">All stories</a>'
            f'<a href="/sources">Sources</a><a href="/corrections">Corrections</a>{extra}<a href="/privacy">Privacy</a><a href="/terms">Terms</a></nav></footer>')


ICON = '<link rel="icon" type="image/png" href="/static/icon.png"><link rel="apple-touch-icon" href="/static/icon.png">'


def share_tags(base_url, image="share/site.png"):
    """The icon, and the picture a shared link shows. Previews need an absolute address, so no base_url means no picture."""
    if not base_url:
        return ICON
    url = html.escape(f"{base_url.rstrip('/')}/{image}", quote=True)
    return (ICON + f'\n<meta property="og:image" content="{url}"><meta property="og:image:width" content="1200">'
            '<meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">')


BASE_CSS = """
  @font-face { font-family: 'Archivo'; src: url('/static/Archivo.woff2') format('woff2'); font-weight: 400 800; font-display: swap; }
  @font-face { font-family: 'Archivo Poster'; src: url('/static/ArchivoPoster.woff2') format('woff2'); font-weight: 900; font-display: swap; }
  @font-face { font-family: 'Thelivu ml'; src: url('/static/Thelivu-ml.woff2') format('woff2'); font-weight: 800; font-display: swap; }
  :root {
    color-scheme: light dark;
    --ink: #14110B; --gold: #FFB612; --red: #C9231A;
    --bg: #FFFFFF; --fg: #14110B; --dim: #575145; --line: #14110B; --accent: #14110B; --on-accent: #FFB612;
    --sans: 'Archivo', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
    --poster: 'Archivo Poster', 'Arial Narrow', 'Archivo', Arial, sans-serif;
    --serif: Charter, 'Bitstream Charter', 'Iowan Old Style', Georgia, serif;
    --gutter: clamp(1rem, 3.2vw, 3rem);
    --ease-out: cubic-bezier(.23, 1, .32, 1);
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg: #211D14; --fg: #FFFFFF; --dim: #C9C2B2; --line: #5E5643; --accent: #FFB612; --on-accent: #14110B; }
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html { background: var(--bg); -webkit-text-size-adjust: 100%; }
  body { background: var(--bg); color: var(--fg); font-family: var(--sans); line-height: 1.5; text-rendering: optimizeLegibility;
    min-height: 100vh; display: flex; flex-direction: column; }
  h1, h2, h3, h4 { font-family: var(--sans); font-weight: 800; text-wrap: balance; overflow-wrap: break-word; }
  p, li { text-wrap: pretty; }
  a { color: inherit; text-underline-offset: .2em; }

  /* headlines and giant figures */
  .poster { font-family: var(--poster); font-weight: 900; line-height: .92; word-spacing: .07em; letter-spacing: 0; text-wrap: balance; }
  .t-l { font-size: clamp(3.4rem, 10.4vw, 8.9rem); }
  .t-m { font-size: clamp(2.9rem, 8vw, 6.6rem); }
  .t-s { font-size: clamp(2.3rem, 5.6vw, 4.6rem); line-height: .96; }

  header.top { background: var(--ink); color: var(--gold); display: flex; flex-wrap: wrap; align-items: center;
    justify-content: space-between; gap: 0 1.5rem; padding: .6rem var(--gutter); }
  .logo { display: flex; align-items: baseline; gap: .7rem; min-height: 44px; font-weight: 800; font-size: 1.2rem; text-decoration: none; }
  .logo .ml { font-family: 'Thelivu ml', 'Noto Sans Malayalam', 'Manjari', 'Malayalam MN', 'Nirmala UI', var(--sans); font-weight: 800;
    font-size: 2.2rem; line-height: 1.25; }
  header.top nav, .foot nav { display: flex; flex-wrap: wrap; gap: 0 1.4rem; font-weight: 700; }
  header.top nav a, .foot nav a { padding: .6rem 0; }
  header.top nav { gap: 0 clamp(.7rem, 3.4vw, 1.4rem); font-size: clamp(.88rem, 3.7vw, 1rem); }   /* four links on one line on a phone */
  .foot { margin-top: auto; background: var(--ink); color: #FFFFFF; padding: 2.5rem var(--gutter) 2rem; }
  .foot .promise { font-family: var(--poster); font-weight: 900; font-size: clamp(2.2rem, 5vw, 3.6rem); line-height: .95; word-spacing: .07em;
    color: var(--gold); max-width: 12em; margin-bottom: 1.2rem; text-wrap: balance; }

  /* a plain page: gold title band, then one column */
  .band { --chip: var(--ink); --chip-text: var(--gold); background: var(--gold); color: var(--ink); padding: clamp(1.75rem, 4vw, 3.5rem) var(--gutter); }
  .band .lede { font-size: 1.2rem; line-height: 1.45; max-width: 42rem; margin-top: 1.1rem; }
  main.page { width: 100%; max-width: 46rem; margin: 0 auto; padding: 2.5rem var(--gutter) 4rem; font-size: 1.08rem; line-height: 1.6; }
  main.page h2 { font-family: var(--poster); font-weight: 900; font-size: clamp(1.9rem, 4vw, 2.5rem); line-height: 1; word-spacing: .07em; margin: 2.4rem 0 .8rem; }
  main.page > p, main.page > ul { margin-bottom: 1rem; }

  /* status and date: a word in a box, never an emoji and never red */
  .meta { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem .7rem; }
  .status { font-size: .95rem; font-weight: 800; padding: .15rem .55rem; line-height: 1.3; border: 2px solid currentColor; }
  .status.confirmed { background: var(--chip, var(--fg)); border-color: var(--chip, var(--fg)); color: var(--chip-text, var(--bg)); }
  .status.contested { border-style: dashed; }
  .when { font-size: .95rem; }

  a.story, a.hero, .logo { transition: transform 160ms var(--ease-out); }
  a.story:active, a.hero:active { transform: scale(.99); }
  ::selection { background: var(--gold); color: var(--ink); }
  html { accent-color: var(--accent); caret-color: var(--accent); scrollbar-color: var(--dim) var(--bg); }
  a:focus-visible, button:focus-visible { outline: 3px solid currentColor; outline-offset: 3px; }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition-duration: .01ms !important; animation-duration: .01ms !important; }
  }
"""
