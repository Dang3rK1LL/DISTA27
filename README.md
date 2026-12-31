# DISTA27

## Explore the 3D rail atlas

The [rail atlas](docs/atlas.md) opens at Budapest-Déli. View a departure
board, follow the route of a scheduled service or inspect individual tracks,
signal positions and gradients. This viewer runs without the simulation.

From the repository root with Python 3.11 or newer, run

```powershell
python -m dista atlas
```

Open [the local atlas](http://127.0.0.1:8727/atlas/) in Chrome or Edge.
Select **?** for a short demonstration. Use **Ctrl+C** to stop the server.

For a meeting without a server or internet connection, run

```powershell
python -m scripts.export_atlas
```

Double-click `output/DISTA27-atlas.html`. This single file includes the
map, local fonts and one service day. You can copy it to another computer.
Both commands accept `--date YYYY-MM-DD` and default to 15 April 2026.

## Simulation

Explore how a late departure, a temporary speed limit or a closed link changes
the rest of a Hungarian passenger timetable. Trains share one network. A line
with a single movement gets the same simulation rules as a busy main line.

The [fixed-block model](docs/signalling.md) uses directional MÁV signal
records, station spacing and clearly identified estimates. To repeat the
thesis's 3 km assumption, use `examples/long-blocks.json`. A fixed run
produces both `events.csv` and a rear-clearance ledger in `blocks.csv`.

## Run locally

Use Python 3.11 or newer in the repository root. The simulator, browser app,
tests and paired experiments use the Python standard library. The timetable,
map, fonts and delay profiles are included. No package install or API key is needed.

```powershell
python -m dista
```

Open [localhost:8727](http://127.0.0.1:8727) and press **Space** to play or pause.
Stop the server with **Ctrl+C**. The app opens on 15 April 2026 with a ten-minute
delay on a Z72 from Budapest-Nyugati to Esztergom.

- Use **Passes** to reveal places the train travels through without a passenger stop.
  **Delay trace** shows where it waits and how much time it recovers.
- Open **Sections** and sort by fewest movements. Select a link to see every train,
  jump to its passage or restrict the line in both directions.
- In **Scenario**, remove the example or load a saved JSON case. Use **Model
  settings** to sample background delays with a repeatable seed.
- **Compare** subtracts each signalling rule's own control. A negative change
  means the scenario actually reduced the total terminal delay under that rule.
- **Export** downloads the settings and interventions as JSON or every event
  as CSV. Use the same JSON file with the command line.

## Reproduce an experiment

```powershell
python -m dista inspect --date 2026-04-15
python -m dista run --case examples/morning.json --output output/morning
python -m dista run --case examples/sampled.json --output output/sampled
python -m dista study --factor signal --runs 30 --seed 42 --output output/signal
python -m dista study --factor blocks --case examples/long-blocks.json --runs 30 --seed 42 --output output/layout
python -m dista study --factor dispatch --runs 30 --seed 42 --output output/dispatch
python -m unittest discover
```

Each study draws the same train and departure shock for both rules in a pair.
Use `--line S80` for one service label or `--shocks 5` for simultaneous shocks.
The output contains the raw pairs and a JSON summary with assumptions, seed,
input checksums, and an interval for the mean paired difference.
For long studies, the CLI saves `progress.json` every ten pairs and at the end.
Repeat the same command with `--resume` to continue a run or raise its pair count.
The resume check verifies the model version, input files, settings and random draws.

This is a timetable simulation for experiments. It cannot certify signalling
safety or predict delays for a specific passenger. The embedded MÁV feed
(`20260331.M2ChangeID`) has running trains from **1 December 2025 to 27 September
2026**. It is a historical snapshot.

See the [research design](docs/design.md) and [input sources](docs/sources.md).
The [earlier TDK implementation](https://github.com/Dang3rK1LL/DISTA) is separate.
