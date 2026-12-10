"""In-house constructive and local-search heuristic for single-depot CVRP."""
from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass
class CVRPInstance:
    name: str
    capacity: int
    edge_weight_type: str
    coords: dict[int, tuple[float, float]]
    demands: dict[int, int]
    depot: int

    @property
    def customers(self) -> list[int]:
        return [n for n in self.coords if n != self.depot]


def parse_vrp_text(text: str, source_name: str = "uploaded instance") -> CVRPInstance:
    headers: dict[str, str] = {}
    coords: dict[int, tuple[float, float]] = {}
    demands: dict[int, int] = {}
    depots: list[int] = []
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line == "EOF":
            continue
        upper = line.upper()
        if upper in {"NODE_COORD_SECTION", "DEMAND_SECTION", "DEPOT_SECTION"}:
            section = upper
            continue
        if section == "NODE_COORD_SECTION":
            parts = line.split()
            if len(parts) >= 3:
                node = int(parts[0]); coords[node] = (float(parts[1]), float(parts[2]))
        elif section == "DEMAND_SECTION":
            parts = line.split()
            if len(parts) >= 2:
                demands[int(parts[0])] = int(float(parts[1]))
        elif section == "DEPOT_SECTION":
            node = int(line.split()[0])
            if node == -1:
                section = ""
            else:
                depots.append(node)
        else:
            if ":" in line:
                key, value = line.split(":", 1)
            else:
                parts = line.split(None, 1)
                if len(parts) < 2:
                    continue
                key, value = parts
            headers[key.strip().upper()] = value.strip()
    if headers.get("TYPE", "CVRP").upper() not in {"CVRP", ""}:
        raise ValueError("Only standard single-depot CVRP files are supported.")
    if headers.get("EDGE_WEIGHT_TYPE", "EUC_2D").upper() != "EUC_2D":
        raise ValueError("This app currently supports EDGE_WEIGHT_TYPE: EUC_2D.")
    if not coords or not demands:
        raise ValueError("Input must include NODE_COORD_SECTION and DEMAND_SECTION.")
    if len(depots) != 1:
        raise ValueError("Input must designate exactly one depot in DEPOT_SECTION.")
    depot = depots[0]
    if depot not in coords or depot not in demands:
        raise ValueError("The designated depot must have coordinates and a demand entry.")
    if set(coords) != set(demands):
        raise ValueError("Coordinate and demand sections must contain the same node IDs.")
    if demands[depot] != 0 or any(d < 0 for d in demands.values()):
        raise ValueError("Depot demand must be zero and customer demands cannot be negative.")
    try:
        capacity = int(headers["CAPACITY"])
    except (KeyError, ValueError):
        raise ValueError("A positive CAPACITY header is required.") from None
    if capacity <= 0:
        raise ValueError("CAPACITY must be positive.")
    if "DIMENSION" in headers and int(headers["DIMENSION"]) != len(coords):
        raise ValueError("DIMENSION does not match the number of coordinate records.")
    return CVRPInstance(headers.get("NAME", source_name), capacity,
                        headers.get("EDGE_WEIGHT_TYPE", "EUC_2D").upper(), coords, demands, depot)


def read_vrp(path: str | Path) -> CVRPInstance:
    p = Path(path)
    return parse_vrp_text(p.read_text(encoding="utf-8-sig"), p.name)


def edge_distance(a: int, b: int, coords: dict[int, tuple[float, float]]) -> int:
    ax, ay = coords[a]; bx, by = coords[b]
    return math.floor(math.hypot(ax - bx, ay - by) + 0.5)


def validate_solution(instance: CVRPInstance, routes: list[list[int]], capacity: int) -> dict:
    expected = set(instance.customers)
    seen: list[int] = []
    distance = 0
    loads, distances = [], []
    errors = []
    for index, route in enumerate(routes, 1):
        if not route:
            errors.append(f"Route {index} is empty."); continue
        if route[0] != instance.depot or route[-1] != instance.depot:
            errors.append(f"Route {index} does not start and end at the designated depot.")
            continue
        customer_seq = route[1:-1]
        if not customer_seq:
            errors.append(f"Route {index} has no customers."); continue
        if any(node not in expected for node in customer_seq):
            errors.append(f"Route {index} contains an unknown node or the depot as a customer.")
            continue
        seen.extend(customer_seq)
        load = sum(instance.demands[n] for n in customer_seq)
        length = sum(edge_distance(a, b, instance.coords) for a, b in zip(route, route[1:]))
        loads.append(load); distances.append(length); distance += length
        if load > capacity:
            errors.append(f"Route {index} load {load} exceeds capacity {capacity}.")
    if len(seen) != len(set(seen)):
        errors.append("One or more customers are visited more than once.")
    missing = expected - set(seen)
    if missing:
        errors.append(f"{len(missing)} customer(s) are missing.")
    return {"feasible": not errors, "errors": errors, "distance": distance,
            "loads": loads, "route_distances": distances,
            "missing_customers": sorted(missing), "vehicles": len(routes)}


