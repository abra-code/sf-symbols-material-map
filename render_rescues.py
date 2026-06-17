#!/usr/bin/env python3
"""Render a standalone review page of THIS session's rescues: every sf whose
mapping changed between the committed `out/sf_to_material.json` (HEAD) and the
current working tree.

Each row shows, left to right:  SF glyph | OLD material (gray) | NEW material
(green) with old->new score and the override note. Rows are grouped by the
override block they came from (quick-wins / pilot / calibration / b2 / b3..b5),
and a "judgment calls" section (new score <= 65) is floated to the top so the
conceptual / non-pixel-exact matches get reviewed first.

    python3 render_rescues.py            # writes out/review/rescues.html

Reads HEAD via `git show`; does not touch decisions.jsonl or the deliverable.
"""
import html
import json
import os
import subprocess

import finalize
import render

OUT = os.path.join(render.OUT_DIR, "review", "rescues.html")
OVERRIDES = os.path.join(render.ROOT, "decisions", "overrides.txt")
JUDGMENT_MAX = 65


def load_map(ref):
    if ref == "WORKING":
        raw = open(os.path.join(render.OUT_DIR, "sf_to_material.json")).read()
    else:
        raw = subprocess.check_output(["git", "show", ref]).decode()
    return json.loads(raw)["map"]


def fill_of(rec, sf):
    return rec.get("fill", sf.endswith(".fill"))


def attribution():
    """Map sf-name -> (group_label, note) using the dated blocks in overrides.txt.
    The first comment line of each block becomes that block's label."""
    label, note_by_sf, group_by_sf = None, {}, {}
    prev_data = True
    if not os.path.exists(OVERRIDES):
        return group_by_sf, note_by_sf
    for line in open(OVERRIDES):
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            if prev_data:                      # first comment after data -> new block
                label = _clean_label(s)
            prev_data = False
            continue
        prev_data = True
        toks = s.split(None, 1)
        sf = toks[0]
        group_by_sf[sf] = label or "other"
        if "|" in s:
            note_by_sf[sf] = s.split("|", 1)[1].strip()
    return group_by_sf, note_by_sf


def _clean_label(comment):
    t = comment.lstrip("#").strip()
    # trim the leading date and tidy the most common headers
    for key, lab in (
        ("rectangle.split", "Motivating fix (06-14): split-rectangle -> view_column"),
        ("quick wins", "Quick wins (80s-band consistency)"),
        ("pilot", "Pilot (hand-picked 50-59 slice)"),
        ("CALIBRATION", "Calibration (random seed=1, 30 icons)"),
        ("TWO-PASS batch", "Batch b2 (seed=2, 100 icons)"),
        ("batch b3", "Overnight b3 (100 icons)"),
        ("batch b4", "Overnight b4 (100 icons)"),
        ("batch b5", "Overnight b5 (100 icons)"),
        ("batch b6", "Batch b6 (seed=6, 100 icons)"),
        ("batch b7", "Batch b7 (seed=7, 100 icons)"),
        ("batch b8", "Batch b8 (seed=8, 100 icons)"),
        ("fill-mirror consistency sweep", "Fill-mirror sweep (mechanical .fill mirrors)"),
        ("batch b9", "Batch b9 (31 fresh families)"),
        ("b9 fill-mirror follow-on", "Batch b9 (31 fresh families)"),
        ("directional-arrow enclosure bulk-bump", "Directional-arrow bulk-bump (enclosure variants)"),
        ("pool c1", "Pool c1 (252 of remaining 504)"),
        ("pool c2", "Pool c2 (final 252 of remaining 504)"),
        ("30s vision batch g1", "30s vision batch g1 (141 icons)"),
        ("30s vision batch g2", "30s vision batch g2 (141 icons)"),
        ("30s currency cluster", "30s currency cluster -> no-match (201)"),
        ("30s automotive/AR", "30s automotive/AR: faithful car_fan rescues + no-match"),
        ("20s band (user-confirmed)", "20s band: airpods->earbud_case rescue + structural no-match (165)"),
        ("90s audit", "90s audit (06-16): dock.rectangle remap + 4 downscores"),
        ("80s audit", "80s audit (06-16): remaps + weather + half-fill"),
        ("70s audit", "70s audit (06-16): remaps + swap-fix + drops + re-scores"),
        ("Tom's manual 70s re-picks", "Tom's 70s re-picks (06-16): bad-match fixes"),
        ("Tom's manual review (30s vision overrides", "Tom's review (06-16): 30s vision overrides (drops + re-pick)"),
        ("Tom's manual review (40s borderlines, round 2)", "Tom's review (06-16) round 2: 40s borderline re-picks + drops"),
        ("Tom's manual review", "Tom's review (06-16): re-picks + arrow direction fixes"),
        ("40s batch f1", "40s batch f1 (256 icons)"),
        ("40s batch f2", "40s batch f2 (256 icons)"),
        ("40s batch f3", "40s batch f3 (255 icons)"),
        ("40s suv/truck vehicle verdict", "40s suv/truck vehicle verdict"),
    ):
        if key in comment:
            return lab
    return t[:80]


