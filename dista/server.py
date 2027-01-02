"""Local-only browser workbench. No database or browser-side model."""

import csv
import gzip
import io
import json
from dataclasses import asdict, replace
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from .experiment import compare, event_rows, manifest
from .gtfs import DEFAULT_DATA, DEFAULT_DAY, load
from .model import Scenario, Settings, run
from .network import build
from .occupancy import blocks, export_blocks
from .signals import layouts

WEB = Path(__file__).with_name("web")
TYPES = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".json": "application/json",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".gz": "application/gzip",
    ".txt": "text/plain; charset=utf-8",
}


def timetable_payload(net, layer=None, trial=None):
    """Make a browser copy. Optional cartography must never mutate the simulator."""
    data = dict(
        stops={k: [s.name, s.lon, s.lat, s.meeting, s.source] for k, s in net.stations.items()},
        signals={k: [asdict(r) for r in group] for k, group in net.signals.items()},
        signalSources=net.signal_sources,
        links=[
            [
                a,
                b,
                x.length,
                x.tracks,
                x.basis,
                x.evidence,
                [[round(lon, 6), round(lat, 6)] for lat, lon in x.geometry],
                x.section,
                x.following,
                x.line,
                x.tariff_source,
                x.evidence,
                asdict(net.roads[a, b]) if (a, b) in net.roads else None,
                x.documented_tracks,
                x.track_source,
            ]
            for (a, b), x in net.links.items()
        ],
        trains={
            k: dict(
                name=t.name,
                operator=t.operator,
                profile=t.profile,
                calls=[[c.station, c.arrival, c.departure, int(c.published)] for c in t.calls],
                floors=net.minimums[k] if trial and trial.settings.running == "profile" else None,
            )
            for k, t in (trial.trains if trial else net.trains).items()
        },
    )
    stops = data["stops"]
    drawn = 0
    if layer:
        for key, (lat, lon) in layer["markers"].items():
            if key in stops:
                stops[key][1:3] = [lon, lat]
        for link in data["links"]:
            a, b = link[:2]
            route = layer["paths"].get(f"{a}|{b}")
            if route:
                link[5] = "osm"
                middle = [[lon, lat] for lat, lon in route]
                drawn += 1
            else:
                middle = link[6][1:-1]
            # Adjacent links must meet at one consistent map position.
            points = [stops[a][1:3]]
            for point in middle + [stops[b][1:3]]:
                if point != points[-1]:
                    points.append(point)
            link[6] = points if len(points) > 1 else [points[0], points[0]]
    data["mapped"] = drawn
    return data


def span_payload(net, settings, scenario):
    """Send only locations and sources. Load train movements on inspection."""
    current = layouts(net, settings.blocks, settings.block_m, scenario.layouts)
    return [
        dict(
            nodes=s.nodes,
            distances=s.distances,
            basis=basis,
            original=s.basis,
            rule=s.rule,
            source=s.source,
            url=s.url,
            mirrored=s.mirrored,
            references=s.references,
            forward=forward,
            reverse=reverse,
            chainages=[s.published(basis, forward), s.published(basis, reverse, True)],
        )
        for s, (basis, (forward, reverse)) in zip(net.spans, current)
    ]


def atlas_payload(net, layer=None):
    """Only geography and the published clock. No simulated events or train positions."""
    data = timetable_payload(net, layer)
    if layer:
        data["streetStops"] = layer.get("streetStops", [])
        data["mapReferences"] = layer.get("references", {})
    for key, train in data["trains"].items():
        del train["floors"]
        train["access"] = {
            i: [c.pickup, c.drop_off, c.sequence]
            for i, c in enumerate(net.trains[key].calls)
            if c.published
        }
        for call in train["calls"]:
            if not call[3]:
                call[1:3] = [None, None]  # Route geometry, no inferred passing time.
    # Keep only documented geometry. Do not invent signals at an assumed spacing.
    data["spans"] = [
        dict(
            nodes=s.nodes,
            distances=s.distances,
            basis=s.basis,
            source=s.source,
            url=s.url,
            references=s.references,
            chainages=s.chainages,
            forward=s.forward,
            reverse=s.reverse,
            mirrored=s.mirrored,
        )
        for s in net.spans
    ]
    for k, s in net.stations.items():
        data["stops"][k].extend((s.lon, s.lat))
    data.update(day=net.day, feed=net.version, audit=net.audit)
    return data


def changes(trial, baseline, net):
    """Send only events differing from schedule, and changes at the terminus."""
    updates = {}
    for k, events in trial.events.items():
        rows = []
        calls = trial.trains[k].calls
        for i, e in enumerate(events):
            c = calls[i]
            if (
                e.arrival != c.arrival
                or e.departure != c.departure
                or e.recovered
                or e.wait
                or e.approach
                or e.speed_loss
                or e.primary
                or e.background
                or e.incident
                or e.stop_loss
            ):
                rows.append([i, asdict(e)])
        if rows:
            updates[k] = rows
    return dict(events=updates, baseline={k: v for k, v in baseline.terminal.items() if v})


