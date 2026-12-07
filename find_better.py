#!/usr/bin/env python3
"""Recall booster: a broad textual bubble that widens the shortlist the vision
pass gets to choose from.

WHY THIS EXISTS
gen_candidates.py caps each icon at MAX_CANDS=5 and scores a query term that
overlaps a *name* token (+5000) far above one that only appears in *tags*
(+1000). So a good cross-vocabulary match whose NAME shares nothing with the SF
query gets buried before the vision pass ever sees it -- e.g. for
`rectangle.split.3x1`, every `*_split` name scores ~6000 while `view_column`
(only *tagged* "split") scores ~1000 and never reaches the top-5 strip. The fix
is not a smarter ranker (ICEdit's filter_names also ranks name-word matches
first); it is a WIDER N plus letting the picture decide.

So this borrows ICEdit's filter_names ranking (search name+tags+categories,
OR-logic over query terms, full-word-name matches first) but:
  * searches the FULL renderable set, ungated by SEED;
  * returns a wide N (default 8), not 5;
  * feeds the EXISTING override loop (override_proposals.txt -> compare /
    strip -> overrides.txt -> apply_overrides) rather than replacing
    gen_candidates.

AI AT THE EDGES
The query is built mechanically (SF tokens + SEED expansion), but a poor
shape-description still buries the answer (no SEED bridges "split" -> "column").
Inject better keywords with --q to fix those -- that is the front-end judgement
call. The back-end pick stays a visual-similarity judgement over the strip.

USAGE
  # inspect one SF's broad shortlist; optionally inject keywords:
  python3 find_better.py "rectangle.split.3x1" [--n=12] [--q="column vertical panes"]

  # build a pilot batch from a score band: writes a proposals file + wide
  # candidate strips (build/sheets/<prefix>_NN.png) + a manifest for scoring:
  python3 find_better.py --band=50-59 [--limit=30] [--n=8] [--prefix=fb]

  # reproducible RANDOM slice for an honest yield calibration (see
  # agents/CALIBRATION_GUIDE.md); --dedupe keeps one icon per variant family,
  # --exclude skips SF names already reviewed (a flat name list):
  python3 find_better.py --band=50-59 --sample=100 --seed=2 --dedupe \
                         --exclude=build/reviewed.txt --rows=4 --n=6 --prefix=b2

  # curated batch with per-line keyword injection (the AI-at-edges front end):
  python3 find_better.py --names=batch.txt [--n=6] [--rows=2]

  # PASS 2 of the two-pass loop (agents/TWO_PASS_GUIDE.md): re-search the FLAGGED
  # icons from a pass-1 results file using the `kw:` keywords the scorer wrote:
  python3 find_better.py --pass2=build/b2_results.txt --prefix=b2p2 --rows=4 --n=6
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

import render
import gen_candidates as G

STYLE = "Rounded"
DECISIONS = os.path.join(render.ROOT, "decisions", "decisions.jsonl")
PROPOSALS = os.path.join(render.ROOT, "decisions", "override_proposals.txt")


# ---------------------------------------------------------------- index + rank

def load_index():
    """Return (index, pop) over RENDERABLE names.

    index[name] = lowercased "name tags categories" searchable text (a name can
    appear in the metadata more than once with different categories, so tags and
    categories are unioned across all of its entries). pop[name] = popularity,
    used only as a final tiebreak so common glyphs surface above obscure ones.
    """
    p = os.path.join(render.REPO, "material", "material_symbols_metadata.json")
    icons = json.load(open(p))["icons"]
    ok = G.renderable()
    terms = {}
    pop = {}
    for ic in icons:
        n = ic["name"]
        if n not in ok:
            continue
        bag = terms.setdefault(n, set())
        bag.update(t.lower() for t in ic.get("tags", []))
        bag.update(c.lower() for c in ic.get("categories", []))
        pop[n] = max(pop.get(n, 0), ic.get("popularity", 0))
    index = {n: (n.replace("_", " ") + " " + " ".join(sorted(bag))).lower()
             for n, bag in terms.items()}
    # renderable names with no metadata row still searchable by name alone
    for n in ok:
        index.setdefault(n, n.replace("_", " ").lower())
        pop.setdefault(n, 0)
    return index, pop


def build_query(sf, extra=""):
    """Mechanical query for an SF name: concept tokens + SEED expansion, plus any
    --q keywords. Returns a set of single lowercased word-terms."""
    _, concept, _ = G.normalize(sf)
    terms = G.expand(sf, concept)            # already word-split, len>1, lowercased
    for w in extra.lower().split():
        if len(w) > 1:
            terms.add(w)
    return terms


def rank(terms, index, pop, n):
    """filter_names-style ranking. A name matches if ANY term appears in its
    name+tags+categories text. Ordered by, most significant first:
      1. word_rank -- terms equal to a whole word of the NAME (split on '_');
      2. rank      -- distinct terms appearing anywhere in the searchable text;
      3. name_rank -- terms appearing in the name string (vs tags/categories);
      4. popularity (tiebreak).
    Returns the top-n names."""
    scored = []
    for name, hay in index.items():
        hits = sum(1 for t in terms if t in hay)
        if not hits:
            continue
        words = set(name.split("_"))
        word_rank = sum(1 for t in terms if t in words)
        name_rank = sum(1 for t in terms if t in name)
        scored.append((word_rank, hits, name_rank, pop.get(name, 0), name))
    scored.sort(key=lambda x: (-x[0], -x[1], -x[2], -x[3], x[4]))
    return [s[4] for s in scored[:n]]


def shortlist(sf, index, pop, n=8, extra="", exclude=None):
    cands = rank(build_query(sf, extra), index, pop, n + (len(exclude or [])))
    exclude = set(exclude or [])
    return [c for c in cands if c not in exclude][:n]


# ----------------------------------------------------------------- strip sheet

CELL = 150
LABEL_H = 24
PAD = 6
SF_LABEL_W = 150
ROWS_PER_SHEET = 4          # keeps each sheet <= ~1.0 MP at this cell size (use --n<=6)
BLUE, GRAY, GREEN, BLACK = (30, 90, 200), (120, 120, 120), (20, 140, 50), (0, 0, 0)


def _font(sz):
    for p in ("/System/Library/Fonts/SFNSMono.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def _mat_cell(name, fill):
    svg = render.render_material_svg(name, weight=400, fill=(1.0 if fill else 0.0))
    return render.load_on_white(render.svg_to_png(svg), CELL) if svg else None


def _sf_cell(name):
    svg = render.render_sf_svg(name)
    return render.load_on_white(render.svg_to_png(svg), CELL) if svg else None


def build_strips(batch, prefix, rows_per_sheet=ROWS_PER_SHEET):
    """batch: list of (sf, fill, current_or_None, [candidate names]).
    Renders SF | now | cand0..candN per row. Returns a manifest list."""
    font, small = _font(12), _font(11)
    sheets = [batch[i:i + rows_per_sheet] for i in range(0, len(batch), rows_per_sheet)]
    os.makedirs(os.path.join(render.BUILD_DIR, "sheets"), exist_ok=True)
    manifest = []
    for si, sheet in enumerate(sheets):
        ncols = max(len(cands) + (2 if cur else 1) for _, _, cur, cands in sheet)
        W = PAD + SF_LABEL_W + ncols * (CELL + PAD)
        H = PAD + len(sheet) * (CELL + LABEL_H + PAD)
        canvas = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        for ri, (sf, fill, cur, cands) in enumerate(sheet):
            y = PAD + ri * (CELL + LABEL_H + PAD)
            d.text((PAD, y + CELL // 2 - 6), sf[:20], fill=BLACK, font=font)
            cols = [("SF", sf, BLUE, None)]
            if cur:
                cols.append(("now", cur, GRAY, fill))
            for k, c in enumerate(cands):
                cols.append(("#%d" % k, c, GREEN, fill))
            for ci, (tag, name, color, cfill) in enumerate(cols):
                x = PAD + SF_LABEL_W + ci * (CELL + PAD)
                img = _sf_cell(name) if tag == "SF" else _mat_cell(name, cfill)
                if img:
                    canvas.paste(img, (x, y))
                else:
                    d.rectangle([x, y, x + CELL, y + CELL], outline=(220, 0, 0))
                    d.text((x + 4, y + CELL // 2), "FAIL", fill=(220, 0, 0), font=small)
                d.text((x, y + CELL + 3), ("%s %s" % (tag, name))[:20], fill=color, font=small)
            manifest.append({"sheet": si, "row": ri, "sf": sf, "fill": fill,
                             "current": cur, "candidates": cands})
        out = os.path.join(render.BUILD_DIR, "sheets", "%s_%02d.png" % (prefix, si))
        canvas.save(out)
        print("wrote %s  (%d x %d, %.2f MP)" %
              (os.path.relpath(out, render.ROOT), W, H, W * H / 1e6))
    return manifest


# ----------------------------------------------------------------------- modes

def band_bounds(spec):
    lo, _, hi = spec.partition("-")
    return int(lo), int(hi)


def load_store():
    by_sf = {}
    for line in open(DECISIONS):
        line = line.strip()
        if line:
            d = json.loads(line)
            by_sf[d["sf"]] = d
    return by_sf


def _emit(items, header, prefix, n=8, rows_per_sheet=ROWS_PER_SHEET):
    """items: list of (sf, extra_keywords). Builds shortlists, proposals, strips,
    manifest. Current mapping + score come from the decisions store."""
    index, pop = load_index()
    store = load_store()
    batch, prop_lines = [], []
    for sf, extra in items:
        d = store.get(sf, {})
        fill = d.get("fill", sf.endswith(".fill"))
        cur = d.get("material")
        cands = shortlist(sf, index, pop, n=n,
                          extra=extra, exclude=[cur] if cur else [])
        batch.append((sf, fill, cur, cands))
        q = ("  +q:%s" % extra) if extra else ""
        prop_lines.append("%-34s %s   # now=%s score=%s%s"
                          % (sf, " ".join(cands), cur, d.get("score", "?"), q))

    with open(PROPOSALS, "w") as f:
        f.write("# %s\n" % header)
        f.write("# <sf>  <cand0..candN>   # now=<current> score=<old>\n")
        f.write("# manual format:\n")
        f.write("# sf-name        proposed material        # trailing # comments are ignored\n")
        f.write("# use `none` (or `null`) as the material to mark \"no match\"\n")
        f.write("# annotate material names with fill and weight, for example:\n")
        f.write("# lightbulb.fill  lightbulb.fill@light\n\n")
        f.write("\n".join(prop_lines) + "\n")
    print("wrote %s  (%d icons)" % (os.path.relpath(PROPOSALS, render.ROOT), len(items)))

    manifest = build_strips(batch, prefix, rows_per_sheet)
    mpath = os.path.join(render.BUILD_DIR, "%s_manifest.json" % prefix)
    with render.atomic_write(mpath) as f:
        json.dump(manifest, f, indent=2)
    print("wrote %s" % os.path.relpath(mpath, render.ROOT))


def _family(sf):
    """Collapse near-duplicate variants to one key (first two dotted tokens),
    so a random sample doesn't load up on e.g. 16 `NN.arrow.trianglehead.*`."""
    return ".".join(sf.split(".")[:2])


