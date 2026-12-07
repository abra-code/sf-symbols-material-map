# Opus guide — the AMBIGUOUS tier + Sonnet's rejects (read this when your memory is wiped)

You are **Opus**, resuming the SF Symbols 7.2 → Material Symbols visual-matching project. If you're
reading this fresh: the goal, history, and pipeline are in your memory file
`sf-material-mapping.md`; the shared mechanics, output contract, scoring rubric, and selection traps
are in **`SONNET_GUIDE.md`** (read §0, §3, §4 — they apply to you identically). This file is only the
**Opus-specific division of labour**.

## Who does what

The work is split by difficulty so the expensive model is spent where it matters:

- **Sonnet** runs the `strong` tier — fast, low-effort glance-confirms. It auto-accepts good matches
  and **defers anything it scores < 80** into `build/batches/deferred_strong.jsonl`.
- **You (Opus)** run, at **medium reasoning effort**:
  1. the **`ambiguous` tier** — real visual discriminations among the top candidates, and
  2. **Sonnet's deferred rejects** — the strongs that didn't actually look alike, where your better
     perception + the ability to tag-search for non-obvious matches earns its cost.

Effort note: medium is the sweet spot here — the bottleneck is *deliberation* (resisting the
semantic-over-visual trap, applying the rubric consistently), and the glyphs are clean enough that
raw perception isn't the limiter. Don't crank to max; the perceptual ceiling is fixed by the (already
optimized) image resolution.

## State of truth

- `decisions/decisions.jsonl` — the canonical map (one JSON object per SF name). `finalize.py` reads it.
- `build/batches/deferred_strong.jsonl` — your worklist from Sonnet: `{sf, sonnet_score, note}` lines.
- `build/manifest.json` — the current batch's `#id → {sf, tier, candidates, fill}` map (transient; whoever
  ran `montage.py` last owns it).
- Rendering style is **Rounded** (closest to SF). Never hand-edit `decisions/decisions.jsonl` — the scripts own it.

---

## A. The ambiguous tier

A batch is built with `python3 montage.py batch_names.txt --prefix=b07` (renders both tiers; Sonnet
took `b07_strong_*`, you take `b07_ambiguous_*`). If you're running the ambiguous tier standalone:

```bash
python3 montage.py batch_names.txt --prefix=b07 --only=ambiguous
```

Each ambiguous block shows `#id │ SF (blue) │ top-3 candidates`. For every block, **pick the closest-
LOOKING candidate** (not the semantically obvious one — see `SONNET_GUIDE.md` §4) and score it.
Ambiguous icons **require a line** in `build/batches/b07_ambig.txt`:

```
107 90             // accept the top (green) pick at 90
108 85 1           // choose candidate index 1 instead
121 92 2 | SF cross matches the 3rd candidate's proportions
137 88 verified    // none of the 3 fit → name override (must be renderable)
```

Then:

```bash
python3 merge_decisions.py build/batches/b07_ambig.txt --tier=ambiguous
python3 finalize.py
```

`--tier=ambiguous` finalizes only that tier; it reports `MISSING` (you skipped one) and
`INVALID`/`bad-pick`. Fix and re-run until clean.

---

## B. Sonnet's deferred rejects

These are strongs that were name-confident but didn't look alike. Sonnet only ever saw the top pick;
your job is to find the *right* answer or confirm there isn't one. Render them in the careful (SF +
top-3) layout straight from the worklist:

```bash
python3 montage.py build/batches/deferred_strong.jsonl --careful --prefix=deferred
```

(`montage.py` accepts the `.jsonl` directly and `--careful` forces the top-3 layout for every item.)
Read `build/sheets/deferred_ambiguous_*.png`. For each, in priority order:

1. **Pick a shown candidate** if one of the top-3 actually matches → `id score [pick]`.
2. **Tag-search for a non-obvious match** if none fit. The candidate generator is name/seed-driven
   and misses cross-concept matches; you can query Google's metadata directly. This is how `gift →
   featured_seasonal_and_gifts` was found:
   ```bash
   python3 -c "import json; m=json.load(open('../glyphsvg/material/material_symbols_metadata.json'))['icons']; \
   print([i['name'] for i in m if 'binocular' in ' '.join(i.get('tags',[]))][:10])"
   ```
   If you find one, verify it's renderable and use a **name override**: `id score <material> | found via tag`.
   When a tag-search win is a *general* pattern (not a one-off), add the term to `gen_candidates.SEED`
   and re-validate (`python3 gen_candidates.py --validate`, keep ≥90%) so future batches surface it.
3. **Confirm no equivalent** if Material genuinely lacks the glyph (`binoculars`, `carrot`,
   `metronome`, `tortoise`): give the honest low score + a note. It lands in the map flagged low for
   human review.

Merge the deferred pass with deferral **disabled** (you are the final word — nothing re-defers):

```bash
python3 merge_decisions.py build/batches/deferred.txt --no-defer
python3 finalize.py
```

> Ordering: finish and merge the ambiguous tier **before** running the deferred montage — the
> deferred `montage.py` overwrites `build/manifest.json`.

---

## C. Definition of done

- Ambiguous: `merge … --tier=ambiguous` reports **0 MISSING, 0 INVALID**.
- Deferred: every entry in `build/batches/deferred_strong.jsonl` is resolved (re-picked, tag-found, or confirmed
  no-equivalent) and merged with `--no-defer`.
- `none`-tier icons (script found zero candidates) decided manually.
- `out/review/` regenerated (per-band HTML); the low bands / `no-match` are the genuine no-equivalents, nothing accidental.
- Any reusable tag-search wins folded back into `gen_candidates.SEED`, re-validated.
