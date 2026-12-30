# How to read station instructions

The station instructions (ÁVU) cover signals inside each station and some
equipment on the approaches. The line instructions (VU, including KÖFI
corridors) often give a more complete sequence between stations. The annual
VPE tables describe the route, track count, meeting and following rules.
They answer different questions.

## Which track and which side?

The [older Budapest-Déli table, p. 16](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-deli.pdf#page=16)
lists entry A at **18+63**. It governs the left-hand track. The mast stands
on the **right** in the direction of travel. Entry B uses the right-hand
track and its mast is on the left. Both entries share one longitudinal
position, 1,863 m along the line. The [updated table, p. 14](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-deli_0.pdf#page=14)
corroborates the positions and sides. The [Kelenföld table, p. 16](https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-kelenfold.pdf#page=16)
places the intermediate pair at 25+78 and the far entries at 35+20.

So a train leaving Déli traverses two open-line intervals, 715 m then
942 m. A train going the other way encounters the longer one first. A mast
on the other side of a track adds no distance or delay. [MÁV F.1 §1.3.8](https://www.mavcsoport.hu/sites/default/files/upload/page/f.1._sz._jelzesi_utasitas_1-_4._mod._egyseges_szerkezetben_2023.04.01-tol_hatalyos.pdf#page=18)
describes the usual placements. We leave missing individual sides blank.

## Operational points outside the station lists

The [2025/26 network statement, amendment 10B](https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-2.zip)
is the base for [operating points](../data/operating_points.csv). The
reviewed exceptions in [the import script](../scripts/infrastructure.py)
use both GTFS ID and name.

* At Komoró the freight connection 100FK and passenger line 100 use the
  same code, 14142. Apply the line 100 row on MÁV annex 2.3.6-1 p. 13. At
  Ligettanya the row for 15693 on p. 16 excludes meetings. At Szilvásvárad,
  Tiborszállás and Balatonederics the permission is conditional. The model
  provides no discretionary crossing there. See pp. 11 and 16 and GYSEV
  2.3.6-1 p. 1. This is a conservative simplification.
* Two station names in MÁV annex 2.3.3 differ from the passenger feed.
  On line 50, code 07013 on p. 43 is Csikóstőttős between Dombóvár and
  Mágocs-Alsómocsolád. On line 87, code 12484 on p. 74 is Bélapátfalvi
  Cementgyár between Bélapátfalva and Szilvásvárad-Szalajkavölgy.
  Annex 5.2-4 pp. 18 and 24 gives their tariff distances. Both are halts.
  The two aliases are limited to those codes, lines and spellings.
* Confirmed halts include Abaújszántói fürdő (MÁV 2.3.3 p. 80), Csánig
  (GYSEV 2.3.3 p. 9) and [Máriahullámtelep, line 30 p. 8](https://www.mavcsoport.hu/sites/default/files/upload/page/30._sz._vonal_szabadbattyan_-_nagykanizsa_vegrehajtasi_utasitas.pdf#page=8).
  In [GYSEV's public instructions](https://palyavasut-info.gysev.hu/pvi/pvi.utasitasinfo)
  dated 1 January 2026 the Szombathely FIR I table p. 8 identifies Újkér,
  Tapolca p. 10 identifies Nemesgulács-Kisapáti and Szombathely p. 11
  identifies Szombathely-Szőlős. A passenger may board here while opposing
  trains still need to meet elsewhere.

## Directional records on line 30

The [line 30 instructions, revision 3, pp. 62–64](https://www.mavcsoport.hu/sites/default/files/upload/page/30._sz._vonal_szabadbattyan_-_nagykanizsa_vegrehajtasi_utasitas.pdf#page=62)
separate the two directions. At Szabadbattyán the first interval towards
Kiscséripuszta is 79,159 − 77,890 = **1,269 m**. The last interval back
towards Szabadbattyán is 79,184 − 77,890 = **1,294 m**. Combining the two
lists would invent a 25 m block. At Szabadisóstó–Siófok the only
intermediate row is a repeater (AIsm), so there is one 1,048 m interval.
The arms of Balatonszemes junction beyond the first entry at 1406+86
lie inside the aggregated approach to Balatonlelle felső.

On p. 64 the signal identifier 2083 and the function disagree. The
[Zalaszentjakab instructions, p. 4](https://www.mavcsoport.hu/sites/default/files/upload/page/zalaszentjakab.pdf#page=4)
explicitly give a block signal at 2081+59. We use that position. At 2125+72
the table gives signal 2125. The separate row marked 2125 Ism is excluded.
Between Bajcsa and Murakeresztúr the GYSEV tables pp. 11 and 12 agree on
2306+10. Only the section with both directions confirmed uses that pair.

On line 80, Füzesabony pp. 13–15 now supplies both directions to
Kál-Kápolna. The two positions at 1150+15 and 1150+16 differ by one
metre. We retain the two values from that same document. The Kál-Kápolna
table p. 15 uses 1150+16 for the first one too. The two Őrhegy junction
limits facing each other on line 2 are 190+52 and 208+24 on p. 119.
The outer limits at 186+24 and 211+52 belong to the neighbouring sections.
See [block sources](../data/block_sources.json) and
[the method](signalling.md) for all page references and alignment choices.
