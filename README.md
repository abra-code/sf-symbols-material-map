# SF Symbols → Material Symbols mapping

Builds a mapping from Apple **SF Symbols** `systemName`s to the closest **Google
Material Symbols** name. SF Symbols' license forbids shipping that font on
non-Apple platforms, so an **ActionUI Android** project keys images by SF
`systemName` and resolves each to a Material Symbol at runtime.

The deliverable is **`out/sf_to_material.json`**. Everything else is tooling to
produce and review it.

> **For AI agents:** read this file first, then `agents/SONNET_GUIDE.md` (shared
> mechanics, scoring rubric, output contract) and `agents/OPUS_GUIDE.md` (the
> ambiguous + deferred tiers). The golden rule: **never hand-edit
> `decisions.jsonl`** — the scripts own it. You write tiny text files; scripts
> validate and merge.

---

## Setup

This repo depends on the **[glyphsvg](https://github.com/abra-code/glyphsvg)** CLI tool as a peer
directory, plus Material Symbols fonts and metadata. Run once to prepare everything:

```bash
python3 setup.py   # checks/installs Pillow, clones glyphsvg if needed,
                   # downloads Material data, builds binary,
                   # creates build/ + out/, generates sf_names_all.txt
```

Expected layout after setup:

```
Development/
  glyphsvg/
    build/bin/glyphsvg    ← built by setup.py
    material/             ← downloaded by setup.py
  sf-symbols-material-map/
    build/                ← created by setup.py
    out/                  ← created by setup.py
```

---

## How it works

SF names are shape-descriptive (`gearshape`, `magnifyingglass`, `xmark`);
Material is semantic (`settings`, `search`, `close`). The pipeline bridges them:

1. **Candidate generation** (`gen_candidates.py`) — for each SF name, query
   Google's per-symbol search tags plus a hand-tuned synonym `SEED` to produce a
   ranked shortlist of Material names. Each icon is classified into a **tier** by
   how confidently the script resolved it:
   - `strong` — top candidate clearly wins → just needs a glance-confirm.
   - `ambiguous` — top candidate is contested → needs careful visual scoring.
   - `none` — **zero candidates found.** ⚠️ This tier is never rendered or
     reviewed, so a `SEED` gap here = silent data loss, not a flag. See
     "Known traps".
2. **Rendering + montage** (`render.py`, `montage.py`) — render both glyphs via
   `glyphsvg` → SVG → `sips` → PNG, and tile them into confidence-shaped review
   sheets at the vision budget (≤1.15 MP, ≤1568 px so Claude never downscales).
   Style is **Rounded** (closest to SF — Android must ship `MaterialSymbolsRounded`).
   `montage.py` stamps each icon with a stable `#id` in `build/manifest.json`.
3. **Visual scoring** — a Claude vision pass reads the sheets and emits a tiny
   `build/batches/<batch>.txt` (one line: `id score [pick-index|material] [| note]`),
   scoring visual similarity 0–100. Two-model split (see `agents/*_GUIDE.md`):
   Sonnet/low-effort runs `strong`; Opus/medium runs `ambiguous` + Sonnet's
   `< 80` deferrals.
4. **Merge** (`merge_decisions.py`) — validates every pick against the
   renderable Material set and folds it into `decisions.jsonl` (the canonical
   store, one JSON object per SF name).
5. **Finalize** (`finalize.py`) — reads `decisions.jsonl`, writes
   `out/sf_to_material.json`, and auto-invokes `review_bands.py` to emit the review.

```
gen_candidates → montage (+build/manifest.json) → [vision scoring → build/batches/*.txt]
   → merge_decisions → decisions/decisions.jsonl → finalize → out/sf_to_material.json + out/review/
```

---

## Files

### Pipeline (tracked)
| file | role |
|---|---|
| `render.py` | glyphsvg→SVG→PNG helpers, `load_font` |
| `gen_candidates.py` | tag/SEED candidate generation + tiering; `--validate` checks recall |
| `montage.py` | renders review sheets + `build/manifest.json` |
| `merge_decisions.py` | validates picks, owns `decisions.jsonl` |
| `finalize.py` | emits `out/sf_to_material.json` and triggers the band split |
| `review_bands.py` | renders the review as `out/review/<band>.html` by score |
| `compare_overrides.py` | renders SF vs current vs proposed for manual re-scoring |
| `apply_overrides.py` | applies name-keyed manual overrides (idempotent) |
| `targets.py` | the icon sets a run maps to (`--target=material`, the default, or `fluent`) and their file locations |
| `agents/SONNET_GUIDE.md`, `agents/OPUS_GUIDE.md` | per-model scoring instructions |
| `agents/FLUENT_GUIDE.md` | scoring instructions for the Fluent fill-in table |

### Data
| path | tracked? | role |
|---|---|---|
| `decisions/decisions.jsonl` | **yes — source of truth** | canonical map, one obj/SF name |
| `decisions/*.txt` | **yes** | scoring inputs / provenance |
| `out/sf_to_material.json` | **yes — deliverable** | the published mapping |
| `build/svg/`, `build/png/`, `build/sheets/` | no (generated) | rendered glyphs + montages |
| `out/review/` | no (generated) | human review views, split by score band |
| `build/manifest.json`, `build/candidates_big.json` | no (transient) | per-batch scratch |
| `build/batches/` | no (generated) | agent scoring text files |
| `build/sf_names_all.txt` | no (regenerable) | sorted SF name list — `sort ../glyphsvg/sfmap/names_7.2.txt > build/sf_names_all.txt` |
| `decisions/fluent_decisions.jsonl` | **yes** | Fluent fill-in decisions, one obj/SF name |
| `out/sf_to_fluent.json` | **yes - deliverable** | Fluent icons for SF names Material cannot cover |
| `out/review-fluent/` | no (generated) | Fluent review views, split by score band |
| `build/fluent_manifest.json` | no (transient) | Fluent per-batch scratch |
| `build/fluent-meta/` | no (downloaded) | Fluent keywords (`assets/*/metadata.json`), see below |

`sf_to_material.json` shape:
```json
{ "_meta": { ... },
  "map": { "<sf-name>": { "material": "<name>", "fill": true, "weight": 100,
                          "score": 0-100, "alternatives": [...], "note": "" } } }
```
Names with no Material equivalent are omitted from `map` (they live in
`decisions.jsonl` as `material:null`). The two **variation axes are emitted only
when non-default**, so a plain row has neither:
- `fill:true` ⇒ set Material's FILL axis to 1 (same name, filled) — used for
  `.fill` SF variants, and forced on for solid non-`.fill` SF glyphs (e.g.
  `applepencil` → filled `stylus`). Omitted (not `false`) otherwise.
- `weight:<100-700>` ⇒ set Material's `wght` axis; a thinner stroke (e.g. 100)
  matches SF's lighter glyphs like `applepencil`/`appletvremote`. Omitted when
  regular (400).

---

## Common tasks

**Regenerate the deliverable + all review views** (after any change to
`decisions.jsonl`):
```bash
python3 finalize.py        # writes out/sf_to_material.json + out/review/<band>.html
open out/review/index.html # browse by confidence band
```

**Score a new batch of SF names:**
```bash
python3 montage.py batch_names.txt --prefix=bNN   # build sheets + build/manifest.json
# ...vision pass writes build/batches/bNN.txt...
python3 merge_decisions.py build/batches/bNN.txt --tier=ambiguous
python3 finalize.py
```

**Check candidate recall after editing `SEED`** (keep it from regressing):
```bash
python3 gen_candidates.py --validate
```

**Manually override a match you spotted is wrong** (the "I found a better one"
workflow — works anywhere in the finished map, including high-confidence picks):
```bash
# 1. list proposals to eyeball:  <sf>  <cand1> [cand2 ...]
$EDITOR decisions/override_proposals.txt
python3 compare_overrides.py decisions/override_proposals.txt --prefix=ov
#    -> build/sheets/ov_NN.png : SF (blue) | current (gray) | proposed (green)

# 2. record final picks:  <sf>  <material>[.fill][@<weight>]  <score>  [| note]
#    (append @100..@700 to pin the wght axis; append .fill to force FILL on
#     even when the SF name has no .fill suffix, e.g. applepencil stylus.fill@100)
$EDITOR decisions/overrides.txt
python3 apply_overrides.py decisions/overrides.txt
python3 finalize.py
```
`override_proposals.txt` is a per-batch scratchpad (overwrite it each round).
`overrides.txt` is the durable, idempotent ledger — **append**, one line per SF
name (edit in place to change your mind; don't add a duplicate line). Score is
re-judged *visual* similarity; a lower visual score is fine for a stronger
*conceptual* match — say so in the note. The displaced pick is preserved as
`alternatives[0]` for audit.

**Fluent fill-ins for SF names Material cannot cover.** Microsoft's Fluent
System Icons (MIT) cover part of the SF names whose best Material match scores
below 60. The same scripts run with `--target=fluent`; the Material store and
deliverable are never touched. Fluent rows look like
`{ "fluent": "<base name>", "filled": true, "score": ..., "alternatives": [...], "note": "" }`
(base names from the Resizable family; `filled` selects Fluent's filled face;
there is no weight axis). A name the Material map covers (a row scored 60 or
more) is left out of `sf_to_fluent.json`, so a runtime draws Material first and
Fluent only where Material has nothing.
```bash
# once: Fluent's keywords (only the metadata files of the repository)
git clone --depth 1 --filter=blob:none --no-checkout \
    https://github.com/microsoft/fluentui-system-icons.git build/fluent-meta
git -C build/fluent-meta sparse-checkout set --no-cone '/assets/*/metadata.json'
git -C build/fluent-meta checkout

python3 montage.py names.txt --target=fluent --prefix=fluNN   # 5 candidates per icon
# ...vision pass (agents/FLUENT_GUIDE.md) writes build/batches/fluNN.txt;
#    every icon needs a line, there is no provisional score...
python3 merge_decisions.py build/batches/fluNN.txt --target=fluent
python3 finalize.py --target=fluent   # out/sf_to_fluent.json + out/review-fluent/
```
Second pass: scorers end a note with `kw: <words>` when they think Fluent has a
better drawing under other words. Feed those lines back as `<sf> | kw: <words>`
in a names file: `montage.py` shows the current pick as candidate 0 and the
best new candidates for the SF name plus those words after it.

Name-keyed corrections go in `decisions/fluent_overrides.txt` (the same line
format as `overrides.txt`, with a Fluent base name; `.fill`/`.nofill` pick the
face, there is no `@weight`):
```bash
python3 apply_overrides.py decisions/fluent_overrides.txt --target=fluent
python3 finalize.py --target=fluent
```
An SF name with `fill` anywhere in it (`rectangle.fill.badge.minus`) is scored
against Fluent's filled face; the Material map keeps its original rule (a
`.fill` suffix).

**Prerequisites for mixing Material and Fluent in one UI.** Both tables hold
per-symbol choices only: the icon name, the filled face, and for Material the
`wght` axis where a lighter stroke matches SF better. No row carries a stroke
or size correction for Fluent, because the gap between the sets is the same for
every glyph; an integrator that draws Fluent fill-ins beside Material icons
applies two set-wide rules itself:
- **Stroke weight.** Measured with `weight_calib.py`'s stroke metric
  (2 x ink area / perimeter, glyphs scaled to the same size) on close outline
  matches: Fluent regular draws at about 0.87 of SF regular's stroke (median of
  90 rows scored 80 or more; quartiles 0.78-1.05), Material at weight 400 at
  about 1.03, Material at 300 at about 0.81. Beside Material 400, Fluent looks
  about 15% lighter: thicken Fluent strokes by about 18% (an outline of about
  9% of the stroke width on each side) or draw the Material icons lighter.
