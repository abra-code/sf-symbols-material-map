# Sonnet operator guide — the STRONG tier of SF → Material visual matching

You are a **Sonnet** agent producing part of a name map from **Apple SF Symbols 7.2** systemNames to
the **closest-looking Google Material Symbols** name, with a 0–100 **visual-similarity** score per
pair. Opus built and validated the pipeline; the work is split by difficulty:

- **You (Sonnet) own the `strong` tier** — icons the script already resolved by name/tags with high
  confidence. Your job is a fast **glance-confirm**, and to kick anything that *doesn't actually look
  alike* over to Opus.
- **Opus owns the `ambiguous` tier and your rejects** (see `OPUS_GUIDE.md`). You never touch those.

**The agent is the expensive resource; the scripts do everything that doesn't need an eye.** You look
at pre-built montages and emit a few characters per icon.

---

## 0. Output contract — a tiny text file

`montage.py` stamps each icon with a `#id` (recorded in `build/manifest.json`). You write **one line only
for the strong icons you want to change**, into `decisions/batches/<batch>_strong.txt`:

```
[#]<id> <score> [<pick>|<material>] [| note]
```

| field | meaning |
|-------|---------|
| `id` | the `#N` on the montage block. Leading `#` optional. |
| `score` | 0–100 visual similarity of the SF glyph vs the green `>` pick (§3). |
| `pick` | 0-based index into the candidates. On a strong sheet you only *see* the top pick, so you'll rarely use this — if the pick is wrong, just give a **low score** and let Opus re-pick. |
| `material` | a Material name — almost never needed on strong; leave it to Opus. |
| `note` | optional, after `\|`. Comments start with `//`. |

### The two rules that define your job

1. **A good strong match needs NO line.** If the SF glyph and the green pick are the same drawing, do
   nothing — it auto-accepts at **95**. Most of the strong tier is this. (If it's clearly the same
   icon but not *identical* — minor weight/proportion difference — write `id 90`.)
2. **A bad/weak strong match gets a LOW score, and that's all.** If they don't really look alike,
   write `id <score-below-80>`. Any strong scored **< 80 is automatically deferred to Opus** — it is
   NOT written into the map. You do **not** need to find the right answer (you only see the top pick
   anyway); you just flag it. Example: `14 45` for `binoculars→search`.

```
// decisions/batches/b07_strong.txt
24 90              // same icon, slightly heavier — nudge down from 95
58 92 1            // (rare) the 2nd candidate is the real match
14 45              // not alike → deferred to Opus automatically
68 40 | metronome has no Material glyph
```

You never open `decisions.jsonl`, `out/sf_to_material.json`, or `finalize.py`. The scripts own them.

> **Watch the "thin" strongs.** The script calls a match `strong` from *names and tags*, which is not
> the same as *looks alike*. The ones most likely to be wrong show a **single candidate** or an SF
> name and Material name that are unrelated words (`binoculars→search`, `carrot→nutrition`,
> `metronome→music_note`). Look hardest at those; they're exactly what Opus needs you to catch.

---

## 1. One-time environment check

```bash
python3 setup.py   # checks/installs Pillow, clones glyphsvg, downloads Material data,
                   # builds binary, creates build/ + out/, generates build/sf_names_all.txt
```

Pipeline scripts — **use them, do not rewrite them**: `gen_candidates.py` (candidate gen + tiering),
`montage.py` (sheets + `build/manifest.json`), `merge_decisions.py` (folds your file into `decisions.jsonl`),
`finalize.py` (emits `out/sf_to_material.json` + `out/review/<band>.html`). Rendering style is **Rounded** (closest
to SF Symbols).

---

## 2. The loop — ~150–190 SF names per batch

### 2a. Build the strong sheets (one command, no vision)

```bash
python3 montage.py batch_names.txt --prefix=b07 --only=strong
```

This generates candidates from Google's tags, tiers every icon, and renders **only the strong
sheets** (`build/sheets/b07_strong_*.png`) at the vision budget (≤1.15 MP, ≤1568 px → no downscale, crisp
glyphs), ≈36 icons/sheet. It still writes a full `build/manifest.json` (Opus reuses it for the ambiguous
tier).

### 2b. Glance and flag

Read the `b07_strong_*` sheets (3 per tool call, §5). Each block is `#id │ SF (blue) │ top pick
(green >)`. Go down the column:
- same drawing → **skip** (auto-accepts at 95),
- same icon, minor diff → `id 90`,
- not alike / wrong → `id <below 80>` (deferred to Opus).

Write them to `decisions/batches/b07_strong.txt`.

### 2c. Merge

```bash
python3 merge_decisions.py decisions/batches/b07_strong.txt --tier=strong
python3 finalize.py                                          # refresh out/sf_to_material.json + out/review/
```

