"""
DISTA-Flow — Delay Propagation Monte Carlo Simulation
=====================================================
Compares Fixed Block vs Moving Block (DISTA) delay propagation
using real MÁV GTFS schedule data.

Usage:
    python simulation.py
    python simulation.py --corridor "Budapest-Nyugati" "Debrecen"
    python simulation.py --runs 1000

Author: Damján Dániel Péter
"""

import pandas as pd
import numpy as np
import math
import time
import json
import argparse
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict


# =============================================================================
# 1. GTFS DATA LOADING
# =============================================================================

DATA_DIR = Path(__file__).parent / "data"


def load_gtfs() -> dict:
    """Load all GTFS files into a dictionary of DataFrames."""
    print("Loading GTFS data...")
    data = {
        'stops':      pd.read_csv(DATA_DIR / "stops.txt"),
        'routes':     pd.read_csv(DATA_DIR / "routes.txt"),
        'trips':      pd.read_csv(DATA_DIR / "trips.txt"),
        'stop_times': pd.read_csv(DATA_DIR / "stop_times.txt"),
        'shapes':     pd.read_csv(DATA_DIR / "shapes.txt"),
        'calendar':   pd.read_csv(DATA_DIR / "calendar.txt"),
    }
    print(f"  {len(data['stops'])} stations, {len(data['trips'])} trips, "
          f"{len(data['stop_times'])} stop events")
    return data


def hav(lat1, lon1, lat2, lon2) -> float:
    """Haversine distance in meters."""
    R = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1-a))


def time_sec(t: str) -> int:
    """HH:MM:SS -> seconds since midnight (supports >24h GTFS times)."""
    h, m, s = str(t).split(':')
    return int(h)*3600 + int(m)*60 + int(s)


# =============================================================================
# 2. CORRIDOR EXTRACTION
# =============================================================================

@dataclass
class Station:
    name: str
    stop_id: int
    lat: float
    lon: float
    km: float  # distance from corridor start in km


@dataclass
class Train:
    trip_id: str
    name: str
    arrivals: List[int]    # arrival seconds at each station
    departures: List[int]  # departure seconds at each station


@dataclass
class Corridor:
    origin: str
    destination: str
    stations: List[Station]
    trains: List[Train]

    @property
    def length_km(self) -> float:
        return self.stations[-1].km if self.stations else 0

    @property
    def n_trains(self) -> int:
        return len(self.trains)

    def print_info(self):
        print(f"\n{'='*60}")
        print(f"  {self.origin}  →  {self.destination}")
        print(f"  {self.length_km:.1f} km  |  {len(self.stations)} stations  |  {self.n_trains} trains/day")
        print(f"{'='*60}")
        for s in self.stations:
            print(f"  {s.km:6.1f} km  {s.name}")
        if self.trains:
            first = self.trains[0].departures[0]
            last = self.trains[-1].departures[0]
            print(f"  First departure: {first//3600:02d}:{(first%3600)//60:02d}")
            print(f"  Last departure:  {last//3600:02d}:{(last%3600)//60:02d}")


