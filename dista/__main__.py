"""Run from the repository root with python -m dista."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .experiment import compare, event_rows, manifest, study, write_results
from .gtfs import DEFAULT_DATA, DEFAULT_DAY, load
from .model import Scenario, Settings, run
from .network import build
from .occupancy import write_blocks
from .stations import export_signals


def main():
    parser = argparse.ArgumentParser(description="DISTA27 • Hungarian railway simulation")
    parser.add_argument(
        "command", nargs="?", choices=["serve", "atlas", "inspect", "run", "study"], default="serve"
    )
    parser.add_argument("--date", help="GTFS service date, YYYY-MM-DD")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--case", type=Path, help="JSON with day, settings and scenario")
    parser.add_argument("--output", type=Path, help="Destination directory")
    parser.add_argument("--port", type=int, default=8727)
    parser.add_argument(
        "--factor", choices=["signal", "blocks", "dispatch", "running"], default="signal"
    )
    parser.add_argument("--runs", type=int, default=30, help="Number of pairs in a study")
    parser.add_argument(
        "--resume", action="store_true", help="Resume a study in the same output directory"
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--shocks", type=int, default=1, help="Random shocks per pair")
    parser.add_argument("--line", default="", help="Sample only this service label, e.g. S80")
    args = parser.parse_args()
    try:
        if args.resume and args.command != "study":
            raise ValueError("--resume applies to study only")
        if args.command == "atlas" and args.case:
            raise ValueError("The atlas uses --date only. Scenarios belong to the simulation.")
        if args.command in ("serve", "atlas"):
            from .server import serve

            serve(
                args.data,
                args.port,
                args.date or DEFAULT_DAY,
                args.case,
                atlas=args.command == "atlas",
            )
            return
        raw = json.loads(args.case.read_text(encoding="utf-8-sig")) if args.case else {}
        if not isinstance(raw, dict):
            raise ValueError("A case must be a JSON object")
        day = args.date or raw.get("day", DEFAULT_DAY)
        net = build(load(day, args.data))
        meta = manifest(net, args.data)
        settings = Settings(**raw.get("settings", {}))
        scenario = Scenario.parse(raw.get("scenario", {}))
        scenario.validate(net)
        dest = args.output or Path("output") / args.command
        if args.command == "run":
            control = run(net, settings)
            trial = run(net, settings, scenario) if scenario != Scenario() else control
            meta.update(
                settings=asdict(settings),
                scenario=asdict(scenario),
                metrics=compare(control, trial),
            )
            write_results(dest, meta, "events.csv", event_rows(net, trial, control))
            write_blocks(dest / "blocks.csv", net, trial)
            with (dest / "signals.csv").open("w", encoding="utf-8-sig", newline="") as file:
                export_signals(file, net)
        elif args.command == "study":
            summary, rows = study(
                net,
                settings,
                args.factor,
                args.runs,
                args.seed,
                args.shocks,
                args.line,
                scenario,
                checkpoint=dest / "progress.json",
                inputs=meta["input_sha256_lf"],
                resume=args.resume,
            )
            meta.update(summary)
            write_results(dest, meta, "pairs.csv", rows)
        print(
            json.dumps(
                {k: v for k, v in meta.items() if k != "input_sha256_lf"},
                ensure_ascii=False,
                indent=2,
            )
        )
        if args.command != "inspect":
            print(f"Saved to {dest.resolve()}")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
