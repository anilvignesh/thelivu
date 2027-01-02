# Light: the Thelivu 1.0 look

Chosen by Vignesh on 2 January 2027. It replaces marigold on the site, covers, link previews and reels. Vignesh has seen it in reels and covers only, so
everything below about the website is Claude's proposal until they have seen a preview.

## The idea

തെളിവ് means clarity and evidence. So the evidence is lit, and the rest is dark.

1. **Light means "this is there, and we can show it".** Light a photo, a line in a document, a number of objects, a bar in a chart.
2. **A light that is off means "this is missing".** Draw it as a hollow outline in the same shape and size. Nothing else may be drawn hollow.
3. **Count honestly.** Lit and unlit objects match the real share whenever a figure is shown: 48% missing is 48 lamps off out of 100.
   A cover drawing with no figure behind it must not look like a count.
4. **One lit thing per screen.** If two things glow, neither is the point.

## Colour

| Name | Value | Use | Contrast on Night |
|---|---|---|---|
| Night | `#07080B` | the ground | |
| White | `#FFFFFF` | headlines, figures, text | 20 to 1 |
| Lamp | `#FFE08A`, centre `#FFF1C4` | lit evidence, the wordmark | 15.5 to 1 |
| Mist | `#C5C9D3` | supporting text | 12 to 1 |
| Haze | `#9AA0AD` | source line, dates, credits | 7.6 to 1 |
| Off | `#6B7489` | hollow outlines only, never text | 4.3 to 1 |

There is no red, green, orange or second accent. Meaning never depends on colour alone: lit is filled, missing is hollow.

## Type

- Headlines and figures: Schibsted Grotesk 800, letter spacing -0.035em, line height 0.95 to 1.
- Text: Schibsted Grotesk 400 to 600. Malayalam text and the wordmark: Anek Malayalam, 800 for the wordmark.
- No serif, no typewriter face, no widely spaced capitals. Both fonts are free to use (SIL Open Font License).

## Not the beta

The beta is also dark with a gold name, so these are compulsory in 1.0 and banned from it:

- **Always:** blue-black Night, pale Lamp yellow, white headlines, and at least one lit or unlit object, photo or document on every cover and front page.
- **Never:** the beta's brown grounds, tan gold `#D2AA6D`, cream text, serif text, stamps, double rules, spaced capitals, or boxed cards with a gold bar.
- The name sits top left, large, in Lamp. The beta centres it. The beta's notice bar should not use Lamp.

## Covers

- The name top left, the picture in the middle, the headline at the bottom in white.
- With a photo: the whole photo at about 20% brightness, with one soft pool of light on the people or thing the story is about.
- Without a photo: one simple drawing of the story's fact, made of repeated shapes, some lit and some off. Plots, chairs, lines on a page, people.
  It should be possible to guess the story with the headline hidden.
- Instagram's grid crops to the middle 3:4, so keep everything between 240 and 1680 on a 1080 by 1920 cover.

## Reels

- The first frame is a finished cover. The name stays top left and the source top right.
- Light moves like a lamp someone is holding: it searches, stops on the evidence, and goes out when something turns out to be missing.
- Document pages are real. Darken the page and light the line being read. Never retype it.
- Captions in white at 1440 from the top, 62 px, upcoming words in grey. On a lit ground they turn Night.
- Labels for claims stay on screen: "The millers' side", "not an audit finding".
- Close on the signature: the name in the dark, two notes, a beat of silence, then the light and the chord together. Then source and photo credits.
- Music rests before the biggest figure. Every spoken line stays at least 10 dB above the music.

## Photos

- Only photos with a clear licence, credited on screen with place and "file photo" when it is not from the event.
- Say "lighting added" in the closing credits. Darkening and lighting is allowed. Adding, removing or recolouring things is not.
- Never light a real person or business in a way that suggests guilt. Keep real mills, shops and faces away from shortage figures.

## Website (proposal)

- **Front page and story header:** always Night, in both light and dark mode, so the brand looks the same to everyone.
- **Reading text, dark mode:** `#E6E8EE` on Night, 18 px on a phone, line height 1.65, at most 66 characters a line. No glow in or behind text.
- **Reading text, light mode:** the story body turns white with Night text below the dark header. Lamp is too pale for text on white, so there it is only
  a highlight behind words, like a marker.
- **Links:** same colour as the text, with a 2 px underline (Lamp in dark mode, Night in light mode). Focus ring 3 px in the same colour.
- **Corrections:** a box with a solid 3 px outline and the word "Correction" with its date. Never hollow shapes, never glow.
- **A story with no picture and no figure:** the headline alone, large, with one pool of light behind its first line. No invented drawing.
- **Status labels:** a plain word, filled for confirmed and outlined with a solid line for developing.
- Glow is decoration. With reduced motion or forced colours, everything still reads.

## Files

- Reel scenes: `publishing/animate/collage/looks/light-full.html`. Cover drawings: `looks/covers.html`. Signature sound: `looks/signature.py`.
