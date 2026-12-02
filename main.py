"""Smart rebalancing and routing of shared scooters.

  python main.py solve benchmarks/cases/hard_morning_s11.json     route sheet + solution file
  python main.py demo  benchmarks/cases/hard_morning_s11.json     animated map, click a road to block it
  python main.py bench                                            whole benchmark against greedy
"""

import argparse
import csv
from multiprocessing import Pool
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "benchmarks"))

from benchmark import evaluate, greedy, read_json, write_json  # noqa: E402  (the shared evaluator)
from scooters import demo  # noqa: E402
from scooters.report import route_sheet  # noqa: E402
from scooters.simulator import solve  # noqa: E402


def planner_options(args):
    return {"time_weight": args.time_weight, "seed": args.seed}


def block_road(case, text):
    """Add a closure 'EDGE@MINUTE' to the case; the opposite direction is closed too."""
    edge_id, minute = text.split("@")
    edges = {edge["id"]: edge for edge in case["edges"]}
    road = edges[edge_id]
    both = [e["id"] for e in case["edges"] if {e["from"], e["to"]} == {road["from"], road["to"]}]
    case["events"].append({"at_minute": float(minute), "edge_ids": both})


def command_solve(args):
    case = read_json(args.case)
    for text in args.block:
        block_road(case, text)
    solution, log = solve(case, **planner_options(args))
    result = evaluate(case, solution)   # the official replay checks every road, load and deadline
    print(route_sheet(case, result, log))
    out = args.out / case["id"]
    write_json(out.with_suffix(".solution.json"), solution)
    out.with_suffix(".routes.txt").write_text(route_sheet(case, result, log) + "\n", encoding="utf-8")
    demo.write_page(out.with_suffix(".html"), demo.timeline(case, result, log))
    print(f"\nSaved {out}.solution.json, .routes.txt and .html (animation)")


def command_demo(args):
    demo.serve(read_json(args.case), planner_options(args), args.port)


def bench_one(job):
    path, options = job
    case = read_json(path)
    baseline = evaluate(case, greedy(case))
    started = time.perf_counter()
    solution, log = solve(case, **options)
    seconds = time.perf_counter() - started
    result = evaluate(case, solution)
    return {"case_id": case["id"], "difficulty": case["difficulty"], "period": case["period"],
            "complete": result["complete"], "distance_km": round(result["distance_km"], 2),
            "makespan_minutes": round(result["makespan_minutes"], 2),
            "greedy_km": round(baseline["distance_km"], 2),
            "greedy_minutes": round(baseline["makespan_minutes"], 2),
            "replans": sum(entry["replanned"] for entry in log) - 1, "runtime_s": round(seconds, 2)}


def command_bench(args):
    paths = sorted(args.cases.glob(args.only))
    jobs = [(path, planner_options(args)) for path in paths]
    with Pool(args.jobs) as pool:
        rows = []
        for row in pool.imap_unordered(bench_one, jobs, chunksize=4):
            rows.append(row)
            print(f"\r{len(rows)}/{len(jobs)}", end="", file=sys.stderr)
    rows.sort(key=lambda row: row["case_id"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\r{'group':8s} {'cases':>5s} {'complete':>8s} {'km':>8s} {'greedy km':>10s} {'saved':>6s} "
          f"{'minutes':>8s} {'greedy min':>10s} {'saved':>6s} {'sec/case':>8s}")
    groups = dict.fromkeys(row["difficulty"] for row in rows)
    for group in [*groups, "all"]:
        part = [row for row in rows if group in (row["difficulty"], "all")]
        mean = lambda key: sum(row[key] for row in part) / len(part)  # noqa: E731
        print(f"{group:8s} {len(part):5d} {sum(row['complete'] for row in part):8d} "
              f"{mean('distance_km'):8.2f} {mean('greedy_km'):10.2f} "
              f"{1 - mean('distance_km') / mean('greedy_km'):6.0%} "
              f"{mean('makespan_minutes'):8.2f} {mean('greedy_minutes'):10.2f} "
              f"{1 - mean('makespan_minutes') / mean('greedy_minutes'):6.0%} {mean('runtime_s'):8.2f}")
    print(f"Per-case results: {args.output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--time-weight", type=float, default=0.02,
                        help="km that one minute of completion time is worth (0 = distance only)")
    parser.add_argument("--seed", type=int, default=0, help="random seed of the ant colony")
    commands = parser.add_subparsers(dest="command", required=True)

    one = commands.add_parser("solve", help="plan one case, print the route sheet")
    one.add_argument("case", type=Path)
    one.add_argument("--block", action="append", default=[], metavar="EDGE@MINUTE",
                     help="block one more road during the run, e.g. n001_n002@12.5")
    one.add_argument("--out", type=Path, default=ROOT / "results")
    one.set_defaults(run=command_solve)

    live = commands.add_parser("demo", help="animated simulation in the browser with live road blocking")
    live.add_argument("case", type=Path)
    live.add_argument("--port", type=int, default=8000)
    live.set_defaults(run=command_demo)

    suite = commands.add_parser("bench", help="run the benchmark and compare with greedy")
    suite.add_argument("--cases", type=Path, default=ROOT / "benchmarks" / "cases")
    suite.add_argument("--only", default="*.json", help="file pattern, e.g. 'hard_*.json'")
    suite.add_argument("--jobs", type=int, default=None, help="parallel processes (default: all cores)")
    suite.add_argument("--output", type=Path, default=ROOT / "results" / "benchmark.csv")
    suite.set_defaults(run=command_bench)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
