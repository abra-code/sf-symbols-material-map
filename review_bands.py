#!/usr/bin/env python3
"""Split the review into one HTML file per visual-score band.

Reads the same decisions store as finalize.py and writes a `review/` directory:

  review/index.html   - band overview + links
  review/no-match.html - null material (tier:none / no Material equivalent)
  review/20s.html .. review/90s.html - icons whose score is in that decade

Each band page carries a nav bar to the others, and is sorted by score then
name (no-match is sorted by name). finalize.py invokes this automatically; run
it standalone to rebuild the review without re-emitting sf_to_material.json (it
reads decisions.jsonl directly).

    python3 review_bands.py
"""
import html
import json
import os

import finalize          # reuse svg_inline, score_class, load_decisions, DECISIONS
import render

OUTDIR = os.path.join(render.OUT_DIR, "review")

WEIGHT_NAMES = {
    100: "ultralight", 200: "thin", 300: "light", 400: "regular",
    500: "medium", 600: "semibold", 700: "bold",
}

# band key -> (label, predicate on (material, score))
NO_MATCH = "no-match"
DECADES = ["20s", "30s", "40s", "50s", "60s", "70s", "80s", "90s"]
BAND_ORDER = [NO_MATCH] + DECADES

CSS = """
  body { font: 14px -apple-system, Helvetica, Arial, sans-serif; margin: 24px; color: #222; }
  h1 { font-size: 18px; }
  .nav { margin: 0 0 16px; padding: 8px 0; border-bottom: 1px solid #eee; }
  .nav a { display:inline-block; margin-right:6px; padding:3px 10px; border-radius:10px;
           text-decoration:none; color:#333; background:#f1f1f1; font-size:13px; }
  .nav a.cur { background:#222; color:#fff; }
  .nav a .n { color:#999; font-size:11px; }
  .nav a.cur .n { color:#ccc; }
  table { border-collapse: collapse; width: 100%; max-width: 900px; }
  td, th { border-bottom: 1px solid #eee; padding: 8px 10px; vertical-align: middle; text-align:left; }
  .idx { color:#aaa; font-variant-numeric: tabular-nums; font-size:12px; text-align:right; width:34px; }
  .glyph svg { width: 44px; height: 44px; display:block; color:#111; }
  .arrow { color:#999; }
  .name { font-family: ui-monospace, Menlo, monospace; font-size: 13px; }
  .name.mat { color:#0a7d24; }
  .alts { color:#777; font-size:12px; max-width:340px; }
  .note { color:#a15; font-size:12px; margin-top:3px; }
  .badge { display:inline-block; min-width:30px; text-align:center; padding:3px 8px;
           border-radius:10px; font-weight:600; color:#fff; }
  .s-high .badge { background:#1a9c3a; }
  .s-good .badge { background:#7bb31a; }
  .s-mid  .badge { background:#e0a106; }
  .s-low  .badge { background:#d33; }
  .missing { color:#bbb; }
  .fill { font-size:10px; background:#eef; color:#449; border:1px solid #cce;
          border-radius:4px; padding:0 4px; }
  .wght { font-size:10px; background:#fee; color:#944; border:1px solid #ecc;
          border-radius:4px; padding:0 4px; }
"""


def band_of(material, score):
    if not material:
        return NO_MATCH
    return "%d0s" % (score // 10)


def nav(counts, current):
    parts = ['<a class="%s" href="%s.html">%s <span class="n">%d</span></a>'
             % ("cur" if b == current else "", b, b, counts.get(b, 0))
             for b in BAND_ORDER]
    return '<div class="nav">%s</div>' % "".join(parts)


def page(title, body):
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
            "<title>%s</title>\n<style>%s</style></head>\n<body>\n%s\n</body></html>\n"
            % (html.escape(title), CSS, body))


