#!/usr/bin/env python3
"""Build confidence-shaped scoring montages for the SF -> Material pilot.

The AI agent is the expensive resource, so this script does everything that
doesn't require an eye and hands the model the minimum:

  * Tier every icon (gen_candidates.tier_for): `strong` matches the script
    already resolved get a dense 2-up (SF + top pick) cell; `ambiguous` ones
    get SF + top-3 for a careful pick; `none` is flagged, never rendered.
  * Render at the vision budget (<=1.15MP, <=1568px long edge) so no pixel is
    wasted on Claude's downscale and glyphs stay crisp.
  * Stamp every icon block with a stable numeric id and write manifest.json,
    so the model scores by id ("#42: 90") instead of retyping Material names.

Output: sheets/<prefix>_NN.png + manifest.json. After scoring, the agent writes
decisions/<batch>.txt and merge_decisions.py folds it into the master map.

Usage:
  python3 montage.py [names.txt] [--prefix big]
  (no names file -> reuse the names already in candidates_big.json)
"""
import json
import os
import sys

import gen_candidates as gc
import render
from PIL import Image, ImageDraw
from render import load_font

MAX_PIXELS = 1_150_000          # Claude downscales above ~1.15MP
MAX_EDGE = 1568                 # ...and above 1568px on the long edge
PROVISIONAL = 95               # score a `strong` match keeps unless flagged
AMBIG_SHOW = 3                  # candidates shown for an ambiguous icon

# Per-tier cell geometry (glyph px, columns of icon-blocks across the sheet).
TIER = {
    "strong":    {"glyph": 96,  "cells": 2,            "cols": 4},
    "ambiguous": {"glyph": 110, "cells": 1 + AMBIG_SHOW, "cols": 2},
}
IDX_W, PAD, CAP_H, MARGIN = 32, 8, 22, 12


def plan_grid(spec):
    """cols/rows-per-sheet/sheet-width that respect MAX_PIXELS and MAX_EDGE."""
    cell = spec["glyph"] + PAD
    block_w = IDX_W + spec["cells"] * cell
    row_h = spec["glyph"] + PAD + CAP_H
    cols = spec["cols"]
    sheet_w = MARGIN + cols * block_w + MARGIN
    assert sheet_w <= MAX_EDGE, "sheet too wide: %d" % sheet_w
    max_h = min(MAX_EDGE, MAX_PIXELS // sheet_w)
    rows = max(1, (max_h - MARGIN) // row_h)
    return cols, rows, sheet_w, block_w, row_h, cell


def build(names, prefix, only=None, careful=False):
    pop, maxpop, tag_index = gc.load_meta()
    ok = gc.renderable()

    items, nocand = [], []
    for sf in names:
        ranked, terms = gc.ranked_for(sf, pop, maxpop, tag_index, ok)
        tier = gc.tier_for(ranked, terms)
        if tier == "none":
            nocand.append(sf)
            continue
        cands = [n for n, _ in ranked[:gc.MAX_CANDS]]
        items.append({"sf": sf, "fill": sf.endswith(".fill"), "tier": tier,
                      "top": cands[0], "candidates": cands})
    # strong first (cheap glance), then ambiguous; stable ids across the run
    items.sort(key=lambda it: (it["tier"] != "strong", it["sf"]))
    for i, it in enumerate(items, 1):
        it["id"] = i

    # render cache (dedup by name+fill)
    sf_png, mat_png = {}, {}

    def sf_img(name):
        if name not in sf_png:
            sf_png[name] = render.svg_to_png(render.render_sf_svg(name), 160)
        return sf_png[name]

    def mat_img(name, fv):
        k = (name, fv)
        if k not in mat_png:
            mat_png[k] = render.svg_to_png(render.render_material_svg(name, fill=fv), 160)
        return mat_png[k]

    font_cap, font_idx = load_font(12), load_font(18)

    def render_tier(tier_items, tier):
        if not tier_items:
            return
        cols, rows, sheet_w, block_w, row_h, cell = plan_grid(TIER[tier])
        glyph = TIER[tier]["glyph"]
        ncell = TIER[tier]["cells"]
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
                fv = 1.0 if it["fill"] else 0.0
                # SF reference cell
                sx = x0 + IDX_W
                sheet.paste(render.load_on_white(sf_img(it["sf"]), glyph), (sx, y0))
                d.rectangle([sx, y0, sx + glyph, y0 + glyph], outline=(120, 120, 220))
                d.text((sx, y0 + glyph + 2),
                       (it["sf"] + (" F" if it["fill"] else ""))[:18], fill=(40, 40, 120), font=font_cap)
                # candidate cells (top pick first)
                for j in range(ncell - 1):
                    cx = sx + (j + 1) * cell
                    if j >= len(it["candidates"]):
                        break
                    nm = it["candidates"][j]
                    sheet.paste(render.load_on_white(mat_img(nm, fv), glyph), (cx, y0))
                    d.rectangle([cx, y0, cx + glyph, y0 + glyph],
                                outline=(40, 160, 40) if j == 0 else (180, 180, 180))
                    d.text((cx, y0 + glyph + 2), ((">" if j == 0 else "") + nm)[:18],
                           fill=(20, 110, 20) if j == 0 else (90, 90, 90), font=font_cap)
            os.makedirs(os.path.join(render.BUILD_DIR, "sheets"), exist_ok=True)
            out = os.path.join(render.BUILD_DIR, "sheets", "%s_%s_%02d.png" % (prefix, tier, si))
            sheet.save(out)
            mp = sheet.size[0] * sheet.size[1] / 1e6
            print("wrote %s %s %.2fMP  ids %d-%d (%s)" %
                  (out, sheet.size, mp, chunk[0]["id"], chunk[-1]["id"], tier))

    if careful:                                   # Opus deferred-strong pass: show top-3 for all
        render_tier(items, "ambiguous")
    else:
        if only in (None, "strong"):
            render_tier([it for it in items if it["tier"] == "strong"], "strong")
        if only in (None, "ambiguous"):
            render_tier([it for it in items if it["tier"] == "ambiguous"], "ambiguous")

    manifest = {
        "prefix": prefix,
        "provisional": PROVISIONAL,
        "counts": {"strong": sum(it["tier"] == "strong" for it in items),
                    "ambiguous": sum(it["tier"] == "ambiguous" for it in items),
                    "none": len(nocand)},
        "none": nocand,
        "items": items,
    }
    mpath = os.path.join(render.BUILD_DIR, "manifest.json")
    json.dump(manifest, open(mpath, "w"), indent=1)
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
    if args:
        names = []
        for l in open(args[0]):                   # plain names, or a deferred_strong.jsonl
            l = l.strip()
            if l:
                names.append(json.loads(l)["sf"] if l.startswith("{") else l)
    else:
        names = [e["sf"] for e in json.load(open(os.path.join(render.BUILD_DIR, "candidates_big.json")))]
    build(names, prefix, only=only, careful=careful)


if __name__ == "__main__":
    main()