def row(i, sf, old, new, note):
    o_fill, n_fill = fill_of(old, sf), fill_of(new, sf)
    o_w, n_w = old.get("weight", 400), new.get("weight", 400)
    o_mat, n_mat = old["material"], new["material"]
    o_sc, n_sc = old["score"], new["score"]
    same = (o_mat == n_mat)
    new_cls = finalize.score_class(n_sc)
    note_html = ('<div class="note">%s</div>' % html.escape(note)) if note else ""
    o_glyph = finalize.svg_inline("mat", o_mat, 1.0 if o_fill else 0.0, o_w)
    n_glyph = finalize.svg_inline("mat", n_mat, 1.0 if n_fill else 0.0, n_w)
    tag = '<span class="rescore">rescore</span>' if same else ""
    return f"""
      <tr class="{new_cls}">
        <td class="idx">{i}</td>
        <td class="glyph">{finalize.svg_inline('sf', sf)}</td>
        <td class="name">{html.escape(sf)}</td>
        <td class="arrow">&rarr;</td>
        <td class="glyph old">{o_glyph}</td>
        <td class="name old">{html.escape(o_mat)} <span class="badge old">{o_sc}</span></td>
        <td class="arrow">&rarr;</td>
        <td class="glyph">{n_glyph}</td>
        <td class="name mat">{html.escape(n_mat)} {tag}</td>
        <td class="score"><span class="badge">{n_sc}</span></td>
        <td class="alts">{note_html}</td>
      </tr>"""


CSS_EXTRA = """
  .glyph.old svg { opacity:.55; }
  .name.old { color:#999; }
  .badge.old { background:#bbb; min-width:24px; padding:2px 6px; font-size:11px; }
  h2 { font-size:15px; margin:26px 0 6px; }
  h2 .n { color:#999; font-weight:400; font-size:13px; }
  .judgment { background:#fff8e6; border:1px solid #f0d27a; border-radius:8px; padding:4px 14px 12px; }
  .rescore { font-size:10px; background:#eef; color:#449; border:1px solid #cce;
             border-radius:4px; padding:0 4px; }
  .lead { color:#555; max-width:760px; }
"""

HEADER = ("<tr><th>#</th><th>SF</th><th>systemName</th><th></th><th>was</th>"
          "<th>old</th><th></th><th>now</th><th>material</th><th>score</th>"
          "<th>note</th></tr>")


def table(rows):
    return f"<table>{HEADER}{''.join(rows)}</table>"


