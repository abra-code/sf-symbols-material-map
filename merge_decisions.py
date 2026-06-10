#!/usr/bin/env python3
"""Fold an agent's per-batch scoring into the decisions store.

The agent reads montages and writes a tiny text file, one icon per line:

    [#]<id> <score> [<pick>|<material>] [| note]

  id        the #N stamped on the montage block (manifest.json)
  score     0-100 visual-similarity
  pick      0-based index into that icon's candidates (0 = the green ">" pick).
            Omit to take the top pick. Use this instead of typing names.
  material  a Material name, only if the right glyph wasn't among the candidates
  note      optional free text after '|'

Rules this script enforces so the agent stays terse:
  * `strong` icons need NO line - they default to (top pick, provisional score).
    Write a line only to override a mismatch or change the score.
  * `ambiguous` icons REQUIRE a line (the agent must pick + score).
  * Every chosen Material name is validated against the renderable set.

It owns decisions.jsonl (rewrites it, deduped by sf, sorted) so the agent never
edits that growing file - only the small batch text.

Usage:
  python3 merge_decisions.py decisions/<batch>.txt [--manifest manifest.json]
"""
import json
import os
import sys

import gen_candidates as gc
import render

DECISIONS = os.path.join(render.ROOT, "decisions", "decisions.jsonl")
DEFERRED = os.path.join(render.BUILD_DIR, "batches", "deferred_strong.jsonl")
ALT_KEEP = 3
DEFER_THRESHOLD = 80   # a `strong` match Sonnet scores below this is set aside for Opus


def parse_batch(path):
    """Return {id: (score, material_or_None, pick_or_None, note)}."""
    out = {}
    for raw in open(path):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        body, _, note = line.partition("|")
        note = note.strip()
        toks = body.split()
        if len(toks) < 2:
            print("  ! skipping unparseable line:", repr(raw.rstrip()))
            continue
        try:
            cid = int(toks[0].lstrip("#"))
            score = int(toks[1])
        except ValueError:
            print("  ! skipping unparseable line:", repr(raw.rstrip()))
            continue
        material, pick = None, None
        if len(toks) >= 3:
            t = toks[2]
            if t.lstrip("-").isdigit():
                pick = int(t)
            else:
                material = t
        out[cid] = (score, material, pick, note)
    return out


def resolve(item, override, ok, provisional):
    """Return (material, score, note, status) for one manifest item."""
    cands = item["candidates"]
    top = item["top"]
    if override is not None:
        score, material, pick, note = override
        if material is None:
            if pick is not None:
                if 0 <= pick < len(cands):
                    material = cands[pick]
                else:
                    return top, score, note, "bad-pick(%d)" % pick
            else:
                material = top
        status = "override"
    elif item["tier"] == "strong":
        material, score, note, status = top, provisional, "", "auto-strong"
    else:  # ambiguous with no line
        return top, None, "", "MISSING"
    if material not in ok:
        status = "INVALID:" + material
    return material, score, note, status


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    manifest_path = os.path.join(render.BUILD_DIR, "manifest.json")
    tier_filter, no_defer = None, False
    for a in sys.argv[1:]:
        if a.startswith("--manifest"):
            manifest_path = a.split("=", 1)[1]
        elif a.startswith("--tier"):
            tier_filter = a.split("=", 1)[1]
        elif a == "--no-defer":
            no_defer = True
    if not args:
        print(__doc__)
        return
    batch = parse_batch(args[0])
    manifest = json.load(open(manifest_path))
    items = {it["id"]: it for it in manifest["items"]}
    provisional = manifest.get("provisional", 95)
    ok = gc.renderable()

    # existing store, deduped by sf
    store = {}
    if os.path.exists(DECISIONS):
        for line in open(DECISIONS):
            line = line.strip()
            if line:
                d = json.loads(line)
                store[d["sf"]] = d

    applied = missing = invalid = 0
    deferred = []
    counts = {"auto-strong": 0, "override": 0}
    for cid, it in items.items():
        if tier_filter and it["tier"] != tier_filter:
            continue
        material, score, note, status = resolve(it, batch.get(cid), ok, provisional)
        if status == "MISSING":
            print("  ! MISSING score for ambiguous #%d %s (candidates: %s)"
                  % (cid, it["sf"], ", ".join(it["candidates"][:gc.MAX_CANDS])))
            missing += 1
            continue
        if status.startswith("INVALID") or status.startswith("bad-pick"):
            print("  ! %s for #%d %s -> %s" % (status, cid, it["sf"], material))
            invalid += 1
            # still record (so it's visible/fixable), but flag in note
            note = (note + " [%s]" % status).strip()
        # weak `strong` match: the script was name-confident but it doesn't look
        # alike -> hand to Opus instead of writing it into the map.
        if (not no_defer) and it["tier"] == "strong" and score < DEFER_THRESHOLD:
            deferred.append({"sf": it["sf"], "sonnet_score": score, "note": note})
            continue
        store[it["sf"]] = {
            "sf": it["sf"], "material": material, "score": score,
            "fill": it["fill"], "alts": [c for c in it["candidates"] if c != material][:ALT_KEEP],
            "note": note, "tier": it["tier"],
        }
        counts[status if status in counts else "override"] = \
            counts.get(status if status in counts else "override", 0) + 1
        applied += 1

    # record script's no-candidate icons as known gaps (material=null), once
    for sf in manifest.get("none", []):
        store.setdefault(sf, {"sf": sf, "material": None, "score": 0, "fill": sf.endswith(".fill"),
                              "alts": [], "note": "no Material equivalent (script found no candidate)",
                              "tier": "none"})

    with open(DECISIONS, "w") as f:
        for sf in sorted(store):
            f.write(json.dumps(store[sf], ensure_ascii=False) + "\n")

    if deferred:                                  # append to the Opus worklist, deduped
        seen = {json.loads(l)["sf"] for l in open(DEFERRED)} if os.path.exists(DEFERRED) else set()
        with open(DEFERRED, "a") as f:
            for d in deferred:
                if d["sf"] not in seen:
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")

    print("merged %d icons  (auto-strong %d, overrides/picks %d)  store now %d"
          % (applied, counts.get("auto-strong", 0), counts.get("override", 0), len(store)))
    if deferred:
        print("  %d weak `strong` matches deferred to Opus -> %s"
              % (len(deferred), os.path.relpath(DEFERRED, render.ROOT)))
    if missing:
        print("  %d ambiguous icons still UNSCORED - add lines and re-run." % missing)
    if invalid:
        print("  %d invalid material/pick - fix and re-run." % invalid)


if __name__ == "__main__":
    main()
