"""Estimate joint origin and en-route delay frequencies from training dates."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from dista import __version__
from dista.gtfs import load
from dista.traffic import Traffic, cohort


def departures(matched):
    # Observed departures are lower bounds. Earlier running is outside this model.
    return {k: Traffic(start) for k, (start, _) in matched.items() if start > 0}


def fit(folder, output, start, end):
    from .observations import observations

    metadata = json.loads((folder / "matching.json").read_text(encoding="utf-8"))
    groups = defaultdict(Counter)
    n = 0
    training = []
    for day, matches in observations(folder).items():
        if not start <= day <= end:
            continue
        training.append(day)
        timetable = load(day)
        for k, (origin, terminal) in matches.items():
            if terminal is None:
                continue
            train = timetable.trains[k]
            minutes = (train.calls[-1].arrival - train.calls[0].departure) // 60
            group = cohort(train.profile, minutes)
            # Use positive growth of lateness as a disruption proxy. This is
            # net of real recovery and may include real conflicts. It does
            # not depend on either simulated signalling rule.
            origin = max(0, origin)
            extra = max(0, terminal - origin)
            groups[group][origin // 60, extra // 60] += 1
            n += 1
        print(day, n, "training journeys so far", flush=True)
    if not training:
        raise ValueError("No matching dates for training")
    profile = dict(
        source=metadata["source"],
        sha256=metadata["sha256"],
        days=training,
        model=__version__,
        method="positive_growth_minutes",
        matched=n,
        minimum_group_size=100,
        groups={},
    )
    # One row per combination of (origin minutes, additional minutes, frequency).
    for group, freq in sorted(groups.items()):
        if freq.total() >= profile["minimum_group_size"]:
            profile["groups"][group] = [[a, b, count] for (a, b), count in sorted(freq.items())]
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(profile, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("output/observations"))
    parser.add_argument("--output", type=Path, default=Path("output/delay_profiles.json"))
    parser.add_argument("--start", default="2026-04-01")
    parser.add_argument("--end", default="2026-04-10")
    args = parser.parse_args()
    fit(args.folder, args.output, args.start, args.end)
