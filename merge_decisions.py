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

With --target=fluent the store is decisions/fluent_decisions.jsonl and the manifest
build/fluent_manifest.json; Fluent has no provisional score, so every icon needs a
line, and a .fill row may only pick a name that has Fluent's filled face.

Usage:
  python3 merge_decisions.py decisions/<batch>.txt [--manifest=manifest.json]
                             [--tier=strong|ambiguous] [--no-defer] [--target=material|fluent]
"""
import json
import os
import sys

import gen_candidates as gc
import render
import targets

ALT_KEEP = 3
DEFER_THRESHOLD = 80   # a `strong` match Sonnet scores below this is set aside for Opus


def parse_batch(path):
    """Return ({id: (score, material_or_None, pick_or_None, note)}, refused_ids, bad_lines).

    A line whose score is outside 0-100 or unreadable is refused by id, so its icon is neither
    stored nor given the default top pick; a line without a readable id or score is counted in
    bad_lines."""
    out, refused, bad_lines = {}, set(), 0
    for raw in open(path):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        body, _, note = line.partition("|")
        note = note.strip()
        toks = body.split()
        cid = score = None
        try:
            cid = int(toks[0].lstrip("#"))
            score = int(toks[1])
        except (IndexError, ValueError):
            print("  ! skipping unparseable line:", repr(raw.rstrip()))
            bad_lines += 1
            if cid is not None:     # a readable id with no readable score: no default either
                refused.add(cid)
            continue
        if not 0 <= score <= 100:
            print("  ! score outside 0-100, skipping:", repr(raw.rstrip()))
            refused.add(cid)
            continue
        material, pick = None, None
        if len(toks) >= 3:
            t = toks[2]
            if t.lstrip("-").isdigit():
                pick = int(t)
            else:
                material = t
        out[cid] = (score, material, pick, note)
    return out, refused, bad_lines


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
    elif item["tier"] == "strong" and provisional is not None:
        material, score, note, status = top, provisional, "", "auto-strong"
    else:  # ambiguous (or any icon of a target without a provisional score) with no line
        return top, None, "", "MISSING"
    if material not in ok:
        status = "INVALID:" + material
    return material, score, note, status


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    target = targets.from_argv()
    tname, key, fill_key = target["name"], target["key"], target["fill_key"]
    DECISIONS, DEFERRED = target["decisions"], target["deferred"]
    manifest_path = target["manifest"]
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
    batch, refused, bad_lines = parse_batch(args[0])
    manifest = json.load(open(manifest_path))
    items = {it["id"]: it for it in manifest["items"]}
    if manifest.get("target", "material") != tname:
        sys.exit("manifest %s was built for --target=%s, not %s"
                 % (manifest_path, manifest.get("target", "material"), tname))
    provisional = manifest.get("provisional", 95)
    ok_all, ok_filled = gc.renderable(tname), gc.renderable(tname, filled=True)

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
        # validate against the face the manifest drew (what the scorer saw, and what is stored)
        ok = ok_filled if (tname == "fluent" and it["fill"]) else ok_all
        if cid in refused and cid not in batch:     # its line was refused: no default either
            invalid += 1
            continue
        material, score, note, status = resolve(it, batch.get(cid), ok, provisional)
        if status == "MISSING":
            print("  ! MISSING score for %s #%d %s (candidates: %s)"
                  % (it["tier"], cid, it["sf"], ", ".join(it["candidates"][:gc.MAX_CANDS])))
            missing += 1
            continue
        if status.startswith("INVALID") or status.startswith("bad-pick"):
            # not stored (as apply_overrides.py does): a flagged row in the store would reach
            # the deliverables if nobody fixed it; the line is fixed and the batch re-run instead
            print("  ! %s for #%d %s -> %s" % (status, cid, it["sf"], material))
            invalid += 1
            continue
        # weak `strong` match: the script was name-confident but it doesn't look
        # alike -> hand to Opus instead of writing it into the map. A target without a provisional
        # score (Fluent) is scored carefully already, so nothing is deferred.
        if (not no_defer) and provisional is not None and it["tier"] == "strong" \
                and score < DEFER_THRESHOLD:
            deferred.append({"sf": it["sf"], "sonnet_score": score, "note": note})
            continue
        store[it["sf"]] = {
            "sf": it["sf"], key: material, "score": score,
            fill_key: it["fill"], "alts": [c for c in it["candidates"] if c != material][:ALT_KEEP],
            "note": note, "tier": it["tier"],
        }
        if tname == "fluent":                     # the review shows every candidate in sheet order
            store[it["sf"]]["candidates"] = it["candidates"]
        counts[status if status in counts else "override"] = \
            counts.get(status if status in counts else "override", 0) + 1
        applied += 1

    # record script's no-candidate icons as known gaps (material=null), once
    for sf in manifest.get("none", []):
        store.setdefault(sf, {"sf": sf, key: None, "score": 0, fill_key: gc.is_filled(sf, tname),
                              "alts": [], "note": "no %s equivalent (script found no candidate)"
                              % target["label"], "tier": "none"})

    with render.atomic_write(DECISIONS) as f:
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
        print("  %d weak `strong` matches deferred for a careful pass -> %s"
              % (len(deferred), os.path.relpath(DEFERRED, render.ROOT)))
    if missing:
        print("  %d icons still UNSCORED - add lines and re-run." % missing)
    if invalid:
        print("  %d invalid material/pick/score - not stored; fix and re-run." % invalid)
    if bad_lines:
        print("  %d unparseable lines - fix and re-run." % bad_lines)
    if invalid or bad_lines or refused:     # refused: also a line another line overrode, or an unknown id
        sys.exit(1)


if __name__ == "__main__":
    main()
