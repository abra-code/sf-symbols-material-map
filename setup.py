#!/usr/bin/env python3
"""One-time (and idempotent) environment setup for the SF → Material pipeline.

Run this once before using any other script:
    python3 setup.py

What it does:
  1. Checks Python dependencies (Pillow) — installs with pip if approved.
  2. Ensures the glyphsvg peer repo is present (prompts to clone or download).
  3. Ensures Material Symbols data (fonts + metadata) is downloaded.
  4. Builds the glyphsvg binary (skips if already up-to-date).
  5. Checks sips is available (macOS SVG→PNG rasterizer).
  6. Creates build/ subdirectories and out/.
  7. Generates build/sf_names_all.txt from glyphsvg's name list.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
GLYPHSVG_DIR = os.path.join(os.path.dirname(ROOT), "glyphsvg")
GLYPHSVG_BIN = os.path.join(GLYPHSVG_DIR, "build", "bin", "glyphsvg")
MATERIAL_DIR = os.path.join(GLYPHSVG_DIR, "material")
SF_NAMES_SRC = os.path.join(GLYPHSVG_DIR, "sfmap", "names_7.2.txt")
BUILD_DIR = os.path.join(ROOT, "build")
OUT_DIR = os.path.join(ROOT, "out")

OK   = "\033[32m✓\033[0m"
WARN = "\033[33m!\033[0m"
ERR  = "\033[31m✗\033[0m"
STEP = "\033[1m→\033[0m"


def banner(msg):
    print("\n%s %s" % (STEP, msg))


def ask(prompt):
    """Prompt for y/n at the terminal; returns True for yes."""
    try:
        return input(prompt + " [y/N] ").strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


# ---------------------------------------------------------------------------
# 1. Python dependencies
# ---------------------------------------------------------------------------

banner("Checking Python dependencies")
try:
    import PIL
    print("  %s Pillow %s" % (OK, PIL.__version__))
except ImportError:
    print("  %s Pillow is not installed." % WARN)
    if ask("  Install Pillow now via pip?"):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "pillow"])
        if r.returncode != 0:
            print("  %s pip install failed. Run manually:  pip install pillow" % ERR)
            sys.exit(1)
        print("  %s Pillow installed." % OK)
    else:
        print("  %s Pillow is required. Install it with:  pip install pillow" % ERR)
        sys.exit(1)
try:
    import numpy
    print("  %s numpy %s" % (OK, numpy.__version__))
except ImportError:
    print("  %s numpy is not installed; only weight_calib.py needs it (pip install numpy)." % WARN)

# ---------------------------------------------------------------------------
# 2. glyphsvg repo
# ---------------------------------------------------------------------------

banner("Checking glyphsvg repo")
if os.path.isdir(GLYPHSVG_DIR):
    print("  %s glyphsvg found at %s" % (OK, os.path.relpath(GLYPHSVG_DIR, ROOT)))
else:
    print("  %s glyphsvg not found at %s" % (WARN, os.path.relpath(GLYPHSVG_DIR, ROOT)))
    git = shutil.which("git")
    if git:
        print("  git is available. Cloning abra-code/glyphsvg …")
        r = subprocess.run([git, "clone", "https://github.com/abra-code/glyphsvg.git",
                            GLYPHSVG_DIR])
        if r.returncode == 0:
            print("  %s cloned successfully." % OK)
        else:
            print("  %s git clone failed (exit %d); its messages are above." % (ERR, r.returncode))
            print("\n  Please clone manually:\n"
                  "    git clone https://github.com/abra-code/glyphsvg.git %s"
                  % os.path.relpath(GLYPHSVG_DIR, ROOT))
            sys.exit(1)
    else:
        print("  git not found. Download the zip from:")
        print("    https://github.com/abra-code/glyphsvg/archive/refs/heads/main.zip")
        print("  and unzip it as: %s" % os.path.relpath(GLYPHSVG_DIR, ROOT))
        sys.exit(1)

# ---------------------------------------------------------------------------
# 3. Material Symbols data
# ---------------------------------------------------------------------------

banner("Checking Material Symbols data")
need_download = False
for fname in ("MaterialSymbolsRounded.codepoints", "MaterialSymbolsRounded.ttf",
              "material_symbols_metadata.json"):
    path = os.path.join(MATERIAL_DIR, fname)
    if os.path.exists(path):
        print("  %s %s" % (OK, fname))
    else:
        print("  %s %s missing" % (WARN, fname))
        need_download = True

if need_download:
    dl = os.path.join(MATERIAL_DIR, "download.sh")
    if not os.path.exists(dl):
        print("  %s download.sh not found in %s" % (ERR, os.path.relpath(MATERIAL_DIR, ROOT)))
        sys.exit(1)
    print("  Downloading Material Symbols data (this may take a minute) …")
    r = subprocess.run(["bash", dl], cwd=MATERIAL_DIR)
    if r.returncode != 0:
        print("  %s download failed. Check your internet connection and retry." % ERR)
        sys.exit(1)
    print("  %s Material Symbols data downloaded." % OK)

# ---------------------------------------------------------------------------
# 4. Build glyphsvg binary
# ---------------------------------------------------------------------------

banner("Building glyphsvg binary")
build_sh = os.path.join(GLYPHSVG_DIR, "build.sh")
if not os.path.exists(build_sh):
    print("  %s build.sh not found in %s" % (ERR, os.path.relpath(GLYPHSVG_DIR, ROOT)))
    sys.exit(1)

if os.path.exists(GLYPHSVG_BIN):
    bin_mtime = os.path.getmtime(GLYPHSVG_BIN)
    src_dir = os.path.join(GLYPHSVG_DIR, "source")
    newer = any(
        os.path.getmtime(os.path.join(dp, f)) > bin_mtime
        for dp, _, files in os.walk(src_dir)
        for f in files
    ) if os.path.isdir(src_dir) else False
    if not newer:
        print("  %s glyphsvg binary is up-to-date." % OK)
    else:
        print("  Source is newer than binary — rebuilding …")
        r = subprocess.run(["bash", build_sh], cwd=GLYPHSVG_DIR)
        if r.returncode != 0:
            print("  %s Build failed." % ERR)
            sys.exit(1)
        print("  %s Rebuilt." % OK)
else:
    print("  Binary not found — building …")
    r = subprocess.run(["bash", build_sh], cwd=GLYPHSVG_DIR)
    if r.returncode != 0:
        print("  %s Build failed." % ERR)
        sys.exit(1)
    print("  %s Built successfully." % OK)

# ---------------------------------------------------------------------------
# 5. sips (macOS SVG→PNG rasterizer)
# ---------------------------------------------------------------------------

banner("Checking sips")
if shutil.which("sips"):
    print("  %s sips found." % OK)
else:
    print("  %s sips not found. This pipeline requires macOS (sips is built-in)." % ERR)
    sys.exit(1)

# ---------------------------------------------------------------------------
# 6. Create build/ subdirectories and out/
# ---------------------------------------------------------------------------

banner("Creating output directories")
for subdir in ("", "svg", "png", "sheets", "batches"):
    os.makedirs(os.path.join(BUILD_DIR, subdir) if subdir else BUILD_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)
print("  %s build/  (svg, png, sheets, batches)" % OK)
print("  %s out/" % OK)

# ---------------------------------------------------------------------------
# 7. Generate build/sf_names_all.txt
# ---------------------------------------------------------------------------

banner("Generating build/sf_names_all.txt")
if not os.path.exists(SF_NAMES_SRC):
    print("  %s Source not found: %s" % (ERR, os.path.relpath(SF_NAMES_SRC, ROOT)))
    sys.exit(1)

names = sorted(l.strip() for l in open(SF_NAMES_SRC) if l.strip())
dest = os.path.join(BUILD_DIR, "sf_names_all.txt")
with open(dest, "w") as f:
    f.write("\n".join(names) + "\n")
print("  %s %d names written to build/sf_names_all.txt." % (OK, len(names)))

# ---------------------------------------------------------------------------

print("\n\033[32mEnvironment ready.\033[0m  Next: python3 montage.py build/sf_names_all.txt --prefix=bNN\n")
