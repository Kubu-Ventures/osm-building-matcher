"""Command line: ``building-matcher <command> ...``."""

from __future__ import annotations

import argparse
from pathlib import Path

from .matcher import DEFAULT_ACCURACY_M


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="building-matcher",
        description="Match GPS points (ChatMap, WhatsApp, any GeoJSON) to OpenStreetMap buildings.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("match", help="match points to buildings")
    m.add_argument("points", type=Path, help="GeoJSON with Point features")
    m.add_argument("--buildings", type=Path,
                   help="OSM buildings (Overpass JSON or GeoJSON); fetched from Overpass if left out")
    m.add_argument("--out", type=Path, default=Path("results"))
    m.add_argument("--accuracy", type=float, default=DEFAULT_ACCURACY_M,
                   help=f"GPS accuracy in metres for points that have none (default {DEFAULT_ACCURACY_M:g})")

    w = sub.add_parser("whatsapp", help="convert a WhatsApp chat export (.txt) to point GeoJSON")
    w.add_argument("chat", type=Path)
    w.add_argument("out", type=Path)
    w.add_argument("--keep-names", action="store_true",
                   help="keep sender names (they are replaced with reporter-N by default)")

    r = sub.add_parser("review", help="make review.html to mark the true building of each point")
    r.add_argument("results", type=Path, help="folder with matched-points.geojson")
    r.add_argument("buildings", type=Path)
    r.add_argument("--photos", type=Path, help="folder with the photos the points refer to")

    s = sub.add_parser("score", help="score results against truth.csv")
    s.add_argument("results", type=Path)
    s.add_argument("--truth", type=Path, help="default: RESULTS/truth.csv")

    g = sub.add_parser("simulate", help="make synthetic points with known answers")
    g.add_argument("buildings", type=Path)
    g.add_argument("out", type=Path)
    g.add_argument("--n", type=int, default=60, help="buildings to report on")
    g.add_argument("--accuracy", type=float, default=10.0, help="true phone accuracy, m")
    g.add_argument("--seed", type=int, default=7)

    ss = sub.add_parser("score-simulated", help="score a matched simulated run")
    ss.add_argument("matched_points", type=Path)

    a = ap.parse_args(argv)
    if a.cmd == "match":
        from .run import run_match

        print(run_match(a.points, a.out, a.buildings, a.accuracy))
        print(f"\nWrote matched-points.geojson, matched-buildings.geojson, matches.csv, summary.txt to {a.out}")
    elif a.cmd == "whatsapp":
        from .whatsapp import convert

        data = convert(a.chat, a.out, a.keep_names)
        print(f"{len(data['features'])} points -> {a.out}")
    elif a.cmd == "review":
        from .review import build_review

        build_review(a.results, a.buildings, a.photos)
    elif a.cmd == "score":
        from .score import score

        print(score(a.results, a.truth))
    elif a.cmd == "simulate":
        from .simulate import simulate

        k = simulate(a.buildings, a.out, a.n, a.accuracy, a.seed)
        print(f"{k} points on {a.n} buildings -> {a.out}")
    elif a.cmd == "score-simulated":
        from .score import score_synthetic

        print(score_synthetic(a.matched_points))


if __name__ == "__main__":
    main()
