"""One event queue, two separation rules. All times are integer service seconds."""

from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil

from .network import Network, edge
from .running import profile_schedule
from .signals import BlockChange, clearance_times, plan, required_time, signal_stops
from .traffic import Traffic, sample


@dataclass(frozen=True)
class Profile:
    length: int  # metres
    deceleration: float  # m/s², illustrative constant
    speed: int  # km/h, limits recovery
    acceleration: float  # m/s², illustrative net acceleration


PROFILES = {
    "intercity": Profile(220, 0.70, 160, 0.35),
    "suburban": Profile(120, 0.95, 140, 0.65),
    "regional": Profile(90, 0.75, 120, 0.45),
    "tram-train": Profile(38, 1.0, 100, 0.85),
    "heritage": Profile(60, 0.5, 25, 0.25),
}


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer from {low} to {high}")


@dataclass(frozen=True)
class Settings:
    signal: str = "fixed"
    blocks: str = "network"
    block_m: int = 1500
    recovery_pct: int = 2
    dwell_pct: int = 50
    dispatch: str = "planned"
    tracks: str = "network"
    floor_s: int = 60
    release_s: int = 30
    traffic: str = "quiet"
    traffic_seed: int = 42
    running: str = "timetable"

    def __post_init__(self):
        if self.signal not in ("fixed", "moving"):
            raise ValueError("Choose fixed or moving separation")
        if self.blocks not in ("network", "uniform"):
            raise ValueError("Choose network or uniform blocks")
        if self.dispatch not in ("ready", "planned"):
            raise ValueError("Choose ready or planned dispatch")
        if self.tracks not in ("network", "single", "double"):
            raise ValueError("Choose network, single or double tracks")
        if self.traffic not in ("quiet", "sample"):
            raise ValueError("Choose quiet or sample traffic")
        if self.running not in ("timetable", "profile"):
            raise ValueError("Choose timetable or profile recovery")
        integer(self.traffic_seed, 0, 2147483647, "Traffic seed")
        integer(self.block_m, 250, 5000, "Block size")
        integer(self.recovery_pct, 0, 20, "Running recovery")
        integer(self.dwell_pct, 0, 100, "Dwell recovery")
        integer(self.floor_s, 10, 300, "Headway floor")
        integer(self.release_s, 0, 300, "Direction change margin")


@dataclass(frozen=True)
class Delay:
    train: str
    index: int
    seconds: int


@dataclass(frozen=True)
class Restriction:
    a: str
    b: str
    start: int
    end: int
    kmh: int = 0  # zero means close this link in both directions


@dataclass(frozen=True)
class Scenario:
    delays: tuple[Delay, ...] = ()
    restrictions: tuple[Restriction, ...] = ()
    layouts: tuple[BlockChange, ...] = ()

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict) or set(raw) - {"delays", "restrictions", "layouts"}:
            raise ValueError("Expected delays, restrictions or block layouts")
        if any(not isinstance(v, (list, tuple)) for v in raw.values()):
            raise ValueError("Each type of intervention must be a list")
        return cls(
            tuple(Delay(**d) for d in raw.get("delays", [])),
            tuple(Restriction(**r) for r in raw.get("restrictions", [])),
            tuple(BlockChange(**r) for r in raw.get("layouts", [])),
        )

    def validate(self, network):
        if len(self.delays) + len(self.restrictions) + len(self.layouts) > 100:
            raise ValueError("Maximum 100 interventions per scenario")
        for d in self.delays:
            if d.train not in network.trains:
                raise ValueError(f"Unknown train {d.train} on {network.day}")
            calls = network.trains[d.train].calls
            integer(d.index, 0, len(calls) - 2, "Departure index")
            if not calls[d.index].published:
                raise ValueError("Choose a published departure for the delay")
            integer(d.seconds, 1, 86400, "Delay in seconds")
        for r in self.restrictions:
            if edge(r.a, r.b) not in network.links:
                raise ValueError("Unknown link for this timetable")
            integer(r.start, 0, 259199, "Restriction start")
            integer(r.end, r.start + 1, 259200, "Restriction end")
            integer(r.kmh, 0, 200, "Speed limit")


def braking_distance(profile, speed):
    """Illustrative reaction time, constant braking, then a 50 m allowance."""
    return speed * 3 + speed**2 / (2 * profile.deceleration) + 50


def headway(profile, leader_length, speed, settings):
    """Common time gap proxy. Fixed blocks add actual clearance checks."""
    return max(settings.floor_s, ceil((braking_distance(profile, speed) + leader_length) / speed))


@dataclass(slots=True)
class Event:
    arrival: int
    departure: int
    primary: int = 0
    wait: int = 0
    cause: str = ""
    blocker: str = ""
    speed_loss: int = 0
    recovered: int = 0
    approach: int = 0
    ahead: str = ""
    background: int = 0
    incident: int = 0
    stop_loss: int = 0
    signal_holds: tuple[tuple[int, int, int], ...] = ()  # metres, arrival, release
    entry_block_s: int = 0  # subset of wait


