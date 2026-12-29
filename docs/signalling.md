# What a fixed block means in DISTA27

The timetable tells us when a train should call at a station. It does not say
where every signal stands. A train may stop twice within one block or pass
several signals between successive stops. The simulation treats those
situations differently.

## Two examples from the same timetable

| Section | Successive distances in the source | Treatment |
| --- | --- | --- |
| Budapest-Keleti towards Kőbánya felső | 827 m, 669 m, 741 m | On the main pair of tracks the listed posts are at 18+12, 26+39 and 33+08. The entry signal at 40+49 ends the third interval. |
| Kaba towards Hajdúszoboszló | 1,606 m, 1,930 m, 1,910 m, 1,920 m, 1,920 m, 1,606 m | Five intermediate posts between the limits at 1898+50 and 2007+42. |

Sources are the [Kőbánya felső instructions, p. 23](https://www.mavcsoport.hu/sites/default/files/upload/page/kobanya_felso_1.pdf#page=23)
and [p. 19](https://www.mavcsoport.hu/sites/default/files/upload/page/kobanya_felso_1.pdf#page=19)
and the [Püspökladány–Debrecen instructions, revision 5, pp. 43, 50 and 65](https://www.mavcsoport.hu/sites/default/files/upload/page/1392_2023_kofi_puspokladany_-_debrecen_kofi_vu_5._sz._modositassal_egyseges_szerkezetben.pdf#page=43).
Hungarian railway chainage uses hundreds of metres before the plus sign.
For example, 26+39 means 2,639 m along that reference line. Subtracting
1,812 m gives 827 m. The two examples show why we avoid assigning one
length to all urban railways.

## Choosing the layout

A **span** runs through intermediate halts until a point where traffic can
meet, branch, start, terminate or reverse, or the number of tracks changes.
The geometry of a span is independent of the zoom level and passenger frequency.

1. Where both named ends and an ordered path match a record in
   [block_posts.csv](../data/block_posts.csv), use its directional chainages.
   [block_limits.csv](../data/block_limits.csv) gives open-line limits for
   selected sections. Outside those limits the simpler time gap still applies.
2. Elsewhere, if the line-specific VPE following rule indicates station spacing,
   use one block across the span. This can include several passenger halts.
3. For other cases we fit a whole number of equally long blocks close to a
   configurable target, initially 1,500 m. This is a fallback assumption,
   including where manual block posts are unknown. Both the general VPE
   rule and the evidence for the boundaries are reported.

The separate **Uniform** setting installs a hypothetical grid at the chosen
spacing. Its final interval can be shorter. The grid has the same physical
locations in both directions. Documented station limits are kept fixed.
Use `examples/long-blocks.json` for a 3 km sensitivity run. This isolates
the layout assumption within the new engine. The original thesis also used
different delays, train profiles, conflict rules and route selection.

## How a train gets permission to move

1. A train becomes ready when its schedule, dwell time and added delays allow.
   Opposing trains cannot use the same single-track reservation at once.
2. Both signal modes require a time gap at the ends of each timetable link.
   The follower's speed estimate uses scheduled distance divided by time,
   with a 30 km/h lower bound and its profile's maximum. In metres, the
   illustrative distance is `3v + v² / (2a) + 50`, with speed in m/s and
   deceleration in m/s². Add the leader's length, divide by speed and round
   up to seconds. The default minimum is 60 s.
3. In fixed mode, look forward from the next signal to the first block end
   covering the braking distance, stopping at the end of the protected span.
   The follower must wait until the leading train's **rear** has passed that
   boundary. A short block may require a second clear block.
4. Calculate rear clearance when the leader's front has travelled one train
   length beyond the boundary. Interpolate between actual events, including
   stops. Beyond the last point continue at the last segment speed, with
   the same 30 km/h lower bound. Departure holds count in `hold_s`.
   Waiting at an intermediate signal is part of `approach_s`.
5. Moving mode retains the common gap, opposing locks, delays, restrictions
   and recovery. It removes the additional whole-block checks. It is an
   idealised upgrade scenario, including on station-spaced lines.

For a 90 m train moving at 10 m/s the rear clears a 1,500 m block after
159 s. A follower needing one block cannot enter after 60 s simply because
the minimum time gap has elapsed. A dwell across that boundary delays the
release. This example is exercised by `tests/test_model.py`.

## Inspect or reproduce

```powershell
python -m dista run --case examples/morning.json --output output/network
python -m dista run --case examples/long-blocks.json --output output/uniform
python -m dista run --case examples/keleti.json --output output/keleti
python -m dista study --factor blocks --case examples/long-blocks.json --runs 30 --seed 42 --output output/layout
```

For a local experiment, `examples/keleti.json` replaces **only** the three
Keleti–Kőbánya intervals with 600, 750 and 887 m. These invented lengths add
to the same 2,237 m. A layout uses the two end IDs of one span and a list
of positive integer lengths in travel order. In the other direction the
same positions apply in reverse. The edit lasts for the service day and
keeps station limits fixed. It is an intervention, so the control still
uses the original layout. Moving mode ignores the changed lengths.

Each run writes `blocks.csv` with the direction, block index, offsets, front
entry and rear release in service seconds, plus the source. It contains only
a header in moving mode. The `events.csv` fields `block_entry_s` and
`intermediate_signal_s` are subsets of hold and approach time. Do not add
them twice. The trip ID and starting event index link the two files.
The coverage audit rebuilds the occupations from the resulting train paths
and checks that successive trains do not overlap within a directional block.

## Evidence and limits

[block_sources.json](../data/block_sources.json) lists the MÁV PDFs and
SHA-256 hashes of the files used. Source and page columns refer to the PDF
pages, including cover sheets. The CSV stores the positions as integer metres
in travel order. `same` reverses the forward list for the opposite direction,
`estimate` mirrors a one-sided record as an explicit assumption, and `none`
represents no intermediate post used from the table. Repeaters and stand-alone
distant signals do not create an extra block.

An origin is an estimated alignment with the model's station reference.
When chainages use a different origin, the set of posts is centred on the
available distance. This keeps the interior gaps exact while estimating
the approaches. A layout that does not fit the active path is left unused.
Do not treat every record in the file as present every day.

The sources span several editions. For instance the
[Keleti table, p. 12](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-keleti_1.pdf#page=12)
gives slightly different positions for the same approach. We use the
Kőbánya felső table for that stretch and do not mix the two sets of posts.
On the Érd elágazás–Tárnok connector the 30a and 40a instructions disagree
by 18 m. We use 40a p. 60 for both directions and the 2+63 entry signal in
the junction's own table on p. 87. Parallel station boundaries can differ
by a few metres. The model uses a common representative boundary on each side.
The [Nyugati instructions, pp. 10–12](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-nyugati.pdf#page=10)
support station spacing on the Rákosrendező route. The model uses a 433 m
open interval between the listed limits, with the time-gap rule through
the two stations. The third local track is not represented separately.

GTFS supplies no track or platform assignments for this model. Parallel
tracks are aggregated into representative directions. No signal aspects,
interlocking routes, sight distances, continuous acceleration curves,
or actual EVM/ETCS commands are simulated. The result is a research model
of separation and delay propagation. It cannot certify safe or permissible
real-world train movements.
