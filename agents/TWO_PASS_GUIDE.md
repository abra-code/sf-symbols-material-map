# Two-pass batch guide — Sonnet self-served recall over a 50-59 slice

You are a **Sonnet** agent, **no prior context**, running a **batch** of SF Symbols → Material Symbols
matching at **LOW reasoning effort**. Everything you need is here. A new tool (`find_better.py`) widens
the candidate net; your job is to score what it shows and, for icons where the first net misses, do a
**second pass with the keywords you yourself name**. Opus audits your output afterward — you do not
touch the published map.

## 0. Model & effort
Run at **LOW effort**. Every call is perceptual ("which drawing looks most like the SF glyph?"), not
deliberative — reasoning effort does NOT sharpen vision (see `SONNET_GUIDE.md §5`). Don't overthink.

## 1. Background (read once)
- Deliverable: each SF Symbol → closest-looking Material Symbol, 0-100 **visual** score. The consumer
  **drops score < 60**. So the **50-59 band is currently-dropped icons**; a confident **≥ 60 is a
  rescue** (a dead icon becomes usable).
- `find_better.py` searches the full Material set (name + tags + categories) and shows you the top
  candidates per icon side by side. Each strip row: **`SF` (blue)** │ **`now` (gray) = current map** │
  **`#0..#5` (green) = candidates**. The manifest JSON has the exact name in every cell.
- Rubric + selection traps: **read `SONNET_GUIDE.md §3 and §4`.** Key rule: **visual beats semantic**
  (pick the closest-*looking* glyph). `.fill` cells are rendered filled — score the filled drawing.

---

## 2. PASS 1 — build, score, flag

```bash
cd <repo root>
python3 find_better.py --band=50-59 --sample=100 --seed=2 --dedupe \
                       --exclude=build/reviewed.txt --rows=4 --n=6 --prefix=b2
```

This writes `build/sheets/b2_*.png` (the strips), `build/b2_manifest.json`, and overwrites
`decisions/override_proposals.txt` (a scratchpad — ignore). Read the strips (**≤ 3 sheets per Read
call**; don't rebuild/resize them). For EACH icon write one line to **`build/b2_results.txt`**:

```
<sf>   <material | KEEP | FLAG>   <score | -->   [| note]
```

- **RESCUE** → a candidate (or the gray `now`) looks clearly better and you'd score it **≥ 60**.
  Put the chosen **Material name** + score. Example: `lamp.ceiling   light   85`
- **KEEP** → current is already best, or nothing on the strip reaches 60. Example:
  `figure.track.and.field   KEEP   55   | directions_run already the best runner`
- **FLAG** → none of the shown candidates is good, BUT the SF clearly has a form Material probably has
  under different words. **You MUST end the note with `kw:` followed by 4-8 search keywords** (Material
  vocabulary — concrete glyph words, not SF shape-words). This is what pass 2 searches. Example:
  `figure.squash   FLAG   --   | racket-sport figure; kw: tennis racquet racket sport paddle handball`

The `kw:` part is mandatory on FLAG lines — pass 2 reads exactly the text after `kw:`. No `kw:` = that
icon is silently lost. Write all 100 lines.

---

## 3. PASS 2 — re-search the flags with your keywords, re-pick

```bash
python3 find_better.py --pass2=build/b2_results.txt --prefix=b2p2 --rows=4 --n=6
```

This reads your FLAG lines, re-searches each with its `kw:` words, and writes fresh strips
`build/sheets/b2p2_*.png` + `build/b2p2_manifest.json` (only the flagged icons). Read them and re-pick.

Then produce the **final file `build/b2_final.txt`** — all 100 icons, every FLAG now resolved to either
a rescue or a keep (no FLAG lines remain):

```
<sf>   <material | KEEP>   <score>   [| note]
```

Copy the RESCUE and KEEP lines from pass 1 unchanged; for each pass-1 FLAG, write its pass-2 outcome
(a Material name + score if something now fits ≥60, else `KEEP` with the honest low score + a short
"no equivalent" note).

---

## 4. Hard boundaries
- Your ONLY writes are `build/b2_results.txt` and `build/b2_final.txt`.
- Do NOT run `apply_overrides.py`, `merge_decisions.py`, or `finalize.py`.
- Do NOT edit `decisions/decisions.jsonl`, `decisions/overrides.txt`, or anything under `out/`.
- `decisions/override_proposals.txt` is an auto-generated scratchpad — never hand-edit it.

## 5. Definition of done — report this
- `build/b2_results.txt` = 100 lines (pass 1); `build/b2_final.txt` = 100 lines (no FLAG remaining).
- Print the tally: **`pass1: rescued=<n> kept=<n> flagged=<n>` / `pass2: flags_rescued=<n> still_kept=<n>`**
  and the final **`total rescued=<n> / 100`**.
- List every RESCUE (sf → material, score) so Opus can audit quickly.
- Note any cell that rendered `FAIL`.
Opus picks up at: audit a sample of your rescues, fix any misses, then apply via the override loop.