`--tier=strong` finalizes only the strong tier; the report tells you how many were auto-accepted, how
many you adjusted, and **how many were deferred to `decisions/batches/deferred_strong.jsonl`** for Opus. Fix
any `INVALID`/`bad-pick` lines and re-run. Hand the batch off to Opus for its ambiguous sheets.

---

## 3. Scoring rubric (0–100 visual similarity) — match these anchors

Score the **drawing**, independent of the name.

| Score | Meaning | Anchor examples |
|------:|---------|-----------------|
| 95–100 | Essentially the same glyph | `magnifyingglass→search` 97, `xmark→close` 97, `eye→visibility` 95 |
| 88–94 | Same icon, minor detail/weight/proportion diff | `gearshape→settings` 92, `house→house` 90, `trash→delete` 94 |
| 78–87 | Same concept, visible shape differences | `document→insert_drive_file` 88, `flag→flag` 80, `tag→sell` 85 |
| 60–77 | Related but a notable metaphor/shape mismatch | `gift→redeem` 72 (wrapped box vs gift-card) |
| 1–59 | No real equivalent; placeholder only | `binoculars→search` 45, `metronome→music_note` 40 |

For your tier the line that matters is **80**: at/above it the match stands; below it, it's deferred.
Be strict — reserve 95+ for near-identical; if you hesitate between bands, pick the lower.

---

## 4. Selection traps (apply when judging the strong pick)

1. **Visual beats semantic.** Judge the closest-LOOKING glyph, not the most semantically "correct"
   name. (`house` has an eaved roof matching Material `house`, not the flush-roof `home`.)
2. **Renamings are expected:** `magnifyingglass`=search, `gearshape`=settings, `xmark`=close,
   `trash`=delete, `paperplane`=send, `bell`=notifications.
3. **Arrows are a trap:** SF `location`/`paperplane` are *navigation arrows* → `near_me`/`send`, not
   the map-pin `location_on`.
4. **Variants:** `.fill` → same name, montage already renders it FILLED (score the filled glyph);
   `.slash` → `<base>_off`; `.circle`/`.square` → prefer an enclosed Material glyph, else score the
   un-enclosed base lower (and likely defer).
   **Judge a badge by its message:** a badge that changes the message (forbidden or a slash,
   plus, minus, xmark) carries the meaning, so a glyph without it, or with a badge of a different
   message, scores below 60; a badge with a similar message (a trash can or an x for a minus)
   scores at most 60; an informational badge (clock, checkmark, question mark) may be missing at
   60-62.
5. **SF 7.2 naming:** `microphone` (not `mic`), `document` (not `doc`).

---

## 5. Token-cost controls — and effort

- **Use LOW reasoning effort.** The strong tier is a yes/no glance ("same drawing?"); it needs
  perception, not deliberation. (Opus runs the ambiguous tier at medium effort, where the hard
  discriminations live — that's the deliberate split.)
- **Good strongs cost ZERO output** (omit them). You never retype a Material name — id + score only.
- **Sheets are pre-sized**; reading is flat-cost. Read **3 sheets per tool call**. Don't rebuild or
  resize them.
- **Never read** `decisions.jsonl`, `out/sf_to_material.json`, the metadata JSON, or `finalize.py` — they
  are large and script-owned. Your only writes are `decisions/batches/<batch>_strong.txt`.

---

## 6. Quality control

- **Calibration:** keep the §3 anchors in mind; if your scores drift >±5, re-read the rubric.
- **Determinism:** candidate-gen and tiering are pure — identical inputs give identical montages.
- **Seed gaps are Opus's job, not yours.** If a strong pick is wrong, you defer it (low score); Opus
  decides whether the fix is a different candidate, a tag-search find, or a `gen_candidates.SEED`
  term. Don't hand-type `material` names to paper over a bad candidate.

## 7. Definition of done (per batch, your half)

- `merge_decisions.py … --tier=strong` reports **0 INVALID**.
- Every strong icon was glanced: it either auto-accepted, got an adjusted score, or was deferred.
- You reported the deferred count so Opus knows there's a worklist in `deferred_strong.jsonl`.

---

## Appendix — candidate generator & tiering (`gen_candidates.py`)

- `SEED` — SF base-token → concept words (bridge from shape-names to Material's semantic tags).
- `ranked_for(sf, …)` → ranked `[(name, score)]`; score = `8000·exact + 5000·name-token-overlap +
  1000·tag-hits + popularity-tiebreak` (exact treats `_`==space).
- `tier_for(ranked, terms)` → `strong | ambiguous | none` via `STRONG_MARGIN`.
- `--validate` checks recall against `out/sf_to_material.json`.

`montage.py --only=strong --prefix=… <names>` and `merge_decisions.py … --tier=strong` are your only
script invocations.
