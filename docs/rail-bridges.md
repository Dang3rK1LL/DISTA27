# Railway bridges in the atlas

The atlas draws an offline model of the physical network. The timetable,
operating profiles and capacity model never read its drawing heights.

## The Pest end of the southern connecting railway bridge

The north–south tracks below the Budapest railway bridge are the Csepel
HÉV. Tram 1 runs parallel to the railway on the neighbouring Rákóczi road
bridge. The [construction contract, PDF p. 3](https://kereso-core.kozbeszerzes.hu/data/dokumentumtar/38540/9d1ec554-56f9-42a1-a4f0-ad2eba14c863.pdf#page=3)
puts the HÉV and a road in the first span, the Danube in the four middle
spans and the Buda road in the last span.
The atlas leaves both urban railways out of the physical track layer.
The road bridge is a separate structure.

The [2021 construction presentation, PDF pp. 8–9](https://gleisbild.hu/images/2021/02/004aTakacs-Peter_eloadas_tp_02_23.pdf#page=8)
gives the distances between supports as 49.26 + 4 × 98.52 + 49.26 m.
Their sum is 492.60 m. Locating the five interior supports at 10%, 30%,
50%, 70% and 90% of the mapped way preserves the layout on the atlas
projection. The contract opening widths, the 493.60 m superstructure
length and the 510 m overall length describe different measurements.
The [earlier design brief, PDF p. 27](https://beszerzes.mavcsoport.hu/sites/default/files/upload/public-procurement/document/public/3._kotet_muszaki_leiras_deli_duna_hid_tervezes.pdf#page=27)
describes the old bridge. Its dimensions do not set these positions.

The planned 9.50 m navigation clearance is relative to the high navigable
water level. The smoothed terrain grid supplies neither that datum nor a
survey of the rail head. Deck elevations, truss members, pier sections
and approach gradients in the scene are illustrative. No line speed or
vertical profile is inferred from this drawing.

[MÁV](https://www.mavcsoport.hu/printpdf/107893) and the
[project register](https://beruhazas.gov.hu/projektek/deli-osszekoto-vasuti-duna-hid-korszerusitese-reszletes-megvalosithatosagi-tanulmany-keszitese/12247)
document completion. The January 2026 OSM extract maps three steel structures
side by side. Ways 949850402 and 1059980559 carry active tracks. The
third, 629309379, is marked `railway=disused`. A physical structure does
not establish a usable third route.

## Szerémi út

Both the railway and tram approaches carry OSM layer 1. The
[FŐMTERV account, May 2025, PDF p. 24](https://www.fomterv.hu/sites/default/files/Fomterv_Hirado_2025.pdf#page=24)
lists the railway bridge over tram 1. The railway ways 8049440 and
60434547 pass above tram ways 208307631 and 623793088. With the tram
geometry excluded these pairs require no special drawing rule.

Original publications are retained locally under `evidence/references/`.
[Source files](source-files.csv) records their URLs and hashes together
with the OSM extract and relief tiles.

## Reviewing unexpected intersections

Two bounded corrections to the January drawing use archived OpenStreetMap
XML. The original source extract, route lengths and simulation remain intact.

* At Ferencváros, [switch 733, node history](https://www.openstreetmap.org/node/1444211007/history)
  shows the January position in version 5, roughly 364 m away from the
  corrected version 6 of 4 April 2026. All four archived way snapshots
  (131174470, 1026752732, 1026752733, 1027041400) have the same revised
  node. Replacing just that point removes 12 spurious over/under pairs
  and 19 apparent same-level intersections.
* At Csengele the [line 140 geometry](https://www.openstreetmap.org/way/156546582/history)
  and the September 2026 [siding revision](https://www.openstreetmap.org/way/1309354455/history)
  agree on shared switches. Use only the interval bounded by nodes
  12124485613 and 12124485604, sidings 1309354455 and 1309354456, yard
  way 1309354457 and the three corresponding crossing nodes on path
  851994263. Reverse the newer main line fragment to retain the original
  traversal order. Two apparent intersections disappear. Preserve all
  original node IDs, including on the pedestrian path.

The [revision table](../scripts/atlas_revisions.py) pins each way and its
limits. The original XML files and the historical node versions are
saved under `evidence/references/`. The source file manifest includes the
six other way snapshots checked. We found no evidence for a grade
separation on spur pairs 147659519/844534917 and 586636694/586636698. Tram ways
785624054/1165420153 have an apparent crossing at decimetre drawing
precision. These three pairs are outside the retained railways.

## What a level means

The drawing has 1,630 active railway bridge ways. The simulation has no
access to their drawing heights. A bridge gets a common deck level, plus
a second version for terrain mode. Crossings without a shared node need
a bridge tag and a higher layer to establish their order. There are 74
such upper and lower railway pairs, including six with another bridge
underneath. Shared rail nodes carry the same added lift along adjoining
approaches. The added height falls by at most 3.5 cm per metre of track.
At a crossing with a road the surface follows the track only at an
explicit level-crossing node. These are visual constraints, independent
of the permitted railway gradients, train paths and installed signals.
