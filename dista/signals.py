"""Fixed block layouts and the time when a train's rear clears each boundary.

A passenger stop can be inside a block. Distances are integer metres along
the timetable's shared track, independent of the drawing used by the map.
"""

import csv
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import accumulate, pairwise
from math import ceil


@dataclass(frozen=True, slots=True)
class Survey:
    names: tuple[str, str]
    forward: tuple[int, ...]
    reverse: tuple[int, ...]
    origin: int | None
    document: str
    url: str
    mirrored: bool = False
    limits: tuple[int, int] | None = None
    references: tuple = ()
    # A line and IDs are required on pairs sourced only from station tables.
    # These pairs document the endpoints, never the number of blocks between.
    line: str = ""
    end_ids: tuple[str, str] | None = None

    def offsets(self, length):
        layout = self.layout(length)
        return layout[0] if layout is not None else None

    def layout(self, length):
        """Return model offsets and the original chainages for both directions.

        Centre the posts only to place them on the model track. Do not invent
        source chainages for an unknown station limit or a mirrored signal.
        """
        marks = self.forward + self.reverse[::-1] + (self.limits or ())
        if not marks:
            return ((0, length), (0, length)), ((None, None), (None, None))
        order = self.limits or (self.forward if len(self.forward) >= 2 else self.reverse[::-1])
        sign = -1 if len(order) > 1 and order[0] > order[-1] else 1
        low, high = min(sign * x for x in marks), max(sign * x for x in marks)
        if self.limits and (self.limits != (sign * low, sign * high) or low == high):
            raise ValueError(f"Signal outside the stated station limits for {self.names}")
        if high - low > length or (not self.limits and high - low >= length - 1):
            return None
        # Railway chainage and tariff km often have different origins. If
        # there is no usable reference, centre the set of posts on the span.
        start = sign * self.origin if self.origin is not None else None
        if start is None or not start <= low <= high <= start + length:
            start = low - (length - (high - low)) // 2
        begin, end = (low - start, high - start) if self.limits else (0, length)

        # A starting block signal can coincide with a station limit.
        def inside(values):
            for value in values:
                marker = sign * value - start
                if begin < marker < end:
                    yield marker

        forward = (begin, *inside(self.forward), end)
        reverse = (length - end, *(length - m for m in inside(self.reverse)), length - begin)
        for points in (forward, reverse):
            if any(a >= b for a, b in pairwise(points)):
                raise ValueError(f"Unordered block posts between {self.names}")
        left, right = self.limits or (None, None)
        along = tuple(sign * (start + x) for x in forward[1:-1])
        back = tuple(None if self.mirrored else sign * (start + length - x) for x in reverse[1:-1])
        return (forward, reverse), ((left, *along, right), (right, *back, left))


def surveys(folder):
    path = folder / "block_posts.csv"
    if not path.exists():
        return {}
    docs = json.loads((folder / "block_sources.json").read_text(encoding="utf-8-sig"))
    limits = {}
    if (folder / "block_limits.csv").exists():
        with (folder / "block_limits.csv").open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if (row["from"], row["to"]) in limits:
                    raise ValueError("Duplicate station limits")
                limits[row["from"], row["to"]] = row
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            names = row["from"], row["to"]
            if names in result or names[::-1] in result:
                raise ValueError(f"Duplicate signal layout for {names}")

            def positions(value):
                return () if value == "none" else tuple(map(int, value.split()))

            forward = positions(row["forward_m"])
            other = row["reverse_m"]
            reverse = forward[::-1] if other in ("same", "estimate") else positions(other)
            source, pages = row["source"], row["pages"]
            extent = limits.pop(names, None)
            references = []
            if extent:
                for side in ("start", "end"):
                    doc, page = extent[side + "_doc"], extent[side + "_page"]
                    operator = docs[doc].get("operator", "MÁV")
                    ref = f"{operator} {doc} · p. {page}", docs[doc]["url"] + "#page=" + page
                    if ref not in references:
                        references.append(ref)
            result[names] = Survey(
                names,
                forward,
                reverse,
                int(row["origin_m"]) if row["origin_m"] else None,
                f"{docs[source].get('operator', 'MÁV')} {source} · p. {pages}",
                docs[source]["url"] + "#page=" + pages.split("-")[0],
                other == "estimate",
                (int(extent["start_m"]), int(extent["end_m"])) if extent else None,
                tuple(references),
            )
    if limits:
        raise ValueError(f"No signal layout for {list(limits)}")
    return result


