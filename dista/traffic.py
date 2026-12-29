"""Optional sampled delays, shared by every comparison on the same day."""

import json
import random
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate, pairwise
from pathlib import Path

PROFILE_FILE = Path(__file__).resolve().parents[1] / "data" / "delay_profiles.json"


@dataclass(frozen=True, slots=True)
class Traffic:
    origin: int = 0  # seconds before the first departure
    leg: int = 0  # index of the sampled call or outgoing leg
    incident: int = 0  # seconds of additional time
    at_stop: bool = False


def cohort(profile, minutes):
    # Sparse short IC journeys share one group with medium-length IC journeys.
    if minutes <= 30 and profile != "intercity":
        length = "short"
    elif minutes <= 90:
        length = "medium"
    else:
        length = "long"
    return f"{profile}.{length}"


@lru_cache(maxsize=1)
def distributions():
    raw = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    return {
        key: (rows, list(accumulate(count for _, _, count in rows)))
        for key, rows in raw["groups"].items()
    }


def sample(net, seed):
    """Draw one empirical pair per train, independent of the signal rule."""
    rng = random.Random(f"{seed}/{net.day}")
    groups = distributions()
    background = {}
    for key in sorted(net.trains):
        t = net.trains[key]
        minutes = (t.calls[-1].arrival - t.calls[0].departure) // 60
        group = groups.get(cohort(t.profile, minutes))
        if not group:
            continue
        rows, counts = group
        index = bisect_right(counts, rng.randrange(counts[-1]))
        start, extra, _ = rows[index]
        # Choose a random instant on the journey and attribute the extra
        # time to the nearest intermediate passenger stop. On a non-stop
        # journey charge the occupied link instead. Keep origin time separate.
        leg = 0
        at_stop = False
        if extra:
            when = rng.randrange(t.calls[0].departure, t.calls[-1].arrival)
            stops = [i for i in range(1, len(t.calls) - 1) if t.calls[i].published]
            if stops:
                leg = min(stops, key=lambda i: abs(t.calls[i].arrival - when))
                at_stop = True
            else:
                leg = next(i for i, (_, b) in enumerate(pairwise(t.calls)) if b.arrival > when)
        if start or extra:
            background[key] = Traffic(start * 60, leg, extra * 60, at_stop)
    return background
