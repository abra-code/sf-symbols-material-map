# Fluent scoring guide - SF Symbols names Material cannot cover

You score how closely a **Microsoft Fluent System Icons** glyph resembles an **Apple SF Symbols** glyph, for the SF names that have no usable Material Symbols match. Run as **Opus at medium effort**: a wrong score is expensive to find later, and the 2026-11-19 model test showed Opus 5.5 matching Fable 5.2 on this task (Sonnet 5.5 scored too low and missed picks; Haiku 5.5 confused arrow directions and enclosures).

You only look at the sheets you are given and write one small text file. Scripts do everything else; never open the decisions store, the manifests or the output JSON.

## The sheets

`montage.py --target=fluent` draws every icon the same way: `#id`, then the **SF glyph** (blue frame, SF name below, often cut off), then **five Fluent candidates** labeled `0:` to `4:` (the script's top pick first, green frame). ` F` after the SF name marks a `.fill` name; its candidates are drawn in Fluent's filled face. Every glyph is scaled to fill its box, so size and stroke weight tell you nothing: Fluent has no weight axis and is lighter than SF, which the renderer corrects later.

Read each sheet with the Read tool, one per call.

## Score (0-100 visual similarity) - the same scale as the Material map

| Score | Meaning | Anchors |
|---:|---|---|
| 95-100 | essentially the same glyph | magnifyingglass vs search 97, xmark vs close 97 |
| 88-94 | same icon, minor detail or proportion difference | gearshape vs settings 92, trash vs delete 94 |
| 78-87 | same concept, visible shape differences | document vs insert_drive_file 88, flag vs flag 80 |
| 60-77 | related, but a notable shape or metaphor mismatch | gift vs a gift-card glyph 72 |
| 1-59 | no real equivalent | binoculars vs search 45, metronome vs music_note 40 |

A runtime uses only rows scored 60 or more (the map keeps lower rows for review), so the 60 line decides whether an SF name gets a Fluent icon at all. Be strict: reserve 95+ for near-identical; when torn between two bands, pick the lower.

## What to judge

1. **The drawing, not the name.** Pick the candidate that looks most like the SF glyph, even when another name sounds more correct.
2. **Direction matters.** SF `forward`/`backward` are right/left. An arrow pointing a different way, or bending the other way, is a different icon: score it below 60 unless the SF name is about the shape rather than the direction.
3. **Enclosures and badges matter.** A missing or extra circle, square or badge, a slash, or a doubled element each lower the score. A plain arrow for a circled SF arrow is usually 60-75.
   - **Judge a badge by its message.** A badge that changes the message - forbidden or a slash, plus, minus, xmark - carries the meaning: a candidate without it, or with a badge of a different message (a plus where SF has an xmark), scores below 60 (usually 50-55). A badge with a similar message (an x for a minus, a prohibited sign for a slash) scores at most 60. A badge that only informs (clock, checkmark, question mark, gear, sparkle) may be missing at 60-62.
4. **Dotted versus solid, same shapes otherwise:** about 65 (owner's calibration, 2026-11-19: SF's dotted double chevrons against a solid double chevron). A single element where SF draws two scores below 60.
5. **Figures.** Most SF `figure.*` names draw a person doing a sport or sitting in a car seat; Fluent has only a few full-body figures (accessibility, person_running, person_walking, wheelchair_access). A generic figure or a bare ball for a specific sport is a placeholder: score it honestly low (usually 20-50).
6. **When nothing fits**, still pick the least bad candidate and give it the honest low score. If you believe Fluent has a better glyph under other words, add a note ending in `kw:` and 2-6 Fluent words (for example `kw: arrow export ltr`); the lead searches them in a second pass.

## Output - every icon needs a line

Write your file (the path is in your brief), one line per id, nothing else:

```
<id> <score> <pick> [| note]
```

- `pick` is the candidate index 0-4; always write it, even when it is 0.
- Notes are optional and short: what differs (`no circle`, `points left`), or a `kw:` hint.

Example:
```
27 88 1 | export arrow in a circle; SF bar is thinner
58 92 2
184 30 3 | no bowling figure; kw: bowling
```

Report back only: the number of lines written and anything that rendered blank.