def load_name_set(path):
    """Read a flat list of SF names (first token per non-comment line)."""
    out = set()
    if path and os.path.exists(path):
        for raw in open(path):
            line = raw.split("#", 1)[0].strip()
            if line:
                out.add(line.split()[0])
    return out


def run_band(spec, limit, n, prefix, sample=0, seed=0, dedupe=False,
             exclude=None, rows_per_sheet=ROWS_PER_SHEET):
    lo, hi = band_bounds(spec)
    store = load_store()
    skip = exclude or set()
    pool = sorted(d["sf"] for d in store.values()
                  if d.get("material") and lo <= d.get("score", 0) <= hi
                  and d["sf"] not in skip)
    if dedupe:                       # keep one representative per family
        seen, ded = set(), []
        for sf in pool:
            k = _family(sf)
            if k not in seen:
                seen.add(k); ded.append(sf)
        pool = ded
    if sample:                       # reproducible random slice
        import random
        picked = sorted(random.Random(seed).sample(pool, min(sample, len(pool))))
        header = "find_better.py --band=%s --sample=%d --seed=%d%s" % (
            spec, sample, seed, " --dedupe" if dedupe else "")
    else:
        picked = pool[:limit]
        header = "find_better.py --band=%s --limit=%d" % (spec, limit)
    if skip:
        header += " (excluded %d already-reviewed)" % len(skip)
    _emit([(sf, "") for sf in picked], header, prefix, n, rows_per_sheet)


