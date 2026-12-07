#!/usr/bin/env python3
"""Apply manual, human-reviewed overrides to the decisions store BY SF NAME.

Unlike merge_decisions.py (id/manifest-driven, for batch scoring), this targets
individual icons anywhere in the finished map - the "I spotted a better match"
workflow. It owns decisions.jsonl (rewrites it, sorted) so the store is never
hand-edited.

Input: decisions/overrides.txt, one icon per line:

    <sf-name>  <material>[.fill][@<weight>]  <score>  [| note]

  sf-name    must already exist in decisions.jsonl (warns if not).
   material   the new Material name; validated against the renderable set.
              Append @<weight> to pin the Material wght axis when a thinner/
              heavier stroke matches SF better. Weight can be a number (100-700)
              or a name: @ultralight(100), @thin(200), @light(300), @regular(400),
              @medium(500), @semibold(600), @bold(700). Named weights @heavy and
              @black also map to 700 (Material's max). Omit for default regular.
             Append .fill to force the Material FILL axis ON even when the SF
              name has no .fill suffix (e.g. `stylus.fill` for applepencil, a
              solid pencil); .nofill forces it OFF. Omit to auto-detect fill
              from the SF name's .fill suffix. Combine: `stylus.fill@100`.
             Use `none` or `null` as the material name to clear the mapping
              (sets material to null in decisions.jsonl, indicating no Material
              equivalent exists). Score should reflect why (e.g. "no match").
  score      your re-scored 0-100 VISUAL similarity. A lower visual score is
             fine when the override is a stronger CONCEPTUAL match - say so in
             the note (e.g. "visual 55 but only semantic equivalent").
  note       optional, after '|'.

Comments: a line starting with '#' or '//' is skipped, and a '#' may also trail
a data line to comment it inline (everything from '#' to end-of-line in the part
before '|' is ignored; notes after '|' keep any '#'). Blank lines are skipped.

The previous mapping is preserved as the first alternative, so nothing is lost
and the change is auditable. tier is set to "manual". Idempotent: re-running the
same file reproduces the same store.

    python3 apply_overrides.py decisions/overrides.txt
    python3 finalize.py

--target=fluent applies decisions/fluent_overrides.txt to decisions/fluent_decisions.jsonl:
the same line format with a Fluent base name (`.fill`/`.nofill` choose the filled or regular
face; Fluent has no weight axis, so `@<weight>` is refused), validated against the face it names.

    python3 apply_overrides.py decisions/fluent_overrides.txt --target=fluent
    python3 finalize.py --target=fluent
"""
import json
import os
import sys

import gen_candidates as gc
import render
import targets

DECISIONS = os.path.join(render.ROOT, "decisions", "decisions.jsonl")
ALT_KEEP = 3
DEFAULT_WEIGHT = 400

WEIGHT_NAMES = {
    "ultralight": 100, "thin": 200, "light": 300, "regular": 400,
    "medium": 500, "semibold": 600, "bold": 700,
    "heavy": 700, "black": 700,  # Material folds these into bold
}


def split_axes(token):
    """Parse a Material token with optional fill + weight axes.

        stylus            -> ("stylus", 400, None)   # fill auto-detected from SF
        stylus@200        -> ("stylus", 200, None)
        stylus@thin       -> ("stylus", 200, None)   # named weight
        stylus.fill       -> ("stylus", 400, True)   # force FILL on
        stylus.fill@thin  -> ("stylus", 200, True)
        stylus.nofill     -> ("stylus", 400, False)  # force FILL off

    fill is None when unspecified, so the caller falls back to auto-detecting it
    from the SF name's .fill suffix. An explicit .fill/.nofill is needed when the
    SF name carries no .fill but the Material should still be filled to match
    (e.g. applepencil -> stylus.fill, a solid pencil)."""
    name, _, w = token.partition("@")
    if not w:
        weight = DEFAULT_WEIGHT
    elif w.isdigit():
        weight = int(w)
        if weight < 100 or weight > 700:
            print("  ! warning: weight %d clamped to Material range 100-700" % weight)
            weight = max(100, min(700, weight))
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


