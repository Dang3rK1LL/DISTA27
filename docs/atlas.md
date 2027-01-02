# DISTA27 rail atlas

This is a static 3D presentation of the Hungarian rail network. A GTFS
time appears only at a published call. Nothing moves on a timetable, no
delays are generated, and the signal heads have no operational aspects.
The three-car model shows scale and has no assigned trip or platform.

## Two ways to open it

* **Service-day browser**. Run `python -m dista atlas` in the repository,
  then open [the atlas](http://127.0.0.1:8727/atlas/). The date button
  switches to other days within the saved feed. This server accepts no
  simulation requests. The regular simulator also links to the atlas from
  its **3D** control.
* **Meeting copy**. Run `python -m scripts.export_atlas` and double-click
  `output/DISTA27-atlas.html`. This file works offline. Take it alone to
  the meeting. It contains the fonts, WebGL code, map and one timetable.
  After the first export the source folder's `index.html` opens this
  copy as well. Regenerate it after changes. Keep the HTML and raw
  publications local until you have checked their redistribution terms.

Both commands use Python 3.11+ and accept `--date 2026-04-15`. In a
current Chrome or Edge browser use WebGL 2 with graphics acceleration.
All layers load locally. Only following an external citation needs the
internet. On a smaller laptop use full screen.

## A short demonstration

1. Start at **Déli**. The tab marked Departures shows scheduled times.
   **Starting at** scrolls to the first departure at or after the time
   you type. Select a row to show that train's stops and scheduled dwell.
   Search also accepts a name without accents, for example `EC 149`.
2. Use **Direct trains** to compare departure times and inspect the
   stops served between two stations. Return to the station board.
3. Open **Tracks** at Déli and select the link to Kelenföld. The published chainages give
   open-line intervals of 715 and 942 metres. Select the two arrows
   beside the title (**Reverse direction**) and the order changes. These are distances, independent of any speed.
4. Choose **Bicske**. **Track view** moves to the distance cursor.
   **Overview** frames the whole route again.
   Drag the profile to inspect a point on the route. The surface curve
   is an estimate. Coloured strips mark the signed rail gradients we
   could document. Gaps mean unknown grade.
5. Use **Escape** to return. **Hungary** frames the national network.
   Drag to pan, right-drag to turn and tilt, scroll to zoom, or use
   two fingers to zoom and turn. The compass resets north. **H**
   hides or restores the controls. **?** lists the keyboard controls.

On a train or link, the arrows above the profile (or **[** and **]**)
step through the points selected in the dropdown. Choose **Stops** for
published timetable calls, **Signals** for documented chainages in this
direction or **Grades** for the centres of signed gradient intervals.
The speed button opens the corresponding section and its references.
Selecting a stop or chainage above the graph opens its details. **Escape**
restores the previous route, distance and camera. **Track view** moves
the camera with the distance slider. The pointer represents a location chosen by the
viewer. It has no simulated train position or running time.

For example, on Déli → Kelenföld, step to **25+78** and reverse. That
point is 2,578 m into the drawing in one direction and 1,522 m into it
from the other end. The next documented block changes from 942 m to
715 m. Only the chainages are published. Their positions on the
representative alignment are estimates.

The panel on the left holds the search, boards, stops and sources. On a
phone it becomes a sheet below the map. Drag its handle to change the
height. The layers button at the lower right switches each map layer.

## What the layers mean

* The date is a service day of the saved MÁV GTFS, version
  `20260331.M2ChangeID`. On 15 April 2026 the atlas retains all 42,341
  published calls on the 3,517 rail journeys with at least two timed
  calls. Another 51 records have one local call and no drawable leg.
  Intermediate route points have null times. The chosen journey line
  represents a possible alignment through the network. The timetable
  supplies no lane-by-lane route.
* **Direct trains** uses a single trip ID with the two calls in the
  selected order. No connection is constructed by matching train names.
  The search uses the [GTFS stop times reference](https://gtfs.org/documentation/schedule/reference/#stop_timestxt).
  It respects pickup and drop-off restrictions, marks request stops,
  includes departures at the selected minute and understands times past
  24:00. Choosing a result focuses on the selected part. **Full train
  route** restores the entire trip. The station boards retain every
  published call, including calls with a restriction. These are historical
  schedules, unsuitable for planning current travel.
* The [Hungary extract](https://download.geofabrik.de/europe/hungary.html)
  from 1 January 2026 supplies physical tracks, platforms and mapped
  equipment. © OpenStreetMap contributors,
  [Open Database Licence 1.0](https://www.openstreetmap.org/copyright).
  The network drawing and scenery are separate from train routing.
  Missing centre lines use dashed estimates. The station detail shows
  both timetable and cartographic marker positions.
* [Physical track selection](../scripts/atlas_scope.py) starts from
  MÁV and GYSEV railways. Unlabelled tracks need a shared node with
  that network. This is a connectivity estimate, not proof of ownership.
  The map omits tram, HÉV, private, industrial, spur and broad-gauge-only
  ways. It retains two narrow-gauge networks with MÁV timetable stops,
  Gyermekvasút and Balatonfenyves GV. The total is 15,127 railway and
  136 narrow-gauge ways. Each way has a selection reason in `rail.json`.
  The same selection applies to signals, tunnels, road crossings and
  display routes. Unattached signals and platforms require a nearby
  retained track. Proximity does not assign a signal to a route.
* Urban stops 152451–152470 in the saved GTFS belong to the street
  sections of services 1 and 1A. Their calls remain accessible. The map
  omits the urban tracks even when inspecting a service. Algyő is on
  the main railway and remains visible. Of the 1,182 timetable links
  on 15 April, 21 touch an urban stop, 1,154 follow retained railway
  geometry and seven have estimated connections.
* The ERA point and netReference IDs in `tracks.json` identify three
  display anchors. The old Szeged-Rendező estimate matched the tram
  network. Miskolc-Rendező lay outside matching range. Pörböly also
  names a neighbouring forest railway. Match the names to the RINF v12
  references on lines 140, 80/1 and 154 respectively and snap to the
  national railway. The timetable and model distances stay unchanged.
* A track may end at a buffer, a turntable, a transfer table, or a
  segment marked closed or under construction. The atlas checks all
  2,814 single-ended nodes in the physical drawing, including sidings
  and extract edges. Select a track at close range for its source
  nodes. Shared node IDs are required to identify an adjoining feature.
  Nearby ends alone never create a new connection. The 29 turntable and
  three transfer-table outlines are mapped. A stationary bridge shows how
  these work where an attached track is known. Its position is illustrative.
* Shape, colour, height and position of trackside furniture, wire supports,
  buildings and trees are simplified. Building outlines and more detailed
  local streets are concentrated along the tracks. A mapped signal node and
  an [instruction's chainage](stations.md) are separate evidence. A
  projection of a published chainage is approximate. No assumed block
  spacing generates signal markers in the atlas.
* [Mapzen elevation](https://registry.opendata.aws/terrain-tiles/) is a
  coarse surface, including buildings and tree cover. Vertical relief is
  exaggerated in wide views. It cannot establish the height of a rail.
  See [terrain credits](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
  and the in-app source panel. The separate [line profile](route-profile.md)
  provides speed references, grades and estimated curvature.
* [ERA Knowledge Graph v12.0](https://zenodo.org/records/24899606)
  supplies section speed references and an independent check of tunnel
  endpoints. See the [edition comparison](sources.md#speed-and-grade-observations).
* These sources have different editions. A selected service date changes
  the timetable only. The infrastructure layers are a research snapshot.
  No track shown here should be used for navigation or operations.

## Roads over the tracks

The Budapest-Déli station instructions identify the Márvány utca
road overpass by points 48 and 34
([p. 16](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-deli_0.pdf#page=16),
also [p. 20 in the other archived copy](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-deli.pdf#page=20)).
The [bridge segment](https://www.openstreetmap.org/way/60255961) shares
nodes 436615309 and 748766984 with streets 25427610 and 60255927.
The map uses those junctions, including side streets, to carry the
road down to the ground. It never stretches a deck towards a nearby road.

The crossing layer checks the 1 January 2026 Hungary extract. It contains
642 tagged road, pedestrian and cycle bridge **ways** above lower rail
lines. One bridge may have several ways. Of 1,284 ends, 1,278 meet an
adjoining street or path at the same modelled height. The
[six retained endpoints](../data/cartography/bridge_ends.csv) include
three on building outlines, a lift and two ends of one
service span near the M19 with no verified adjoining street. Those ends
stay visible. No road is invented. Other contextual roads remain on the
surface. Road tunnels do not become overpasses. The 7,374 crossing
panels require a crossing tag and a shared surface rail and street node.
Some crossings have several nodes, one per intersected track.

The [deck heights and approaches](rail-bridges.md) are **drawing estimates**.
The distance to the nearest deck follows the connected street network.
The illustrative transition runs for 14 m on steps, 42 m on footways,
124 m on major roads and 85 m otherwise, or less if a level crossing
intervenes. Relative layers establish order only. Piers, walls, widths,
barrier details and clearances are illustrative. No height here determines
a track gradient, a signal rule or whether a train may pass.

## Rebuilding the layers

The finished files are checked into `data/cartography/atlas`. The
archive and [SHA-256 inventory](source-files.csv) identify each input.
To reproduce the layers, use the matching `evidence` folder, osmium,
Shapely, NumPy, SciPy and Pillow. No credentials or map key are required
to open the viewer.

```powershell
python -m scripts.verify_sources --pages
python -m scripts.atlas_data
python -m scripts.atlas_days
python -m scripts.cartography evidence/infrastructure/hungary-260101.osm.pbf --atlas --inventory output/atlas/inventory.csv
python -m scripts.crossings
python -m scripts.rail_bridges
python -m scripts.scenery
```

The viewer imports a local, MIT-licensed subset of Three.js. To rebuild
it in PowerShell, from the project root, run

```powershell
npm.cmd install --prefix tmp/atlas-build --no-fund --no-audit --ignore-scripts --save-exact three@0.188.0 esbuild@0.28.2
Copy-Item scripts/atlas-three.mjs tmp/atlas-build/three.mjs
Copy-Item tmp/atlas-build/node_modules/three/LICENSE dista/web/atlas/three-license.txt
tmp/atlas-build/node_modules/.bin/esbuild.cmd tmp/atlas-build/three.mjs --bundle --format=esm --minify --legal-comments=inline --outfile=dista/web/atlas/three.js
```

The panels, toolbar and profile are a React interface in `atlas-ui`,
built on shadcn and Base UI components. The map modules in
`dista/web/atlas` stay separate. The built `ui.js` and `atlas.css` are
checked in, so Node.js is needed only to change the interface.

```powershell
npm.cmd ci --prefix atlas-ui
npm.cmd run build --prefix atlas-ui
```

With the local atlas running, `npm.cmd run check --prefix atlas-ui` opens
it in Edge and exercises the boards, routes, search, direct trains, map
controls and phone layout. Set `BROWSER` to `chrome` to use Chrome.

The local and portable viewers share the same source modules.
`dista/server.py` supplies the static timetable to both. The atlas never
calls the event simulator. Future animation can consume positions in a
separate layer without changing any published call or physical map feature.
