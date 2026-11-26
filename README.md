# osm-building-matcher

Match GPS points to the OpenStreetMap building they were taken at.

People share locations from phones all the time: a WhatsApp pin, a
[ChatMap](https://chatmap.hotosm.org) export, a field survey. Each pin is a few metres off,
and in dense areas the nearest building is often the wrong one. This tool takes those points
and suggests the right building for each, with a confidence score, the top 3 candidates for a
person to confirm, and a flag when several points land on the same building.

It is built for mapping teams and responders who collect locations over WhatsApp or ChatMap
and need to know which building each report is about.

It is the building-matching step from [Matata](https://www.matatacrisis.xyz), a crisis damage
reporting platform, pulled out as a standalone tool. It needs no server and no database.

## Results

![Murang'a test: WhatsApp pins and the buildings they were matched to](docs/muranga-market-area.png)

Murang'a town, Kenya, 20 Nov 2026. 19 WhatsApp location pins taken outside shops and
buildings, each with the phone's reported accuracy, then checked against the real building on
the ground. The data is in [`examples/muranga-2026-11`](examples/muranga-2026-11).

| | Points |
|---|---|
| Right building in the top 3 suggestions | 14 of 14 |
| Right building as the first guess | 10 of 14 |
| Building missing from OSM | 1 (P07) |
| Left out (unsure of the true building) | 4 |

Three of the four first-guess misses (P04, P09, P11) were shops in a row of adjoining outlines,
where the pin fell on the neighbour. In all four the right building was second or third. Points
under 0.8 confidence (10 of 19 here) are the ones a person should confirm.

## Install

    pip install git+https://github.com/Kubu-Ventures/osm-building-matcher

Python 3.10 or newer. Dependencies are shapely, pyproj and numpy.

## Use

    # Match a GeoJSON of points. Buildings for the area are fetched from Overpass.
    building-matcher match points.geojson --out results/

    # Or use a buildings file you already have (Overpass JSON or GeoJSON).
    building-matcher match points.geojson --buildings osm-buildings.json --out results/

Points are read from any GeoJSON with Point features, so a ChatMap export works as it is. If a
point has an `accuracy_m` or `accuracy` property, that GPS accuracy is used. Otherwise 15 m is
assumed (change it with `--accuracy 10`).

Straight from a WhatsApp chat export (the `.txt` inside the zip):

    building-matcher whatsapp "WhatsApp Chat with Survey.txt" points.geojson

Each shared location is one point. Texts and photos the same person sends after it belong to
that point, and "Accurate to 8 m" in a text becomes its accuracy. Sender names are replaced with
`reporter-1`, `reporter-2` and so on, unless you pass `--keep-names`.

### Output

In the `--out` folder:

- `matched-points.geojson`: every point with its original properties, plus `matched_building`
  (`osm:way/...`), `confidence`, `distance_m`, `match_step` (`inside`, `nearest` or
  `no_building`), `needs_confirmation`, `points_on_same_building` and the top 3 `candidates`
- `matched-buildings.geojson`: one footprint per matched building with its point count, for a
  map of buildings instead of dots
- `matches.csv`: the same as a spreadsheet
- `summary.txt`

## How matching works

1. **Inside a footprint.** If the point falls inside a building, that building leads.
2. **Nearest edge.** Otherwise the building with the nearest edge within 30 m leads. A point
   with accuracy worse than 50 m searches 1.5 times its accuracy, up to 100 m.
3. **Probability.** The nearest 10 buildings in range share the match by a 2-D Gaussian of
   distance. Sigma combines the phone's accuracy with 2 m of map error, so a precise phone gives
   a confident match and a vague one spreads it out.
4. **A person confirms.** The top 3 are kept, and matches under 0.8 confidence are flagged.
   A point with no building in range stays unmatched, which usually means the building is not
   mapped yet.

## Test it on your own area

Mark the true buildings on a map, then score:

    building-matcher review results/ osm-buildings.json --photos path/to/photos
    # open results/review.html, click the real building for each point,
    # then "Download truth.csv" into results/
    building-matcher score results/

`truth.csv` has two columns, `point_id,true_building`. Use an OSM id, `not_mapped` when the
building is missing from OSM, or `skip`.

Without field data, you can simulate reports with known answers on any buildings file:

    building-matcher simulate osm-buildings.json sim.geojson --n 60 --accuracy 10
    building-matcher match sim.geojson --buildings osm-buildings.json --out sim-results/
    building-matcher score-simulated sim-results/matched-points.geojson

## Reproduce the Murang'a result

    building-matcher match examples/muranga-2026-11/points.geojson \
        --buildings examples/muranga-2026-11/osm-buildings.json --out results/
    building-matcher score results/ --truth examples/muranga-2026-11/truth.csv

## Development

    pip install -e ".[dev]"
    pytest

## License

Code: Apache 2.0, © 2026 Origin Apex Solutions Africa Limited.
Building data in `examples/`: © OpenStreetMap contributors, available under the
[ODbL](https://www.openstreetmap.org/copyright).
