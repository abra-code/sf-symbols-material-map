#!/usr/bin/env python3
"""Build confidence-shaped scoring montages for SF -> Material (or Fluent) matching.

The AI agent is the expensive resource, so this script does everything that
doesn't require an eye and hands the model the minimum:

  * Tier every icon (gen_candidates.tier_for): `strong` matches the script
    already resolved get a dense 2-up (SF + top pick) cell; `ambiguous` ones
    get SF + top-N for a careful pick; `none` is flagged, never rendered.
  * Render at the vision budget (<=1.15MP, <=1568px long edge) so no pixel is
    wasted on Claude's downscale and glyphs stay crisp.
  * Stamp every icon block with a stable numeric id and write the manifest,
    so the model scores by id ("#42: 90") instead of retyping names.

--target=fluent draws Fluent System Icons candidates (5 per icon) and lays out
every icon carefully: Fluent has no provisional score, so each icon needs a
line from the scorer and the dense strong layout would only hide the runners-up.

Output: sheets/<prefix>_<tier>_NN.png + the target's manifest (build/manifest.json
for Material, build/fluent_manifest.json for Fluent). After scoring, the agent
writes a batch file and merge_decisions.py folds it into the target's store.

Usage:
  python3 montage.py [names.txt] [--prefix=big] [--only=strong|ambiguous] [--careful]
                     [--target=material|fluent]
  A names line "<sf> | ... kw: word word" asks for a second pass: the icon's current pick is
  shown first, then the best candidates for the SF name plus those words.
  (no names file -> reuse the names already in candidates_big.json)
"""
import json
import os
import sys

import gen_candidates as gc
import render
import targets
from PIL import Image, ImageDraw
from render import load_font

MAX_PIXELS = 1_150_000          # Claude downscales above ~1.15MP
MAX_EDGE = 1568                 # ...and above 1568px on the long edge

# Per-tier cell geometry (glyph px, columns of icon-blocks across the sheet). The
# ambiguous tier's cell count is 1 + the target's `show`.
TIER = {
    "strong":    {"glyph": 96,  "cells": 2, "cols": 4},
    "ambiguous": {"glyph": 110, "cells": None, "cols": 2},
}
IDX_W, PAD, CAP_H, MARGIN = 32, 8, 22, 12
IDX_W_WIDE = 46                 # "#387" in the 18 px font needs ~40 px; 32 px cut it to "#38"


