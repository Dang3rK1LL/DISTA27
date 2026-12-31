"""Counterfactual comparisons on identical traffic and disturbances."""

import csv
import json
import random
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from statistics import mean, stdev

from . import __version__
from .model import Delay, Scenario, run
from .network import edge
from .traffic import PROFILE_FILE


def manifest(net, folder):
    files = (
        "agency",
        "calendar",
        "calendar_dates",
        "feed_info",
        "routes",
        "shapes",
        "stops",
        "stop_times",
        "trips",
    )
    digests = {}
    for stem in files:
        path = Path(folder) / (stem + ".txt")
        if path.exists():
            digests[path.name] = sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    for name in (
        "operating_points.csv",
        "rail_lines.csv",
        "track_counts.csv",
        "line_speeds.csv",
        "local_speeds.csv",
        "block_posts.csv",
        "block_limits.csv",
        "station_signals.csv",
        "station_sections.csv",
        "station_sources.json",
        "block_sources.json",
        "grades.csv",
        "line_evidence.csv",
        "cartography/profiles.json",
    ):
        path = Path(folder) / name
        if path.exists():
            digests[name] = sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if PROFILE_FILE.exists():
        digests[PROFILE_FILE.name] = sha256(
            PROFILE_FILE.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
    return dict(
        model=__version__, day=net.day, feed=net.version, input_sha256_lf=digests, audit=net.audit
    )


def compare(baseline, trial):
    """Report *changes*, including negative changes due to altered order."""
    if (
        baseline.day != trial.day
        or baseline.settings != trial.settings
        or baseline.terminal.keys() != trial.terminal.keys()
        or baseline.background != trial.background
    ):
        raise ValueError("Runs must use identical trains, service day, settings and background")
    delta = {k: v - baseline.terminal[k] for k, v in trial.terminal.items()}
    injected = {d.train for d in trial.scenario.delays}
    return dict(
        baseline_s=sum(baseline.terminal.values()),
        terminal_s=sum(trial.terminal.values()),
        net_s=sum(delta.values()),
        added_s=sum(max(0, v) for v in delta.values()),
        saved_s=sum(max(0, -v) for v in delta.values()),
        affected=sum(v > 30 for v in delta.values()),
        other_affected=sum(v > 30 and k not in injected for k, v in delta.items()),
        improved=sum(v < -30 for v in delta.values()),
        late_5m=sum(v > 300 for v in trial.terminal.values()),
        max_s=max(trial.terminal.values()),
    )


def bootstrap(values, seed, samples=2000):
    """Paired percentile interval for the mean difference (sampling noise only)."""
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    n = len(values)
    draws = sorted(sum(rng.choices(values, k=n)) / n for _ in range(samples))
    return [draws[int(samples * 0.025)], draws[int(samples * 0.975) - 1]]


def variants(settings, factor):
    if factor == "signal":
        return replace(settings, signal="fixed"), replace(settings, signal="moving")
    if factor == "dispatch":
        return replace(settings, dispatch="ready"), replace(settings, dispatch="planned")
    if factor == "blocks":
        return (
            replace(settings, signal="fixed", blocks="uniform"),
            replace(settings, signal="fixed", blocks="network"),
        )
    if factor == "running":
        return replace(settings, running="timetable"), replace(settings, running="profile")
    raise ValueError("Choose signal, blocks, dispatch or running")


def save_progress(path, signature, rows):
    """Keep the last complete checkpoint if a long study is interrupted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"signature": signature, "rows": rows}), encoding="utf-8")
    temporary.replace(path)


def study(
    net,
    settings,
    factor,
    runs,
    seed,
    shocks,
    line="",
    scenario=Scenario(),
    *,
    checkpoint=None,
    inputs=None,
    resume=False,
):
    """Sample trips uniformly, adding the same shocks in each arm."""
    left, right = variants(settings, factor)
    population = sorted(
        k
        for k, t in net.trains.items()
        if not line or t.name.split()[0].casefold() == line.casefold()
    )
    if not 1 <= shocks <= min(len(population), 100):
        raise ValueError(f"Choose 1–100 shocks within the {len(population)} eligible trains")
    if runs < 1:
        raise ValueError("Choose at least one pair")
    if shocks + len(scenario.delays) + len(scenario.restrictions) + len(scenario.layouts) > 100:
        raise ValueError("Choose at most 100 total interventions, including the sampled shocks")
    scenario.validate(net)
    plan = [
        __version__,
        net.day,
        inputs,
        asdict(settings),
        factor,
        seed,
        shocks,
        line,
        asdict(scenario),
    ]
    signature = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    rows = []
    if resume:
        if checkpoint is None or not checkpoint.is_file():
            raise ValueError("No study checkpoint in the requested output directory")
        previous = json.loads(checkpoint.read_text(encoding="utf-8"))
        if previous["signature"] != signature or len(previous["rows"]) > runs:
            raise ValueError(
                "Checkpoint uses different data, settings or more pairs than requested"
            )
        rows = previous["rows"]
    if checkpoint is not None and not resume:
        save_progress(checkpoint, signature, rows)
    controls = run(net, left), run(net, right)
    rng = random.Random(seed)
    for i in range(runs):
        picked = rng.sample(population, shocks)
        doses = [round(60 * min(15, max(1, rng.gauss(5, 3)))) for _ in picked]
        # Regenerate the original draws in order so resuming consumes
        # exactly the same random numbers as an uninterrupted study.
        if i < len(rows):
            old = rows[i]
            if (
                old["pair"] != i + 1
                or old["trains"] != "|".join(picked)
                or old["seconds"] != "|".join(map(str, doses))
            ):
                raise ValueError("Checkpoint and current random draws differ")
            continue
        delays = tuple(Delay(k, 0, dose) for k, dose in zip(picked, doses))
        case = replace(scenario, delays=scenario.delays + delays)
        row = dict(pair=i + 1, trains="|".join(picked), seconds="|".join(map(str, doses)))
        for tag, control in zip(("a", "b"), controls):
            result = compare(control, run(net, control.settings, case))
            row.update({tag + "_" + k: v for k, v in result.items()})
        row["a_minus_b_s"] = row["a_net_s"] - row["b_net_s"]
        rows.append(row)
        if checkpoint is not None and (len(rows) % 10 == 0 or len(rows) == runs):
            save_progress(checkpoint, signature, rows)
    diff = [r["a_minus_b_s"] for r in rows]
    summary = dict(
        factor=factor,
        a=asdict(left),
        b=asdict(right),
        scenario=asdict(scenario),
        runs=runs,
        seed=seed,
        shocks=shocks,
        line=line,
        eligible=len(population),
        mean_a_net_s=mean(r["a_net_s"] for r in rows),
        mean_b_net_s=mean(r["b_net_s"] for r in rows),
        mean_a_minus_b_s=mean(diff),
        sd_s=stdev(diff) if runs > 1 else None,
        paired_mean_95pct_s=bootstrap(diff, seed),
        ties=diff.count(0),
        a_lower=sum(d < 0 for d in diff),
        b_lower=sum(d > 0 for d in diff),
    )
    return summary, rows


def event_rows(net, trial, baseline):
    for k, train in trial.trains.items():
        events = trial.events[k]
        for i, (call, e) in enumerate(zip(train.calls, events)):
            last = i == len(events) - 1
            pair = None if last else edge(call.station, train.calls[i + 1].station)
            link = net.links.get(pair)
            road = net.roads.get(pair)
            setting = trial.settings.tracks
            yield dict(
                trip_id=k,
                service=train.name,
                operator=train.operator,
                profile=train.profile,
                index=i,
                stop_id=call.station,
                station=net.stations[call.station].name,
                published=call.published,
                next_line=link.line if link else "",
                next_tracks=(
                    link.tracks if setting == "network" else (1 if setting == "single" else 2)
                )
                if link
                else "",
                next_tracks_basis=(link.basis if setting == "network" else "override")
                if link
                else "",
                registered_tracks=(link.documented_tracks or "") if link else "",
                track_source=link.track_source if link else "",
                section_max_kmh=road.rinf_speed if road and road.rinf_speed else "",
                section_id=road.reference if road else "",
                era_record=road.era_record if road else "",
                line_max_kmh=road.line_speed if road and road.line_speed else "",
                motor_coach_kmh=road.motor_speed if road and road.motor_speed else "",
                speed_source=road.speed_source if road else "",
                speed_url=road.speed_url if road else "",
                model_line_ceiling_kmh=road.speed if road and road.speed else "",
                speed_selection=(
                    "estimated lower value"
                    if road.motor_speed
                    or (road.rinf_speed and road.line_speed and road.line_speed != road.rinf_speed)
                    else "published maximum"
                    if road.speed
                    else "estimated class only"
                )
                if road
                else "",
                scheduled_arr_s=call.arrival,
                scheduled_dep_s="" if last else call.departure,
                profile_min_s=net.minimums[k][i]
                if not last and trial.settings.running == "profile"
                else "",
                arrival_s=e.arrival,
                departure_s="" if last else e.departure,
                baseline_arr_s=baseline.events[k][i].arrival,
                primary_s=e.primary,
                background_s=e.background,
                incident_s=e.incident,
                extra_stop_s=e.stop_loss,
                hold_s=e.wait,
                last_hold_reason=e.cause,
                last_blocker=e.blocker,
                approach_s=e.approach,
                block_entry_s=e.entry_block_s,
                intermediate_signal_s=sum(end - start for _, start, end in e.signal_holds),
                signal_holds=json.dumps(e.signal_holds, separators=(",", ":"))
                if e.signal_holds
                else "",
                ahead=e.ahead,
                speed_loss_s=e.speed_loss,
                recovered_s=e.recovered,
            )


def write_results(folder, metadata, filename, records):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (folder / filename).open("w", newline="", encoding="utf-8-sig") as f:
        rows = iter(records)
        first = next(rows)
        writer = csv.DictWriter(f, fieldnames=first.keys())
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)
