# Input data and evidence

## Local research archive

The original files are stored under `evidence/` in this working copy,
independently of the temporary extraction files. The [file list](source-files.csv)
records each byte count, SHA-256, source URL or archive member, local path
and PDF page count. It includes the full documents, the GTFS edition,
the original results, the VPE archive, the European register, map and
terrain files, and both months of observations. Some saved documents are
background reading. Only the references on a model record support it.

The Git repository carries the file list and the model inputs. The raw
research collection stays local. Back up the entire `evidence/` folder
with the project. A fresh clone runs the simulator without the archive.
An online file with the same name can be a different edition.

```powershell
python -m scripts.verify_sources evidence
python -m scripts.verify_sources evidence --pages
```

The optional second check requires `pypdfium2`. It locates chainages on
the cited PDF pages (including the cover) and regenerates the signed
gradients. It cannot decide which track a mark governs. Read the heading,
direction and any adjacent table rows in the archived PDF for that.

## Published service

The eight original text files in `data/` are the MÁV GTFS snapshot supplied
with DISTA27. The feed identifies itself as `20260331.M2ChangeID`. It covers
part of the 2025/26 timetable. The labels MÁV, GYSEV and Gyermekvasút come
from `agency.txt`. A service day is a timetable day in Europe/Budapest. A clock
above 24:00 continues that day's train. See the [GTFS Schedule reference](https://gtfs.org/documentation/schedule/reference/).

A model link connects consecutive locations in the simulation. A track,
a line number and a passenger service can each span many links. GTFS supplies
stopping patterns and scheduled times. The control file for a run records the
SHA-256 of each input with line endings normalized to LF.

## Infrastructure