@dataclass(slots=True)
class Run:
    settings: Settings
    scenario: Scenario
    events: dict[str, list[Event]]
    terminal: dict[str, int]
    day: str
    background: dict[str, Traffic]
    trains: dict


@dataclass(slots=True)
class Movement:
    train: str
    entry: int
    exit: int
    length: int


def run(net: Network, settings=Settings(), scenario=Scenario(), *, background=None):
    """Reserve one link at a time. A blocked train returns to the queue."""
    scenario.validate(net)
    if settings.traffic == "sample":
        if background is not None:
            raise ValueError("Use either sampled or supplied background delays")
        background = sample(net, settings.traffic_seed)
    background = {} if background is None else dict(background)
    for key, traffic in background.items():
        if key not in net.trains:
            raise ValueError(f"Unknown background train {key}")
        calls = net.trains[key].calls
        integer(traffic.leg, 0, len(calls) - 2, "Incident leg")
        if traffic.at_stop and (traffic.leg == 0 or not calls[traffic.leg].published):
            raise ValueError("A background hold requires an intermediate passenger stop")
        integer(traffic.origin, 0, 86400, "Background seconds")
        integer(traffic.incident, 0, 86400, "Incident seconds")
    shocks = defaultdict(int)
    limits = defaultdict(list)
    for d in scenario.delays:
        shocks[d.train, d.index] += d.seconds
    for r in scenario.restrictions:
        limits[edge(r.a, r.b)].append(r)

    legs = plan(net, settings.blocks, settings.block_m, scenario.layouts)
    fixed = settings.signal == "fixed"
    clearances = {}  # directed span -> when the preceding train's rear cleared each post
    queue = []
    last = {}  # most recent committed movement on each directed link
    inbound = defaultdict(dict)
    release = {}  # section -> (release time, last train, direction of travel)
    queued = defaultdict(dict)
    events = {key: [] for key in net.trains}
    terminal = {}

    def arrive(key, i, arrival):
        train = trains[key]
        call = train.calls[i]
        if i == len(train.calls) - 1:
            terminal[key] = arrival - call.arrival
            events[key].append(Event(arrival, arrival))
            return
        dwell = call.departure - call.arrival
        spare = min(max(dwell - 30, 0), dwell * settings.dwell_pct // 100)
        ready = max(call.departure, arrival + dwell - spare)
        primary = shocks.get((key, i), 0)
        traffic = background.get(key)
        extra = traffic.origin if traffic and i == 0 else 0
        incident = traffic.incident if traffic and i == traffic.leg else 0
        hold = incident if traffic and traffic.at_stop else 0
        events[key].append(
            Event(
                arrival,
                ready + primary + extra + hold,
                primary,
                recovered=arrival + dwell - ready,
                background=extra,
                incident=incident - hold,
                stop_loss=hold,
            )
        )
        ready += primary + extra + hold
        priority = 1
        if settings.dispatch == "planned" and not call.published:
            # Only a train already en route to this node can claim a pass.
            inbound[call.station, train.calls[i + 1].station][key] = (ready, i)
            priority = 0
        return (ready, priority, ready, key, i)

    # Draw the same background incidents on the same links in both modes.
    trains = profile_schedule(net, PROFILES) if settings.running == "profile" else net.trains
    for key, train in trains.items():
        first = train.calls[0]
        # An inbound border dwell before the first published departure is exogenous.
        heappush(queue, arrive(key, 0, first.arrival))

    # Inside a section there is no crossing or route choice. Book the
    # remaining links in sequence before considering another train.
    continuation = None
    while queue or continuation:
        inside = continuation is not None
        now, priority, ready, key, i = continuation if inside else heappop(queue)
        continuation = None
        train = trains[key]
        a, b = train.calls[i : i + 2]
        u, v = a.station, b.station
        pair = edge(u, v)
        link = net.links[pair]
        profile = PROFILES[train.profile]
        runtime = b.arrival - a.departure
        speed = min(profile.speed / 3.6, max(8.33, link.length / runtime))
        leg = legs[u, v]
        single = settings.tracks == "single" or (settings.tracks == "network" and link.tracks == 1)
        event = events[key][i]
        section = link.section if single else 0
        if single and not section and (leg.start or not leg.last):
            section = -abs(leg.span)  # all-single sensitivity on a paired line

        # A follower must respect separation at both ends. The second test
        # prevents overtaking within the link even if the follower is faster.
        enter, cause, blocker = now, "", ""
        if not inside:
            direction = u
            if section and section in release:
                clear, owner, start = release[section]
                # Do not keep extending a convoy past a waiting opposing train.
                turn_due = any(
                    side != u and when <= ready for side, when in queued[section].values()
                )
                if clear > now and not (
                    (link.following or section < 0) and start == u and not turn_due
                ):
                    enter, cause, blocker = clear, "section", owner
                    queued[section][key] = u, ready
        front = last.get((u, v))
        releases = clearances.get(leg.span) if fixed and front else None
        if front:
            gap = headway(profile, front.length, speed, settings)
            if front.entry + gap > enter:
                enter, cause, blocker = front.entry + gap, "following", front.train
            if releases:
                braking = braking_distance(profile, speed)
                if leg.checks and leg.checks[0][1] == 0:
                    clear = required_time(leg.bounds, releases, leg.checks[0][0], braking)
                    if clear > enter:
                        enter, cause, blocker = clear, "block", front.train
        opposite = last.get((v, u))
        if single and opposite and opposite.exit + settings.release_s > enter:
            enter, cause, blocker = opposite.exit + settings.release_s, "opposing", opposite.train

        # A long stop or an origin may encode a planned overtake. Hold the
        # local briefly if a confirmed through train is due within two minutes
        # and timetabled to get ahead within the next three common links.
        if (
            settings.dispatch == "planned"
            and a.published
            and not inside
            and (i == 0 or a.departure - a.arrival >= 120)
        ):
            for other, (due, j) in inbound.get((u, v), {}).items():
                if now < due <= ready + 120 and due > enter:
                    express = trains[other].calls
                    for x, y in zip(train.calls[i + 1 : i + 4], express[j + 1 : j + 4]):
                        if x.station != y.station:
                            break
                        if y.arrival < x.arrival:
                            enter, cause, blocker = due, "passing", other
                            break

        # A timetable margin can absorb delay, but cannot create early arrival.
        floor = ceil(link.length * 3.6 / profile.speed)
        if settings.running == "profile":
            floor = max(floor, net.minimums[key][i])
        spare = min(
            runtime * settings.recovery_pct // 100,
            max(0, runtime - floor),
        )
        free_exit = max(b.arrival, enter + runtime - spare)
        exit_at = free_exit
        rules = limits.get(pair, ())
        for r in rules:
            if r.kmh and r.start <= enter < r.end:
                exit_at = max(exit_at, enter + ceil(link.length * 3.6 / r.kmh))
        speed_loss = exit_at - free_exit
        exit_at += event.incident
        holds = ()
        if releases and leg.checks and enter == now:
            holds, delayed = signal_stops(leg, releases, braking, now, exit_at)
            exit_at += delayed
        # A signal hold may already provide the required arrival gap. Apply
        # only the remainder. Adding both waits in full amplifies delays.
        if front:
            ahead = front.exit
            if not leg.last:
                # The previous train may still be dwelling at a passenger
                # halt without a track where the follower could pass.
                ahead = last[v, train.calls[i + 2].station].entry
            exit_at = max(exit_at, ahead + gap)
        for r in rules:
            if not r.kmh and enter < r.end and exit_at > r.start:
                enter, cause, blocker = r.end, "closure", ""
        if enter > now:
            if cause == "block":
                event.entry_block_s += enter - now
            event.cause, event.blocker = cause, blocker
            # A train already queued keeps its place in front of newly
            # arriving through trains, except for an explicit planned pass.
            retry = (enter, 1 if cause == "passing" else -1, ready, key, i)
            if inside:
                continuation = retry
            else:
                heappush(queue, retry)
            continue

        event.wait = now - ready
        if section:
            queued[section].pop(key, None)
        event.departure = now
        event.signal_holds = holds
        event.speed_loss = speed_loss
        event.recovered += now + runtime - free_exit
        event.approach = exit_at - free_exit - speed_loss - event.incident
        if event.approach:
            event.ahead = front.train
        if settings.dispatch == "planned" and not a.published:
            del inbound[u, v][key]
        last[u, v] = Movement(key, now, exit_at, profile.length)
        if fixed:
            # The whole approach is known before another train can follow
            # through it. A stopped train may occupy a block across a halt.
            if not leg.start:
                trajectory = []
            trajectory.append((leg.start, now))
            for offset, reached, released in holds:
                trajectory.extend(((leg.start + offset, reached), (leg.start + offset, released)))
            trajectory.append((leg.end, exit_at))
            if leg.last:
                clearances[leg.span] = clearance_times(leg.bounds, trajectory, profile.length)
        request = arrive(key, i + 1, exit_at)
        same_section = (
            section > 0
            and request
            and net.links[edge(v, train.calls[i + 2].station)].section == section
        )
        if not leg.last or same_section:
            continuation = request
        else:
            if section:
                release[section] = exit_at + settings.release_s, key, direction
            if request:
                heappush(queue, request)

    if len(terminal) != len(net.trains):
        raise RuntimeError("Not all trains reached their last recorded call")
    return Run(settings, scenario, events, terminal, net.day, background, trains)
