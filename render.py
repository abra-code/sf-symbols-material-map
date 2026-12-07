#!/usr/bin/env python3
"""Rendering helpers for the SF Symbols -> Material Symbols mapping.

glyphsvg already scales each glyph to fit a square `size` box, so we only need:
  glyphsvg -> SVG  ->  sips -> PNG  ->  PIL composites.

sips honors the SVG faithfully (verified: rendered content bbox matches the
glyph's viewBox), unlike qlmanage which anchors glyphs to the corner.
"""
import contextlib
import os
import re
import subprocess
import sys
import tempfile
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


FLUENT_SET = os.path.join(REPO, "sets", "fluent")

# glyphsvg finds the Material set through GLYPHSVG_MATERIAL_DIR or the current directory, and the
# scripts run from this repo, so point it at the peer checkout unless the caller already did.
_ENV = dict(os.environ)
_ENV.setdefault("GLYPHSVG_MATERIAL_DIR", os.path.join(REPO, "material"))
if "GLYPHSVG_MATERIAL_DIR" in os.environ:
    print("note: Material set from GLYPHSVG_MATERIAL_DIR: %s" % os.environ["GLYPHSVG_MATERIAL_DIR"],
          file=sys.stderr)

# The longest a single glyphsvg or sips call may take. One glyph takes well under a second.
RUN_TIMEOUT = 120


# The shape of an SF Symbols name: words of lowercase letters and digits joined by single dots, as
# every one of the 7,007 is. ActionUI writes these names into a map of space-separated lines, so a
# name with a space or a line break in it would become a forged row there; every script that takes
# SF names from a file checks them with this.
SF_NAME_RE = re.compile(r"[a-z0-9]+(?:\.[a-z0-9]+)*")


def is_sf_name(name):
    """True when name has the shape of an SF Symbols name (see SF_NAME_RE)."""
    return isinstance(name, str) and SF_NAME_RE.fullmatch(name) is not None


# Any glyph name handed to glyphsvg, from any set: it starts with a letter or digit and holds only
# letters, digits, dots and underscores (every SF, Material and Fluent name does). glyphsvg reads an
# argument with an option prefix as an option wherever it stands and has no "--" marker, so a name
# such as "--font-file=/some/path" would change what it loads; a name with "/" or ".." would point
# the output file elsewhere.
GLYPH_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._]*")


def is_glyph_name(name):
    """True when name is safe to pass to glyphsvg and to use in a cache file name."""
    return isinstance(name, str) and GLYPH_NAME_RE.fullmatch(name) is not None and ".." not in name


def _run(cmd):
    """Run a tool; a call that hangs past RUN_TIMEOUT counts as a failed call."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, env=_ENV, timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, -1, "", "timed out after %d s" % RUN_TIMEOUT)


def _rendered(out, r):
    """out when the call succeeded and wrote it, else None. A failed or timed-out call may leave
    a partial file, and callers reuse any file that exists, so it is removed."""
    if r.returncode == 0 and os.path.exists(out):
        return out
    try:
        os.unlink(out)
    except OSError:
        pass
    return None


@contextlib.contextmanager
def atomic_write(path):
    """Open path for writing through a temporary file in the same folder, moved over path only
    when the block finishes, so an interrupted run leaves the previous file whole. The new file
    keeps the old one's permissions (or the usual ones for a new file)."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix="." + os.path.basename(path) + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            try:
                mode = os.stat(path).st_mode & 0o777
            except FileNotFoundError:
                umask = os.umask(0)
                os.umask(umask)
                mode = 0o666 & ~umask
            os.fchmod(f.fileno(), mode)
            yield f
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def render_sf_svg(name, size=256, weight="regular"):
    """Extract an SF Symbol glyph to SVG. Returns svg path or None on failure."""
    if not is_glyph_name(name):
        return None
    out = os.path.join(SVG_DIR, "sf__" + name.replace("/", "_") + ".svg")
    r = _run([GLYPHSVG, name, weight, str(size), "--output=" + out])
    return _rendered(out, r)


def render_material_svg(name, size=256, style="rounded", weight=400, fill=0.0):
    """Extract a Material Symbol glyph to SVG. fill (0-1) drives the FILL axis,
    weight (100-700) the wght axis. Returns svg path or None.
    Non-default axes are encoded in the filename so different weights/fills of
    the same glyph don't collide in the cache."""
    if not is_glyph_name(name):
        return None
    fsuf = "" if fill <= 0 else "__f%d" % int(round(fill * 100))
    wsuf = "" if weight == 400 else "__w%d" % weight
    out = os.path.join(SVG_DIR, "mat__%s__%s%s%s.svg" % (style, name, wsuf, fsuf))
    cmd = [GLYPHSVG, "--material=" + style, name, str(size), "--weight=%d" % weight]
    if fill > 0:
        cmd.append("--fill=%g" % fill)
    cmd.append("--output=" + out)
    r = _run(cmd)
    return _rendered(out, r)


def render_fluent_svg(name, filled=False, size=256):
    """Extract a Fluent System Icons glyph (Resizable family) to SVG. Fluent has no FILL axis: the
    filled drawing is a separate face of the same base name. Returns svg path or None."""
    if not is_glyph_name(name):
        return None
    face = "filled" if filled else "regular"
    out = os.path.join(SVG_DIR, "flu__%s__%s.svg" % (face, name))
    r = _run([GLYPHSVG, "--set=" + FLUENT_SET, "--face=" + face, name, str(size), "--output=" + out])
    return _rendered(out, r)


def render_target_svg(target, name, fill=False):
    """The candidate glyph for a target set ("material" or "fluent"), drawn filled for .fill rows."""
    if target == "fluent":
        return render_fluent_svg(name, filled=fill)
    return render_material_svg(name, fill=1.0 if fill else 0.0)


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
