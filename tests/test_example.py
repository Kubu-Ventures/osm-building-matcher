"""End to end on the Murang'a field test: match, score, review page, simulation."""

from pathlib import Path

from osm_building_matcher.cli import main
from osm_building_matcher.review import build_review
from osm_building_matcher.run import run_match
from osm_building_matcher.score import score, score_synthetic
from osm_building_matcher.simulate import simulate

EX = Path(__file__).resolve().parent.parent / "examples" / "muranga-2026-11"


def test_muranga_result_is_reproducible(tmp_path):
    summary = run_match(EX / "points.geojson", tmp_path, EX / "osm-buildings.json")
    assert "Points: 19" in summary
    for name in ("matched-points.geojson", "matched-buildings.geojson", "matches.csv", "summary.txt"):
        assert (tmp_path / name).exists()

    out = score(tmp_path, EX / "truth.csv")
    assert "Best guess right: 10/14" in out
    assert "Right building in top 3: 14/14" in out

    page = build_review(tmp_path, EX / "osm-buildings.json")
    assert "P01" in page.read_text(encoding="utf-8")


def test_simulation_round_trip(tmp_path):
    sim = tmp_path / "sim.geojson"
    k = simulate(EX / "osm-buildings.json", sim, n=20, accuracy=5, seed=1)
    assert k >= 20
    run_match(sim, tmp_path / "res", EX / "osm-buildings.json")
    assert score_synthetic(tmp_path / "res" / "matched-points.geojson").startswith(f"{k} points")


def test_cli_match(tmp_path, capsys):
    main(["match", str(EX / "points.geojson"), "--buildings", str(EX / "osm-buildings.json"),
          "--out", str(tmp_path)])
    assert "Matched to a building: 19" in capsys.readouterr().out
