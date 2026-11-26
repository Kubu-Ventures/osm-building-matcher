"""Match GPS points to OpenStreetMap building footprints.

The method is the one Matata uses in production:

1. Point in polygon. A building that contains the point leads.
2. Nearest edge. Otherwise the nearest building edge within 30 m
   (accuracy over 50 m widens the search to 1.5 x accuracy, capped at 100 m).
3. Probability. The nearest 10 buildings in range share the match by a 2-D
   Gaussian of distance, with sigma = hypot(accuracy / 1.515, 2 m map error).
4. The top 3 candidates are kept for a person to confirm. A point with no
   building in range stays unmatched, which usually means a mapping gap.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from pyproj import CRS, Transformer
from shapely import STRtree
from shapely.geometry import MultiPolygon, Point, Polygon, shape
from shapely.geometry.base import BaseGeometry

SEARCH_RADIUS_M = 30.0
MAX_SEARCH_RADIUS_M = 100.0
WIDE_ACCURACY_M = 50.0
MAX_CANDIDATES = 3
PROBABILITY_POOL = 10
# A phone's reported accuracy is a ~68% radius; dividing by 1.515 turns it
# into the sigma of a 2-D Gaussian with the same 68% radius.
ACCURACY_TO_SIGMA = 1.515
MAP_SIGMA_M = 2.0
DEFAULT_ACCURACY_M = 15.0
# Matches below this confidence are flagged for a person to confirm.
CONFIRM_BELOW = 0.8

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "osm-building-matcher/0.1"


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------


@dataclass
class InputPoint:
    id: Any
    lat: float
    lng: float
    accuracy_m: float | None
    props: dict = field(default_factory=dict)


def load_points(path: Path) -> list[InputPoint]:
    """Read Point features from GeoJSON (ChatMap exports work as they are).

    GPS accuracy is read from an ``accuracy_m`` or ``accuracy`` property.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    feats = data["features"] if data.get("type") == "FeatureCollection" else [data]
    points = []
    for i, f in enumerate(feats):
        geom = f.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        lng, lat = geom["coordinates"][:2]
        props = f.get("properties") or {}
        acc = props.get("accuracy_m", props.get("accuracy"))
        try:
            acc = float(acc) if acc is not None else None
        except (TypeError, ValueError):
            acc = None
        pid = props.get("id", f.get("id", i))
        points.append(InputPoint(pid, float(lat), float(lng), acc, props))
    return points


def _ring(coords: list[dict]) -> list[tuple[float, float]]:
    return [(c["lon"], c["lat"]) for c in coords if c]


def _valid(poly: BaseGeometry) -> bool:
    return poly.is_valid and poly.area > 0


def load_buildings(path: Path) -> list[tuple[str, BaseGeometry]]:
    """Read Overpass JSON (``out geom``) or GeoJSON; return (osm_id, polygon)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out: list[tuple[str, BaseGeometry]] = []
    if "elements" in data:
        for el in data["elements"]:
            if el["type"] == "way" and el.get("geometry"):
                ring = _ring(el["geometry"])
                if len(ring) >= 4:
                    poly = Polygon(ring)
                    if _valid(poly):
                        out.append((f"osm:way/{el['id']}", poly))
            elif el["type"] == "relation":
                outers = [
                    Polygon(_ring(m["geometry"]))
                    for m in el.get("members", [])
                    if m.get("role") == "outer" and m.get("geometry") and len(m["geometry"]) >= 4
                ]
                outers = [p for p in outers if _valid(p)]
                if outers:
                    out.append((f"osm:relation/{el['id']}", MultiPolygon(outers)))
    else:
        for i, f in enumerate(data.get("features", [])):
            geom = shape(f["geometry"])
            if geom.geom_type not in ("Polygon", "MultiPolygon"):
                continue
            props = f.get("properties") or {}
            fid = str(props.get("@id") or props.get("osm_id") or f.get("id") or i)
            if not fid.startswith("osm:") and "/" in fid:
                fid = "osm:" + fid
            out.append((fid, geom))
    return out


def fetch_buildings(points: list[InputPoint], dest: Path, pad_deg: float = 0.0015) -> Path:
    """Download OSM buildings for the points' bounding box (plus ~150 m)."""
    s = min(p.lat for p in points) - pad_deg
    n = max(p.lat for p in points) + pad_deg
    w = min(p.lng for p in points) - pad_deg
    e = max(p.lng for p in points) + pad_deg
    if (n - s) * (e - w) > 0.05:
        sys.exit("Points cover too large an area for one Overpass request; pass --buildings instead.")
    bbox = f"{s},{w},{n},{e}"
    query = (
        f"[out:json][timeout:180];"
        f"(way[building]({bbox});relation[building][type=multipolygon]({bbox}););out geom;"
    )
    print(f"Fetching OSM buildings for {s:.5f},{w:.5f},{n:.5f},{e:.5f} ...")
    for url in OVERPASS_URLS:
        req = urllib.request.Request(
            url,
            data=urllib.parse.urlencode({"data": query}).encode(),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=200) as r:
                body = r.read()
        except Exception as exc:  # busy server: try the next mirror
            print(f"  {url} failed ({exc}); trying next")
            continue
        if body.lstrip()[:1] == b"{":
            dest.write_bytes(body)
            return dest
        print(f"  {url} returned a non-JSON page (busy); trying next")
    sys.exit("All Overpass servers are busy. Wait a few minutes and run again.")


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------


