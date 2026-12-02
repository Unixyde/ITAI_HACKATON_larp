"""Ant Colony Optimization planner.

Decides which van visits which zones, in what order, and how many scooters it picks up or drops
there. An ant builds a complete plan for the whole fleet step by step; short plans leave pheromone
on the zone-to-zone moves they used, so later ants prefer them. The best plan of every iteration
is polished by a local search before it leaves pheromone.

A plan is one route per van: a list of (place, change), where change > 0 is a pickup and
change < 0 is a drop. Places are numbered: first the vans' current positions, then the zones
that still have a surplus or a deficit.
"""

import math
import random

ANTS = 12                # plans built per iteration
ITERATIONS = 60
EVAPORATION = 0.1        # share of pheromone lost per iteration
MIN_PHEROMONE = 0.02     # keeps every move possible (pheromone lives in [MIN_PHEROMONE, 1])
DISTANCE_POWER = 3       # how strongly ants prefer near zones (beta)
STANDING_KM = 0.05       # distance used for "the van is already there", avoids division by zero
LATE_PENALTY = 1000      # cost per minute after the deadline
TIME_WEIGHT = 0.02       # km that one minute of total completion time is worth


class Planner:
    def __init__(self, roads, vans, balance, station_node, deadline, now=0.0,
                 time_weight=TIME_WEIGHT, ants=ANTS, iterations=ITERATIONS, seed=0):
        """balance: scooters above (+) or below (-) the target for every station."""
        self.vans = vans
        self.stations = [station for station, extra in balance.items() if extra]
        nodes = [van.node for van in vans] + [station_node[station] for station in self.stations]
        self.km = [[roads.km(a, b) for b in nodes] for a in nodes]
        self.minutes = [[roads.minutes(a, b) for b in nodes] for a in nodes]
        self.need = [0] * len(vans) + [balance[station] for station in self.stations]
        self.start_time = [max(van.time, now) for van in vans]
        self.deadline = deadline
        self.time_weight = time_weight
        self.ants = ants
        self.iterations = iterations
        self.random = random.Random(seed)

    # ---------------------------------------------------------------- public

    def solve(self, warm_start=None):
        """Return {van id: [(station id, change), ...]}; warm_start is a plan in the same form."""
        if not self.stations:
            return {van.id: [] for van in self.vans}
        places = range(len(self.need))
        nearness = [[(1 / (self.km[a][b] + STANDING_KM)) ** DISTANCE_POWER for b in places]
                    for a in places]
        pheromone = [[1.0] * len(places) for _ in places]
        best, best_cost = None, math.inf
        if warm_start:
            place_of = {station: len(self.vans) + i for i, station in enumerate(self.stations)}
            best = self.improve([[(place_of[station], change) for station, change in warm_start[van.id]]
                                 for van in self.vans])
            best_cost = self.cost(best)

        for _ in range(self.iterations):
            attraction = [[pheromone[a][b] * nearness[a][b] for b in places] for a in places]
            plans = [self.build(attraction) for _ in range(self.ants)]
            leader = self.improve(min(plans, key=self.cost))
            if self.cost(leader) < best_cost:
                best, best_cost = leader, self.cost(leader)
            for row in pheromone:
                for b in places:
                    row[b] = max(MIN_PHEROMONE, row[b] * (1 - EVAPORATION))
            for plan in (leader, best):
                for van, route in enumerate(plan):
                    here = van
                    for place, _ in route:
                        pheromone[here][place] = min(1.0, pheromone[here][place] + EVAPORATION)
                        here = place
        return {van.id: [(self.stations[place - len(self.vans)], change) for place, change in route]
                for van, route in zip(self.vans, best)}

    # ------------------------------------------------------------- ant walk

    def build(self, attraction):
        """One ant: repeatedly pick a (van, zone) move until no imbalance is left."""
        need = self.need[:]
        position = list(range(len(self.vans)))
        load = [van.load for van in self.vans]
        routes = [[] for _ in self.vans]
        sources = [place for place, extra in enumerate(need) if extra > 0]
        sinks = [place for place, extra in enumerate(need) if extra < 0]
        while sources or sinks:
            moves, weights = [], []
            for van, info in enumerate(self.vans):
                row = attraction[position[van]]
                for place in (sources if load[van] < info.capacity else []) + (sinks if load[van] else []):
                    moves.append((van, place))
                    weights.append(row[place])
            van, place = self.random.choices(moves, weights)[0]
            if need[place] > 0:   # pick up as much as fits
                change = min(need[place], self.vans[van].capacity - load[van])
            else:                 # drop as much as is needed
                change = -min(-need[place], load[van])
            need[place] -= change
            load[van] += change
            routes[van].append((place, change))
            position[van] = place
            if not need[place]:
                (sources if change > 0 else sinks).remove(place)
        return routes

    # ----------------------------------------------------------------- cost

    def route_cost(self, van, route):
        """Kilometres driven and the minute the van finishes."""
        km, clock, here = 0.0, self.start_time[van], van
        for place, _ in route:
            km += self.km[here][place]
            clock += self.minutes[here][place]
            here = place
        return km, clock

    def total(self, costs):
        km = sum(cost[0] for cost in costs)
        makespan = max(cost[1] for cost in costs)
        return km + self.time_weight * makespan + LATE_PENALTY * max(0.0, makespan - self.deadline)

    def cost(self, plan):
        return self.total([self.route_cost(van, route) for van, route in enumerate(plan)])

    def loads_fit(self, van, route):
        load = self.vans[van].load
        for _, change in route:
            load += change
            if not 0 <= load <= self.vans[van].capacity:
                return False
        return True

    # --------------------------------------------------------- local search

    def improve(self, plan):
        """Apply improving moves until none is left (first improvement)."""
        plan = [tidy(route) for route in plan]
        costs = [self.route_cost(van, route) for van, route in enumerate(plan)]
        best = self.total(costs)
        improved = True
        while improved:
            improved = False
            for changes in self.neighbours(plan):
                if not all(self.loads_fit(van, route) for van, route in changes.items()):
                    continue
                new_costs = costs[:]
                for van, route in changes.items():
                    new_costs[van] = self.route_cost(van, route)
                if self.total(new_costs) < best - 1e-9:
                    for van, route in changes.items():
                        plan[van] = tidy(route)
                    costs, best, improved = new_costs, self.total(new_costs), True
                    break
        return plan

    def neighbours(self, plan):
        """Candidate changes as {van: new route}."""
        for van, route in enumerate(plan):
            for i in range(len(route)):
                for j in range(i + 1, len(route)):   # 2-opt: reverse a part of the route
                    yield {van: route[:i] + route[i:j + 1][::-1] + route[j + 1:]}
                rest = route[:i] + route[i + 1:]
                for j in range(len(route)):          # move one stop to another position
                    if j != i:
                        yield {van: rest[:j] + [route[i]] + rest[j:]}
        loads = [self.loads_along(van, route) for van, route in enumerate(plan)]
        for a in range(len(plan)):
            for b in range(a + 1, len(plan)):        # two vans swap the rest of their routes
                for i, load_a in enumerate(loads[a]):
                    for j, load_b in enumerate(loads[b]):
                        if load_a == load_b:
                            yield {a: plan[a][:i] + plan[b][j:], b: plan[b][:j] + plan[a][i:]}

    def loads_along(self, van, route):
        loads = [self.vans[van].load]
        for _, change in route:
            loads.append(loads[-1] + change)
        return loads


def tidy(route):
    """Merge consecutive visits to the same place."""
    merged = []
    for place, change in route:
        if merged and merged[-1][0] == place:
            change += merged.pop()[1]
        if change:
            merged.append((place, change))
    return merged
