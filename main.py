"""Smart rebalancing and routing of shared scooters.

  python main.py solve benchmarks/cases/hard_morning_s11.json     route sheet + solution file
"""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "benchmarks"))

from benchmark import evaluate, read_json, write_json  # noqa: E402  (the shared evaluator)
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
    print(f"\nSaved {out}.solution.json and .routes.txt")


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

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
