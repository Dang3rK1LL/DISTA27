"""Reconstruct fixed-block occupancies from the saved movements for audit."""

import csv
from collections import defaultdict
from itertools import pairwise
from math import ceil

from .model import PROFILES
from .signals import layouts, plan


def crossing(points, position, leaving=False):
    """First arrival, or last departure if the train waits at this position."""
    for (m, t), (n, u) in pairwise(points):
        if position < n or (not leaving and position == n):
            return t + ceil((u - t) * (position - m) / (n - m))
    if position == points[-1][0]:
        return points[-1][1]
    # The rear is still on the line after the front has reached the stop.
    return u + ceil((position - n) * min(0.12, (u - t) / (n - m)))


def blocks(net, trial, selected=None):
    """Yield the physical blocks traversed by each train in travel order."""
    if trial.settings.signal != "fixed":
        return
    legs = plan(net, trial.settings.blocks, trial.settings.block_m, trial.scenario.layouts)
    for key, train in trial.trains.items():
        events = trial.events[key]
        length = PROFILES[train.profile].length
        for i, (a, b) in enumerate(pairwise(train.calls)):
            part = legs[a.station, b.station]
            if selected and abs(part.span) != selected:
                continue
            if not part.start:
                points = []
                first = i
            entering, leaving = events[i : i + 2]
            points.append((part.start, entering.departure))
            for offset, arrived, released in entering.signal_holds:
                points.extend(((part.start + offset, arrived), (part.start + offset, released)))
            points.append((part.end, leaving.arrival))
            if part.last:
                for j, (start, end) in enumerate(pairwise(part.bounds), 1):
                    yield (
                        part.span,
                        j,
                        key,
                        first,
                        start,
                        end,
                        crossing(points, start, True),
                        crossing(points, end + length),
                    )


def block_rows(net, trial):
    """A portable record of occupation, including where the geometry came from."""
    sources = {}
    current = layouts(net, trial.settings.blocks, trial.settings.block_m, trial.scenario.layouts)
    for k, (basis, (forward, reverse)) in enumerate(current, 1):
        span = net.spans[k - 1]
        sources[k] = basis, span.published(basis, forward)
        sources[-k] = basis, span.published(basis, reverse, True)
    for number, j, key, i, start, end, entry, release in blocks(net, trial):
        span = net.spans[abs(number) - 1]
        basis, chainages = sources[number]
        a, b = span.nodes[0], span.nodes[-1]
        if number < 0:
            a, b = b, a
        yield dict(
            trip_id=key,
            first_event=i,
            from_id=a,
            to_id=b,
            start=net.stations[a].name,
            end=net.stations[b].name,
            block=j,
            from_m=start,
            to_m=end,
            length_m=end - start,
            entry_s=entry,
            rear_clear_s=release,
            basis=basis,
            source=span.source,
            document=span.url,
            start_chainage_m=chainages[j - 1],
            end_chainage_m=chainages[j],
            mirrored=basis == "posts" and number < 0 and span.mirrored,
            limit_documents=" ".join(url for _, url in span.references),
        )


def export_blocks(stream, net, trial):
    columns = [
        "trip_id",
        "first_event",
        "from_id",
        "to_id",
        "start",
        "end",
        "block",
        "from_m",
        "to_m",
        "length_m",
        "entry_s",
        "rear_clear_s",
        "basis",
        "source",
        "document",
        "start_chainage_m",
        "end_chainage_m",
        "mirrored",
        "limit_documents",
    ]
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(block_rows(net, trial))


def write_blocks(path, net, trial):
    # A moving run has an empty ledger. Always replace a previous run in
    # this directory so an old fixed-block export cannot look current.
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        export_blocks(stream, net, trial)


def check_blocks(net, trial):
    """Every follower must enter after the previous rear has cleared."""
    used = defaultdict(list)
    for span, j, key, _, _, _, entry, release in blocks(net, trial):
        used[span, j].append((entry, release, key))
    count = 0
    for block, entries in used.items():
        count += len(entries)
        for (_, release, lead), (entry, _, follow) in pairwise(sorted(entries)):
            if entry < release:
                raise AssertionError(
                    f"Block {block} on {net.day}: {lead} clears at {release}, "
                    f"{follow} enters at {entry}"
                )
    return count
