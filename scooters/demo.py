"""Animated simulation in the browser. With the local server, clicking a road blocks it at the
current minute: the simulation is run again with that closure and the vans replan on screen."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import copy
import json
import math
from pathlib import Path

from benchmark import evaluate

from .simulator import solve

PAGE = Path(__file__).with_name("demo.html")


def timeline(case, result, log):
    """Everything the page needs to replay the run."""
    count = len(case["nodes"])
    nodes = [{"id": node["id"],
              # reference cases have no coordinates: put their nodes on a circle
              "x": node.get("x_km", math.cos(2 * math.pi * i / count)),
              "y": node.get("y_km", math.sin(2 * math.pi * i / count))}
             for i, node in enumerate(case["nodes"])]
    start = {truck["id"]: truck["start_node_id"] for truck in case["trucks"]}
    return {
        "id": case["id"], "period": case["period"], "deadline": case["deadline_minutes"],
        "nodes": nodes,
        "edges": [{"id": e["id"], "from": e["from"], "to": e["to"], "km": e["distance_km"]} for e in case["edges"]],
        "stations": [{"id": s["id"], "node": s["node_id"], "available": s["available"], "target": s["target"]}
                     for s in case["stations"]],
        "vans": [{"id": route["truck_id"], "start": start[route["truck_id"]],
                  "legs": [{"edge": step["edge_id"], "depart": step["depart_minute"], "arrive": step["arrive_minute"]}
                           for step in route["traversals"]],
                  "visits": [{"station": v["station_id"], "at": v["at_minute"], "pickup": v["pickup"],
                              "drop": v["drop"], "load": v["load_after"]} for v in route["visits"]]}
                 for route in result["routes"]],
        "closures": [{"at": event["at_minute"], "edges": event["edge_ids"]} for event in case["events"]],
        "log": [{"at": entry["at_minute"], "note": entry["note"], "replanned": entry["replanned"]} for entry in log],
        "km": result["distance_km"], "makespan": result["makespan_minutes"], "complete": result["complete"],
    }


def write_page(path, data, live=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page(data, live), encoding="utf-8")


def page(data, live):
    return PAGE.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps({**data, "live": live}))


def serve(case, planner_options, port):
    """Serve the animation; POST /block closes a road, POST /reset removes the added closures."""
    original = copy.deepcopy(case)

    def run(current):
        solution, log = solve(current, **planner_options)
        return timeline(current, evaluate(current, solution), log)

    state = {"case": case, "data": run(case)}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.reply(page(state["data"], live=True), "text/html")

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or "{}")
            changed = copy.deepcopy(original if self.path == "/reset" else state["case"])
            if self.path == "/block":
                changed["events"].append({"at_minute": max(body["minute"], 0.01), "edge_ids": body["edges"]})
            try:
                state["data"] = run(changed)
                state["case"] = changed
                answer = {**state["data"], "live": True}
            except (KeyError, ValueError):   # the closure cuts a zone off or breaks the deadline
                answer = {"error": "This road cannot be blocked: a zone would become unreachable in time."}
            self.reply(json.dumps(answer), "application/json")

        def reply(self, text, kind):
            body = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    print(f"Demo of {case['id']}: open http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        HTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