def run_names(path, prefix, n, rows_per_sheet=ROWS_PER_SHEET):
    """Read a curated batch file. Each line: `sf [| extra query keywords]`.
    The optional `| ...` is the AI-at-edges keyword injection for shape-words
    the mechanical SEED query can't bridge."""
    items = []
    for raw in open(path):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        sf, _, extra = line.partition("|")
        items.append((sf.strip(), extra.strip()))
    _emit(items, "find_better.py --names=%s" % os.path.basename(path), prefix, n,
          rows_per_sheet)


def parse_results(path):
    """Parse a pass-1 results file. Each line:
        <sf>   <material | KEEP | FLAG>   <score | -->   [| note]
    FLAG lines carry pass-2 keywords as `kw: word word ...` at the END of the
    note. Returns list of (sf, verdict, score, note, keywords)."""
    rows = []
    for raw in open(path):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        body, _, note = line.partition("|")
        note = note.strip()
        toks = body.split()
        if len(toks) < 2:
            continue
        sf, verdict = toks[0], toks[1]
        score = toks[2] if len(toks) > 2 else "--"
        kw = ""
        if "kw:" in note:
            kw = note.split("kw:", 1)[1].strip()
        rows.append((sf, verdict, score, note, kw))
    return rows


def run_pass2(results_path, prefix, n, rows_per_sheet=ROWS_PER_SHEET):
    """Second pass: take the FLAGGED icons from a pass-1 results file plus the
    keywords the scorer suggested, re-search with that injection, and render fresh
    strips for a re-pick. This is the cheap stand-in for an Opus injection pass --
    the scorer supplies the bridge words it already named when flagging."""
    flagged = [(sf, kw) for sf, verdict, _, _, kw in parse_results(results_path)
               if verdict.upper() == "FLAG"]
    missing = [sf for sf, kw in flagged if not kw]
    if missing:
        print("  ! %d FLAG lines have no `kw:` keywords (skipped): %s"
              % (len(missing), ", ".join(missing)))
    items = [(sf, kw) for sf, kw in flagged if kw]
    if not items:
        print("no FLAG lines with keywords in %s" % results_path)
        return
    _emit(items, "find_better.py --pass2=%s" % os.path.basename(results_path),
          prefix, n, rows_per_sheet)