def main():
    head = load_map("HEAD:out/sf_to_material.json")
    work = load_map("WORKING")
    group_by_sf, note_by_sf = attribution()

    changed = []
    for sf in set(head) & set(work):
        o, n = head[sf], work[sf]
        if o["material"] != n["material"] or o["score"] != n["score"]:
            changed.append((sf, o, n))

    remaps = [c for c in changed if c[1]["material"] != c[2]["material"]]
    rescores = [c for c in changed if c[1]["material"] == c[2]["material"]]

    # judgment-calls section: conceptual / low-confidence rescues
    judg = sorted([c for c in changed if c[2]["score"] <= JUDGMENT_MAX],
                  key=lambda c: c[2]["score"])

    # group the rest by override block, in a stable order
    order = ["Motivating fix (06-14): split-rectangle -> view_column",
             "Quick wins (80s-band consistency)",
             "Pilot (hand-picked 50-59 slice)",
             "Calibration (random seed=1, 30 icons)",
             "Batch b2 (seed=2, 100 icons)",
             "Overnight b3 (100 icons)",
             "Overnight b4 (100 icons)",
             "Overnight b5 (100 icons)",
             "Batch b6 (seed=6, 100 icons)",
             "Batch b7 (seed=7, 100 icons)",
             "Batch b8 (seed=8, 100 icons)",
             "Fill-mirror sweep (mechanical .fill mirrors)",
             "Batch b9 (31 fresh families)",
             "Directional-arrow bulk-bump (enclosure variants)",
             "Pool c1 (252 of remaining 504)",
             "Pool c2 (final 252 of remaining 504)",
             "30s vision batch g1 (141 icons)",
             "30s vision batch g2 (141 icons)",
             "30s automotive/AR: faithful car_fan rescues + no-match",
             "30s currency cluster -> no-match (201)",
             "20s band: airpods->earbud_case rescue + structural no-match (165)",
             "90s audit (06-16): dock.rectangle remap + 4 downscores",
             "80s audit (06-16): remaps + weather + half-fill",
             "70s audit (06-16): remaps + swap-fix + drops + re-scores",
             "Tom's 70s re-picks (06-16): bad-match fixes",
             "Tom's review (06-16): 30s vision overrides (drops + re-pick)",
             "Tom's review (06-16) round 2: 40s borderline re-picks + drops",
             "Tom's review (06-16): re-picks + arrow direction fixes",
             "40s batch f1 (256 icons)",
             "40s batch f2 (256 icons)",
             "40s batch f3 (255 icons)",
             "40s suv/truck vehicle verdict"]
    groups = {}
    for c in changed:
        groups.setdefault(group_by_sf.get(c[0], "other"), []).append(c)

    parts = [f"<h1>Session rescues &mdash; {len(changed)} icons changed "
             f"<span style='color:#999;font-weight:400'>"
             f"({len(remaps)} remaps + {len(rescores)} rescores)</span></h1>",
             "<p class='lead'>Every sf whose mapping changed vs the committed file. "
             "Gray = old mapping, green = new. Review the <b>judgment calls</b> first "
             "(conceptual / non-pixel-exact, scored &le;65); the rest are grouped by "
             "the batch they came from.</p>"]

    # judgment section
    jr = [row(i, c[0], c[1], c[2], note_by_sf.get(c[0], "")) for i, c in enumerate(judg, 1)]
    parts.append(f"<h2>&#9888; Judgment calls <span class='n'>(score &le; {JUDGMENT_MAX}, {len(judg)})</span></h2>")
    parts.append(f"<div class='judgment'>{table(jr)}</div>")

    # per-group full listing (sorted best-first within group)
    seen_groups = []
    for g in order + [k for k in groups if k not in order]:
        items = groups.get(g)
        if not items or g in seen_groups:
            continue
        seen_groups.append(g)
        items = sorted(items, key=lambda c: (-c[2]["score"], c[0]))
        rows = [row(i, c[0], c[1], c[2], note_by_sf.get(c[0], "")) for i, c in enumerate(items, 1)]
        parts.append(f"<h2>{html.escape(g)} <span class='n'>({len(items)})</span></h2>")
        parts.append(table(rows))

    body = "".join(parts)
    page = ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
            "<title>Session rescues</title>\n<style>%s\n%s</style></head>\n<body>\n%s\n</body></html>\n"
            % (__import__("review_bands").CSS, CSS_EXTRA, body))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write(page)
    print("wrote %s  (%d changed: %d remaps + %d rescores; %d judgment calls)"
          % (OUT, len(changed), len(remaps), len(rescores), len(judg)))


if __name__ == "__main__":
    main()