class Lab:
    def __init__(self, folder):
        self.folder = folder
        path = Path(folder) / "cartography" / "tracks.json"
        self.layer = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        self.lock = Lock()

    @lru_cache(maxsize=2)
    def network(self, day):
        net = build(load(day, self.folder))
        return net, manifest(net, self.folder)

    @lru_cache(maxsize=2)
    def atlas(self, day):
        net, _ = self.network(day)
        return atlas_payload(net, self.layer)

    @lru_cache(maxsize=4)
    def trial(self, day, settings, scenario=Scenario()):
        net, _ = self.network(day)
        return run(net, settings, scenario)

    def simulate(self, request, export=False, *, inspect=False):
        if not isinstance(request, dict):
            raise ValueError("Expected scenario object")
        day = request["day"]
        settings = Settings(**request.get("settings", {}))
        scenario = Scenario.parse(request.get("scenario", {}))
        net, metadata = self.network(day)
        scenario.validate(net)
        trial = self.trial(day, settings, scenario)
        if inspect:
            number = request["span"]
            if type(number) is not int or not 1 <= number <= len(net.spans):
                raise ValueError("Choose a signal span on this timetable")
            return dict(
                movements=[
                    [1 if n > 0 else -1, j, k, entry, release]
                    for n, j, k, _, _, _, entry, release in blocks(net, trial, number)
                ]
            )
        if export == "blocks":
            buf = io.StringIO(newline="")
            export_blocks(buf, net, trial)
            return buf.getvalue().encode("utf-8-sig")
        baseline = self.trial(day, settings)
        if export:
            buf = io.StringIO(newline="")
            rows = event_rows(net, trial, baseline)
            first = next(rows)
            out = csv.DictWriter(buf, fieldnames=first.keys())
            out.writeheader()
            out.writerow(first)
            out.writerows(rows)
            return buf.getvalue().encode("utf-8-sig")
        result = dict(
            **metadata,
            settings=asdict(settings),
            scenario=asdict(scenario),
            spans=span_payload(net, settings, scenario),
            metrics=compare(baseline, trial),
            **changes(trial, baseline, net),
        )
        if request.get("network"):
            result.update(timetable_payload(net, self.layer, trial))
        if request.get("compare"):
            alt = replace(settings, signal="moving" if settings.signal == "fixed" else "fixed")
            control = self.trial(day, alt)
            other = self.trial(day, alt, scenario)
            result["other"] = compare(control, other)
        return result


def make_server(folder=DEFAULT_DATA, port=8727, day=DEFAULT_DAY, case=None, *, atlas=False):
    lab = Lab(folder)
    if case:
        initial = json.loads(case.read_text(encoding="utf-8-sig"))
    elif not atlas and day == DEFAULT_DAY and Path(folder).resolve() == DEFAULT_DATA:
        initial = json.loads((WEB.parents[1] / "examples" / "morning.json").read_text())
    else:
        initial = {"day": day}
    if not isinstance(initial, dict):
        raise ValueError("Expected a scenario object")
    initial.setdefault("day", day)
    if Path(folder).resolve() == DEFAULT_DATA:
        initial["calendar"] = ["2025-12-01", "2026-09-27"]

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, mime="application/json", status=200):
            if not isinstance(body, bytes):
                body = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
            self.send_response(status)
            if (
                len(body) > 1024
                and "gzip" in self.headers.get("Accept-Encoding", "")
                and "font" not in mime
                and mime not in ("application/gzip", "image/png")
            ):
                body = gzip.compress(body, compresslevel=2)
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
            )
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self):
            url = urlsplit(self.path)
            path = url.path
            if path == "/api/initial":
                return self.reply(initial)
            if path == "/api/atlas":
                date = parse_qs(url.query).get("day", [initial["day"]])[0]
                try:
                    with lab.lock:
                        result = lab.atlas(date)
                    return self.reply(result)
                except (KeyError, ValueError, TypeError) as exc:
                    return self.reply({"error": str(exc)}, status=400)
            if path in ("/atlas", "/atlas/", "/atlas/index.html") or (atlas and path == "/"):
                return self.reply((WEB / "atlas/viewer.html").read_bytes(), TYPES[".html"])
            if path.startswith("/atlas/layers/"):
                base = (DEFAULT_DATA / "cartography/atlas").resolve()
                file = (base / path.removeprefix("/atlas/layers/")).resolve()
                if file.parent != base or file.suffix not in (".gz", ".png") or not file.is_file():
                    return self.reply({"error": "Layer unavailable"}, status=404)
                return self.reply(file.read_bytes(), TYPES[file.suffix])
            file = (WEB / (path.lstrip("/") or "index.html")).resolve()
            if WEB not in file.parents or file.suffix not in TYPES or not file.is_file():
                return self.reply({"error": "Not found"}, status=404)
            self.reply(file.read_bytes(), TYPES[file.suffix])

        def do_POST(self):
            if atlas or self.path not in ("/api/run", "/api/export", "/api/blocks", "/api/span"):
                return self.reply({"error": "Not found"}, status=404)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Send a JSON request smaller than 64 KiB")
                body = json.loads(self.rfile.read(size))
                export = "blocks" if self.path == "/api/blocks" else self.path == "/api/export"
                with lab.lock:
                    answer = lab.simulate(body, export, inspect=self.path == "/api/span")
                self.reply(answer, "text/csv" if export else "application/json")
            except (KeyError, ValueError, TypeError, RecursionError, OverflowError) as exc:
                self.reply({"error": str(exc)}, status=400)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(folder, port, day, case, *, atlas=False):
    with make_server(folder, port, day, case, atlas=atlas) as server:
        print(f"DISTA27   http://127.0.0.1:{server.server_port}   (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
