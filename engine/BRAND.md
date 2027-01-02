# Thelivu — Brand Basics

**Name:** Thelivu (തെളിവ്) — Malayalam for *clarity* and *evidence/proof*. Names
both the method (the receipts) and the goal (understanding).

**Tagline:** "The evidence, and what it means." — a writing/positioning line only.
**It does not appear in the visual system.** The reel sign-off card shows the
*descriptor* instead (see "Reels & sign-off" below); the tagline was tried there
and cut.

**Descriptor** (the line the brand leads with on-surface): *"Public records, explained,
with the sources named."* Until 2 January 2027 it was "Fact-checked stories. Every claim checked against its sources.", which
promised more than we could show.

**About blurb** (also the public statement of stance):
> Thelivu is explanatory journalism. We take important but under-reported stories —
> wherever they are — verify them across independent sources, and explain why they
> matter — openly from the side of ordinary people and public goods, and we tell you
> when we're arguing a view. Every claim is sourced. We correct mistakes in the open.

*(Positioning: global in scope with a working emphasis on uncovering Kerala — where
much of the audience is — but never Kerala-limited. This is a sourcing emphasis, not
a public frame: we don't brand as "Kerala-first." See PROJECT-STATUS, 2026-07-16.)*

**Standing footer** (on every published piece). The publishing code fills in who checked
it (`publishing/parser.py`, `state_review`): *"approved by a human editor before
publishing"* only when a person tapped approve, otherwise *"checked by automated editorial
review before publishing, not by a human editor"*. Never write either by hand.
> Sources above. Drafted with AI assistance, [who checked it]. Spotted an error? We correct openly — [contact].

**Handles to secure (check availability before announcing):**
`@thelivu` on Telegram (bot + channel), and the YouTube/Instagram handles if you
mirror there. Fallbacks: `@thelivunews`, `@thelivu_in`.

**Two lines to keep verbatim, always:**
"…and we tell you when we're arguing a view" (the transparent-perspective promise)
and the open-correction line. They are what make the stance honest instead of a
label.

## Visual identity — "The Dossier"

**Light (chosen by the owner for Thelivu 1.0, 2 January 2027)** covers the website, link previews and reel covers, and replaces the marigold look.
The case-file direction below now applies only to carousel slides and older reels.

- What the record shows is lit. What is missing is a light that is off: an empty outline. Nothing else is ever an empty outline.
- When a drawing stands for a figure, its lit and unlit parts match the true share, and a note says what one part is worth.
- Night `#07080B` ground, White headlines and figures, Lamp `#FFE08A` only for lit evidence, the marked words of a source and the name,
  Mist `#C5C9D3` supporting text, Haze `#9AA0AD` dates, Off `#6B7489` outlines only, never text. No red, green or orange.
- One lit thing per screen. On the front page a beam of light follows the pointer, or crosses the middle of a phone, and the stories pass through it.
- Boldness belongs to the opening of the front page (`publishing/opening.py`), which says what Thelivu is. Stories stay simple, so that they
  need no design work: a headline, one figure from that headline, the text, the sources. Chosen by the owner on 2 January 2027.
- A story's figure is automatic (`publishing/lightart.py`). A headline that says plainly what share of a thing is
  there, or is not ("94% of it is empty"), gets 100 lights with the true share on, and a note. Rises, rates and unclear wording get none. Another telling number is set large on the front page. No number, no figure. Nothing is drawn by hand for one story.
- Motion: in the opening the lights of the name gather into a real finding and the missing ones go out. On a story they come on once, from left
  to right. No fade-and-rise reveals, parallax, bounces or loops. With reduced motion everything is simply there in its final state.
- Schibsted Grotesk: 800 for headlines, set tight; 400 to 600 for text. No serif, typewriter face or spaced capitals.
- A lead story with no figure shows its headline in one pool of light. Never invent a picture.
- Reading pages: white with Night text in light mode, Night with `#E6E8EE` text in dark mode. Story headers and the front page are always Night.
- തെളിവ് (Anek Malayalam ExtraBold) is on every page, cover and preview. Code: `publishing/sitestyle.py`, `sharecard.py`, `reelcover.py`.

Locked direction for the Instagram/social slide template (chosen from three
explored directions — dossier/case-file, kayal/backwater, verdict/newsroom).
Rationale: Thelivu means *evidence, proof* — the visual should read as "here
are the receipts," not "here is an opinion." Case-file aesthetic: kraft paper,
redaction-red stamps, typewriter metadata.

**Colours** — authoritative for rendering is `publishing/slides.py PALETTE`; this
table documents it. If they ever drift, slides.py wins and this gets corrected.

| Token | Hex | Use |
|---|---|---|
| Ink (dark bg) | `#17140D` | **the default ground** — social surfaces |
| Ink (text on kraft) | `#1B1710` | foreground on the light/kraft variant |
| Gold (dark accent) | `#D2AA6D` | accent + stamp colour on the ink ground |
| Kraft (light bg) | `#E6DCC3` | light variant — article/bio pages |
| Kraft-fg on dark | `#E9E0C8` | text on the ink ground |
| Redaction red | `#8C2A1B` | accent + stamp on the kraft/light variant |
| Kraft-dim | `#B3A891` | secondary/muted tone |

**Theme lock (2026-07-26):** the social surface is **single ink-dark**. This
reverses the earlier mood-based kraft/ink alternation — one ground, so the grid
reads as one system. Kraft is demoted to a *light variant* retained for the
article and bio pages (`publishing/biopage.py`, `articlepage.py`), which are
unchanged. On the ink ground the accent is **gold**, not redaction-red; red
stays the accent on the kraft variant.

**Type**
- Display / headline: Georgia or Times New Roman, **bold**, serif — "case-file" weight
- Body / metadata: Courier New (or ui-monospace fallback) — typewriter, "typed record" feel
- Utility (verdict stamps, citations): monospace, uppercase, letter-spaced

**Components**
- **Stamp**: top-left, border `2px solid #8C2A1B` (or `#D2AA6D` on dark bg), rotated
  `-3deg`, uppercase, e.g. `VERIFIED`, `FACT vs ALLEGATION`
- **Headline (`.hl`)**: serif bold, ~21px, tight line-height (1.22)
- **Sub** (supporting line): monospace, smaller, separated by a dashed top rule in
  redaction red (`1px dashed #8C2A1B66`)
- **Footer**: tiny uppercase monospace, ~75% opacity — site/handle + CTA

Full explored-directions artifact (for reference, not the source of truth —
this section is): https://claude.ai/code/artifact/15020fc7-bfd3-494d-bb21-1bc6333dc35c

## What goes on screen in ANY video (2026-09-11)

Written here rather than in one script skill because it applies to every video
this desk makes — reel, Short or long-form. The long-form skill adds its own
frame types on top; these rules are the floor.

Anil, after watching the first long-form samples: *"we need to print out
numbers, facts, screenshots, evidences. generated images like these won't
work."* / *"there should be things valid on the screen, its a video at the end
of the day."*

**1. A picture may never do a number's job.** No lettering in a generated image
— that is a brand rule and diffusion models are bad at it anyway. So a prompt
whose point is a readable word or figure produces neither: asked for *"a large
invoice stamped PAID IN FULL"*, FLUX returned a broken column on cracked ground,
because the only distinguishing part of the request had been stripped out.
If the point is a word or a number, it is drawn type or a rendered document —
never a generated picture. Generated images describe **objects, space and
scale**.

**2. Numbers on screen are declared, never scraped.** A figure a regex lifted
out of narration is a figure nobody checked, rendered at 200pt in the middle of
the screen. The writer states the value, what it is, and its source, and a human
checks all three against the same line before it renders.

**3. Every figure carries its source in the frame**, and the video description
carries the full list. The description is assembled from the sources actually
shown, not written separately — a hand-kept list drifts the moment a chapter is
edited.

**4. Real footage and photographs need a licence and a verification, in that
order.** This is the one that will bite. A clip of a road collapsing, pulled off
social media or a news site, has no licence (a Content ID claim or a strike) and
no guarantee it is the right road on the right date — and being wrong about what
a record shows is the only thing this desk cannot survive. Acceptable sources
are, in order of preference:

  * **Government-released footage and stills** — PIB, ministry and NHAI releases,
    much of it under GODL-India. Attribution required, and the release is also
    the provenance.
  * **Explicitly licensed material** — CC-BY / CC-BY-SA with the licence named on
    screen, or footage licensed from the outlet that shot it.
  * **Our own material.**

A clip with no licence field does not render. Verification is separate from
licence and both are required: what it shows, where, and when — a correctly
licensed clip of the wrong flyover is still a false claim.

**5. A rendered document page is evidence, not decoration.** It is the one place
lettering belongs, because its text is the reason to show it. Cropping to the
relevant table is allowed; anything that changes what the page says is not, and
it is captioned with what it is and where it came from so a viewer can go and
read it.

## Reels & sign-off (locked 2026-07-26)

Reels are the **default reach surface**; carousels are optional — the "receipts"
deep-dive for stories that merit one.

**The mark** is the real Instagram logo: **ത + തെളിവ് inside a gold frame**.
Repo asset: `branding/assets/logo-hires.png` (recreated crisp/high-res; a tiny
illegible subtext in the original was dropped). Anything drawing the sign-off
should use this asset rather than redrawing the ത glyph — the repo serif has no
Malayalam glyphs, and the system font that does
(`/usr/share/fonts/.../NotoSerifMalayalam-Bold.ttf`) is not bundled.

**Frame furniture** — every reel frame: full-bleed illustration, bottom scrim,
`THELIVU · reel` wordmark, serif caption, progress bar, and
`thelivu.reports · sources in bio`.

**The sign-off card** closes every reel: ink ground, the logo mark, and the
**descriptor** — *"Public records, explained, with the sources named."* Not the tagline.

**The sign-off is SILENT.** The story plays in Anil's cloned voice, then the card
holds ~3s with no speech. Two things were tried and rejected: the cloned TTS
cannot pronounce "തെളിവ്", and splicing in a real-voice recording clashed with
the cloned voice badly enough that reel #8 was posted and pulled. The fix is to
say nothing and show the brand. **Do not rebuild the voice-splice.**

**The voice never speaks a bare acronym.** Same root cause as the sign-off: the cloned
TTS mangles initialisms. Write the expansion into the spoken line and let the CAPTION
carry the acronym — the renderer already highlights acronyms and numbers in the accent
colour, because those are precisely the tokens the voice gets wrong and the muted viewer
reads anyway. Familiar ones (RBI, NEET, CAG) may be spoken; a technical agency's initials
may not. This lived only as a code comment in `publishing/reel.py` for a long while, so
the script generator was never told and kept producing them — it is a brand rule, stated
in `skills/video-script/SKILL.md`.

**Signature elements — not theme variables.** The mark, the wordmark, the
serif/mono pairing, the layout skeleton and the sign-off card are fixed. The
illustration is the only thing that varies per story.

**Illustration lane:** *conceptual illustration* — symbolic, non-photoreal. This
protects the verification brand: no image may read as fabricated evidence of a
real event or person. Generated with FLUX.1-dev on the free NVIDIA key, on
**dark grounds** so the whole feed is one ink-dark system (owner's call,
2026-07-26 — earlier prototypes had warm/kraft skies with only the furniture in
ink). Watch the NIM safety filter: 'somber/grave/vulnerable/redaction' phrasing
returns all-black frames (`finishReason=CONTENT_FILTERED`) — check finishReason
and reject sub-50KB images.
