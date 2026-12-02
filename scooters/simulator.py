"""Online simulation: vans follow the plan, roads get blocked on the way, the system replans.

The planner never sees a closure before it happens. When a road is blocked, every van finishes
the road it is on, and if any remaining route uses a blocked road the whole remaining job is
planned again from the current positions, loads and stocks.

The result is what the vans really drove, in the format of the benchmark evaluator.
"""

from dataclasses import dataclass, field
import math

from .planner import Planner
from .roads import City, Roads

EPS = 1e-9


@dataclass
class Van:
    id: str
    node: str
    capacity: int
    load: int = 0
    time: float = 0.0                           # minute at which the van is at `node`
    plan: list = field(default_factory=list)    # stops ahead: station, change, path (road IDs left)
    done: list = field(default_factory=list)    # stops served, in the evaluator's format
    driven: list = field(default_factory=list)  # roads driven since the last served stop


class Simulation:
    def __init__(self, case, **planner_options):
        self.case = case
        self.city = City(case)
        self.station_node = {s["id"]: s["node_id"] for s in case["stations"]}
        self.balance = {s["id"]: s["available"] - s["target"] for s in case["stations"]}
        self.vans = [Van(t["id"], t["start_node_id"], t["capacity"], t["initial_load"])
                     for t in sorted(case["trucks"], key=lambda t: t["id"])]
        self.closed = set()
        self.planner_options = planner_options
        self.log = []   # one entry per planning decision, for the report

    def run(self):
        self.replan(0.0, "initial plan")
        for event in sorted(self.case["events"], key=lambda event: event["at_minute"]):
            minute = event["at_minute"]
            self.advance(minute)
            self.closed.update(event["edge_ids"])
            hit = [van.id for van in self.vans
                   if any(edge in self.closed for stop in van.plan for edge in stop["path"])]
            if hit:
                self.replan(minute, f"closed {', '.join(event['edge_ids'])}; routes of {', '.join(hit)} hit")
            else:
                self.log.append({"at_minute": minute, "closed": event["edge_ids"], "replanned": False,
                                 "note": f"closed {', '.join(event['edge_ids'])}; no route uses them"})
        self.advance(math.inf)
        return self.solution()

    def replan(self, now, note):
        """Plan the remaining job from the current state, starting from the current plan if any."""
        roads = Roads(self.city, self.closed)
        planner = Planner(roads, self.vans, self.balance, self.station_node,
                          self.case["deadline_minutes"], now, **self.planner_options)
        current = {van.id: [(stop["station"], stop["change"]) for stop in van.plan] for van in self.vans}
        plan = planner.solve(current if any(current.values()) else None)
        for van in self.vans:
            van.plan, here = [], van.node
            for station, change in plan[van.id]:
                node = self.station_node[station]
                van.plan.append({"station": station, "change": change, "path": roads.path(here, node)})
                here = node
        self.log.append({"at_minute": now, "closed": sorted(self.closed), "replanned": True, "note": note})

    def advance(self, until):
        """Move every van along its plan; nothing that starts at minute `until` or later happens."""
        for van in self.vans:
            while van.plan and van.time < until - EPS:
                stop = van.plan[0]
                if stop["path"]:
                    edge = stop["path"].pop(0)
                    van.driven.append(edge)
                    van.node = self.city.edges[edge]["to"]
                    van.time += self.city.minutes(edge)
                else:
                    self.serve(van, van.plan.pop(0))

    def serve(self, van, stop):
        change = stop["change"]
        van.load += change
        self.balance[stop["station"]] -= change
        van.done.append({"station_id": stop["station"], "pickup": max(change, 0), "drop": max(-change, 0),
                         "edge_ids": van.driven})
        van.driven = []

    def solution(self):
        routes = []
        for van in self.vans:
            if van.driven:
                # The van drove towards a stop that a replan gave away: record the trip honestly
                # by ending it at the nearest station without moving any scooters.
                roads = Roads(self.city, self.closed)
                station = min(self.station_node, key=lambda s: roads.km(van.node, self.station_node[s]))
                van.plan = [{"station": station, "change": 0,
                             "path": roads.path(van.node, self.station_node[station])}]
                self.advance(math.inf)
            if van.done:
                routes.append({"truck_id": van.id, "stops": van.done})
        return {"routes": routes}


def solve(case, **planner_options):
    """Return (solution for the evaluator, planning log)."""
    simulation = Simulation(case, **planner_options)
    return simulation.run(), simulation.log