def parse(path):
    out = []
    for raw in open(path):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        body, _, note = line.partition("|")
        # Strip a '#' comment from the BODY only. sf/material/score never contain
        # '#', so anything from '#' onward in the pre-'|' part is a comment (this
        # also makes a whole-line '# ...' comment collapse to empty -> skipped).
        # Notes after '|' may legitimately contain '#' (e.g. "(#2)"), so the note
        # is left untouched.
        body = body.split("#", 1)[0]
        note = note.strip()
        toks = body.split()
        if not toks:                       # line was just a '#' comment
            continue
        if len(toks) < 3:
            print("  ! skipping unparseable line:", repr(raw.rstrip()))
            continue
        sf = toks[0]
        try:
            material, weight, fill = split_axes(toks[1])
        except ValueError:
            print("  ! bad weight, skipping:", repr(raw.rstrip()))
            continue
        try:
            score = int(toks[2])
        except ValueError:
            print("  ! bad score, skipping:", repr(raw.rstrip()))
            continue
        if not 0 <= score <= 100:
            print("  ! score outside 0-100, skipping:", repr(raw.rstrip()))
            continue
        out.append((sf, material, weight, fill, score, note))
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return
    overrides = parse(args[0])
    target = targets.from_argv()
    tname, key, fill_key = target["name"], target["key"], target["fill_key"]
    DECISIONS = target["decisions"]
    ok, ok_filled = gc.renderable(tname), gc.renderable(tname, filled=True)

    store = {}
    if os.path.exists(DECISIONS):
        for line in open(DECISIONS):
            line = line.strip()
            if line:
                d = json.loads(line)
                store[d["sf"]] = d

    applied = invalid = unknown = 0
    for sf, material, weight, fill, score, note in overrides:
        if not render.is_sf_name(sf):
            print("  ! INVALID sf name (lowercase letters and digits, joined by single dots): %r" % (sf,))
            invalid += 1
            continue
        # Handle null material (no match)
        is_null = material.lower() in ("none", "null")
        # explicit .fill/.nofill on the token wins; else auto-detect from SF name
        eff_fill = fill if fill is not None else gc.is_filled(sf, tname)
        if tname == "fluent" and weight != DEFAULT_WEIGHT:
            print("  ! Fluent has no weight axis, skipping: %s -> %s@%d" % (sf, material, weight))
            invalid += 1
            continue
        valid = ok_filled if (tname == "fluent" and eff_fill) else ok
        if not is_null and material not in valid:
            print("  ! INVALID material (not renderable): %s -> %s" % (sf, material))
            invalid += 1
            continue
        rec = store.get(sf)
        if rec is None:
            print("  ! UNKNOWN sf (not in store), creating fresh: %s" % sf)
            unknown += 1
            rec = {"sf": sf, key: None, fill_key: eff_fill,
                   "alts": [], "note": "", "tier": "manual"}
        prev = rec.get(key)
        # preserve the previous pick as an alternative, dedup, keep order
        alts = [a for a in ([prev] + rec.get("alts", [])) if a and a != material]
        seen, deduped = set(), []
        for a in alts:
            if a not in seen:
                seen.add(a); deduped.append(a)
        # provenance (the displaced pick) lives in alts[0], so the note stays
        # exactly what the human wrote -> re-running the same file is idempotent.
        rec_out = {
            "sf": sf, key: None if is_null else material, "score": score,
            fill_key: eff_fill,
            "alts": deduped[:ALT_KEEP],
            "note": note,
            "tier": "manual",
        }
        if rec.get("candidates"):            # Fluent rows keep their sheet candidates for the review
            rec_out["candidates"] = rec["candidates"]
        if weight != DEFAULT_WEIGHT:        # keep the store minimal for regular
            rec_out["weight"] = weight
        store[sf] = rec_out
        applied += 1
        wnote = "" if weight == DEFAULT_WEIGHT else " @%d" % weight
        fnote = " +fill" if eff_fill else ""
        print("  %-32s %s -> %s%s%s  (%d)" % (sf, prev, material, wnote, fnote, score))

    with render.atomic_write(DECISIONS) as f:
        for sf in sorted(store):
            f.write(json.dumps(store[sf], ensure_ascii=False) + "\n")

    print("applied %d overrides  store now %d" % (applied, len(store)))
    if invalid:
        print("  %d invalid (not renderable, or a malformed sf name) - fix and re-run." % invalid)
    if unknown:
        print("  %d sf names were not previously in the store." % unknown)


if __name__ == "__main__":
    main()
