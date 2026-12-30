"""Station instructions as a register of evidence, independent of GTFS.

Station instructions list several kinds of equipment, often on many lines.
Only explicitly reviewed pairs of limits may change the operating model.
"""

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from urllib.parse import urlsplit

from .signals import Survey


@dataclass(frozen=True, slots=True)
class Signal:
    kind: str
    code: str
    metres: int
    track: str
    side: str
    source: str
    page: int


def register(folder):
    """Retain the source ID + PDF page. Never infer the track from the mast."""
    path = folder / "station_signals.csv"
    if not path.exists():
        return {}, {}
    docs = json.loads((folder / "station_sources.json").read_text(encoding="utf-8-sig"))
    for source, doc in docs.items():
        url = urlsplit(doc["url"])
        if url.scheme != "https" or not url.netloc or len(doc["sha256"]) != 64:
            raise ValueError(f"Invalid station reference {source}")
    records = defaultdict(list)
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            stop = row["stop_id"], row["station"]
            signal = Signal(
                row["kind"],
                row["code"],
                int(row["chainage_m"]),
                row["track"],
                row["side"],
                row["source"],
                int(row["page"]),
            )
            key = stop, signal.kind, signal.code or signal.metres
            if (
                not all(stop)
                or key in seen
                or signal.source not in docs
                or signal.kind not in {"entry", "exit", "block", "limit"}
                or bool(signal.code) == (signal.kind == "limit")
                or signal.side not in {"", "left", "right", "overhead"}
                or signal.page < 1
                or signal.metres < 0
            ):
                raise ValueError(f"Invalid or duplicate station record {row}")
            seen.add(key)
            records[stop].append(signal)
    return dict(records), docs


def station_limits(net, folder):
    """Attach evidence on exact IDs and names. Return reviewed pairs by name."""
    records, docs = register(folder)
    net.signals = {
        key: records[key, s.name] for key, s in net.stations.items() if (key, s.name) in records
    }
    sources = {r.source for group in net.signals.values() for r in group}
    net.signal_sources = {key: doc for key, doc in docs.items() if key in sources}
    net.audit.update(
        signal_stations=len(net.signals),
        signal_records=dict(Counter(r.kind for group in net.signals.values() for r in group)),
        signal_sides=sum(bool(r.side) for group in net.signals.values() for r in group),
        signal_tracks=sum(bool(r.track) for group in net.signals.values() for r in group),
    )
    path = folder / "station_sections.csv"
    if not records or not path.exists():
        return {}
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            ends = row["from_id"], row["to_id"]
            if any(k not in net.signals for k in ends):
                continue
            names = tuple(net.stations[k].name for k in ends)
            if not row["line"] or ends[0] == ends[1] or names in result or names[::-1] in result:
                raise ValueError(f"Ambiguous station section {row}")
            references = []
            positions = []
            for key, prefix in zip(ends, ("from", "to")):
                metres = int(row[prefix + "_m"])
                code = row[prefix + "_code"]
                matches = [
                    r
                    for r in net.signals[key]
                    if r.kind in {"limit", "entry"} and r.code == code and r.metres == metres
                ]
                if len(matches) != 1:
                    raise ValueError(f"Missing station limit for {key} in {row}")
                signal = matches[0]
                doc = docs[signal.source]
                title = f"{doc['operator']} {net.stations[key].name} · p. {signal.page}"
                references.append((title, doc["url"] + f"#page={signal.page}"))
                positions.append(metres)
            result[names] = Survey(
                names,
                (),
                (),
                None,
                "",
                "",
                limits=tuple(positions),
                references=tuple(references),
                line=row["line"],
                end_ids=ends,
            )
    return result


def export_signals(stream, net):
    """Export published records separately from simulated occupations."""
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        (
            "stop_id",
            "station",
            "kind",
            "code",
            "chainage_m",
            "track",
            "mast_side",
            "source",
            "page",
            "document",
            "sha256",
            "edition",
        )
    )
    for k, entries in net.signals.items():
        for r in entries:
            doc = net.signal_sources[r.source]
            writer.writerow(
                (
                    k,
                    net.stations[k].name,
                    r.kind,
                    r.code,
                    r.metres,
                    r.track,
                    r.side,
                    r.source,
                    r.page,
                    doc["url"] + f"#page={r.page}",
                    doc["sha256"],
                    doc["edition"],
                )
            )
