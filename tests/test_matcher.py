import json
import math
from pathlib import Path

import pytest
from shapely.geometry import Polygon

from osm_building_matcher.matcher import (
    MAX_SEARCH_RADIUS_M,
    SEARCH_RADIUS_M,
    Matcher,
    load_buildings,
    load_points,
    probabilities,
    search_radius,
    sigma_m,
)

LAT0, LNG0 = -0.72, 37.16
M_PER_DEG = 111_320


def offset(dx_m: float, dy_m: float) -> tuple[float, float]:
    """(lat, lng) a given number of metres east/north of the origin."""
    return LAT0 + dy_m / M_PER_DEG, LNG0 + dx_m / (M_PER_DEG * math.cos(math.radians(LAT0)))


def square(x0: float, y0: float, size: float = 10.0) -> Polygon:
    """A size x size m building with its south-west corner x0, y0 m from the origin."""
    corners = [offset(x0, y0), offset(x0 + size, y0), offset(x0 + size, y0 + size), offset(x0, y0 + size)]
    return Polygon([(lng, lat) for lat, lng in corners])


@pytest.fixture
def matcher() -> Matcher:
    # Three 10 m buildings in a row with 5 m gaps: A at 0-10 m, B at 15-25 m, C at 30-40 m.
    blds = [("osm:way/1", square(0, 0)), ("osm:way/2", square(15, 0)), ("osm:way/3", square(30, 0))]
    return Matcher(blds, LAT0, LNG0)


def test_point_inside_a_building_matches_it(matcher):
    r = matcher.match(*offset(20, 5), acc=5)
    assert r.building == "osm:way/2"
    assert r.step == "inside"
    assert r.distance_m == 0


def test_point_outside_matches_nearest_edge(matcher):
    r = matcher.match(*offset(12, 5), acc=5)  # 2 m from A, 3 m from B
    assert r.building == "osm:way/1"
    assert r.step == "nearest"
    assert r.distance_m == pytest.approx(2.0, abs=0.2)
    assert [c["building"] for c in r.candidates][:2] == ["osm:way/1", "osm:way/2"]


def test_no_building_in_range_is_a_possible_gap(matcher):
    r = matcher.match(*offset(200, 200), acc=5)
    assert r.building is None
    assert r.step == "no_building"
    assert r.candidates == []


def test_precise_phone_is_more_confident_than_vague_one(matcher):
    precise = matcher.match(*offset(12, 5), acc=3)
    vague = matcher.match(*offset(12, 5), acc=30)
    assert precise.confidence > vague.confidence


def test_at_most_three_candidates(matcher):
    r = matcher.match(*offset(20, -5), acc=15)
    assert len(r.candidates) == 3
    assert sum(c["probability"] for c in r.candidates) <= 1.0001


def test_search_radius_widens_only_for_poor_accuracy():
    assert search_radius(None) == SEARCH_RADIUS_M
    assert search_radius(40) == SEARCH_RADIUS_M
    assert search_radius(60) == 90
    assert search_radius(500) == MAX_SEARCH_RADIUS_M


def test_sigma_uses_default_when_accuracy_missing():
    assert sigma_m(None, 15) == sigma_m(15)
    assert sigma_m(0, 10) == sigma_m(10)


def test_probabilities_sum_to_one_and_fall_with_distance():
    p = probabilities([0, 5, 10], sigma=5)
    assert sum(p) == pytest.approx(1)
    assert p[0] > p[1] > p[2]
    assert probabilities([], 5) == []


def test_load_points_reads_accuracy(tmp_path: Path):
    path = tmp_path / "p.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"id": "a", "accuracy_m": 8},
         "geometry": {"type": "Point", "coordinates": [37.1, -0.7]}},
        {"type": "Feature", "properties": {"accuracy": "bad"},
         "geometry": {"type": "Point", "coordinates": [37.2, -0.8]}},
        {"type": "Feature", "properties": {}, "geometry": {"type": "LineString", "coordinates": []}},
    ]}))
    pts = load_points(path)
    assert [(p.id, p.accuracy_m) for p in pts] == [("a", 8.0), (1, None)]
    assert (pts[0].lat, pts[0].lng) == (-0.7, 37.1)


def test_load_buildings_from_overpass_and_geojson(tmp_path: Path):
    ring = [{"lat": -0.7, "lon": 37.1}, {"lat": -0.7, "lon": 37.1001},
            {"lat": -0.7001, "lon": 37.1001}, {"lat": -0.7, "lon": 37.1}]
    overpass = tmp_path / "o.json"
    overpass.write_text(json.dumps({"elements": [{"type": "way", "id": 42, "geometry": ring}]}))
    assert [b[0] for b in load_buildings(overpass)] == ["osm:way/42"]

    gj = tmp_path / "b.geojson"
    gj.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"@id": "way/7"},
         "geometry": {"type": "Polygon", "coordinates": [[[37.1, -0.7], [37.1001, -0.7],
                                                          [37.1001, -0.7001], [37.1, -0.7]]]}},
    ]}))
    assert [b[0] for b in load_buildings(gj)] == ["osm:way/7"]