def extract_corridor(gtfs: dict, origin: str, dest: str,
                     train_filter: str = 'all') -> Optional[Corridor]:
    """
    Extract a corridor from GTFS data.
    Returns ordered stations with distances and all trains on that corridor.
    """
    stops = gtfs['stops']
    routes = gtfs['routes']
    trips = gtfs['trips']
    st = gtfs['stop_times']
    shapes = gtfs['shapes']
    cal = gtfs['calendar']

    # Find origin/destination stop IDs
    o_ids = set(stops[stops['stop_name'] == origin]['stop_id'])
    d_ids = set(stops[stops['stop_name'] == dest]['stop_id'])
    if not o_ids:
        print(f"  Origin '{origin}' not found!")
        return None
    if not d_ids:
        print(f"  Destination '{dest}' not found!")
        return None

    # Filter to rail services (route_type=2)
    rail_routes = set(routes[routes['route_type'] == 2]['route_id'])

    # Filter by train type
    if train_filter == 'IC':
        ic_routes = routes[routes['route_long_name'].str.contains('IC', na=False)]
        rail_routes = rail_routes & set(ic_routes['route_id'])

    # Weekday services
    weekday = cal[(cal['monday']==1) & (cal['tuesday']==1) &
                  (cal['wednesday']==1) & (cal['thursday']==1) &
                  (cal['friday']==1)]
    svc_ids = set(weekday['service_id'])

    # Candidate trips
    cand = trips[(trips['route_id'].isin(rail_routes)) &
                 (trips['service_id'].isin(svc_ids))]
    cand_ids = set(cand['trip_id'])

    # Find trips visiting both origin and dest
    sub_st = st[st['trip_id'].isin(cand_ids)]
    t_origin = set(sub_st[sub_st['stop_id'].isin(o_ids)]['trip_id'])
    t_dest = set(sub_st[sub_st['stop_id'].isin(d_ids)]['trip_id'])
    both = t_origin & t_dest

    if not both:
        if train_filter != 'all':
            return extract_corridor(gtfs, origin, dest, 'all')
        print(f"  No trips found between {origin} and {dest}")
        return None

    # Pick the trip with most stops as representative (for station ordering)
    best_trip = None
    best_stations = []
    best_count = 0

    for tid in list(both)[:30]:  # Check first 30 trips
        tst = sub_st[sub_st['trip_id'] == tid].sort_values('stop_sequence')
        o_seq = tst[tst['stop_id'].isin(o_ids)]['stop_sequence'].min()
        d_seq = tst[tst['stop_id'].isin(d_ids)]['stop_sequence'].min()
        if pd.isna(o_seq) or pd.isna(d_seq) or o_seq >= d_seq:
            continue
        seg = tst[(tst['stop_sequence'] >= o_seq) & (tst['stop_sequence'] <= d_seq)]
        if len(seg) > best_count:
            best_count = len(seg)
            best_trip = tid
            best_stations = seg

    if best_trip is None:
        print("  Could not find valid trip direction")
        return None

    # Build station list with distances from shapes
    shape_id = cand[cand['trip_id'] == best_trip].iloc[0].get('shape_id')
    station_list = []
    cum_km = 0.0
    prev_lat = prev_lon = None

    for _, row in best_stations.iterrows():
        si = stops[stops['stop_id'] == row['stop_id']]
        if si.empty:
            continue
        s = si.iloc[0]
        lat, lon = s['stop_lat'], s['stop_lon']

        if prev_lat is not None:
            cum_km += hav(prev_lat, prev_lon, lat, lon) / 1000
        prev_lat, prev_lon = lat, lon

        station_list.append(Station(
            name=s['stop_name'], stop_id=row['stop_id'],
            lat=lat, lon=lon, km=round(cum_km, 2)
        ))

    # Correct distances using shape geometry if available
    if pd.notna(shape_id):
        sh = shapes[shapes['shape_id'].astype(str).str.startswith(
            str(int(float(shape_id)))
        )].sort_values('shape_pt_sequence')

        if len(sh) > 10:
            # Build cumulative shape distance
            slat = sh['shape_pt_lat'].values
            slon = sh['shape_pt_lon'].values
            sdist = [0.0]
            for i in range(1, len(slat)):
                sdist.append(sdist[-1] + hav(slat[i-1], slon[i-1], slat[i], slon[i]))

            # Snap each station to nearest shape point
            origin_snap = None
            for st_obj in station_list:
                best_d = float('inf')
                best_sd = 0.0
                for j in range(len(slat)):
                    d = hav(st_obj.lat, st_obj.lon, slat[j], slon[j])
                    if d < best_d:
                        best_d = d
                        best_sd = sdist[j]
                if origin_snap is None:
                    origin_snap = best_sd
                st_obj.km = round((best_sd - origin_snap) / 1000, 2)

            # Ensure monotonic
            for i in range(1, len(station_list)):
                if station_list[i].km <= station_list[i-1].km:
                    station_list[i].km = station_list[i-1].km + 1.0

    # Build station stop_id set for fast lookup
    station_ids = [s.stop_id for s in station_list]
    station_id_set = set(station_ids)
    station_id_to_idx = {sid: i for i, sid in enumerate(station_ids)}

    # Extract ALL trains on this corridor
    trains = []
    seen_deps = set()  # deduplicate

    for tid in both:
        tst = sub_st[sub_st['trip_id'] == tid].sort_values('stop_sequence')
        o_seq = tst[tst['stop_id'].isin(o_ids)]['stop_sequence'].min()
        d_seq = tst[tst['stop_id'].isin(d_ids)]['stop_sequence'].min()
        if pd.isna(o_seq) or pd.isna(d_seq) or o_seq >= d_seq:
            continue

        seg = tst[(tst['stop_sequence'] >= o_seq) & (tst['stop_sequence'] <= d_seq)]

        arrivals = [0] * len(station_list)
        departures = [0] * len(station_list)
        filled = 0

        for _, row in seg.iterrows():
            idx = station_id_to_idx.get(row['stop_id'])
            if idx is not None:
                try:
                    arrivals[idx] = time_sec(row['arrival_time'])
                    departures[idx] = time_sec(row['departure_time'])
                    filled += 1
                except:
                    pass

        if filled < 2:
            continue

        # Interpolate missing stations
        for i in range(len(station_list)):
            if arrivals[i] == 0 and i > 0 and i < len(station_list) - 1:
                # Find prev and next filled
                prev_i = next_i = None
                for p in range(i-1, -1, -1):
                    if arrivals[p] > 0:
                        prev_i = p; break
                for n in range(i+1, len(station_list)):
                    if arrivals[n] > 0:
                        next_i = n; break
                if prev_i is not None and next_i is not None:
                    frac = (station_list[i].km - station_list[prev_i].km) / \
                           max(0.1, station_list[next_i].km - station_list[prev_i].km)
                    arrivals[i] = int(arrivals[prev_i] + frac * (arrivals[next_i] - arrivals[prev_i]))
                    departures[i] = arrivals[i]

        # Dedup by first departure time
        dep0 = departures[0]
        if dep0 == 0:
            dep0 = arrivals[0]
        if dep0 in seen_deps or dep0 == 0:
            continue
        seen_deps.add(dep0)

        # Get route name
        trip_row = cand[cand['trip_id'] == tid]
        rid = trip_row.iloc[0]['route_id'] if not trip_row.empty else ''
        rinfo = routes[routes['route_id'] == rid]
        rname = str(rinfo.iloc[0].get('route_long_name', rid))[:50] if not rinfo.empty else str(rid)

        trains.append(Train(trip_id=str(tid), name=rname,
                            arrivals=arrivals, departures=departures))

    # Sort by departure from origin
    trains.sort(key=lambda t: t.departures[0] if t.departures[0] > 0 else t.arrivals[0])

    corridor = Corridor(origin=origin, destination=dest,
                        stations=station_list, trains=trains)
    return corridor