- **Size.** Every glyph here is compared cropped to its ink box, so the tables
  record no size offset. Each set pads its glyphs differently inside its design
  grid, so scale Fluent fill-ins to the ink size of the Material icons around
  them (or by one measured per-set factor) rather than by point size alone.

Scores below 60 mean "no stand-in": a runtime draws nothing rather than a glyph
that says something else. A badge that changes the message (forbidden or a
slash, plus, minus, xmark) is part of the meaning, so a glyph without it scores
below 60 in both tables; an informational badge (clock, checkmark, question
mark) may be missing at 60-62.

---

## Known traps

- **`tier:none` is trusted blind.** It's the only tier never rendered or
  reviewed. If `gen_candidates.SEED` lacks an entry for an SF stem that isn't
  also a Material tag/name word, the icon gets zero candidates and is silently
  dropped (e.g. `hifispeaker` → should be `speaker`). Before a final ship, route
  every non-digit / non-letter / non-currency `none` through review. The
  `no-match` band in `out/review/` lists them with any rejected candidates.
- **Never hand-edit `decisions.jsonl`.** Use `merge_decisions.py` /
  `apply_overrides.py`; they validate against the renderable set and keep it
  sorted and idempotent.
- **Don't read too many sheets in one vision turn.** ~200 KB PNGs add up; >~3
  per turn can trip the 32 MB request limit.
- **Effort ≠ perception.** Reasoning effort buys deliberation, not sharper
  vision; the perceptual ceiling is fixed by model + image fidelity. Tier-match
  effort; change the model to raise the ceiling.
