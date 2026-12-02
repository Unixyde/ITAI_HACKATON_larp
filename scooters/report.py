"""Readable results: allocation plan, route sheet per van and the two final metrics."""


def route_sheet(case, result, log):
    """`result` is the evaluator's replay of our solution, `log` the planning log of the simulation."""
    edges = {edge["id"]: edge for edge in case["edges"]}
    node_of = {station["id"]: station["node_id"] for station in case["stations"]}
    start = {truck["id"]: truck["start_node_id"] for truck in case["trucks"]}
    moved = sum(max(0, s["available"] - s["target"]) for s in case["stations"])
    lines = [f"Case {case['id']}: {case['period']}, deadline {case['deadline_minutes']} min, "
             f"{len(case['trucks'])} vans, {len(case['stations'])} zones, {moved} scooters to move",
             "", "Planning log"]
    lines += [f"  {entry['at_minute']:6.1f} min  {entry['note']}"
              f"{' -> replanned' if entry['replanned'] and entry['at_minute'] else ''}" for entry in log]

    lines += ["", "Allocation plan (van: zones)"]
    for route in result["routes"]:
        zones = list(dict.fromkeys(visit["station_id"] for visit in route["visits"]))
        lines.append(f"  {route['truck_id']}: {', '.join(zones) or 'stays parked'}")

    lines += ["", "Route sheets"]
    for route in result["routes"]:
        if not route["visits"]:
            continue
        lines.append(f"  {route['truck_id']} starts at {start[route['truck_id']]}: "
                     f"{route['distance_km']:.2f} km, done at minute {route['minutes']:.1f}")
        lines.append("     arrive  zone         action   load  leg km  leg min  path")
        first = 0
        for visit in route["visits"]:
            leg = route["traversals"][first:visit["edges_traversed"]]
            first = visit["edges_traversed"]
            km = sum(edges[step["edge_id"]]["distance_km"] for step in leg)
            minutes = sum(step["arrive_minute"] - step["depart_minute"] for step in leg)
            path = " > ".join([edges[leg[0]["edge_id"]]["from"]] + [edges[step["edge_id"]]["to"] for step in leg]
                              ) if leg else "already there"
            action = " ".join(f"{verb} {visit[key]}" for key, verb in (("drop", "drop"), ("pickup", "pick"))
                              if visit[key]) or "-"
            zone = f"{visit['station_id']} ({node_of[visit['station_id']]})"
            lines.append(f"    {visit['at_minute']:7.1f}  {zone:12s} {action:8s} {visit['load_after']:4d}  "
                         f"{km:6.2f}  {minutes:7.1f}  {path}")

    lines += ["", f"Metric 1, total time (last van done): {result['makespan_minutes']:.2f} min",
              f"Metric 2, total distance of all vans:  {result['distance_km']:.2f} km",
              f"All imbalances resolved, vans empty:   {'yes' if result['complete'] else 'NO'}"]
    return "\n".join(lines)