# =============================================================================
# 3. BRAKING PHYSICS (UIC 544-1)
# =============================================================================

G = 9.81  # m/s²

# Train type -> (brake_pct, reaction_time_s, length_m, max_speed_kmh)
TRAIN_PROFILES = {
    'IC':       (110, 2.0, 180, 160),
    'regional': (95,  3.5, 50,  100),
    'freight':  (65,  8.0, 450, 100),
    'emu':      (135, 2.0, 120, 160),
}

def braking_distance_m(speed_kmh: float, profile: str = 'IC',
                       adhesion: float = 0.33) -> float:
    """Braking distance from speed to stop (meters). UIC 544-1."""
    v = speed_kmh / 3.6
    bp, rt, _, _ = TRAIN_PROFILES[profile]
    a = min(bp/100 * adhesion * G, adhesion * G)
    return v * rt + v**2 / (2 * a)


def min_headway_fixed_block(speed_kmh: float, block_km: float,
                            profile: str = 'IC') -> float:
    """Minimum headway in SECONDS for fixed-block signaling."""
    v = speed_kmh / 3.6
    if v <= 0: return 0
    _, _, length, _ = TRAIN_PROFILES[profile]
    bd = braking_distance_m(speed_kmh, profile)
    n_blocks = int(bd / (block_km * 1000)) + 2
    clearance = n_blocks * block_km * 1000 + length
    return clearance / v


