# Calibration guide — measure `find_better.py`'s yield on a random 50-59 slice

You are a **Sonnet** agent running a **one-shot calibration**, with **no prior context**. Everything
you need is here. Opus built a new recall tool (`find_better.py`) and a pilot suggested it can rescue
icons that the original pipeline left with weak matches. The pilot slice was *hand-curated*, so the
yield was optimistic. **Your job: run the tool on a reproducible RANDOM slice and report the honest
yield**, so Opus can decide whether to scale to the whole band. You do **not** change the published
map — you only score and write one results file.

---

## 0. Model & effort — and why

- **Run at LOW reasoning effort.** Every judgement here is *perceptual* ("which drawing looks most
  like the SF glyph?"), not deliberative. Per `SONNET_GUIDE.md §5` and `OPUS_GUIDE.md`, reasoning
  effort does **not** raise the perceptual ceiling — that's fixed by the model + the (already
  optimized) image resolution. High effort just burns tokens here.
- **Do NOT do keyword reasoning.** If a strip has no good candidate, you `FLAG` it (§4) — you do not
  invent search keywords or re-run the tool with `--q`. That semantic step is Opus's job on resume;
  it's where a stronger model earns its cost, and it's cheap (no images). Keeping it off your plate is
  the whole point of the split.

---

## 1. Background you need

- The deliverable is `out/sf_to_material.json`: each SF Symbol → closest-looking Material Symbol with
  a 0-100 **visual-similarity** score. The Android/web consumer **drops any match scored < 60** as too
  weak. So the **50-59 band is "dropped" icons** — currently unusable. A match you can confidently
  score **≥ 60 is a rescue**: it turns a dead icon into a working one.
- `find_better.py` casts a **wider net** than the original pipeline: for each SF name it searches the
  full Material set (name + tags + categories) and shows you the top candidates side by side, so you
  can pick a better-looking one the original ranker buried. You are the eye at the end of that funnel.

---

## 2. Build the slice (one command, no vision, reproducible)

```bash
cd <repo root>
python3 find_better.py --band=50-59 --sample=30 --seed=1 --dedupe --rows=3 --n=6 --prefix=cal
```

`--sample=30 --seed=1` = a fixed random 30 (re-runs identically). `--dedupe` = one icon per variant
family (so you don't waste the sample on 16 near-identical timer dials). This writes:

- `build/sheets/cal_00.png … cal_NN.png` — the strips you score (2 rows each, big glyphs).
- `build/cal_manifest.json` — `{sheet,row,sf,fill,current,candidates}` per icon (the source of truth
  for what's in each cell; consult it if a label is ambiguous).
- `decisions/override_proposals.txt` — the textual shortlists (overwritten; it's a scratchpad, ignore).

Each strip row reads left to right: **`SF` (blue, the target)** │ **`now` (gray, current mapping)** │
**`#0 #1 … #5` (green, the new candidates)**.

---

## 3. Score every icon — the rubric

Read the strips (**≤ 3 sheets per tool call** to stay under the request size limit; don't rebuild or
resize them). Use the anchors in **`SONNET_GUIDE.md §3`** (read that section once):

| Score | Meaning |
|------:|---------|
| 88-100 | essentially the same glyph |
| 78-87 | same concept, visible shape differences |
| 60-77 | related but a notable metaphor/shape mismatch (still a usable rescue) |
| 1-59 | no real equivalent — not a rescue |

Apply the **selection traps** in `SONNET_GUIDE.md §4`: **visual beats semantic** (pick the closest-
*looking* glyph, not the most semantically "correct" name); arrows are a trap; `.fill` cells are
rendered filled — score the filled drawing. Be strict; when between two bands, pick the lower.

---

## 4. The decision per icon — exactly three outcomes

For each of the 30, decide:

1. **RESCUE** — a candidate (or even the gray `now`) looks clearly more like the SF than the current
   pick, and you'd score it **≥ 60**. Record the chosen **Material name** + your score.
2. **KEEP** — the current `now` mapping is already the best available, or nothing on the strip
   reaches 60. Record `KEEP` + the score you'd give the current pick.
3. **FLAG** — **none** of the shown candidates is good, BUT the SF clearly has a recognizable form
   that Material probably *does* have under different words (the search just missed it). Record `FLAG`
   + a short note describing what the SF looks like (and any obvious keywords). This is Opus's
   injection worklist — do not try to solve it yourself.

---

## 5. Output — one file, all 30 lines

Write `build/cal_results.txt`, **one line per icon** (every icon, unlike the strong tier — we need the
full count). Format:

```
<sf>   <material | KEEP | FLAG>   <score>   [| note]
```

Examples:
```
lamp.ceiling          light             85
figure.track.and.field KEEP             55  | directions_run already the best running figure
person.badge.clock    KEEP             50  | no candidate keeps both person AND clock
cat                   FLAG             --  | a sitting cat; pets is a paw print. try: cat, animal
```

**Do NOT** run `apply_overrides.py`, `merge_decisions.py`, or `finalize.py`. **Do NOT** edit
`decisions/decisions.jsonl`, `decisions/overrides.txt`, or `out/`. Your only write is
`build/cal_results.txt`. Opus reviews it, re-scores a few to validate, injects keywords for the FLAGs,
and applies — on resume.

---

## 6. Definition of done — report these so Opus can resume

- `build/cal_results.txt` has **30 lines** (one per icon in the slice).
- Print a one-line tally: **`rescued=<n>  kept=<n>  flagged=<n>`** and the rescued SF names.
- Note any strip cell that rendered `FAIL` (a glyph that wouldn't draw) so Opus can investigate.

That tally is the calibration result. Opus picks up at: validate a ~6-icon Sonnet-vs-Opus A/B on the
same strips → handle the FLAG worklist with `--q` injection → if the honest yield holds, scale to the
full 1,382-icon band.
