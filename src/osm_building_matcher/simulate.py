"""Make synthetic reports with known answers, to test the matcher on any area.

Random buildings are picked, a reporter stands at a random spot inside each,
and the pin is moved by GPS error for a phone that reports ``accuracy`` metres
(a 68% radius). About a quarter of buildings get 2 or 3 reports, as real
duplicates do. Each point carries ``true_building`` for scoring.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from shapely.geometry import Point

from .matcher import ACCURACY_TO_SIGMA, load_buildings

METRES_PER_DEGREE = 111_320


def simulate(buildings_path: Path, out: Path, n: int = 60, accuracy: float = 10.0,
             seed: int = 7) -> int:
    rng = random.Random(seed)
    blds = load_buildings(buildings_path)
    if n > len(blds):
        raise SystemExit(f"Asked for {n} buildings but the file has {len(blds)}.")
    sigma_deg = accuracy / ACCURACY_TO_SIGMA / METRES_PER_DEGREE
    feats, k = [], 0
    for bid, poly in rng.sample(blds, n):
        reports = rng.choices([1, 2, 3], weights=[75, 18, 7])[0]
        minx, miny, maxx, maxy = poly.bounds
        for _ in range(reports):
            while True:
                x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
                if poly.contains(Point(x, y)):
                    break
            k += 1
            feats.append(
                {
                    "type": "Feature",
                    "properties": {"id": f"sim-{k}", "message": "simulated report",
                                   "accuracy_m": accuracy, "true_building": bid},
                    "geometry": {
                        "type": "Point",
                        "coordinates": [round(x + rng.gauss(0, sigma_deg), 7),
                                        round(y + rng.gauss(0, sigma_deg), 7)],
                    },
                }
            )
    Path(out).write_text(json.dumps({"type": "FeatureCollection", "features": feats}, indent=1))
    return len(feats)