def search_radius(acc: float | None) -> float:
    if acc is not None and acc > WIDE_ACCURACY_M:
        return min(acc * 1.5, MAX_SEARCH_RADIUS_M)
    return SEARCH_RADIUS_M


def sigma_m(acc: float | None, default_accuracy: float = DEFAULT_ACCURACY_M) -> float:
    a = acc if acc and acc > 0 else default_accuracy
    return math.hypot(a / ACCURACY_TO_SIGMA, MAP_SIGMA_M)


def probabilities(dists: list[float], sigma: float) -> list[float]:
    if not dists:
        return []
    w = [math.exp(-(d * d) / (2 * sigma * sigma)) for d in dists]
    t = sum(w)
    if t <= 0:
        return [1 / len(w)] * len(w)
    return [x / t for x in w]


@dataclass
class Match:
    building: str | None
    confidence: float
    distance_m: float | None
    step: str  # inside | nearest | no_building
    candidates: list[dict]


class Matcher:
    """Spatial index of buildings in a local UTM projection (metres)."""

    def __init__(
        self,
        buildings: list[tuple[str, BaseGeometry]],
        lat0: float,
        lng0: float,
        default_accuracy: float = DEFAULT_ACCURACY_M,
    ):
        zone = int((lng0 + 180) // 6) + 1
        epsg = (32700 if lat0 < 0 else 32600) + zone
        tr = Transformer.from_crs(4326, CRS.from_epsg(epsg), always_xy=True)
        self._fwd = tr.transform
        self.default_accuracy = default_accuracy
        self.ids = [b[0] for b in buildings]
        self.geoms_ll = [b[1] for b in buildings]
        self.geoms = list(
            shapely.transform(
                self.geoms_ll,
                lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1])),
            )
        )
        self.tree = STRtree(self.geoms)

    def match(self, lat: float, lng: float, acc: float | None = None) -> Match:
        p = Point(self._fwd(lng, lat))
        radius = search_radius(acc)
        idx = self.tree.query(p.buffer(radius))
        near = sorted((self.geoms[i].distance(p), i) for i in idx)
        near = [(d, i) for d, i in near if d <= radius]
        if not near:
            return Match(None, 0.0, None, "no_building", [])
        # A containing building has distance 0, so it sorts first.
        lead_d, lead_i = near[0]
        pool = near[:PROBABILITY_POOL]
        probs = probabilities([d for d, _ in pool], sigma_m(acc, self.default_accuracy))
        cands = [
            {"building": self.ids[i], "distance_m": round(d, 1), "probability": round(pr, 3)}
            for (d, i), pr in zip(pool, probs)
        ][:MAX_CANDIDATES]
        return Match(
            building=self.ids[lead_i],
            confidence=round(probs[0], 3),
            distance_m=round(lead_d, 1),
            step="inside" if lead_d == 0 else "nearest",
            candidates=cands,
        )

    def geometry_of(self, building_id: str) -> BaseGeometry:
        if not hasattr(self, "_index"):
            self._index = {bid: i for i, bid in enumerate(self.ids)}
        return self.geoms_ll[self._index[building_id]]