def run_single(sf, n, extra):
    index, pop = load_index()
    terms = build_query(sf, extra)
    print("sf:    %s" % sf)
    print("query: %s" % " ".join(sorted(terms)))
    print("top-%d:" % n)
    for i, name in enumerate(rank(terms, index, pop, n)):
        print("  %2d. %-30s pop=%d" % (i, name, pop.get(name, 0)))


if __name__ == "__main__":
    flags = {a.split("=", 1)[0]: (a.split("=", 1)[1] if "=" in a else True)
             for a in sys.argv[1:] if a.startswith("--")}
    pos = [a for a in sys.argv[1:] if not a.startswith("--")]
    n = int(flags.get("--n", 8))
    rows = int(flags.get("--rows", ROWS_PER_SHEET))
    if flags.get("--names"):
        run_names(flags["--names"], flags.get("--prefix", "fb"), n, rows)
    elif flags.get("--pass2"):
        run_pass2(flags["--pass2"], flags.get("--prefix", "p2"), n, rows)
    elif flags.get("--band"):
        run_band(flags["--band"], int(flags.get("--limit", 30)), n,
                 flags.get("--prefix", "fb"),
                 sample=int(flags.get("--sample", 0)),
                 seed=int(flags.get("--seed", 0)),
                 dedupe=bool(flags.get("--dedupe", False)),
                 exclude=load_name_set(flags.get("--exclude", "")),
                 rows_per_sheet=rows)
    elif pos:
        run_single(pos[0], int(flags.get("--n", 12)), flags.get("--q", ""))
    else:
        print(__doc__)