def solve(instance: CVRPInstance, capacity: int | None = None, time_limit: float = 30.0,
          seed: int = 42) -> dict:
    """Clarke-Wright savings merges followed by route-level 2-opt.

    Deterministic; `seed` is retained in the public interface for reproducible CLI/app
    defaults, but this heuristic uses no random choices.
    """
    requested_seed = int(seed)
    time_limit = min(30.0, max(0.0, float(time_limit)))
    cap = instance.capacity if capacity is None else int(capacity)
    if cap <= 0:
        raise ValueError("Scenario vehicle capacity must be positive.")
    customers = instance.customers
    oversized = [n for n in customers if instance.demands[n] > cap]
    if oversized:
        raise ValueError(f"Customer(s) {oversized[:8]} have demand above scenario capacity {cap}.")
    started = time.monotonic()
    deadline = started + max(0.0, time_limit)
    nodes = [instance.depot] + customers
    d = {a: {} for a in nodes}
    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            dist = edge_distance(a, b, instance.coords)
            d[a][b] = dist; d[b][a] = dist
    # Independent singleton routes guarantee a feasible incumbent before search.
    routes: dict[int, list[int]] = {n: [n] for n in customers}
    route_load: dict[int, int] = {n: instance.demands[n] for n in customers}
    route_key: dict[int, int] = {n: n for n in customers}
    best = [[instance.depot, n, instance.depot] for n in customers]
    best_info = validate_solution(instance, best, cap)
    best_found = time.monotonic()
    savings = sorted(((d[instance.depot][a] + d[instance.depot][b] - d[a][b], a, b)
                      for i, a in enumerate(customers) for b in customers[i + 1:]), reverse=True)
    for _, a, b in savings:
        if time.monotonic() >= deadline:
            break
        ka, kb = route_key[a], route_key[b]
        if ka == kb:
            continue
        ra, rb = routes[ka], routes[kb]
        if route_load[ka] + route_load[kb] > cap:
            continue
        # Orient the two paths so a and b become adjacent at their joining ends.
        if ra[0] == a: ra.reverse()
        if ra[-1] != a: continue
        if rb[-1] == b: rb.reverse()
        if rb[0] != b: continue
        merged = ra + rb
        routes[ka] = merged
        route_load[ka] += route_load[kb]
        for n in rb: route_key[n] = ka
        del routes[kb], route_load[kb]

    candidate = [[instance.depot] + r + [instance.depot] for r in routes.values()]
    candidate_info = validate_solution(instance, candidate, cap)
    if candidate_info["feasible"] and candidate_info["distance"] < best_info["distance"]:
        best, best_info = candidate, candidate_info
        best_found = time.monotonic()

    # First-improvement 2-opt on each route, checking the shared 30 s deadline.
    improved = True
    while improved and time.monotonic() < deadline:
        improved = False
        for route in best:
            if time.monotonic() >= deadline: break
            m = len(route)
            for i in range(1, m - 2):
                if time.monotonic() >= deadline: break
                for k in range(i + 1, m - 1):
                    gain = d[route[i - 1]][route[i]] + d[route[k]][route[k + 1]] \
                           - d[route[i - 1]][route[k]] - d[route[i]][route[k + 1]]
                    if gain > 0:
                        route[i:k + 1] = reversed(route[i:k + 1])
                        improved = True
                        break
                if improved: break
            if improved: break
        if improved:
            info = validate_solution(instance, best, cap)
            if info["feasible"]:
                best_info = info
                best_found = time.monotonic()
    ended = time.monotonic()
    return {"routes": best, **best_info, "capacity": cap,
            "elapsed_seconds": ended - started,
            "best_found_seconds": best_found - started,
            "time_limit_seconds": time_limit,
            "seed": requested_seed, "randomness": "Deterministic heuristic; no random choices (seed unused)."}


def main() -> None:
    parser = argparse.ArgumentParser(description="Solve a standard EUC_2D CVRP instance.")
    parser.add_argument("instance", help="Path to a compatible .vrp file")
    parser.add_argument("--time-limit", type=float, default=30.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--capacity", type=int, help="Scenario override; omit for benchmark mode")
    args = parser.parse_args()
    instance = read_vrp(args.instance)
    result = solve(instance, args.capacity, args.time_limit, args.seed)
    print(json.dumps({"instance": instance.name, "mode": "benchmark" if args.capacity is None else "scenario",
                      **result}, indent=2))
    if not result["feasible"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
