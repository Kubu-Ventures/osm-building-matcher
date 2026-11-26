"""Match a points file and write GeoJSON, CSV and a text summary."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from shapely.geometry import mapping

from .matcher import (
    CONFIRM_BELOW,
    DEFAULT_ACCURACY_M,
    SEARCH_RADIUS_M,
    Matcher,
    fetch_buildings,
    load_buildings,
    load_points,
)


def run_match(
    points_path: Path,
    out: Path,
    buildings_path: Path | None = None,
    default_accuracy: float = DEFAULT_ACCURACY_M,
) -> str:
    """Match every point and write the result files into ``out``. Returns the summary."""
    out.mkdir(parents=True, exist_ok=True)
    points = load_points(points_path)
    if not points:
        raise SystemExit(f"No Point features found in {points_path}")
    bpath = buildings_path or fetch_buildings(points, out / "osm-buildings.json")
    buildings = load_buildings(bpath)
    print(f"{len(points)} points, {len(buildings)} buildings loaded")
    if not buildings:
        raise SystemExit("No buildings loaded.")

    lat0 = sum(p.lat for p in points) / len(points)
    lng0 = sum(p.lng for p in points) / len(points)
    m = Matcher(buildings, lat0, lng0, default_accuracy)

    results = []
    by_building: dict[str, list] = defaultdict(list)
    for p in points:
        r = m.match(p.lat, p.lng, p.accuracy_m)
        results.append((p, r))
        if r.building:
            by_building[r.building].append(p.id)

    def same(r) -> int:
        return len(by_building[r.building]) if r.building else 0

    # Points: original properties plus the match.
    feats = []
    for p, r in results:
        props = dict(p.props)
        props.update(
            {
                "matched_building": r.building,
                "confidence": r.confidence,
                "distance_m": r.distance_m,
                "match_step": r.step,
                "needs_confirmation": bool(r.building) and r.confidence < CONFIRM_BELOW,
                "points_on_same_building": same(r),
                "accuracy_used_m": p.accuracy_m or default_accuracy,
                "accuracy_assumed": p.accuracy_m is None,
                "candidates": r.candidates,
            }
        )
        feats.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": {"type": "Point", "coordinates": [p.lng, p.lat]},
            }
        )
    _write_geojson(out / "matched-points.geojson", feats)

    # Buildings: one footprint per matched building, with its point count.
    bfeats = [
        {
            "type": "Feature",
            "properties": {"osm_id": bid, "points": len(pids), "point_ids": pids},
            "geometry": mapping(m.geometry_of(bid)),
        }
        for bid, pids in by_building.items()
    ]
    _write_geojson(out / "matched-buildings.geojson", bfeats)

    with open(out / "matches.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "point_id", "lat", "lng", "accuracy_used_m", "accuracy_assumed",
                "matched_building", "confidence", "distance_m", "match_step",
                "needs_confirmation", "points_on_same_building",
                "cand2_building", "cand2_probability", "cand3_building", "cand3_probability",
            ]
        )
        for p, r in results:
            c = r.candidates + [{}] * (3 - len(r.candidates))
            w.writerow(
                [
                    p.id, p.lat, p.lng, p.accuracy_m or default_accuracy, p.accuracy_m is None,
                    r.building or "", r.confidence,
                    "" if r.distance_m is None else r.distance_m, r.step,
                    bool(r.building) and r.confidence < CONFIRM_BELOW, same(r),
                    c[1].get("building", ""), c[1].get("probability", ""),
                    c[2].get("building", ""), c[2].get("probability", ""),
                ]
            )

    n = len(results)
    matched = [r for _, r in results if r.building]
    inside = sum(r.step == "inside" for r in matched)
    confident = sum(r.confidence >= CONFIRM_BELOW for r in matched)
    shared = {b: v for b, v in by_building.items() if len(v) > 1}
    assumed = sum(p.accuracy_m is None for p, _ in results)
    lines = [
        f"Points: {n}",
        f"Matched to a building: {len(matched)} ({inside} inside a footprint, "
        f"{len(matched) - inside} nearest within range)",
        f"No building within range (possible mapping gap): {n - len(matched)}",
        f"Confident (>= {CONFIRM_BELOW}): {confident}; need a person to confirm: "
        f"{len(matched) - confident}",
        f"Distinct buildings: {len(by_building)}; buildings with 2+ points (possible duplicates): "
        f"{len(shared)} covering {sum(len(v) for v in shared.values())} points",
        f"Accuracy assumed for {assumed} points ({default_accuracy:g} m); "
        f"search radius {SEARCH_RADIUS_M:g} m",
        f"Buildings file: {bpath}",
    ]
    summary = "\n".join(lines)
    (out / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    return summary


def _write_geojson(path: Path, feats: list[dict]) -> None:
    data = {
        "type": "FeatureCollection",
        "attribution": "Buildings © OpenStreetMap contributors (ODbL)",
        "features": feats,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
