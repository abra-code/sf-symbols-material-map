#!/usr/bin/env python3
"""Stroke-weight calibration: SF Symbols regular (400) tend to have THINNER
lines than Material Symbols regular (400). For each outline (non-fill) match
currently at the default weight (400), compare the Material glyph at regular
(400) vs light (300) and decide which stroke thickness better matches the SF
glyph, so we can annotate `@light` where it helps.

Stroke width is estimated, render-size-independent, as 2*area/perimeter on the
binary ink mask (for a stroke of width w: area~=w*L, perimeter~=2L, so
2*area/per ~= w). glyphsvg scales every glyph to the same box, so px stroke
widths are directly comparable between SF and Material.

    python3 weight_calib.py --measure --band=90        # table + summary
    python3 weight_calib.py --strips  --band=90 [--only-proposed]   # eyeball sheets
    python3 weight_calib.py --propose --band=90 > build/wc_90.txt   # override lines

--names=FILE (one sf per line) overrides --band. Viewing strips rasterize at a
small realistic size (--view-px, default 56) then upscale NEAREST to --cell so
the thin-line difference is judged the way a scaled-down icon actually renders,
not at the 700px sizes where everything looks heavy.
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import render

METRIC_PX = 256
VIEW_PX = 56
CELL = 200
ROWS_PER_SHEET = 6
LABEL_H = 30
PAD = 8
MIN_GAP_IMPROVE = 0.18   # px: 300 must close the stroke gap by at least this
HEAVY_MARGIN = 1.06      # only bother when Mat@400 is >=6% heavier than SF

BLUE = (30, 90, 200); GRAY = (120, 120, 120); GREEN = (20, 140, 50); RED = (200, 40, 40)


def _font(sz=13):
    for p in ("/System/Library/Fonts/SFNSMono.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def ink_mask(png, px):
    im = render.load_on_white(png, px).convert("L")
    return np.asarray(im) < 128


def stroke_width(mask):
    area = int(mask.sum())
    if area == 0:
        return 0.0
    m = mask
    edge = np.zeros_like(m)
    edge[1:, :]  |= m[1:, :]  & ~m[:-1, :]
    edge[:-1, :] |= m[:-1, :] & ~m[1:, :]
    edge[:, 1:]  |= m[:, 1:]  & ~m[:, :-1]
    edge[:, :-1] |= m[:, :-1] & ~m[:, 1:]
    per = int(edge.sum())
    return 2.0 * area / per if per else 0.0


def sw_sf(sf, px=METRIC_PX):
    s = render.render_sf_svg(sf)
    p = render.svg_to_png(s, px) if s else None
    return stroke_width(ink_mask(p, px)) if p else None


def sw_mat(mat, fill, w, px=METRIC_PX):
    s = render.render_material_svg(mat, weight=w, fill=(1.0 if fill else 0.0))
    p = render.svg_to_png(s, px) if s else None
    return stroke_width(ink_mask(p, px)) if p else None


def decide(a, b, c):
    """a=sw_sf b=sw400 c=sw300 -> ('light'|'keep', reason). Propose light when
    Material@400 is heavier than SF and @300 closes the gap meaningfully."""
    if not a or not b or not c:
        return "keep", "render-fail"
    if b < a * HEAVY_MARGIN:
        return "keep", "400 not heavier than SF"
    if abs(c - a) + MIN_GAP_IMPROVE <= abs(b - a):
        return "light", "300 closer"
    return "keep", "400 already closest"


def candidates(args):
    m = json.load(open(os.path.join(render.OUT_DIR, "sf_to_material.json")))["map"]
    names = None
    for a in args:
        if a.startswith("--names="):
            names = [l.strip() for l in open(a.split("=", 1)[1]) if l.strip()]
    band = None
    for a in args:
        if a.startswith("--band="):
            band = int(a.split("=", 1)[1])
    out = []
    for sf, r in m.items():
        if not r["material"] or r.get("fill"):
            continue
        if r["score"] < 60:
            continue
        if "--any-weight" not in args and r.get("weight", 400) != 400:
            continue
        if names is not None:
            if sf not in names:
                continue
        elif band is not None:
            if not (band <= r["score"] < band + 10):
                continue
        out.append((sf, r))
    return sorted(out, key=lambda x: x[0])


def rows_for(args):
    rows = []
    for sf, r in candidates(args):
        a = sw_sf(sf); b = sw_mat(r["material"], False, 400); c = sw_mat(r["material"], False, 300)
        verdict, why = decide(a, b, c)
        rows.append((sf, r, a, b, c, verdict, why))
    return rows


def measure(args):
    rows = rows_for(args)
    print("%-30s %6s %6s %6s %7s %7s  %-6s %s" %
          ("sf", "sw_sf", "sw400", "sw300", "400/sf", "300/sf", "verdict", "why"))
    n_light = 0
    for sf, r, a, b, c, v, why in rows:
        if a and b and c:
            print("%-30s %6.2f %6.2f %6.2f %7.2f %7.2f  %-6s %s" %
                  (sf, a, b, c, b / a, c / a, v, why))
        else:
            print("%-30s   render-fail" % sf)
        n_light += (v == "light")
    print("\n%d assessed, %d -> light, %d keep" % (len(rows), n_light, len(rows) - n_light))


def propose(args):
    for sf, r, a, b, c, v, why in rows_for(args):
        if v == "light":
            note = "Mat@400 %.2fpx vs SF %.2fpx; @300 %.2fpx closer" % (b, a, c)
            print("%s  %s@light  %d  | %s" % (sf, r["material"], r["score"], note))


def mat_cell(name, fill, w, view_px, cell):
    s = render.render_material_svg(name, weight=w, fill=(1.0 if fill else 0.0))
    p = render.svg_to_png(s, view_px) if s else None
    if not p:
        return None
    small = render.load_on_white(p, view_px)
    return small.resize((cell, cell), Image.NEAREST)


def sf_cell(sf, view_px, cell):
    s = render.render_sf_svg(sf)
    p = render.svg_to_png(s, view_px) if s else None
    if not p:
        return None
    return render.load_on_white(p, view_px).resize((cell, cell), Image.NEAREST)


def strips(args):
    view_px = next((int(a.split("=", 1)[1]) for a in args if a.startswith("--view-px=")), VIEW_PX)
    cell = next((int(a.split("=", 1)[1]) for a in args if a.startswith("--cell=")), CELL)
    prefix = next((a.split("=", 1)[1] for a in args if a.startswith("--prefix=")), "wc")
    only_prop = "--only-proposed" in args
    rows = [r for r in rows_for(args) if (r[5] == "light" or not only_prop)]
    font, hdr = _font(13), _font(12)
    out_dir = os.path.join(render.BUILD_DIR, "sheets")
    os.makedirs(out_dir, exist_ok=True)
    sheets = [rows[i:i + ROWS_PER_SHEET] for i in range(0, len(rows), ROWS_PER_SHEET)]
    for si, sheet in enumerate(sheets):
        cols = 3
        W = PAD + 220 + cols * (cell + PAD)
        H = PAD + len(sheet) * (cell + LABEL_H + PAD)
        img = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(img)
        y = PAD
        for sf, r, a, b, c, v, why in sheet:
            d.text((PAD, y + cell // 2), sf, fill=BLUE, font=font)
            d.text((PAD, y + cell // 2 + 16),
                   "%s  %s" % (r["material"], ("=> LIGHT" if v == "light" else "keep")),
                   fill=(GREEN if v == "light" else GRAY), font=hdr)
            cells = [("SF reg", sf_cell(sf, view_px, cell), a, BLUE),
                     ("Mat 400", mat_cell(r["material"], False, 400, view_px, cell), b, GRAY),
                     ("Mat 300", mat_cell(r["material"], False, 300, view_px, cell), c,
                      GREEN if v == "light" else GRAY)]
            x = PAD + 220
            for lab, im, sw, col in cells:
                if im is not None:
                    img.paste(im, (x, y))
                else:
                    d.rectangle([x, y, x + cell, y + cell], outline=RED, width=3)
                d.text((x + 4, y + cell + 4),
                       "%s  sw=%.2f" % (lab, sw or 0), fill=col, font=hdr)
                x += cell + PAD
            y += cell + LABEL_H + PAD
        path = os.path.join(out_dir, "%s_%02d.png" % (prefix, si))
        img.save(path)
        print("wrote %s (%d rows)" % (path, len(sheet)))


def html(args):
    """Scrollable review page of every proposed @light change: SF reg | Mat 400
    (gray) | Mat 300 (green), inline SVG so it can be zoomed to any size."""
    import finalize, review_bands, html as H
    bandlbl = next((a.split("=", 1)[1] + "s" for a in args if a.startswith("--band=")), "")
    # show every glyph currently SERVED at light (weight 300) so all changes are reviewable
    rows = [r for r in rows_for(args) if r[1].get("weight") == 300]
    px = next((int(a.split("=", 1)[1]) for a in args if a.startswith("--px=")), 64)
    cells = []
    for sf, r, a, b, c, v, why in rows:
        mat = r["material"]
        cells.append(f"""
      <tr>
        <td class="name">{H.escape(sf)}</td>
        <td class="glyph">{finalize.svg_inline('sf', sf)}</td>
        <td class="name">{H.escape(mat)}</td>
        <td class="glyph old">{finalize.svg_inline('mat', mat, 0.0, 400)}<div class=sw>400 · {b:.1f}px</div></td>
        <td class="glyph">{finalize.svg_inline('mat', mat, 0.0, 300)}<div class=sw>300 · {c:.1f}px</div></td>
        <td class="score">SF {a:.1f}px<br>×{b/a:.2f}→×{c/a:.2f}</td>
      </tr>""")
    css_extra = ("svg{width:%dpx;height:%dpx} .glyph.old svg{opacity:.6}"
                 ".sw{font-size:10px;color:#999} td.name{font-size:12px} "
                 ".score{font-size:11px;color:#777}" % (px, px))
    page = ("<!doctype html><meta charset=utf-8><title>Weight calibration</title>"
            f"<style>{review_bands.CSS}\n{css_extra}</style>"
            f"<h1>{bandlbl} weight calibration &mdash; {len(rows)} outline glyphs served at @light</h1>"
            "<p class=lead>SF regular is thinner than Material 400. Each row: "
            "SF&nbsp;regular | Material&nbsp;<b>400</b> (current, gray) | Material&nbsp;"
            "<b>300</b> (proposed, green). stroke px and the SF-relative ratios shown.</p>"
            "<table><tr><th>systemName</th><th>SF</th><th>material</th>"
            "<th>now 400</th><th>&rarr; 300</th><th>stroke</th></tr>"
            + "".join(cells) + "</table>")
    band = next((a.split("=", 1)[1] for a in args if a.startswith("--band=")), None)
    fname = "weights_%ss.html" % band if band else "weights.html"
    out = os.path.join(render.OUT_DIR, "review", fname)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write(page)
    print("wrote %s (%d rows)" % (out, len(rows)))


def main():
    args = sys.argv[1:]
    if "--measure" in args:
        measure(args)
    elif "--html" in args:
        html(args)
    elif "--propose" in args:
        propose(args)
    elif "--strips" in args:
        strips(args)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
