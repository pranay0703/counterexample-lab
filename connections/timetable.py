"""Finite transit scenarios with public reports and uncertain travel times."""

from dataclasses import dataclass
from itertools import groupby


def label(s):
    if not isinstance(s, str) or not 1 <= len(s) <= 80:
        raise ValueError("expected a nonempty label, up to 80 characters")
    return s


def tick(t):
    if type(t) is not int or not 0 <= t <= 1_000_000:
        raise ValueError("times must be integers in 0..1000000")
    return t


@dataclass(frozen=True, order=True)
class Trip:
    depart: int
    service: str
    origin: str
    destination: str
    arrive: int


@dataclass(frozen=True)
class World:
    name: str
    trips: tuple[Trip, ...]
    news: tuple[tuple[int, str], ...]


def sequence(xs, limit):
    if not isinstance(xs, list) or len(xs) > limit:
        raise ValueError(f"expected at most {limit} entries")
    return xs


def world(name, data):
    trips = []
    seen = set()
    if not isinstance(data, dict) or set(data) - {"trips", "news"}:
        raise ValueError("a scenario contains trips and optional news")
    for row in sequence(data["trips"], 20):
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError("trip requires [service, from, to, departure, arrival]")
        service, a, b, t, u = row
        if tick(u) <= tick(t) or label(service) in seen:
            raise ValueError("trips require positive duration and unique service IDs")
        seen.add(service)
        trips.append(Trip(t, service, label(a), label(b), u))
    reports = []
    for row in sequence(data.get("news", []), 12):
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError("reports require [time, message]")
        reports.append((tick(row[0]), label(row[1])))
    return World(label(name), tuple(sorted(trips)), tuple(sorted(reports)))


class Timetable:
    def __init__(self, data, *, report_delay=0):
        if type(report_delay) is not int or report_delay < 0:
            raise ValueError("report delay must be a nonnegative integer")
        self.report_delay = report_delay
        if not isinstance(data, dict) or set(data) != {"from", "to", "start", "worlds"}:
            raise ValueError("supply from, to, start and worlds")
        self.start = tick(data["start"])
        self.origin = label(data["from"])
        self.destination = label(data["to"])
        raw = data["worlds"]
        if not isinstance(raw, dict) or not 1 <= len(raw) <= 7:
            raise ValueError("supply 1..7 named scenarios")
        self.worlds = {name: world(name, raw[name]) for name in sorted(raw)}
        self.board = {}
        departures = {}
        for name, w in self.worlds.items():
            for trip in w.trips:
                key = (name, trip.origin, trip.depart)
                self.board.setdefault(key, {})[trip.service] = trip
                departures.setdefault(trip.origin, set()).add(trip.depart)
        self.times = {stop: sorted(times) for stop, times in departures.items()}

    def clairvoyant(self, name):
        """With known travel times, earlier arrival at a stop dominates later arrival."""
        best = {self.origin: self.start}
        journey = {self.origin: []}
        for trip in self.worlds[name].trips:
            if trip.origin not in best or best[trip.origin] > trip.depart:
                continue
            if trip.destination not in best or trip.arrive < best[trip.destination]:
                best[trip.destination] = trip.arrive
                journey[trip.destination] = journey[trip.origin] + [trip.service]
        if self.destination not in best:
            return None
        return {"arrival": best[self.destination], "rides": journey[self.destination]}

    def observe(self, name, stop, t):
        reports = tuple(
            item for item in self.worlds[name].news if item[0] + self.report_delay <= t
        )
        board = self.board.get((name, stop, t), {})
        choices = tuple(sorted((s, r.destination) for s, r in board.items()))
        return reports, choices

    def split(self, names, stop, t):
        def key(name):
            return self.observe(name, stop, t)

        for view, group in groupby(sorted(names, key=key), key):
            yield view, tuple(group)

    def advance(self, names, stop, t, service):
        """Group travelers by the next observable place/time, never by hidden scenario."""
        if service is None:
            later = next((x for x in self.times.get(stop, ()) if x > t), None)
            return [] if later is None else [(stop, later, names)]
        groups = {}
        for name in names:
            trip = self.board[name, stop, t][service]
            groups.setdefault((trip.destination, trip.arrive), []).append(name)
        return [(a, b, tuple(g)) for (a, b), g in sorted(groups.items())]