@dataclass(frozen=True, slots=True)
class Span:
    nodes: tuple[str, ...]
    distances: tuple[int, ...]  # cumulative at each operating point
    basis: str
    rule: str
    source: str
    url: str = ""
    forward: tuple[int, ...] = ()
    reverse: tuple[int, ...] = ()
    mirrored: bool = False
    references: tuple = ()
    chainages: tuple = ()  # published metres in travel order, None where unknown

    @property
    def length(self):
        return self.distances[-1]

    def published(self, basis, bounds, reverse=False):
        """Scenario changes keep published limits but replace intermediate posts."""
        if not self.chainages:
            return (None,) * len(bounds)
        points = self.chainages[int(reverse)]
        if basis == "posts":
            return points
        return (points[0], *((None,) * (len(bounds) - 2)), points[-1])

    def boundaries(self, layout, target):
        if layout == "network" and self.basis in {"station", "posts"} and self.forward:
            return self.forward, self.reverse
        if layout == "network" and self.basis == "station":
            return (0, self.length), (0, self.length)
        a, b = (self.forward[0], self.forward[-1]) if self.forward else (0, self.length)
        if layout == "uniform":
            # Keep station limits identical. The end block may be shorter.
            forward = (*range(a, b, target), b)
        else:
            count = max(1, round((b - a) / target))
            forward = tuple(a + round((b - a) * i / count) for i in range(count + 1))
        return forward, tuple(self.length - x for x in forward[::-1])


def make_spans(net, records):
    """Walk through non-meeting halts in order, never through a route choice."""
    adjacent = defaultdict(list)
    for a, b in net.links:
        adjacent[a].append(b)
        adjacent[b].append(a)

    def link(u, v):
        return net.links[(u, v) if u < v else (v, u)]

    # A shared GTFS halt can have two independent through lines. Continue
    # only along a unique pair of double-track links with the same line ID.
    continuations = {}
    for k, others in adjacent.items():
        if len(others) != 4 or net.stations[k].meeting != "halt":
            continue
        by_line = defaultdict(list)
        for b in others:
            part = link(k, b)
            if part.line and part.tracks == 2:
                by_line[part.line].append(b)
        if len(by_line) == 2 and all(len(pair) == 2 for pair in by_line.values()):
            for u, v in by_line.values():
                continuations[u, k] = v
                continuations[v, k] = u
    boundaries = {
        k
        for k, s in net.stations.items()
        if s.meeting not in {"halt", "no_meet"}
        or s.spacing == "junction"
        or (len(adjacent[k]) != 2 and not (adjacent[k] and (adjacent[k][0], k) in continuations))
    }
    for t in net.trains.values():
        boundaries.update((t.calls[0].station, t.calls[-1].station))
        for a, b, c in zip(t.calls, t.calls[1:], t.calls[2:]):
            expected = continuations.get((a.station, b.station))
            if a.station == c.station or (expected and expected != c.station):
                boundaries.add(b.station)

    for k, others in adjacent.items():
        if len({link(k, b).tracks for b in others}) > 1:
            boundaries.add(k)

    spans = []
    visited = set()
    for start in sorted(boundaries):
        for other in sorted(adjacent[start]):
            if (start, other) in visited:
                continue
            nodes = [start, other]
            while nodes[-1] not in boundaries:
                nxt = continuations.get((nodes[-2], nodes[-1]))
                if nxt:
                    nodes.append(nxt)
                    continue
                a, b = adjacent[nodes[-1]]
                nodes.append(a if a != nodes[-2] else b)
            names = net.stations[start].name, net.stations[nodes[-1]].name
            record = records.get(names)
            if not record and names[::-1] in records:
                record = records[names[::-1]]
                nodes.reverse()
            distance = [0]
            rules, sources, lines = set(), set(), set()
            for u, v in pairwise(nodes):
                visited.update(((u, v), (v, u)))
                part = link(u, v)
                lines.add(part.line)
                distance.append(distance[-1] + part.length)
                if part.spacing:
                    rules.add(part.spacing)
                    sources.add(part.spacing_source)
            rule = next(iter(rules)) if len(rules) == 1 else "unknown"
            source = " · ".join(sorted(sources))
            if (
                record
                and record.end_ids
                and (record.end_ids != (nodes[0], nodes[-1]) or lines != {record.line})
            ):
                record = None
            layout = record.layout(distance[-1]) if record else None
            basis = "station" if rule == "station" else "estimate"
            if layout is not None:
                points, chainages = layout
                span = Span(
                    tuple(nodes),
                    tuple(distance),
                    basis if record.end_ids else "posts",
                    rule,
                    record.document or source,
                    record.url,
                    *points,
                    record.mirrored,
                    record.references,
                    chainages,
                )
            else:
                span = Span(tuple(nodes), tuple(distance), basis, rule, source)
            spans.append(span)
    if len(visited) != 2 * len(net.links):
        raise ValueError("A railway loop has no stopping or turning point")
    net.audit["block_spans"] = dict(Counter(s.basis for s in spans))
    net.audit["limited_spans"] = sum(
        bool(s.chainages and s.chainages[0][0] is not None) for s in spans
    )
    net.audit["mirrored_spans"] = sum(s.mirrored for s in spans)
    net.audit["documented_directions"] = sum(
        None not in points for s in spans if s.basis != "estimate" for points in s.chainages
    )
    net.audit["limits_by_basis"] = dict(
        Counter(s.basis for s in spans if s.chainages and s.chainages[0][0] is not None)
    )
    return tuple(spans)


