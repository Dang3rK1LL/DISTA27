"""Check daily terminal delay distributions and predictions against observations."""

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import asdict
from math import ceil, sqrt
from pathlib import Path
from statistics import mean

from dista import __version__
from dista.gtfs import load
from dista.model import Settings, run
from dista.network import build
from dista.traffic import PROFILE_FILE

from .fit_traffic import departures
from .observations import observations


def scores(actual, model):
    """Seconds per train. Compare sorted times for a distribution, paired for MAE."""
    if len(actual) != len(model) or not actual:
        raise ValueError("Expected equally many non-empty terminal observations")
    ordered = sorted(model)
    n = len(ordered)
    return dict(
        mean_s=mean(ordered),
        median_s=ordered[ceil(n * 0.5) - 1],
        p95_s=ordered[ceil(n * 0.95) - 1],
        over_5m_pct=100 * sum(x > 300 for x in ordered) / n,
        distribution_error_s=mean(abs(a - b) for a, b in zip(sorted(actual), ordered)),
        mae_s=mean(abs(a - b) for a, b in zip(actual, model)),
        rmse_s=sqrt(mean((a - b) ** 2 for a, b in zip(actual, model))),
    )


def evaluate(day, matches, seeds):
    net = build(load(day))
    keys = [k for k, (_, end) in matches.items() if end is not None]
    actual = [max(0, matches[k][1]) for k in keys]
    quiet = run(net)
    replay = run(net, background=departures(matches))
    profile = Settings(running="profile")
    quiet_profile = run(net, profile)
    replay_profile = run(net, profile, background=departures(matches))
    variants = [
        ("observed", actual),
        ("on_time", [0] * len(keys)),
        ("carry_departure", [max(0, matches[k][0]) for k in keys]),
        ("quiet", [quiet.terminal[k] for k in keys]),
        ("recorded_starts", [replay.terminal[k] for k in keys]),
        ("quiet_profile", [quiet_profile.terminal[k] for k in keys]),
        ("recorded_starts_profile", [replay_profile.terminal[k] for k in keys]),
    ]
    n = len(keys)
    for name, result in variants:
        yield dict(day=day, scored=n, mode=name, seed="", **scores(actual, result))
    for seed in seeds:
        for name, running in (("sample", "timetable"), ("sample_profile", "profile")):
            trial = run(net, Settings(traffic="sample", traffic_seed=seed, running=running))
            yield dict(
                day=day,
                scored=n,
                mode=name,
                seed=seed,
                **scores(actual, [trial.terminal[k] for k in keys]),
            )


def summarize(rows):
    # Average replications within a day, then weight dates equally.
    groups = defaultdict(list)
    for row in rows:
        groups[row["mode"]].append(row)
    result = {}
    for mode, group in groups.items():
        stats = {}
        for field in scores([0], [0]):
            days = defaultdict(list)
            for row in group:
                days[row["day"]].append(row[field])
            stats[field] = round(mean(mean(d) for d in days.values()), 3)
        result[mode] = stats
    return result


def validate(folder, output, start, end, seeds):
    profile = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    metadata = json.loads((folder / "matching.json").read_text(encoding="utf-8"))
    days = {k: v for k, v in observations(folder).items() if start <= k <= end}
    if not days or not seeds:
        raise ValueError("Choose at least one evaluation day and one seed")
    if set(days).intersection(profile["days"]):
        raise ValueError("Evaluation dates overlap calibration")
    output.mkdir(exist_ok=True, parents=True)
    records = []
    with (output / "daily.csv").open("w", newline="", encoding="utf-8") as f:
        for day, matches in days.items():
            for record in evaluate(day, matches, seeds):
                if not records:
                    writer = csv.DictWriter(f, fieldnames=record.keys(), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(record)
                records.append(record)
            f.flush()
            print(day, "evaluated", flush=True)
    metadata["days"] = {d: metadata["days"][d] for d in days}
    report = dict(
        model=__version__,
        settings=asdict(Settings()),
        profile_changes={"running": "profile"},
        training=profile["days"],
        samples=list(seeds),
        matching=metadata,
        gtfs_trips=sum(v["gtfs_trips"] for v in metadata["days"].values()),
        matched_terminals=sum(r["scored"] for r in records if r["mode"] == "observed"),
        mean_daily_metrics=summarize(records),
    )
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["mean_daily_metrics"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("output/observations"))
    parser.add_argument("--output", type=Path, default=Path("output/validation"))
    parser.add_argument("--start", default="2026-04-16")
    parser.add_argument("--end", default="2026-04-30")
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    validate(args.folder, args.output, args.start, args.end, range(42, 42 + args.samples))
