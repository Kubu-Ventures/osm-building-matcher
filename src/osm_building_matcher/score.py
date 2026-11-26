"""Score matches against ground truth.

``truth.csv`` has the columns ``point_id,true_building``, where
true_building is an OSM id (``osm:way/123``), ``not_mapped`` when the real
building is missing from OSM, or ``skip`` / blank to leave the point out.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from .matcher import CONFIRM_BELOW


def score(results_dir: Path, truth_path: Path | None = None) -> str:
    res = Path(results_dir)
    truth_path = truth_path or res / "truth.csv"
    with open(truth_path, encoding="utf-8") as fh:
        truth = {r["point_id"]: (r["true_building"] or "").strip() for r in csv.DictReader(fh)}
    feats = json.loads((res / "matched-points.geojson").read_text(encoding="utf-8"))["features"]
    pts = [f["properties"] for f in feats]
    for p in pts:
        p["id"] = str(p["id"])

    scored = [p for p in pts if truth.get(p["id"], "") not in ("", "skip")]
    mapped = [p for p in scored if truth[p["id"]] != "not_mapped"]
    gaps = [p for p in scored if truth[p["id"]] == "not_mapped"]
    top1 = [p for p in mapped if p["matched_building"] == truth[p["id"]]]
    top3 = [p for p in mapped if truth[p["id"]] in [c["building"] for c in p["candidates"]]]
    conf = [p for p in mapped if p["confidence"] >= CONFIRM_BELOW]
    conf_ok = [p for p in conf if p["matched_building"] == truth[p["id"]]]
    gaps_found = [p for p in gaps if p["matched_building"] is None]

    n = len(mapped)

    def pct(a: list) -> str:
        return f"{len(a)}/{n} ({len(a) / n:.0%})" if n else "0/0"

    lines = [
        f"Points scored: {len(scored)} (skipped or unmarked: {len(pts) - len(scored)})",
        f"On a mapped building: {n}; building not in OSM: {len(gaps)} "
        f"({len(gaps_found)} left unmatched by the matcher)",
        f"Best guess right: {pct(top1)}",
        f"Right building in top 3: {pct(top3)}",
        f"Confident (>= {CONFIRM_BELOW}): {len(conf)}, of which right: {len(conf_ok)}",
        "",
        "Per point (truth -> best guess):",
    ]
    for p in scored:
        t = truth[p["id"]]
        rank = next((i + 1 for i, c in enumerate(p["candidates"]) if c["building"] == t), None)
        if t == "not_mapped":
            mark = "GAP"
        elif p["matched_building"] == t:
            mark = "OK"
        else:
            mark = f"#{rank}" if rank else "MISS"
        conf_s = f"{p['confidence']:.2f}"
        lines.append(
            f"  {p['id']} {mark:4} truth {t}  guess {p['matched_building']} "
            f"({conf_s}, {p['distance_m']} m)  {(p.get('message') or '')[:50]}"
        )

    by_true: dict[str, set] = defaultdict(set)
    by_guess: dict[str, set] = defaultdict(set)
    for p in mapped:
        by_true[truth[p["id"]]].add(p["id"])
        by_guess[p["matched_building"]].add(p["id"])
    lines += ["", "Duplicates (several points on one real building):"]
    dups = [(b, ids) for b, ids in by_true.items() if len(ids) > 1]
    for b, ids in dups:
        caught = any(ids <= g for g in by_guess.values())
        lines.append(f"  {sorted(ids)} on {b}: {'caught' if caught else 'missed'}")
    if not dups:
        lines.append("  none")
    false = [sorted(g) for g in by_guess.values() if len(g) > 1 and len({truth[i] for i in g}) > 1]
    lines.append(f"Points put on one building that are really on different ones: {false or 'none'}")

    out = "\n".join(lines)
    (res / "score.txt").write_text(out + "\n", encoding="utf-8")
    return out


def score_synthetic(matched_points: Path) -> str:
    """Score a simulated run, where each point carries ``true_building``."""
    feats = json.loads(Path(matched_points).read_text(encoding="utf-8"))["features"]
    pts = [f["properties"] for f in feats]
    n = len(pts)
    top1 = sum(p["matched_building"] == p["true_building"] for p in pts)
    top3 = sum(p["true_building"] in [c["building"] for c in p["candidates"]] for p in pts)
    hi = [p for p in pts if p["confidence"] >= CONFIRM_BELOW]
    hi_ok = sum(p["matched_building"] == p["true_building"] for p in hi)
    return (
        f"{n} points: best guess right {top1} ({top1 / n:.0%}), "
        f"right building in top 3 {top3} ({top3 / n:.0%}); "
        f"confident >= {CONFIRM_BELOW}: {len(hi)}, of which right {hi_ok}"
    )
