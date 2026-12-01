"""City road graph and shortest paths (Dijkstra) on the roads that are still open."""

from collections import defaultdict
from functools import lru_cache
from heapq import heappop, heappush
import math


class City:
    """Directed weighted graph: every road has a length and a travel time for the current period."""

    def __init__(self, case):
        self.period = case["period"]
        self.edges = {edge["id"]: edge for edge in case["edges"]}
        self.outgoing = defaultdict(list)
        for edge in case["edges"]:
            self.outgoing[edge["from"]].append(edge)

    def minutes(self, edge_id):
        return self.edges[edge_id]["travel_minutes"][self.period]

    def km(self, edge_id):
        return self.edges[edge_id]["distance_km"]


class Roads:
    """Shortest paths while a given set of roads is closed.

    A path is the shortest in kilometres; among equally short ones the fastest in current traffic wins.
    """

    def __init__(self, city, closed=()):
        self.city = city
        self.closed = frozenset(closed)

    @lru_cache(maxsize=None)
    def tree(self, source):
        """Dijkstra from one node: best (km, minutes) to every node and the road used to enter it."""
        best = {source: (0.0, 0.0)}
        entered_by = {}
        queue = [(0.0, 0.0, source)]
        while queue:
            km, minutes, node = heappop(queue)
            if (km, minutes) != best[node]:
                continue  # an outdated queue entry
            for edge in self.city.outgoing[node]:
                if edge["id"] in self.closed:
                    continue
                cost = (km + edge["distance_km"], minutes + edge["travel_minutes"][self.city.period])
                if cost < best.get(edge["to"], (math.inf, math.inf)):
                    best[edge["to"]] = cost
                    entered_by[edge["to"]] = edge
                    heappush(queue, (*cost, edge["to"]))
        return best, entered_by

    def km(self, source, target):
        return self.tree(source)[0].get(target, (math.inf, math.inf))[0]

    def minutes(self, source, target):
        return self.tree(source)[0].get(target, (math.inf, math.inf))[1]

    def path(self, source, target):
        """Road IDs from source to target."""
        entered_by = self.tree(source)[1]
        path = []
        while target != source:
            edge = entered_by[target]
            path.append(edge["id"])
            target = edge["from"]
        return path[::-1]