def min_headway_dista(speed_kmh: float, profile: str = 'IC',
                      ai_reaction: float = 0.8, safety_m: float = 50) -> float:
    """Minimum headway in SECONDS for DISTA moving-block."""
    v = speed_kmh / 3.6
    if v <= 0: return 0
    _, _, length, _ = TRAIN_PROFILES[profile]
    bp, _, _, _ = TRAIN_PROFILES[profile]
    a = min(bp/100 * 0.33 * G, 0.33 * G)
    d_safe = v * ai_reaction + v**2 / (2*a) + safety_m + length
    return d_safe / v


# =============================================================================
# 4. DELAY PROPAGATION SIMULATION
# =============================================================================

@dataclass
class RunResult:
    mode: str  # 'fixed_block' or 'dista'
    delays: List[List[float]]  # [train_idx][station_idx] = delay in seconds
    total_system_delay: float
    cascade_count: int
    cascade_depth: int


def simulate(corridor: Corridor, mode: str, delayed_idx: int,
             delay_s: float, block_km: float = 3.0,
             profile: str = 'IC',
             max_train_delay_s: float = 1800) -> RunResult:
    """
    Simulate delay propagation for one scenario.

    For each consecutive train pair, check if the following train's headway
    to the preceding train drops below minimum at any station. If so,
    delay the following train by the difference.

    max_train_delay_s: Per-train delay cap (default 1800s = 30 min).
        Models real-world dispatch intervention: when a train's delay
        exceeds this threshold, dispatchers reroute, cancel, or hold
        the train in a siding, stopping further cascade propagation.
    """
    n_trains = corridor.n_trains
    n_stations = len(corridor.stations)

    # actual[i][j] = actual departure time of train i at station j
    actual = []
    sched = []
    for t in corridor.trains:
        actual.append([d if d > 0 else a for d, a in zip(t.departures, t.arrivals)])
        sched.append([d if d > 0 else a for d, a in zip(t.departures, t.arrivals)])

    # Inject delay
    for j in range(n_stations):
        actual[delayed_idx][j] += delay_s

    # Propagate
    for i in range(delayed_idx + 1, n_trains):
        for j in range(n_stations):
            prec_dep = actual[i-1][j]
            curr_dep = actual[i][j]
            gap_s = curr_dep - prec_dep

            # Estimate speed on this segment
            # Floor at 30 km/h: very short inter-station distances
            # combined with dwell times produce spuriously low speeds.
            # Real line speed is never below ~30 km/h.
            if j < n_stations - 1:
                dist_km = corridor.stations[j+1].km - corridor.stations[j].km
                sched_time = corridor.trains[i].arrivals[j+1] - corridor.trains[i].departures[j]
                if sched_time > 0 and dist_km > 0:
                    speed_kmh = min((dist_km / (sched_time/3600)) * 1.3, 160)
                else:
                    speed_kmh = 80
            else:
                speed_kmh = 80
            speed_kmh = max(speed_kmh, 30)

            if mode == 'fixed_block':
                min_hw = min_headway_fixed_block(speed_kmh, block_km, profile)
                # Extra penalty: if trains converge mid-segment, the follower
                # hits block signals and must stop/restart (~30s per encounter)
                if j > 0:
                    gap_prev = actual[i][j-1] - actual[i-1][j-1]
                    if gap_s < gap_prev and gap_s < min_hw * 1.5:
                        seg_dist = (corridor.stations[j].km - corridor.stations[j-1].km) * 1000
                        block_encounters = max(0, int(seg_dist / (block_km * 1000)) - 1)
                        min_hw += block_encounters * 30  # restart penalty
            else:
                min_hw = min_headway_dista(speed_kmh, profile)

            if gap_s < min_hw:
                push = min_hw - gap_s
                # Cap: don't let this train's delay exceed max_train_delay_s.
                # Models dispatch intervention (cancellation, siding, reroute).
                current_delay = actual[i][j] + push - sched[i][j]
                if current_delay > max_train_delay_s:
                    push = max(0, max_train_delay_s - (actual[i][j] - sched[i][j]))
                if push > 0:
                    for j2 in range(j, n_stations):
                        actual[i][j2] += push

    # Calculate delays
    delays = []
    for i in range(n_trains):
        d = []
        for j in range(n_stations):
            sched_val = corridor.trains[i].departures[j] if corridor.trains[i].departures[j] > 0 \
                        else corridor.trains[i].arrivals[j]
            d.append(max(0, actual[i][j] - sched_val))
        delays.append(d)

    total = sum(d[-1] for d in delays)
    cascade = sum(1 for i, d in enumerate(delays)
                  if i != delayed_idx and d[-1] > 30)
    depth = 0
    for i in range(delayed_idx + 1, n_trains):
        if delays[i][-1] > 30:
            depth += 1
        else:
            break

    return RunResult(mode=mode, delays=delays,
                     total_system_delay=total,
                     cascade_count=cascade, cascade_depth=depth)


