# Smart rebalancing and routing of shared scooters

Hackathon prototype for *Introduction to AI*. Vans move scooters between parking zones so that
every zone reaches its target stock before the next time slot, driving as few kilometres as
possible, and replan on the spot when a road gets blocked.

## Run it

Python 3.10+ and nothing else (standard library only).

```bash
python main.py solve benchmarks/cases/hard_morning_s11.json   # route sheet, solution file, animation
python main.py demo  benchmarks/cases/hard_morning_s11.json   # live map: click a road to block it
python main.py bench                                          # all 1000 cases against greedy
```

- `solve` prints the allocation plan, a route sheet for every van and both metrics, and writes
  `results/<case>.solution.json` (evaluator format, with explicit `edge_ids`), `.routes.txt`
  and `.html` (a replay you can open offline). Add `--block n010_n011@12.5` to close a road
  at minute 12.5.
- `demo` opens the same replay on <http://127.0.0.1:8000>. Clicking a road blocks it at the
  minute shown; the vans replan and the animation continues.
- `bench` writes `results/benchmark.csv` and prints averages per difficulty. `--only 'hard_*.json'`
  limits the cases.
- `--time-weight` (before the command) sets how many kilometres one minute of total time is
  worth. `0.02` (default) minimises distance, larger values finish sooner at a few extra km.

Every solution is replayed by the shared evaluator `benchmarks/benchmark.py`, which checks
each road, load, stock and the deadline. The metrics we report are the evaluator's.

## How it works

| Step | Algorithm | File |
|---|---|---|
| Path between two zones on the city graph, in current traffic, around blocked roads | Dijkstra (shortest km, ties by minutes) | `scooters/roads.py` |
| Which van visits which zones, in what order, how many scooters | Ant Colony Optimization + local search | `scooters/planner.py` |
| Driving, road closures, replanning | Event simulation | `scooters/simulator.py` |
| Route sheet and metrics | | `scooters/report.py` |
| Animated map with live blocking | | `scooters/demo.py`, `demo.html` |

**Ant colony.** One ant builds a plan for the whole fleet. At every step it picks a (van, zone)
move: a van with free space may go to a zone with a surplus, a van carrying scooters may go to a
zone with a deficit. The move is drawn with probability proportional to
`pheromone × (1 / distance)³`. At a surplus zone the van takes as much as fits, at a deficit zone
it drops as much as is needed, so capacity is never exceeded and the walk ends exactly when all
imbalances are resolved and the vans are empty. Each iteration the best ant's plan is improved
by local search and then, together with the best plan so far, reinforces the pheromone on its
moves; all pheromone evaporates by 10%.

**Local search.** Three moves, accepted when the plan gets cheaper and loads stay within
0..capacity: reverse a part of a route (2-opt), move one stop to another position, and let two
vans swap the rest of their routes at points where they carry the same load.

**Cost.** `km + time_weight × finish minute of the last van`, plus a large penalty per minute
after the deadline.

**Road closures.** The planner never sees a closure in advance. When one happens, vans finish
the road they are on. If no remaining route uses the blocked road, nothing changes. Otherwise
the remaining job is planned again from the current positions, loads and stocks; the old plan
with repaired paths is the starting point, so the new plan is never worse than a simple detour.

## Results

All 1000 benchmark cases, default settings, averages per case (`results/benchmark.csv`):

| Group | Cases | Our km | Greedy km | Km saved | Our min | Greedy min | Min saved | Planning time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Easy | 331 | 8.36 | 18.39 | 55% | 14.5 | 25.0 | 42% | 0.02 s |
| Medium | 330 | 22.29 | 71.80 | 69% | 28.7 | 61.8 | 54% | 0.2 s |
| Hard | 330 | 50.58 | 216.46 | 77% | 47.9 | 112.1 | 57% | 2.5 s |
| Reference | 9 | 2.80 | 2.96 | 5% | 5.8 | 5.3 | −8% | 0 s |
| All | 1000 | 26.84 | 101.24 | 73% | 30.2 | 65.7 | 54% | 0.9 s |

Every plan is complete and inside the deadline. Distance is lower than greedy on all 1000
cases, finish time on 984. Greedy is the benchmark baseline with the evaluator's own
fastest-path routing; it is a reference point, not an optimum.

Time weight on 120 cases (seeds 40–49): 0.02 gives 26.8 km / 30.0 min, 0.2 gives
27.6 km / 24.6 min, 1.0 gives 29.1 km / 21.6 min.

## Limits

- Scooters are only taken from zones with a surplus and only dropped at zones with a deficit;
  a zone is never used as a temporary buffer.
- A van takes or drops the maximum possible at each stop; partial amounts are not explored.
- The ant colony is a heuristic: it gives no proof of optimality.
- A replan of a 64-node case takes 1–3 seconds in pure Python.
