# Murang'a town field test, 20 Nov 2026

19 points shared as WhatsApp locations while standing outside shops and buildings in the
market area of Murang'a town, Kenya. Most messages include the phone's reported accuracy and
the name of the place.

- `points.geojson`: the points, made with `building-matcher whatsapp` (sender names and photos
  removed)
- `osm-buildings.json`: OSM buildings within 300 m of the points (Overpass, July 2026 data,
  © OpenStreetMap contributors, ODbL)
- `truth.csv`: the real building for each point, checked on the ground and on imagery.
  P07 is a building missing from OSM. P08, P17, P18 and P19 are `skip` because the true
  building was uncertain (P18 and P19 sit by a large structure that is not mapped).

Reproduce:

    building-matcher match points.geojson --buildings osm-buildings.json --out results/
    building-matcher score results/ --truth truth.csv
