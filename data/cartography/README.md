# Offline railway layer

The geometry in `tracks.json` and the derived path measurements in
`profiles.json` are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
and available under the [Open Database Licence 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
This separate derivative database has its own licence. The MIT licence in the
repository covers the software. The map displays the credit in its lower corner.

The source is [Geofabrik's Hungary extract for 1 January 2026](https://download.geofabrik.de/europe/hungary-260101.osm.pbf),
SHA-256 `de89abf73a0978fac17da27be3629e12e4035e21a0071acbee74f41dea56ba1e`.
The keys refer to the timetable's operating points. Each path is an ordered list
of [latitude, longitude] pairs with a nominal simplification tolerance of 2 m.
A marker gives a common endpoint to all paths meeting at the same stop.

To rebuild, install `osmium` in a development environment, download that dated
extract and run these commands from the repository root.

```powershell
python -m scripts.coverage --inventory output/inventory.csv
python -m scripts.cartography hungary-260101.osm.pbf --inventory output/inventory.csv --raw output/paths.json
python -m scripts.terrain output/paths.json output/elevation --download
```

The routing search favours ordinary railway tracks over sidings and checks
path length against the model link. Complex stations, parallel lines and
junctions can still have multiple plausible routes. A missing match uses
the timetable's own shape fragment or a straight line. Changes to the
display drawing never affect movement times.

## Profile measurements

`scripts.terrain` uses the original railway vertices before drawing
simplification. It skips an entire path if a snap is over 250 m from
the chosen reference, the route is shorter than 25 m, or the distance
differs from the model by more than the larger of 300 m and 15%. A separate
length check runs on the chosen service day. Rejected paths retain their
trains and their ordinary map fallback.

At approximately 100 m spacing, fit circles through three points on the
railway, first 100 m to each side and then 200 m. The radii must have the
same sign and a ratio between 0.7 and 1.3. Keep the larger-window estimate
only if a neighbouring sample agrees to within 35% and the radius lies
between 120 m and 6 km. These screens remove isolated kinks and some
crossovers. They cannot distinguish all station routes. A zero value means
no supported estimate. Array indices run from zero to the last sample at
equal fractions of link distance, starting at the first key in `a|b`.

The elevation series is the median of up to five surface samples within
60 m along the path. Tile hashes are in `profiles.json`. The one-arcsecond
HGT tiles come from [Mapzen terrain on AWS](https://registry.opendata.aws/terrain-tiles/).
Europe terrain data produced using Copernicus data and information funded
by the European Union – EU-DEM layers. Austria terrain data © offene Daten
Österreichs – Digitales Geländemodell Österreich. Global SRTM and GMTED2010
data courtesy of the U.S. Geological Survey. See the [provider and attribution
list](https://github.com/tilezen/joerd/blob/master/docs/attribution.md).

Only the separate, optional [route profile calculation](../../docs/route-profile.md)
uses the radius estimates. The surface heights are strictly a visual aid.
