#!/usr/bin/env python3
"""Split the review into one HTML file per visual-score band.

Reads the same decisions store as finalize.py and writes a review directory:

  index.html    - band overview + links
  no-match.html - null pick (tier:none / no equivalent)
  20s.html .. 90s.html - icons whose score is in that decade (below 20 joins 20s)

Each band page carries a nav bar to the others, and is sorted by score then
name (no-match is sorted by name). finalize.py invokes this automatically; run
it standalone to rebuild the review without re-emitting the JSON (it reads the
decisions store directly).

--target=fluent reviews decisions/fluent_decisions.jsonl into out/review-fluent/.
Its rows also show the runner-up candidates as glyphs with their sheet index (so a
reviewer can say "use 2 instead") and the Material pick the map dropped, with its score.

    python3 review_bands.py [--target=material|fluent]
"""
import html
import os

import finalize          # reuse svg_inline, score_class, load_decisions, DECISIONS
import render
import targets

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
  .runners { display:flex; gap:8px; flex-wrap:wrap; }
  .runner { width:64px; text-align:center; font-size:10px; color:#888;
            font-family: ui-monospace, Menlo, monospace; overflow-wrap:anywhere; }
  .runner svg { width:28px; height:28px; display:block; margin:0 auto 2px; color:#555; }
  .matref { width:76px; text-align:center; font-size:10px; color:#888;
            font-family: ui-monospace, Menlo, monospace; overflow-wrap:anywhere; }
  .matref svg { width:28px; height:28px; display:block; margin:0 auto 2px; color:#999; }
"""


def band_of(pick, score):
    if not pick:
        return NO_MATCH
    return "%d0s" % max(2, min(9, score // 10))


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


def fluent_row(i, d, candidates, material_row):
    """One Fluent row: SF, the pick (or no match), score, the other candidates as glyphs with their
    sheet index, and the Material pick the map dropped."""
    sf, pick, score = d["sf"], d.get("fluent"), d["score"]
    fill = d.get("filled", "fill" in sf.split("."))
    fv = 1.0 if fill else 0.0
    note = ('<div class="note">%s</div>' % html.escape(d["note"])) if d.get("note") else ""
    fb = '<span class="fill">filled</span>' if fill else ""
    runners = "".join(
        '<div class="runner">%s%d:%s</div>' % (finalize.svg_inline('flu', c, fv), j, html.escape(c))
        for j, c in enumerate(candidates) if c != pick)
    if material_row and material_row.get("material"):
        mfill = 1.0 if material_row.get("fill") else 0.0
        mat = ('<div class="matref">%s%s %d</div>'
               % (finalize.svg_inline('mat', material_row["material"], mfill,
                                      material_row.get("weight", 400)),
                  html.escape(material_row["material"]), material_row.get("score", 0)))
    else:
        mat = '<div class="matref">no Material</div>'
    if pick:
        cls, glyph = finalize.score_class(score), finalize.svg_inline('flu', pick, fv)
        name = '%s %s' % (html.escape(pick), fb)
        badge = '<span class="badge">%d</span>' % score
    else:
        cls, glyph, name, badge = "", '<span class="missing">&mdash;</span>', "no match", ""
    return f"""
      <tr class="{cls}">
        <td class="idx">{i}</td>
        <td class="glyph">{finalize.svg_inline('sf', sf)}</td>
        <td class="name">{html.escape(sf)}</td>
        <td class="arrow">&rarr;</td>
        <td class="glyph">{glyph}</td>
        <td class="name mat">{name}</td>
        <td class="score">{badge}</td>
        <td class="alts"><div class="runners">{runners}</div>{note}</td>
        <td>{mat}</td>
      </tr>"""


def nomatch_row(i, d):
    sf = d["sf"]
    fill = d.get("fill", sf.endswith(".fill"))
    # alts here are the candidates the generator *did* offer but were rejected.
    alt = html.escape(", ".join(d.get("alts", []))) or "&mdash;"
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


def main(target=None):
    target = target or targets.from_argv()
    fluent = target["name"] == "fluent"
    key, label, outdir = target["key"], target["label"], target["review"]
    decisions = finalize.load_decisions(target["decisions"])
    material, covered = {}, set()
    if fluent:
        material = {d["sf"]: d for d in finalize.load_decisions(finalize.DECISIONS)}
        covered = finalize.material_covered()
        decisions = [d for d in decisions if d["sf"] not in covered]
    bands = {b: [] for b in BAND_ORDER}
    for d in decisions:
        bands[band_of(d.get(key), d["score"])].append(d)
    counts = {b: len(v) for b, v in bands.items()}

    os.makedirs(outdir, exist_ok=True)
    if fluent:
        header = ("<tr><th>#</th><th>SF</th><th>systemName</th><th></th><th>Fluent</th><th>name</th>"
                  "<th>score</th><th>other candidates (sheet index) / notes</th>"
                  "<th>Material (dropped)</th></tr>")
    else:
        header = ("<tr><th>#</th><th>SF</th><th>systemName</th><th></th>"
                  "<th>Material</th><th>name</th><th>score</th><th>alternatives / notes</th></tr>")

    for b in BAND_ORDER:
        items = bands[b]
        if b == NO_MATCH:
            items.sort(key=lambda d: d["sf"])
            blurb = ("These produced no %s mapping (the candidate generator "
                     "found nothing, or the match was confirmed absent). Any "
                     "rejected candidates are shown under alternatives." % label)
        else:
            items.sort(key=lambda d: (d["score"], d["sf"]))
            blurb = "Visual-similarity score in the %s." % b
            if fluent:
                blurb += (" Glyphs are each scaled to fill their box; Fluent's lighter line and"
                          " larger em are corrected later, so judge the shape.")
        if fluent:
            rows = [fluent_row(i, d, d.get("candidates") or d.get("alts", []), material.get(d["sf"]))
                    for i, d in enumerate(items, 1)]
        elif b == NO_MATCH:
            rows = [nomatch_row(i, d) for i, d in enumerate(items, 1)]
        else:
            rows = [matched_row(i, d) for i, d in enumerate(items, 1)]
        body = (f"<h1>SF &rarr; {label} &mdash; band <em>{b}</em> ({len(items)} icons)</h1>"
                f"{nav(counts, b)}<p>{blurb}</p>"
                f"<table>{header}{''.join(rows)}</table>")
        with open(os.path.join(outdir, "%s.html" % b), "w") as f:
            f.write(page("SF -> %s - %s" % (label, b), body))

    # index
    total = sum(counts.values())
    lis = "".join(
        '<li><a href="%s.html">%s</a> &mdash; <b>%d</b> icons</li>' % (b, b, counts[b])
        for b in BAND_ORDER)
    full = "Material Symbols" if not fluent else "Fluent System Icons"
    body = (f"<h1>SF Symbols &rarr; {full} &mdash; review by band</h1>"
            f"<p>{total} icons total. Pick a confidence band:</p><ul>{lis}</ul>"
            + (f"<p>{len(covered & set(d['sf'] for d in finalize.load_decisions(target['decisions'])))}"
               " scored names are left out: the Material map now covers them.</p>" if fluent else ""))
    with open(os.path.join(outdir, "index.html"), "w") as f:
        f.write(page("SF -> %s - review bands" % label, body))

    print("wrote %s/ : " % os.path.relpath(outdir, render.ROOT)
          + "  ".join("%s=%d" % (b, counts[b]) for b in BAND_ORDER))


if __name__ == "__main__":
    main()
