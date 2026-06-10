#!/usr/bin/env python3
"""Render SF glyphs beside their CURRENT mapping + PROPOSED Material names so a
manual override can be re-scored by eye.

Input: a proposals file, one line per SF name:

    <sf-name>  <proposed1>[.fill][@<weight>] [<proposed2> ...]   # optional comment

For each line it renders, left-to-right:  SF (blue) | current map (gray) | each
proposed (green). The current mapping is read from decisions.jsonl and always
shown for comparison (skipped if it equals a proposal). Fill defaults to the SF
name's .fill suffix, so filled SF variants compare against the FILLED Material
glyph. Append `.fill` (or `.nofill`) to a proposal to force the Material FILL
axis even when the SF name has no .fill — e.g. `stylus.fill@100` for applepencil
(a solid pencil). Append @<weight> to preview the wght axis (100-700), e.g.
`stylus@100`; combine as `stylus.fill@100`.

    python3 compare_overrides.py decisions/override_proposals.txt [--prefix=ov]

Writes sheets/<prefix>_NN.png (<=12 rows/sheet) and prints which name is in each
cell. Then eyeball, decide, and write decisions/overrides.txt for apply_overrides.py.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

import render

CELL = 150
LABEL_H = 26
PAD = 8
ROWS_PER_SHEET = 12
DECISIONS = os.path.join(render.ROOT, "decisions", "decisions.jsonl")

BLUE = (30, 90, 200)
GRAY = (120, 120, 120)
GREEN = (20, 140, 50)


def _font(sz=13):
    for p in ("/System/Library/Fonts/SFNSMono.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def load_store():
    store = {}
    if os.path.exists(DECISIONS):
        for line in open(DECISIONS):
            line = line.strip()
            if line:
                d = json.loads(line)
                store[d["sf"]] = d
    return store


DEFAULT_WEIGHT = 400

WEIGHT_NAMES = {
    "ultralight": 100, "thin": 200, "light": 300, "regular": 400,
    "medium": 500, "semibold": 600, "bold": 700,
    "heavy": 700, "black": 700,  # Material folds these into bold
}


def split_axes(token):
    """`stylus` -> ("stylus",400,None); `stylus.fill@thin` -> ("stylus",200,True).
    fill is None when unspecified (caller falls back to the row's fill)."""
    name, _, w = token.partition("@")
    if not w:
        weight = DEFAULT_WEIGHT
    elif w.isdigit():
        weight = int(w)
    elif w.lower() in WEIGHT_NAMES:
        weight = WEIGHT_NAMES[w.lower()]
    else:
        raise ValueError("unknown weight: %r" % w)
    fill = None
    if name.endswith(".fill"):
        name, fill = name[:-len(".fill")], True
    elif name.endswith(".nofill"):
        name, fill = name[:-len(".nofill")], False
    return name, weight, fill


def sf_cell(name, fill, weight=DEFAULT_WEIGHT):
    svg = render.render_sf_svg(name)
    return render.load_on_white(render.svg_to_png(svg), CELL) if svg else None


def mat_cell(name, fill, weight=DEFAULT_WEIGHT):
    svg = render.render_material_svg(name, weight=weight, fill=(1.0 if fill else 0.0))
    return render.load_on_white(render.svg_to_png(svg), CELL) if svg else None


def parse(path):
    rows = []
    for raw in open(path):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        toks = line.split()
        rows.append((toks[0], toks[1:]))
    return rows


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    prefix = "ov"
    for a in sys.argv[1:]:
        if a.startswith("--prefix"):
            prefix = a.split("=", 1)[1]
    if not args:
        print(__doc__)
        return
    store = load_store()
    rows = parse(args[0])
    font, hdr = _font(13), _font(12)

    sheets, buf = [], []
    for sf, proposals in rows:
        rec = store.get(sf, {})
        fill = rec.get("fill", sf.endswith(".fill"))
        cur = rec.get("material")
        cur_w = rec.get("weight", DEFAULT_WEIGHT)
        props = [split_axes(p) for p in proposals]
        prop_names = [n for n, _, _ in props]
        # columns: SF, current (if not already a proposal), proposals...
        cols = [("SF", sf, BLUE, DEFAULT_WEIGHT, fill)]
        if cur and cur not in prop_names:
            cols.append(("now", cur, GRAY, cur_w, fill))
        for name, w, f in props:
            cols.append(("->", name, GREEN, w, fill if f is None else f))
        buf.append((sf, fill, cols))
        if len(buf) == ROWS_PER_SHEET:
            sheets.append(buf); buf = []
    if buf:
        sheets.append(buf)

    os.makedirs(os.path.join(render.BUILD_DIR, "sheets"), exist_ok=True)
    maxcols = max(len(c) for _, _, c in (r for s in sheets for r in s)) + 1  # +1 label
    for si, sheet in enumerate(sheets):
        W = PAD + 150 + maxcols * (CELL + PAD)
        H = PAD + len(sheet) * (CELL + LABEL_H + PAD)
        canvas = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        for ri, (sf, fill, cols) in enumerate(sheet):
            y = PAD + ri * (CELL + LABEL_H + PAD)
            d.text((PAD, y + CELL // 2), sf[:18], fill=(0, 0, 0), font=hdr)
            for ci, (tag, name, color, weight, cfill) in enumerate(cols):
                x = PAD + 150 + ci * (CELL + PAD)
                img = (sf_cell(name, cfill) if tag == "SF"
                       else mat_cell(name, cfill, weight))
                if img:
                    canvas.paste(img, (x, y))
                else:
                    d.rectangle([x, y, x + CELL, y + CELL], outline=(220, 0, 0))
                    d.text((x + 6, y + CELL // 2), "FAIL", fill=(220, 0, 0), font=font)
                wtag = "" if weight == DEFAULT_WEIGHT else "@%d" % weight
                ftag = ".fill" if (tag != "SF" and cfill) else ""
                d.text((x, y + CELL + 4), ("%s %s%s%s" % (tag, name, ftag, wtag))[:24],
                       fill=color, font=font)
            print("sheet %d row %d  %s  ::  %s" %
                  (si, ri, sf,
                   "  ".join("%s=%s%s%s" % (t, n, ".fill" if (t != "SF" and cf) else "",
                                            "" if w == DEFAULT_WEIGHT else "@%d" % w)
                             for t, n, _, w, cf in cols)))
        out = os.path.join(render.BUILD_DIR, "sheets", "%s_%02d.png" % (prefix, si))
        canvas.save(out)
        print("wrote", os.path.relpath(out, render.ROOT))


if __name__ == "__main__":
    main()
