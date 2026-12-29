# Offline railway layer

The geometry in `tracks.json` is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
and available under the [Open Database Licence 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
This separate derivative database has its own licence. The MIT licence in the
repository covers the software. The map displays the credit in its lower corner.

The source is [Geofabrik's Hungary extract for 1 January 2026](https://download.geofabrik.de/europe/hungary-260101.osm.pbf),
SHA-256 `de89abf73a0978fac17da27be3629e12e4035e21a0071acbee74f41dea56ba1e`.
The keys refer to the timetable's operating points. Each path is an ordered list
of [latitude, longitude] pairs with a nominal simplification tolerance of 12 m.
A marker gives a common endpoint to all paths meeting at the same stop.

To rebuild, install `osmium` in a development environment, download that dated
extract and run these commands from the repository root.

```powershell
python -m scripts.coverage --inventory output/inventory.csv
python -m scripts.cartography hungary-260101.osm.pbf --inventory output/inventory.csv
```

The routing search favours ordinary railway tracks over sidings and checks
path length against the model link. Complex stations, parallel lines and
junctions can still have multiple plausible routes. A missing match uses
the timetable's own shape fragment or a straight line. The simulator reads
neither this layer nor its map coordinates to decide what trains can do.