@dataclass(frozen=True, slots=True)
class Leg:
    span: int  # signed, one-based. Negative in the reverse direction
    start: int
    end: int
    bounds: tuple[int, ...]
    checks: tuple[tuple[int, int], ...]  # boundary index and distance from this leg's start
    last: bool


@dataclass(frozen=True)
class BlockChange:
    """Replace the open-line layout in both directions between two named nodes."""

    a: str
    b: str
    lengths: tuple[int, ...]

    def __post_init__(self):
        if not all(isinstance(k, str) and k for k in (self.a, self.b)) or self.a == self.b:
            raise ValueError("Choose two different signal span ends")
        if not isinstance(self.lengths, (list, tuple)) or not 1 <= len(self.lengths) <= 200:
            raise ValueError("Choose between 1 and 200 blocks")
        if any(type(x) is not int or x <= 0 for x in self.lengths):
            raise ValueError("Block lengths must be positive whole metres")
        object.__setattr__(self, "lengths", tuple(self.lengths))


def custom_layouts(net, changes):
    edits = {}
    for change in changes:
        ends = {change.a, change.b}
        matches = [(j, s) for j, s in enumerate(net.spans, 1) if {s.nodes[0], s.nodes[-1]} == ends]
        if len(matches) != 1:
            raise ValueError("Choose the two ends of one unambiguous signal span")
        number, span = matches[0]
        if number in edits:
            raise ValueError("Only one edited layout per span is allowed")
        start, end = (span.forward[0], span.forward[-1]) if span.forward else (0, span.length)
        if sum(change.lengths) != end - start:
            raise ValueError(f"Block lengths must add up to {end - start} m")
        sizes = change.lengths if span.nodes[0] == change.a else change.lengths[::-1]
        forward = tuple(accumulate(sizes, initial=start))
        edits[number] = (forward, tuple(span.length - m for m in forward[::-1]))
    return edits


def layouts(net, layout, target, changes=()):
    """The same ordered layouts are used for dispatch, the map and exports."""
    edits = custom_layouts(net, changes)
    for number, span in enumerate(net.spans, 1):
        if number in edits:
            yield "custom", edits[number]
        else:
            yield span.basis if layout == "network" else "uniform", span.boundaries(layout, target)


def plan(net, layout, target, changes=()):
    """Map each direction of each timetable link to its signal checks."""
    if not net.spans:
        net.spans = make_spans(net, {})
    key = layout, target, changes
    if key in net.plans:
        return net.plans[key]
    legs = {}
    for number, (_, markers) in enumerate(layouts(net, layout, target, changes), 1):
        span = net.spans[number - 1]
        for direction, bounds in zip((1, -1), markers):
            nodes, distances = span.nodes, span.distances
            if direction < 0:
                nodes = nodes[::-1]
                distances = tuple(span.length - m for m in distances[::-1])
            for (u, v), (start, end) in zip(pairwise(nodes), pairwise(distances)):
                checks = tuple(
                    (i, m - start) for i, m in enumerate(bounds[:-1]) if start <= m < end
                )
                legs[u, v] = Leg(number * direction, start, end, bounds, checks, end == span.length)
    if len(net.plans) >= 4:
        net.plans.clear()
    net.plans[key] = legs
    return legs


def clearance_times(bounds, trajectory, train_length):
    """When is the rear past each boundary? Preserve dwell in the trajectory.

    A train clears a signal when its front has gone one train length beyond
    it. Outside the last timing point extrapolate the last speed, using the
    same 30 km/h minimum proxy as the moving headway.
    """
    cleared = [0]
    i = 1
    for boundary in bounds[1:]:
        target = boundary + train_length
        while i < len(trajectory) - 1 and trajectory[i][0] < target:
            i += 1
        m0, t0 = trajectory[i - 1]
        m1, t1 = trajectory[i]
        if target > m1:
            when = t1 + ceil((target - m1) * min(0.12, (t1 - t0) / (m1 - m0)))
        else:
            when = t0 + ceil((target - m0) * (t1 - t0) / (m1 - m0))
        cleared.append(when)
    return cleared


def required_time(bounds, releases, index, braking):
    """Protect whole blocks up to the braking horizon or the next station."""
    target = bounds[index] + braking
    needed = bisect_left(bounds, target, index + 1, len(bounds) - 1)
    return releases[needed]


def signal_stops(leg, releases, braking, departure, arrival):
    """Delay only the part of the movement after an occupied signal."""
    holds = []
    delay = 0
    for idx, metres in leg.checks:
        if metres == 0:
            continue  # dispatch checked this boundary before departure
        time = departure + (arrival - departure) * metres // (leg.end - leg.start) + delay
        clear = required_time(leg.bounds, releases, idx, braking)
        if time < clear:
            holds.append((metres, time, clear))
            delay += clear - time
    return tuple(holds), delay
