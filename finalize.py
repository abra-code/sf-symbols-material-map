#!/usr/bin/env python3
"""Emit the scored SF Symbols -> Material Symbols mapping.

Reads the decisions store (decisions.jsonl) - one JSON object per icon, written
by merge_decisions.py from the agent's per-batch scoring. Nothing is hand-edited
here anymore: the growing map lives in data, not code, so the agent never reopens
a large source file to add a row.

Produces:
  sf_to_material.json  - the machine-readable mapping (for ActionUI/Android)
  review/<band>.html   - side-by-side visual review, split by score band
                         (delegated to review_bands.py)

Scores are a 0-100 visual-similarity judgement from a vision pass over the
montages (see montage.py / sheets/). `.fill` variants set fill=true so the
Android side can drive Material's FILL axis (same Material name, filled).
"""
import datetime
import json
import os

import render

STYLE = "rounded"
SF_VERSION = "7.2"
DECISIONS = os.path.join(render.ROOT, "decisions", "decisions.jsonl")


def load_decisions():
    """Read decisions.jsonl; last record for a given sf wins (append-only edits).
    Returns a list of dicts with keys: sf, material, score, fill, alts, note."""
    by_sf = {}
    with open(DECISIONS) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            by_sf[d["sf"]] = d           # later lines override earlier
    return list(by_sf.values())


def svg_inline(kind, name, fill=0.0, weight=400):
    """Return inline <svg> markup for an SF or Material glyph, rendering if needed.
    fill (0-1) drives the Material FILL axis so .fill variants preview filled;
    weight (100-700) drives the Material wght axis."""
    if kind == "sf":
        path = os.path.join(render.SVG_DIR, "sf__" + name.replace("/", "_") + ".svg")
        if not os.path.exists(path):
            render.render_sf_svg(name)
    else:
        fsuf = "" if fill <= 0 else "__f%d" % int(round(fill * 100))
        wsuf = "" if weight == 400 else "__w%d" % weight
        path = os.path.join(render.SVG_DIR, "mat__%s__%s%s%s.svg" % (STYLE, name, wsuf, fsuf))
        if not os.path.exists(path):
            render.render_material_svg(name, style=STYLE, weight=weight, fill=fill)
    if not os.path.exists(path):
        return '<span class="missing">?</span>'
    svg = open(path).read()
    # strip XML decl if any; keep the <svg>...</svg>
    return svg[svg.index("<svg"):]


def score_class(s):
    if s >= 90:
        return "s-high"
    if s >= 80:
        return "s-good"
    if s >= 60:
        return "s-mid"
    return "s-low"


def main():
    decisions = load_decisions()
    rows = []
    mapping = {}
    for d in decisions:
        sf = d["sf"]
        mat = d["material"]
        if not mat:                      # unmapped (no Material equivalent) - skip
            continue
        score = d["score"]
        alts = d.get("alts", [])
        note = d.get("note", "") or ""
        fill = d.get("fill", sf.endswith(".fill"))
        weight = d.get("weight", 400)
        # Only the non-default axes are emitted: fill is dropped when false and
        # weight when it's regular (400), so a plain row stays minimal.
        entry = {"material": mat}
        if fill:
            entry["fill"] = True
        if weight != 400:
            entry["weight"] = weight
        entry["score"] = score
        entry["alternatives"] = alts
        entry["note"] = note
        mapping[sf] = entry
        rows.append((sf, mat, score, alts, note, fill, weight))

    out = {
        "_meta": {
            "sf_symbols_version": SF_VERSION,
            "material_style": STYLE,
            "generated": datetime.date.today().isoformat(),
            "count": len(rows),
            "scoring": "0-100 visual-similarity judgement (vision pass).",
            "fill": "fill=true => set Material FILL axis to 1 (same Material name); .fill rows were scored against the FILLED Material glyph. Omitted when false.",
            "weight": "Material wght axis (100-700); thinner strokes match SF's lighter glyphs. Omitted when default (400).",
        },
        "map": mapping,
    }
    os.makedirs(render.OUT_DIR, exist_ok=True)
    out_path = os.path.join(render.OUT_DIR, "sf_to_material.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print("wrote out/sf_to_material.json (%d entries)" % len(rows))

    # Review is emitted as a per-band split (review/<band>.html) rather than one
    # giant page - easier to review a decade at a time. review_bands reuses our
    # svg_inline/score_class/load_decisions; imported lazily because it imports
    # us back (a top-level import would be circular).
    import review_bands
    review_bands.main()


if __name__ == "__main__":
    main()