# =============================================================================
# 5. MONTE CARLO ENGINE
# =============================================================================

@dataclass
class MCResult:
    corridor_name: str
    n_trains: int
    length_km: float
    n_runs: int
    block_km: float
    profile: str
    delay_mean_min: float
    delay_std_min: float

    # Per-run metrics
    fb_system_delays: List[float] = field(default_factory=list)
    fb_cascade_counts: List[float] = field(default_factory=list)
    fb_cascade_depths: List[float] = field(default_factory=list)
    di_system_delays: List[float] = field(default_factory=list)
    di_cascade_counts: List[float] = field(default_factory=list)
    di_cascade_depths: List[float] = field(default_factory=list)

    # Per-station average delay profiles
    fb_station_avg: Optional[np.ndarray] = None
    di_station_avg: Optional[np.ndarray] = None

    injected_delays: List[float] = field(default_factory=list)
    elapsed_s: float = 0

    @property
    def reduction_pct(self) -> float:
        fb = np.mean(self.fb_system_delays) if self.fb_system_delays else 0
        di = np.mean(self.di_system_delays) if self.di_system_delays else 0
        return (1 - di / fb) * 100 if fb > 0 else 0

    @property
    def cascade_reduction_pct(self) -> float:
        fb = np.mean(self.fb_cascade_counts) if self.fb_cascade_counts else 0
        di = np.mean(self.di_cascade_counts) if self.di_cascade_counts else 0
        return (1 - di / fb) * 100 if fb > 0 else 0

    def summary(self) -> str:
        fb_sys = np.array(self.fb_system_delays) / 60
        di_sys = np.array(self.di_system_delays) / 60
        fb_casc = np.array(self.fb_cascade_depths)
        di_casc = np.array(self.di_cascade_depths)

        return f"""
╔══════════════════════════════════════════════════════════════╗
║  DISTA-Flow Monte Carlo Analysis                            ║
╠══════════════════════════════════════════════════════════════╣
║  Corridor: {self.corridor_name:<48}║
║  {self.n_trains} trains  |  {self.length_km:.0f} km  |  {self.n_runs} simulations{' '*20}║
║  Block length: {self.block_km:.1f} km  |  Delay: N({self.delay_mean_min:.0f}±{self.delay_std_min:.0f}) min{' '*12}║
╠══════════════════════════════════════════════════════════════╣
║                    Fixed Block    DISTA      Improvement     ║
║  System delay    {np.mean(fb_sys):8.1f} min  {np.mean(di_sys):8.1f} min   {self.reduction_pct:5.1f}%       ║
║  Std dev         {np.std(fb_sys):8.1f} min  {np.std(di_sys):8.1f} min                ║
║  P95 delay       {np.percentile(fb_sys,95):8.1f} min  {np.percentile(di_sys,95):8.1f} min                ║
║  Cascade depth   {np.mean(fb_casc):8.1f}      {np.mean(di_casc):8.1f}       {(1-np.mean(di_casc)/max(0.01,np.mean(fb_casc)))*100:5.1f}%       ║
║  Cascade count   {np.mean(self.fb_cascade_counts):8.1f}      {np.mean(self.di_cascade_counts):8.1f}       {self.cascade_reduction_pct:5.1f}%       ║
╠══════════════════════════════════════════════════════════════╣
║  ⏱  Elapsed: {self.elapsed_s:.1f}s                                         ║
╚══════════════════════════════════════════════════════════════╝"""


