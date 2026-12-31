# Curves, gradients and running time

A passenger timetable may say “Tatabánya, then Kelenföld” even though the
train follows a winding railway through the hills. Three different questions
need three different measurements.

| Question | Data and unit | Use in DISTA27 |
| --- | --- | --- |
| Where does the train go? | Dated GTFS calls and the shared graph, then a matched OpenStreetMap railway path | Choose rail links in order and draw them. Express trains still pass intermediate operating points. |
| How far does it travel? | Tariff distances or checked shape estimates, in metres | Model distance, signal placement and each trip's distance axis. The distance on the map is an independent check. |
| How quickly could it run? | Open-line speeds, estimated radii, signed rail grades and a train profile | An optional calculation for timing passes and estimating recovery. It never rewrites GTFS. |

## Keeping the joins small

`data/line_evidence.csv` is a separate table of facts. It cannot create or
remove trains, calls or links. Matching uses the VPE line, both operating
codes and an unambiguous section in the Hungarian part of the European
register ([v12.0, 6 December 2026](https://zenodo.org/records/24899606)).
A positive maximum permitted speed must agree across the listed
tracks. The line identifier before a slash must agree with the VPE line.
For instance a matching pair on line 347 does not supply a speed for line 1.
The active model checks both stop IDs, names and the line again. Missing
register data prompt a second check against the Hungarian line tables.

The register's [parameter 1.1.1.1.2.5, PDF p. 77](https://rinf.data.era.europa.eu/vocabulary/rinf-appGuide/documentation.pdf#page=77)
is a nominal maximum in km/h. The [Hungarian network statement, 10B](https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-2.zip)
also lists a line maximum in annex 2.3.1. Each row of
`line_speeds.csv` records the tariff line, endpoints, annex line and PDF
pages. Some boundaries only cover part of the passenger route. A different
line number is accepted only for the corresponding named stretch. For
example tariff 30M connects Érd elágazás and Tárnok, listed under 31 on
page 4. No range extends across a change of speed at an unidentified junction.
Rows marked # on 108 and B on 150 change on 2 and 10 May 2026 respectively
(p. 12). Dates include the start and exclude the end.

On Gárdony–Agárd the 160 km/h line maximum and the 120 km/h register
section differ. The profile uses 120. A split value such as 40/50 means
locomotive/motor coach (p. 12). GTFS lacks vehicle assignments, so we
retain both and use the lower as an estimate. If the register and the line
table differ we take their lower figure as well. Ambiguous line ranges
leave the register in place. If neither source matches, only the train
profile remains. The event CSV includes both figures and their references.

`local_speeds.csv` uses exact stop IDs and names for three special systems.
The [urban tram-train sections](https://www.mavcsoport.hu/printpdf/136885#page=1)
have a 50 km/h limit. We leave both transitions to national tracks unstated.
The [Gyermekvasút, 2025 edition p. 73](https://sihuhu.com/konyv/Gyermekvasutas_Tankonyv_2025_kicsi.pdf#page=73)
specifies 20 km/h. Operator publications support 25 km/h to
[Somogyszentpál](https://www.mavcsoport.hu/printpdf/1111#page=3)
and [Csisztafürdő](https://www.mavcsoport.hu/printpdf/88231#page=1).
These documents do not establish later temporary restrictions.

A reported top speed does not describe every metre between platforms. A
short registered open line may exclude much of the station areas at either
end. We keep the original distances. Track counts from the register are
retained for audit, without turning a count into a platform assignment.

The same CSV reports the **maximum** climb and descent between consecutive
VPE operating points. Both directions must agree after swapping uphill and
downhill. A maximum may cover several passenger halts. Using that gradient
for the whole distance would invent a hill. These values are shown as
context only.

## The slope calculation

`data/grades.csv` uses published intervals from the MÁV KÖFI instructions.
The source is identified by its key in [the document list](../data/block_sources.json)
and its PDF page. Only the part between documented station limits is used.
The [signal model](signalling.md) supplies the same chainage origin. The
decoder drops reversed or empty intervals and omits the conflicting parts
of overlapping entries. Each connector starts its own kilometre system.
For the Szárliget–Tatabánya descent we use one consistent table in section 1.

For example, the [line 1 instructions, p. 4](https://www.mavcsoport.hu/sites/default/files/upload/page/1-es_kofi_budapest-_kelenfold_kizar-_hegyeshalom_kizar_vu_20356_2024_mav_1_szakasz_1-2_mellekletek.pdf#page=4)
give an 8‰ climb between 502+52 and 517+63 from Bicske towards Szárliget.
That is 1,511 m of track, or about 12.1 m of rise. A train going the other
way descends the same slope. On the other side of the hills, see also
[section 2, p. 2](https://www.mavcsoport.hu/sites/default/files/upload/page/1-es_kofi_budapest-_kelenfold_kizar-_hegyeshalom_kizar_vu_20356_2024_mav_2_szakasz_1-2_mellekletek.pdf#page=2).
Some instructions list only steeper grades. Unknown pieces receive zero
gradient **correction**, with the gap left visible in the evidence.

The plotted elevation is a smoothed estimate of the surrounding **surface**
from Mapzen. This can follow a roof above a platform, a hillside over a
tunnel or a valley below a bridge. It never enters the force calculation.
See the [map and elevation sources](../data/cartography/README.md).

## The running calculation

In **Timetable** mode, inferred times use distance shares. In **Route
profile** mode, use a small physics calculation for each pair of passenger
calls. Both use the same service day, route and published times.

1. Divide the links into steps of at most 100 m. Use the smaller of the
   class maximum and a matching register speed. Where supported, add the
   curve ceiling `sqrt(1.6 × radius)` in m/s. The effective lateral
   acceleration of 1.6 m/s² is a sensitivity assumption combining cant
   and uncompensated acceleration. Actual cant is unknown. See the
   [railway geometry equations](https://jernbaneteknologi.no/en/chapters/07-geometric-design/).
2. Start at rest. In a forward pass calculate the speed after each step
   from `v² = u² + 2ad`, capped at the speed ceiling. For signed grade
   `g` in per mille, use acceleration `a − 9.81g/1000`. Then work
   backwards from rest at the next passenger call, limiting the speed
   needed to brake with `b + 9.81g/1000`. An inferred pass keeps its
   speed. A step crossing two slopes uses their distance-weighted value.
3. For each step divide distance by average speed, then add the seconds
   for each link and round up. The profile uses those times as weights
   to divide the published interval. For example, weights of 240 and
   360 s split a 10-minute non-stop journey into four and six minutes.
4. The estimated minimum also limits how much a delayed train can recover.
   When it exceeds the timetable, keep the timetable and allow no recovery
   from the affected link. In the export, compare `profile_min_s` with
   the gap to the next scheduled arrival to diagnose these conflicts.
   A mismatch calls for checking the route, rounding and train assumptions.

The animation and block-occupation audit interpolate between the resulting
events and freeze during explicit signal holds. The speed calculation
allocates time across links. It does not impose a new continuous driving
curve during each replay. A driver, a turnout, temporary works or the actual
trainset can give a different result. These are engineering estimates for
a sensitivity experiment, unsuitable for specifying an operating speed.

## Run both

```powershell
python -m dista serve --case examples/terrain.json
python -m dista run --case examples/terrain.json --output output/terrain
python -m dista study --factor running --runs 30 --seed 42 --output output/running
```

The example adds ten minutes to EC 149 at Hegyeshalom. It heads east on
the railway used by westbound trains to Austria. The simulation ends at
the last GTFS point for each service. It does not invent an Austrian
continuation beyond the feed.
