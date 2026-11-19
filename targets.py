#!/usr/bin/env python3
"""The icon sets this pipeline maps SF Symbols to, and where each one keeps its files.

Material Symbols (Rounded) is the default and the original deliverable. Fluent System Icons
(Resizable family) fills the SF names Material cannot cover; it runs through the same scripts with
--target=fluent and never touches the Material store or output.

  key         field naming the chosen glyph in the store and the output ("material" / "fluent")
  fill_key    field marking the filled drawing ("fill" drives Material's FILL axis; Fluent's
              "filled" selects its filled face)
  show        candidates drawn beside the SF glyph on a careful (top-N) sheet
  provisional score a `strong` icon keeps when the scorer writes no line; None means every icon
              needs an explicit line (Fluent: a wrong score is costly to find later)
"""
import os
import sys

import render

TARGETS = {
    "material": {
        "key": "material", "fill_key": "fill", "label": "Material",
        "decisions": os.path.join(render.ROOT, "decisions", "decisions.jsonl"),
        "out": os.path.join(render.OUT_DIR, "sf_to_material.json"),
        "review": os.path.join(render.OUT_DIR, "review"),
        "manifest": os.path.join(render.BUILD_DIR, "manifest.json"),
        "deferred": os.path.join(render.BUILD_DIR, "batches", "deferred_strong.jsonl"),
        "show": 3, "provisional": 95,
    },
    "fluent": {
        "key": "fluent", "fill_key": "filled", "label": "Fluent",
        "decisions": os.path.join(render.ROOT, "decisions", "fluent_decisions.jsonl"),
        "out": os.path.join(render.OUT_DIR, "sf_to_fluent.json"),
        "review": os.path.join(render.OUT_DIR, "review-fluent"),
        "manifest": os.path.join(render.BUILD_DIR, "fluent_manifest.json"),
        "deferred": os.path.join(render.BUILD_DIR, "batches", "fluent_deferred.jsonl"),
        "show": 5, "provisional": None,
    },
}


def from_argv(argv=None):
    """The target named by --target=<name> (default material). Exits on an unknown name."""
    name = "material"
    for a in (sys.argv[1:] if argv is None else argv):
        if a.startswith("--target="):
            name = a.split("=", 1)[1]
    if name not in TARGETS:
        print("unknown --target=%s (expected one of: %s)" % (name, ", ".join(sorted(TARGETS))),
              file=sys.stderr)
        sys.exit(2)
    return dict(TARGETS[name], name=name)