def run_monte_carlo(corridor: Corridor, n_runs: int = 500,
                    delay_mean_min: float = 5, delay_std_min: float = 3,
                    block_km: float = 3.0, profile: str = 'IC',
                    seed: int = 42) -> MCResult:
    """Run Monte Carlo delay propagation comparison."""

    rng = np.random.default_rng(seed)
    n_trains = corridor.n_trains
    n_stations = len(corridor.stations)

    result = MCResult(
        corridor_name=f"{corridor.origin} → {corridor.destination}",
        n_trains=n_trains, length_km=corridor.length_km,
        n_runs=n_runs, block_km=block_km, profile=profile,
        delay_mean_min=delay_mean_min, delay_std_min=delay_std_min,
    )

    fb_station_sums = np.zeros(n_stations)
    di_station_sums = np.zeros(n_stations)

    t0 = time.time()

    for i in range(n_runs):
        # Sample delay (truncated normal, 1-15 minutes)
        delay_s = rng.normal(delay_mean_min * 60, delay_std_min * 60)
        delay_s = np.clip(delay_s, 60, 900)

        # Pick random train from first 2/3
        idx = int(rng.integers(0, max(1, int(n_trains * 0.67))))

        result.injected_delays.append(delay_s)

        # Fixed Block
        fb = simulate(corridor, 'fixed_block', idx, delay_s, block_km, profile)
        result.fb_system_delays.append(fb.total_system_delay)
        result.fb_cascade_counts.append(fb.cascade_count)
        result.fb_cascade_depths.append(fb.cascade_depth)

        # DISTA
        di = simulate(corridor, 'dista', idx, delay_s, block_km, profile)
        result.di_system_delays.append(di.total_system_delay)
        result.di_cascade_counts.append(di.cascade_count)
        result.di_cascade_depths.append(di.cascade_depth)

        # Station profiles (average delay across all trains at each station)
        for j in range(n_stations):
            fb_station_sums[j] += np.mean([fb.delays[t][j] for t in range(n_trains)])
            di_station_sums[j] += np.mean([di.delays[t][j] for t in range(n_trains)])

        if (i+1) % 100 == 0:
            print(f"  {i+1}/{n_runs} runs complete...")

    result.fb_station_avg = fb_station_sums / n_runs
    result.di_station_avg = di_station_sums / n_runs
    result.elapsed_s = time.time() - t0

    return result


# =============================================================================
# 6. RESULTS EXPORT (for visualization)
# =============================================================================