The primary supplementary source is the [Hungarian network statement, 2025/26 archive](https://vpe.kti.hu/husz-archiv/archiv-husz-dokumentumok-2025-2026/).
The two derived CSV files use [amendment 10B](https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-2.zip),
with a [change list](https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-valtozasi-jegyzek-2.pdf).
This is a fixed infrastructure snapshot across the simulation dates. Works,
temporary layouts and changes in the rest of the timetable year are possible.

| File | Derivation | Important limitation |
| --- | --- | --- |
| `operating_points.csv` | Match by normalized station name, then require stop ID and name when loading. Annex 2.3.6-1 supplies permission for meetings and a hint about station or automatic spacing. Annex 2.3.3 supplies passenger halts. | A station classification cannot identify the exact platform, turnout or block protecting a train. Conflicting matches are left unclassified. |
| `rail_lines.csv` | Annexes 5.2-4 and 5.2-5 give ordered operating points and tariff kilometres for MÁV and GYSEV. Each source reference is operator, annex and one-based page number. | Tariff distances approximate railway length. The model rejects values shorter than the straight line or above 2.5 times that distance plus 300 m. The two short tram connections use the separate distances in annex 2.2.2-4. |

The two operators can restart the tariff counter at a network boundary.
The extractor joins matching end and start codes labelled `pvh.` and carries
the preceding length forward. The original source column identifies each
operator. This preserves the line into Tapolca even on a day when a seasonal
express skips all the intermediate stops.

The line tables include operating points without passenger stops. DISTA27 places
their map symbols between their two GTFS anchors in proportion to the tariff
distance. A train can pass or wait at these locations without gaining a
fictitious passenger stop. Examples include Center on 92A, Sávoly on 30 and
Mátéházapuszta on 154. The two junctions on 135 mark transitions in track count.

To regenerate the tables, install `pypdfium2` and run the following against the
unchanged 10B archive. The extractor reads named PDF columns by position and
checks the number of matches. Check column positions manually for any other edition.

```powershell
python -m scripts.infrastructure path/to/10b.zip
git diff -- data/operating_points.csv data/rail_lines.csv
```

Other route decisions use the following evidence.

- The [MÁV network diagram dated 26 January 2026](https://www.mavcsoport.hu/sites/default/files/upload/page/trkp_mav_palyahalozat_2026-01-26_a0.pdf)
  informs the main corridor list in `dista/network.py`. These are corridor
  approximations, including around junctions. The [Rákosszentmihály station instructions](https://www.mavcsoport.hu/sites/default/files/upload/page/rakosszentmihaly.pdf)
  inform the Budapest ring line.
- The [line 2 station plans](https://www.mavcsoport.hu/sites/default/files/upload/page/2_vonal_42223_2022_mav_kofi_vu_1_sz_modositassal_egyseges_szerkezetben_3_melleklet_vazlatos_helyszinrajzok.pdf#page=5)
  show the two platforms at Újpest and Aquincum and the single track between
  them. A halt can have paired tracks even when it has no independent loop.
  Annex 2.3.1 p. 1 and the [line 2 instructions, pp. 119–121](https://www.mavcsoport.hu/sites/default/files/upload/page/2_vonal_42223_2022_mav_kofi_vu_1_sz_modositassal_egyseges_szerkezetben.pdf#page=121)
  support two tracks between Őrhegy A and B. B has no separate tariff row.
  We estimate its position from A and the 2,514 m difference between the
  full double-track limits. Available standing length is shorter.
- The [Dombóvár alsó instructions, p. 8](https://www.mavcsoport.hu/sites/default/files/upload/page/dombovar_also_0.pdf#page=8)
  and annex 5.2-4 support the connection between lines 41 and 40 over 40M.
  The Kaposvár–Szentlőrinc leg uses this junction. Similarly the routes
  from Szeged to Szeged-Rókus and Szentmihálytelek share Szeged-Rendező.
- The [MÁV account of the Ercsi bypass](https://megallo.mavcsoport.hu/hirvonal/uj-nyomvonalon-epult-vasuti-palyaszakaszt-avattunk)
  informs the separate non-stop alignment. The local and non-stop routes
  merge at Ercsi elágazás, code 05852 on lines 40E and 40.
- Budafok has one stop ID on two separate approaches. Tariff tables 5.2-4
  pp. 14–16 put Albertfalva on line 30 and Háros on line 40. Direct calls
  between Kelenföld and Budafok in this feed take the latter approach.
  At such a common halt the two pairs of links stay separate when through
  movements agree with the line numbers. The [30a instructions](https://www.mavcsoport.hu/sites/default/files/upload/page/30a_vonal_42895_2022_mav_kofi_vu_1_sz_modositassal_egyseges_szerkezetben.pdf#page=8)
  identify single-track connectors from Érd elágazás to Tárnok and Érd
  alsó elágazás to Érd, coded 30M and 32 in the tariff table.
  See also the [40a instructions, pp. 59–60 and 87](https://www.mavcsoport.hu/sites/default/files/upload/page/40a_vonal_42692_2022_mav_kofi_vu_1_sz_modositassal_egyseges_szerkezetben.pdf#page=87).
- Trains from Nyírtelek continue over line 80V to Nyíregyháza at code
  42135. The [Mezőzombor–Nyíregyháza instructions, p. 39](https://www.mavcsoport.hu/sites/default/files/upload/page/1131_2023_mav_mezozombor_nyiregyhaza_kofi_vu.pdf#page=39)
  confirm the two posts on the approach. The station-spacing row at the
  same code on the way to Sóstóhegy describes a different direction.
- On line 135, annex 2.3.1 p. 9 identifies two double-track stretches. See the
  [MÁV tram-train project](https://www.mavcsoport.hu/mav-szemelyszallitas/bemutatkozas/tram-train-jarmubeszerzes-szeged-hodmezovasarhely-viszonylatra)
  and the [feasibility study, p. 112](https://atlatszo.hu/wp-content/uploads/2022/12/Tram-train_megvalosithatosagi_tan.pdf#page=112)
  for the urban connection. Other city tram traffic is outside the GTFS sample.

## Number of tracks

The [track table](../data/track_counts.csv) uses the **Vágányok száma**
column in [2025/26 amendment 10B](https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-2.zip),
annex 2.3.1. The table records the first and last model points within a
constant-count stretch, the count and the PDF page. The line key follows
`rail_lines.csv`. Some numbering systems differ. For example, the tariff
line 80 continues from Mezőzombor towards Nyíregyháza (annex p. 6, 100c)
while tariff line 80C continues to Sátoraljaújhely (annex p. 5).
Line 30M follows the line 31 connector, 40M follows 267, and the shared
Székesfehérvár–Börgönd stretch of tariff line 45 is listed under 44.

Use the tariff order and require both IDs and both names on each link.
A missing stop on one date can be skipped inside a single count range.
Never propagate a count across a change of range or use conflicting counts
on an unidentified route. The more detailed line 2 station plans above
resolve the short sections on either side of the Danube bridge.

For example, annex p. 6 lists two tracks from Nyíregyháza to Tuzsér and
one towards Záhony. On line 40, p. 4 lists single track south of
Pusztaszabolcs. Overlapping inferred passes on that line can delay a train.
They cannot create an extra track. On the Keleti approach, p. 5 reports
three tracks. Without track assignments, the model uses two paths, one per
direction. The event CSV distinguishes the published count
(`registered_tracks`), its reference (`track_source`), and the capacity
in the experiment (`next_tracks`, `next_tracks_basis`).

On remaining links, the model first uses the network diagram, then looks
for repeated opposing movements in the timetable, then assumes single
track. These are estimates. Track objects in the ERA speed data may refer
to different limits or station tracks. They are kept for comparison only.

## Fixed blocks

The [signalling notes](signalling.md) describe the station limits, directional
signal positions and fallbacks with worked examples. Each manually checked
record refers to one or more page numbers in a
[specific edition](../data/block_sources.json). The original PDFs are not
required to run the simulation.

## Speed and grade observations

The [ERA Knowledge Graph v12.0](https://zenodo.org/records/24899606)
is a release of the European Union Agency for Railways dated 6 December
2026. Its [metadata](https://zenodo.org/api/records/24899606) lists
[EUPL 1.2](../data/EUPL-1.2.txt). The archive contains all three original
files and their checksums. Only `export-rinfkg.nq.gz` supplies infrastructure.
Its SHA-256 is `37ccfc46ab81e4953fb5cfa5a9ad149ad072c5fc9f95c8da4721fdad0e7c6725`.
The OCR organisation and ERA-LEX graphs are retained for reference.

DISTA27 filters graph 0055 for Hungarian section IDs, speeds and reported
track counts. These fields in `line_evidence.csv` and the tunnel identifiers
derived from ERA retain the source's EUPL 1.2 terms. These are modified
extracts prepared by DISTA27. The separate MIT software licence does
not cover source datasets. Use `era_record` and `rinf_id` together for
each speed. Values for `gradientProfile` and `minimumHorizontalRadius`
occur only as fields marked unavailable in this graph. The grade columns
come from VPE annex 2.3.6-1 in the 10B archive.

The [3 May 2026 snapshot](https://zenodo.org/records/20012690) remains
available in the research archive for replication. Both editions supply
the same 1,797 unambiguous Hungarian speed records. Matching both against
the revised VPE station list gives 964 rows with section speeds in each.
The earlier derived table had 960. The additional four come from retaining
Csikóstőttős on line 50 and Bélapátfalvi Cementgyár on line 87. The
European register was unchanged for these sections. The December snapshot
is supplementary infrastructure evidence, not proof of what applied on
every prior date in the passenger timetable.

The [calculation notes](route-profile.md) describe the checks, limitations
and separation of surface heights from rail grades. Rebuild the tables with
the optional `pypdfium2` package and local copies of the cited archives
and the PDFs named in `data/block_sources.json`.

```powershell
python -m scripts.line_data evidence/infrastructure/10b.zip evidence/infrastructure/era-24899606/export-rinfkg.nq.gz
python -m scripts.slopes path/to/mav-pdfs
```

## Map

The browser combines Natural Earth geography with a separate
[offline railway layer](../data/cartography/README.md) derived from
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
The layer changes only the display. Each link keeps its original source of
distance. Both sources are visible under **Sections**.

## Observed train times

Tamás Ferenci's [vonat-keses.hu project](https://github.com/ferenci-tamas/vonat-keses)
publishes a daily collection of recorded Elvira times. The author describes
missing late-night observations and preprocessing in the repository. The
April 2026 analysis uses the [monthly Feather file at a pinned revision](https://github.com/ferenci-tamas/vonat-keses/blob/f7968b5b56e5e8ae69ef483088adb1b915082ded/data/RawData202604.feather).
Its SHA-256 is `8494af9423bd1518b0ca72008280293d6b6252d72f748166bbfc212ef53ca5f6`.

The simulator stores aggregate frequency counts in `delay_profiles.json`.
Raw observations and linked train records stay outside version control.
The independent matching code in `scripts/observations.py` compares the
service date, both endpoints, scheduled endpoint minutes, the entire ordered
stop list and every available scheduled stop time. Ambiguous matches are
discarded. Two explicit 30-character abbreviations on the Hódmezővásárhely
tram line are unique in this feed. Observed delays never decide a match.

## Interface assets

The offline basemap contains simplified country boundaries, lakes and rivers
from [Natural Earth](https://github.com/nvkelso/natural-earth-vector/tree/master/geojson),
[public domain](https://www.naturalearthdata.com/about/terms-of-use/).
The Barlow Condensed, IBM Plex Sans and IBM Plex Mono font files and their
OFL notices are stored in [the fonts directory](../dista/web/fonts/).
The basemap and diagram are visual aids. They do not measure track length.
