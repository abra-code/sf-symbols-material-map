#!/usr/bin/env python3
"""Rendering helpers for the SF Symbols -> Material Symbols mapping.

glyphsvg already scales each glyph to fit a square `size` box, so we only need:
  glyphsvg -> SVG  ->  sips -> PNG  ->  PIL composites.

sips honors the SVG faithfully (verified: rendered content bbox matches the
glyph's viewBox), unlike qlmanage which anchors glyphs to the corner.
"""
import os
import subprocess
from PIL import Image, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(os.path.dirname(ROOT), "glyphsvg")
GLYPHSVG = os.path.join(REPO, "build", "bin", "glyphsvg")

BUILD_DIR = os.path.join(ROOT, "build")
OUT_DIR = os.path.join(ROOT, "out")
SVG_DIR = os.path.join(BUILD_DIR, "svg")
PNG_DIR = os.path.join(BUILD_DIR, "png")
for d in (SVG_DIR, PNG_DIR):
    os.makedirs(d, exist_ok=True)


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def render_sf_svg(name, size=256, weight="regular"):
    """Extract an SF Symbol glyph to SVG. Returns svg path or None on failure."""
    out = os.path.join(SVG_DIR, "sf__" + name.replace("/", "_") + ".svg")
    r = _run([GLYPHSVG, name, weight, str(size), "--output=" + out])
    return out if (r.returncode == 0 and os.path.exists(out)) else None


def render_material_svg(name, size=256, style="rounded", weight=400, fill=0.0):
    """Extract a Material Symbol glyph to SVG. fill (0-1) drives the FILL axis,
    weight (100-700) the wght axis. Returns svg path or None.
    Non-default axes are encoded in the filename so different weights/fills of
    the same glyph don't collide in the cache."""
    fsuf = "" if fill <= 0 else "__f%d" % int(round(fill * 100))
    wsuf = "" if weight == 400 else "__w%d" % weight
    out = os.path.join(SVG_DIR, "mat__%s__%s%s%s.svg" % (style, name, wsuf, fsuf))
    cmd = [GLYPHSVG, "--material=" + style, name, str(size), "--weight=%d" % weight]
    if fill > 0:
        cmd.append("--fill=%g" % fill)
    cmd.append("--output=" + out)
    r = _run(cmd)
    return out if (r.returncode == 0 and os.path.exists(out)) else None


def svg_to_png(svg_path, size=160):
    """Rasterize an SVG to PNG via sips. Returns the PNG path or None."""
    if not svg_path or not os.path.exists(svg_path):
        return None
    png_path = os.path.join(PNG_DIR, os.path.basename(svg_path)[:-4] + ".png")
    r = _run(["sips", "-z", str(size), str(size), "-s", "format", "png",
              svg_path, "--out", png_path])
    return png_path if (r.returncode == 0 and os.path.exists(png_path)) else None


def load_on_white(png_path, size=160):
    """Load a (possibly transparent) PNG flattened onto white at size x size."""
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    if png_path and os.path.exists(png_path):
        im = Image.open(png_path).convert("RGBA")
        if im.size != (size, size):
            im = im.resize((size, size))
        canvas = Image.alpha_composite(canvas, im)
    return canvas.convert("RGB")


def load_font(size):
    """A system sans-serif TrueType font for montage labels (falls back to PIL)."""
    for path in ("/System/Library/Fonts/Helvetica.ttc",
                 "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()