def plan_grid(spec, idx_w=IDX_W):
    """cols/rows-per-sheet/sheet-width that respect MAX_PIXELS and MAX_EDGE."""
    cell = spec["glyph"] + PAD
    block_w = idx_w + spec["cells"] * cell
    row_h = spec["glyph"] + PAD + CAP_H
    cols = spec["cols"]
    sheet_w = MARGIN + cols * block_w + MARGIN
    assert sheet_w <= MAX_EDGE, "sheet too wide: %d" % sheet_w
    max_h = min(MAX_EDGE, MAX_PIXELS // sheet_w)
    rows = max(1, (max_h - MARGIN) // row_h)
    return cols, rows, sheet_w, block_w, row_h, cell


def current_picks(target):
    """{sf: chosen name} from the target's decisions store (for a second pass)."""
    picks = {}
    if os.path.exists(target["decisions"]):
        for line in open(target["decisions"]):
            if line.strip():
                d = json.loads(line)
                if d.get(target["key"]):
                    picks[d["sf"]] = d[target["key"]]
    return picks


def build(names, prefix, only=None, careful=False, target=None, extra=None):
    """extra: {sf: [kw words]} for a second pass; such an icon shows its current pick first, then
    the best new candidates for the SF name plus those words."""
    target = target or targets.from_argv([])
    tname = target["name"]
    extra = extra or {}
    if target["provisional"] is None:
        careful = True                            # every icon gets a line, so show its runners-up
    pop, maxpop, tag_index = gc.load_meta(tname)
    ok, ok_filled = gc.renderable(tname), gc.renderable(tname, filled=True)
    current = current_picks(target) if extra else {}

    items, nocand = [], []
    for sf in names:
        ranked, terms = gc.ranked_for(sf, pop, maxpop, tag_index, gc.ok_for(sf, tname, ok, ok_filled), tname,
                                      extra.get(sf))
        tier = gc.tier_for(ranked, terms)
        if tier == "none":
            nocand.append(sf)
            continue
        cands = [n for n, _ in ranked[:gc.MAX_CANDS]]
        if sf in current and sf in extra:
            cands = [current[sf]] + [n for n, _ in ranked if n != current[sf]][:gc.MAX_CANDS - 1]
        items.append({"sf": sf, "fill": gc.is_filled(sf, tname), "tier": tier,
                      "top": cands[0], "candidates": cands})
    # strong first (cheap glance), then ambiguous; stable ids across the run
    items.sort(key=lambda it: (it["tier"] != "strong", it["sf"]))
    for i, it in enumerate(items, 1):
        it["id"] = i

    # render cache (dedup by name+fill)
    sf_png, cand_png = {}, {}

    def sf_img(name):
        if name not in sf_png:
            sf_png[name] = render.svg_to_png(render.render_sf_svg(name), 160)
        return sf_png[name]

    def cand_img(name, fill):
        k = (name, fill)
        if k not in cand_png:
            cand_png[k] = render.svg_to_png(render.render_target_svg(tname, name, fill), 160)
        return cand_png[k]

    font_cap, font_idx = load_font(12), load_font(18)

    def render_tier(tier_items, tier):
        if not tier_items:
            return
        spec = dict(TIER[tier])
        if spec["cells"] is None:
            spec["cells"] = 1 + target["show"]
        idx_w = IDX_W_WIDE if max(it["id"] for it in tier_items) >= 100 else IDX_W
        cols, rows, sheet_w, block_w, row_h, cell = plan_grid(spec, idx_w)
        glyph = spec["glyph"]
        ncell = spec["cells"]
        per_sheet = cols * rows
        for si, start in enumerate(range(0, len(tier_items), per_sheet)):
            chunk = tier_items[start:start + per_sheet]
            used_rows = (len(chunk) + cols - 1) // cols
            sheet = Image.new("RGB", (sheet_w, MARGIN + used_rows * row_h), (250, 250, 250))
            d = ImageDraw.Draw(sheet)
            for k, it in enumerate(chunk):
                r, c = divmod(k, cols)
                x0 = MARGIN + c * block_w
                y0 = MARGIN + r * row_h
                d.text((x0, y0 + glyph // 2 - 8), "#%d" % it["id"], fill=(0, 0, 0), font=font_idx)
                # SF reference cell
                sx = x0 + idx_w
                sheet.paste(render.load_on_white(sf_img(it["sf"]), glyph), (sx, y0))
                d.rectangle([sx, y0, sx + glyph, y0 + glyph], outline=(120, 120, 220))
                d.text((sx, y0 + glyph + 2),
                       it["sf"][:15 if it["fill"] else 18] + (" F" if it["fill"] else ""),
                       fill=(40, 40, 120), font=font_cap)
                # candidate cells (top pick first)
                for j in range(ncell - 1):
                    cx = sx + (j + 1) * cell
                    if j >= len(it["candidates"]):
                        break
                    nm = it["candidates"][j]
                    sheet.paste(render.load_on_white(cand_img(nm, it["fill"]), glyph), (cx, y0))
                    d.rectangle([cx, y0, cx + glyph, y0 + glyph],
                                outline=(40, 160, 40) if j == 0 else (180, 180, 180))
                    label = nm if tname == "material" else "%d:%s" % (j, nm)
                    d.text((cx, y0 + glyph + 2), ((">" if j == 0 else "") + label)[:18],
                           fill=(20, 110, 20) if j == 0 else (90, 90, 90), font=font_cap)
            os.makedirs(os.path.join(render.BUILD_DIR, "sheets"), exist_ok=True)
            out = os.path.join(render.BUILD_DIR, "sheets", "%s_%s_%02d.png" % (prefix, tier, si))
            sheet.save(out)
            mp = sheet.size[0] * sheet.size[1] / 1e6
            print("wrote %s %s %.2fMP  ids %d-%d (%s)" %
                  (out, sheet.size, mp, chunk[0]["id"], chunk[-1]["id"], tier))

    if careful:                                   # Opus deferred-strong pass: show top-N for all
        render_tier(items, "ambiguous")
    else:
        if only in (None, "strong"):
            render_tier([it for it in items if it["tier"] == "strong"], "strong")
        if only in (None, "ambiguous"):
            render_tier([it for it in items if it["tier"] == "ambiguous"], "ambiguous")

    manifest = {
        "prefix": prefix,
        "target": tname,
        # a second pass re-scores icons that already have a score: every one needs a line
        "provisional": None if extra else target["provisional"],
        "counts": {"strong": sum(it["tier"] == "strong" for it in items),
                    "ambiguous": sum(it["tier"] == "ambiguous" for it in items),
                    "none": len(nocand)},
        "none": nocand,
        "items": items,
    }
    mpath = target["manifest"]
    with render.atomic_write(mpath) as f:
        json.dump(manifest, f, indent=1)
    print("\nmanifest: %s  (strong %d, ambiguous %d, none %d)" %
          (mpath, manifest["counts"]["strong"], manifest["counts"]["ambiguous"], len(nocand)))
    if nocand:
        print("  no-candidate (handle manually):", ", ".join(nocand))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    prefix, only, careful = "big", None, False
    for a in sys.argv[1:]:
        if a.startswith("--prefix"):
            prefix = a.split("=", 1)[1] if "=" in a else "big"
        elif a.startswith("--only"):
            only = a.split("=", 1)[1]
        elif a == "--careful":
            careful = True
    target = targets.from_argv()
    extra = {}
    if args:
        names = []
        for l in open(args[0]):                   # plain names, a deferred_strong.jsonl, or
            l = l.strip()                         # second-pass lines "<sf> | ... kw: words"
            if not l:
                continue
            if l.startswith("{"):
                names.append(json.loads(l)["sf"])
                continue
            sf, _, rest = l.partition("|")
            sf = sf.strip()
            names.append(sf)
            if "kw:" in rest:
                extra[sf] = [w.strip(",;.") for w in rest.split("kw:", 1)[1].split()]
    else:
        names = [e["sf"] for e in json.load(open(os.path.join(render.BUILD_DIR, "candidates_big.json")))]
    bad = [n for n in names if not render.is_sf_name(n)]
    if bad:
        for n in bad:
            print("  ! not an SF name (lowercase letters and digits, joined by single dots): %r" % (n,), file=sys.stderr)
        sys.exit("%d malformed SF name(s); fix the names file and re-run." % len(bad))
    build(names, prefix, only=only, careful=careful, target=target, extra=extra)


if __name__ == "__main__":
    main()