def export_results(mc: MCResult, corridor: Corridor, path: Path):
    """Export results to JSON for the visualization HTML."""
    data = {
        'corridor': {
            'name': mc.corridor_name,
            'n_trains': mc.n_trains,
            'length_km': mc.length_km,
            'stations': [{'name': s.name, 'km': s.km, 'lat': s.lat, 'lon': s.lon}
                         for s in corridor.stations],
        },
        'config': {
            'n_runs': mc.n_runs,
            'block_km': mc.block_km,
            'delay_mean_min': mc.delay_mean_min,
            'delay_std_min': mc.delay_std_min,
            'profile': mc.profile,
        },
        'results': {
            'reduction_pct': round(mc.reduction_pct, 1),
            'cascade_reduction_pct': round(mc.cascade_reduction_pct, 1),
            'fb_system_delays_min': [round(x/60, 2) for x in mc.fb_system_delays],
            'di_system_delays_min': [round(x/60, 2) for x in mc.di_system_delays],
            'fb_cascade_depths': mc.fb_cascade_depths,
            'di_cascade_depths': mc.di_cascade_depths,
            'fb_cascade_counts': mc.fb_cascade_counts,
            'di_cascade_counts': mc.di_cascade_counts,
            'fb_station_avg_min': [round(x/60, 2) for x in mc.fb_station_avg.tolist()],
            'di_station_avg_min': [round(x/60, 2) for x in mc.di_station_avg.tolist()],
            'injected_delays_min': [round(x/60, 2) for x in mc.injected_delays],
            'fb_mean_system_min': round(np.mean(mc.fb_system_delays)/60, 1),
            'di_mean_system_min': round(np.mean(mc.di_system_delays)/60, 1),
            'fb_p95_system_min': round(np.percentile(mc.fb_system_delays, 95)/60, 1),
            'di_p95_system_min': round(np.percentile(mc.di_system_delays, 95)/60, 1),
            'fb_mean_cascade_depth': round(np.mean(mc.fb_cascade_depths), 1),
            'di_mean_cascade_depth': round(np.mean(mc.di_cascade_depths), 1),
            'fb_mean_cascade_count': round(np.mean(mc.fb_cascade_counts), 1),
            'di_mean_cascade_count': round(np.mean(mc.di_cascade_counts), 1),
        },
        'trains': [
            {'name': t.name,
             'dep': f"{t.departures[0]//3600:02d}:{(t.departures[0]%3600)//60:02d}"}
            for t in corridor.trains
        ],
    }

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  Results exported to {path}")


# =============================================================================
# 7. MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description='DISTA-Flow Delay Propagation MC')
    parser.add_argument('--origin', default='Budapest-Nyugati')
    parser.add_argument('--dest', default='Debrecen')
    parser.add_argument('--filter', default='all', choices=['IC', 'all'])
    parser.add_argument('--runs', type=int, default=500)
    parser.add_argument('--delay-mean', type=float, default=5, help='Mean delay in minutes')
    parser.add_argument('--delay-std', type=float, default=3, help='Delay std dev in minutes')
    parser.add_argument('--block-km', type=float, default=3.0)
    parser.add_argument('--profile', default='IC', choices=['IC', 'regional', 'freight', 'emu'])
    args = parser.parse_args()

    gtfs = load_gtfs()

    corridor = extract_corridor(gtfs, args.origin, args.dest, args.filter)
    if corridor is None or corridor.n_trains < 3:
        print("ERROR: Could not extract a usable corridor.")
        return

    corridor.print_info()

    print(f"\nRunning {args.runs} Monte Carlo simulations...")
    mc = run_monte_carlo(
        corridor, n_runs=args.runs,
        delay_mean_min=args.delay_mean, delay_std_min=args.delay_std,
        block_km=args.block_km, profile=args.profile,
    )
    print(mc.summary())

    out_path = Path(__file__).parent / "results.json"
    export_results(mc, corridor, out_path)
    print("\nDone! Run 'python visualize.py' to generate the interactive dashboard.")


if __name__ == '__main__':
    main()
