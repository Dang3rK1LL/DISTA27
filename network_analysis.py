"""
DISTA-Flow — Network-Wide Delay Propagation Analysis
=====================================================
Auto-discovers ALL corridors from GTFS route data and runs
Monte Carlo simulation on each. Generates an interactive
network dashboard with OpenStreetMap-based heatmap.

Usage:
    python network_analysis.py
    python network_analysis.py --runs 200
    python network_analysis.py --runs 100 --min-trains 5

Output:
    network_results.json   — raw data
    network_dashboard.html — interactive map + charts

Author: Damján Dániel Péter
"""

import csv
import json
import time
import argparse
import numpy as np
from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple

from simulation import (
    load_gtfs, extract_corridor, run_monte_carlo,
    Corridor, MCResult, DATA_DIR
)


# =============================================================================
# 1. AUTO-DISCOVER CORRIDORS FROM GTFS
# =============================================================================

def discover_corridors(gtfs: dict,
                       min_trips: int = 80,
                       min_stops: int = 4) -> List[Tuple[str, str, str]]:
    """
    Auto-discover ALL meaningful corridors from GTFS data.

    Analyses EVERY trip (named and unnamed routes — including IC, EC,
    regional services) and groups by origin-destination pair. Corridors
    with enough trips and stops are included.

    Returns list of (label, origin, destination).
    """

    stops_raw = {}
    with open(DATA_DIR / "stops.txt", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            stops_raw[r["stop_id"]] = r["stop_name"]

    routes_raw = {}
    with open(DATA_DIR / "routes.txt", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            routes_raw[r["route_id"]] = {
                "name": r.get("route_short_name", ""),
                "long": r.get("route_long_name", ""),
            }

    trips_raw = {}
    with open(DATA_DIR / "trips.txt", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            trips_raw[r["trip_id"]] = r["route_id"]

    # Group stop_times by trip
    trip_stops = defaultdict(list)
    with open(DATA_DIR / "stop_times.txt", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            trip_stops[r["trip_id"]].append(r)

    # Count ALL trips by OD pair (both directions counted separately)
    od_data = defaultdict(lambda: {"count": 0, "max_stops": 0, "labels": set()})

    for tid, st_list in trip_stops.items():
        if tid not in trips_raw:
            continue

        st_sorted = sorted(st_list, key=lambda x: int(x["stop_sequence"]))
        origin = stops_raw.get(st_sorted[0]["stop_id"], "?")
        dest = stops_raw.get(st_sorted[-1]["stop_id"], "?")
        n_stops = len(st_sorted)

        if origin == dest or origin == "?" or dest == "?":
            continue

        key = (origin, dest)
        od_data[key]["count"] += 1
        od_data[key]["max_stops"] = max(od_data[key]["max_stops"], n_stops)

        # Collect route labels for this OD pair
        rid = trips_raw[tid]
        rinfo = routes_raw.get(rid, {})
        label = rinfo.get("name", "")
        if label:
            od_data[key]["labels"].add(label)

    # Merge both directions: (A→B) and (B→A) count together
    merged = {}
    for (o, d), info in od_data.items():
        # Canonical key: alphabetically sorted
        canonical = tuple(sorted([o, d]))
        if canonical not in merged:
            merged[canonical] = {
                "origin": o, "dest": d,  # keep one direction
                "count": 0, "max_stops": 0, "labels": set()
            }
        merged[canonical]["count"] += info["count"]
        merged[canonical]["max_stops"] = max(merged[canonical]["max_stops"],
                                              info["max_stops"])
        merged[canonical]["labels"].update(info["labels"])

    # Filter and sort by trip count
    candidates = []
    for canonical, info in merged.items():
        if info["count"] < min_trips or info["max_stops"] < min_stops:
            continue
        # Generate label: use route_short_name if available, else derive
        labels = sorted(info["labels"])
        if labels:
            label = "/".join(labels[:3])
        else:
            # Derive short label from long_name patterns
            o_short = info["origin"].replace(" vasútállomás", "").replace(" pályaudvar", "")
            d_short = info["dest"].replace(" vasútállomás", "").replace(" pályaudvar", "")
            label = f"{o_short[:8]}→{d_short[:8]}"

        candidates.append((label, info["origin"], info["dest"],
                          info["count"], info["max_stops"]))

    # Sort by trip count descending, take meaningful corridors
    candidates.sort(key=lambda x: -x[3])

    # Deduplicate overlapping corridors: if A→C exists and A→B is a subset,
    # keep both (they serve different analysis purposes)
    corridors = []
    seen_od = set()

    for label, origin, dest, count, max_stops in candidates:
        od_key = tuple(sorted([origin, dest]))
        if od_key in seen_od:
            continue
        seen_od.add(od_key)
        corridors.append((label, origin, dest))

    print(f"  {len(corridors)} corridors pass filters "
          f"(min_trips={min_trips}, min_stops={min_stops})")
    return corridors


# =============================================================================
# 2. CORRIDOR RESULT
# =============================================================================

@dataclass
class CorridorResult:
    """Result for one corridor."""
    route_name: str
    origin: str
    destination: str
    n_trains: int
    length_km: float
    n_stations: int
    reduction_pct: float
    cascade_reduction_pct: float
    fb_mean_delay_min: float
    di_mean_delay_min: float
    fb_cascade_depth: float
    di_cascade_depth: float
    # Station coordinates for route polyline
    station_lats: List[float] = field(default_factory=list)
    station_lons: List[float] = field(default_factory=list)
    station_names: List[str] = field(default_factory=list)
    station_kms: List[float] = field(default_factory=list)
    fb_station_avg: List[float] = field(default_factory=list)
    di_station_avg: List[float] = field(default_factory=list)


# =============================================================================
# 3. NETWORK ANALYSIS ENGINE
# =============================================================================

def run_network_analysis(n_runs: int = 200, block_km: float = 3.0,
                         min_trains: int = 3) -> List[CorridorResult]:
    """Run Monte Carlo on all auto-discovered corridors."""

    gtfs = load_gtfs()

    print("Discovering corridors from GTFS...")
    corridors_def = discover_corridors(gtfs)
    print(f"  Found {len(corridors_def)} unique corridors\n")

    results = []
    failed = []
    skipped = []
    total = len(corridors_def)
    t0 = time.time()

    for i, (rname, origin, dest) in enumerate(corridors_def):
        print(f"[{i+1}/{total}] {rname}: {origin} → {dest}")

        corridor = extract_corridor(gtfs, origin, dest, 'all')

        if corridor is None or corridor.n_trains < min_trains:
            n = corridor.n_trains if corridor else 0
            print(f"  SKIP: only {n} trains (min={min_trains})")
            skipped.append(f"{rname}: {origin}→{dest}")
            continue

        print(f"  {corridor.n_trains} trains, {corridor.length_km:.0f} km, "
              f"{len(corridor.stations)} stations")

        try:
            mc = run_monte_carlo(corridor, n_runs=n_runs, block_km=block_km)
        except Exception as e:
            print(f"  FAIL: {e}")
            failed.append(f"{rname}: {origin}→{dest}")
            continue

        cr = CorridorResult(
            route_name=rname,
            origin=origin, destination=dest,
            n_trains=corridor.n_trains,
            length_km=corridor.length_km,
            n_stations=len(corridor.stations),
            reduction_pct=mc.reduction_pct,
            cascade_reduction_pct=mc.cascade_reduction_pct,
            fb_mean_delay_min=np.mean(mc.fb_system_delays) / 60,
            di_mean_delay_min=np.mean(mc.di_system_delays) / 60,
            fb_cascade_depth=np.mean(mc.fb_cascade_depths),
            di_cascade_depth=np.mean(mc.di_cascade_depths),
            station_lats=[s.lat for s in corridor.stations],
            station_lons=[s.lon for s in corridor.stations],
            station_names=[s.name for s in corridor.stations],
            station_kms=[s.km for s in corridor.stations],
            fb_station_avg=(mc.fb_station_avg / 60).tolist(),
            di_station_avg=(mc.di_station_avg / 60).tolist(),
        )
        results.append(cr)
        print(f"  → {cr.reduction_pct:.1f}% reduction, "
              f"cascade {cr.fb_cascade_depth:.1f}→{cr.di_cascade_depth:.1f}")

    elapsed = time.time() - t0
    print(f"\n{'='*60}")
    print(f"Complete: {len(results)} analyzed, {len(skipped)} skipped, "
          f"{len(failed)} failed — {elapsed:.1f}s")

    return results


# =============================================================================
# 4. JSON EXPORT
# =============================================================================

# Corridors excluded from results/dashboard due to unrealistic delay values
# caused by distance estimation artefacts (monotonic fallback + uniform block length).
EXCLUDED_CORRIDORS = {
    ("Budapest-Nyugati", "Cegléd"),
    ("Budapest-Nyugati", "Vác"),
}


def export_network_results(results: List[CorridorResult], path: Path):
    """Export to JSON."""
    filtered = [r for r in results
                if (r.origin, r.destination) not in EXCLUDED_CORRIDORS
                and (r.destination, r.origin) not in EXCLUDED_CORRIDORS]
    data = {
        "corridors": [{
            "route": r.route_name,
            "origin": r.origin,
            "destination": r.destination,
            "n_trains": r.n_trains,
            "length_km": round(r.length_km, 1),
            "n_stations": r.n_stations,
            "reduction_pct": round(r.reduction_pct, 1),
            "cascade_reduction_pct": round(r.cascade_reduction_pct, 1),
            "fb_mean_delay_min": round(r.fb_mean_delay_min, 1),
            "di_mean_delay_min": round(r.di_mean_delay_min, 1),
            "fb_cascade": round(r.fb_cascade_depth, 1),
            "di_cascade": round(r.di_cascade_depth, 1),
            "station_lats": [round(x, 5) for x in r.station_lats],
            "station_lons": [round(x, 5) for x in r.station_lons],
            "station_names": r.station_names,
            "station_kms": [round(x, 1) for x in r.station_kms],
            "fb_station_avg": [round(x, 2) for x in r.fb_station_avg],
            "di_station_avg": [round(x, 2) for x in r.di_station_avg],
        } for r in filtered],
        "summary": {
            "n_corridors": len(filtered),
            "total_trains": sum(r.n_trains for r in filtered),
            "total_km": round(sum(r.length_km for r in filtered), 0),
            "total_stations": sum(r.n_stations for r in filtered),
            "avg_reduction_pct": round(np.mean([r.reduction_pct for r in filtered]), 1),
            "max_reduction_pct": round(max(r.reduction_pct for r in filtered), 1),
            "max_reduction_corridor":
                max(filtered, key=lambda r: r.reduction_pct).origin + " → " +
                max(filtered, key=lambda r: r.reduction_pct).destination,
            "avg_fb_cascade": round(np.mean([r.fb_cascade_depth for r in filtered]), 1),
            "avg_di_cascade": round(np.mean([r.di_cascade_depth for r in filtered]), 1),
        }
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Results → {path}")


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="DISTA-Flow Network Analysis")
    parser.add_argument("--runs", type=int, default=200,
                        help="Monte Carlo runs per corridor (default: 200)")
    parser.add_argument("--block-km", type=float, default=3.0)
    parser.add_argument("--min-trains", type=int, default=3,
                        help="Minimum trains to include corridor (default: 3)")
    args = parser.parse_args()

    print("=" * 60)
    print("  DISTA-Flow — Network-Wide Analysis")
    print("=" * 60)

    results = run_network_analysis(
        n_runs=args.runs,
        block_km=args.block_km,
        min_trains=args.min_trains,
    )

    if not results:
        print("ERROR: No corridors could be analyzed!")
        return

    # Summary
    print(f"\n{'='*60}")
    print("  NETWORK SUMMARY")
    print(f"{'='*60}")
    print(f"  Corridors: {len(results)}")
    print(f"  Trains: {sum(r.n_trains for r in results)}")
    print(f"  Network: {sum(r.length_km for r in results):.0f} km")
    print(f"  Avg reduction: {np.mean([r.reduction_pct for r in results]):.1f}%")
    best = max(results, key=lambda r: r.reduction_pct)
    print(f"  Best: {best.route_name} {best.origin}→{best.destination} ({best.reduction_pct:.1f}%)")
    print(f"  Cascade: FB {np.mean([r.fb_cascade_depth for r in results]):.1f} "
          f"→ DISTA {np.mean([r.di_cascade_depth for r in results]):.1f}")

    # Export
    base = Path(__file__).parent
    json_path = base / "network_results.json"
    export_network_results(results, json_path)

    print(f"\nDone! Open network_dashboard.html in your browser.")


if __name__ == "__main__":
    main()