def matched_row(i, d):
    sf, mat, score = d["sf"], d["material"], d["score"]
    fill = d.get("fill", sf.endswith(".fill"))
    weight = d.get("weight", 400)
    alt = ", ".join(d.get("alts", [])) or "—"
    note = ('<div class="note">%s</div>' % html.escape(d["note"])) if d.get("note") else ""
    fb = '<span class="fill">fill</span>' if fill else ""
    wb = ('<span class="wght">%s</span>' % WEIGHT_NAMES.get(weight, str(weight))) if weight != 400 else ""
    return f"""
      <tr class="{finalize.score_class(score)}">
        <td class="idx">{i}</td>
        <td class="glyph">{finalize.svg_inline('sf', sf)}</td>
        <td class="name">{html.escape(sf)}</td>
        <td class="arrow">&rarr;</td>
        <td class="glyph">{finalize.svg_inline('mat', mat, 1.0 if fill else 0.0, weight)}</td>
        <td class="name mat">{html.escape(mat)} {fb} {wb}</td>
        <td class="score"><span class="badge">{score}</span></td>
        <td class="alts">{html.escape(alt)}{note}</td>
      </tr>"""


def nomatch_row(i, d):
    sf = d["sf"]
    fill = d.get("fill", sf.endswith(".fill"))
    # alts here are the candidates the generator *did* offer but were rejected.
    alt = ", ".join(d.get("alts", [])) or "&mdash;"
    note = ('<div class="note">%s</div>' % html.escape(d["note"])) if d.get("note") else ""
    fb = '<span class="fill">fill</span>' if fill else ""
    return f"""
      <tr>
        <td class="idx">{i}</td>
        <td class="glyph">{finalize.svg_inline('sf', sf)}</td>
        <td class="name">{html.escape(sf)}</td>
        <td class="arrow">&rarr;</td>
        <td class="glyph"><span class="missing">&mdash;</span></td>
        <td class="name mat missing">no match</td>
        <td class="score"></td>
        <td class="alts">{alt}{note}</td>
      </tr>"""


def main():
    decisions = finalize.load_decisions()
    bands = {b: [] for b in BAND_ORDER}
    for d in decisions:
        bands[band_of(d["material"], d["score"])].append(d)
    counts = {b: len(v) for b, v in bands.items()}

    os.makedirs(OUTDIR, exist_ok=True)
    header = ("<tr><th>#</th><th>SF</th><th>systemName</th><th></th>"
              "<th>Material</th><th>name</th><th>score</th><th>alternatives / notes</th></tr>")

    for b in BAND_ORDER:
        items = bands[b]
        if b == NO_MATCH:
            items.sort(key=lambda d: d["sf"])
            rows = [nomatch_row(i, d) for i, d in enumerate(items, 1)]
            blurb = ("These produced no Material mapping (the candidate generator "
                     "found nothing, or the match was confirmed absent). Any "
                     "rejected candidates are shown under alternatives.")
        else:
            items.sort(key=lambda d: (d["score"], d["sf"]))
            rows = [matched_row(i, d) for i, d in enumerate(items, 1)]
            blurb = "Visual-similarity score in the %s." % b
        body = (f"<h1>SF &rarr; Material &mdash; band <em>{b}</em> ({len(items)} icons)</h1>"
                f"{nav(counts, b)}<p>{blurb}</p>"
                f"<table>{header}{''.join(rows)}</table>")
        with open(os.path.join(OUTDIR, "%s.html" % b), "w") as f:
            f.write(page("SF -> Material - %s" % b, body))

    # index
    total = sum(counts.values())
    lis = "".join(
        '<li><a href="%s.html">%s</a> &mdash; <b>%d</b> icons</li>' % (b, b, counts[b])
        for b in BAND_ORDER)
    body = (f"<h1>SF Symbols &rarr; Material Symbols &mdash; review by band</h1>"
            f"<p>{total} icons total. Pick a confidence band:</p><ul>{lis}</ul>")
    with open(os.path.join(OUTDIR, "index.html"), "w") as f:
        f.write(page("SF -> Material - review bands", body))

    print("wrote review/ : " + "  ".join("%s=%d" % (b, counts[b]) for b in BAND_ORDER))


if __name__ == "__main__":
    main()
