"""Risk-aware safe routing.

Classic Dijkstra, but the cost of a road is not just distance:
    cost = distance × (1 + risk penalty) + hazard penalty
Roads through CRITICAL segments are treated as blocked unless no
alternative exists, in which case the route is returned with an
explicit warning instead of silently sending someone into danger.
"""
from __future__ import annotations

import heapq

from .data import EDGES
from .risk_engine import assess_all

BLOCK_SCORE = 78.0


def _graph(assessed: list[dict], allow_critical: bool) -> dict:
    by_id = {s["id"]: s for s in assessed}
    graph: dict[str, list] = {s["id"]: [] for s in assessed}
    for a, b, distance_km, road_type in EDGES:
        worst = max(by_id[a]["risk_score"], by_id[b]["risk_score"])
        if worst >= BLOCK_SCORE and not allow_critical:
            continue
        risk_penalty = (worst / 100.0) ** 2 * 6.0          # strongly avoid red zones
        hazard_penalty = 0.8 * (len(by_id[a]["hazards"]) + len(by_id[b]["hazards"]))
        cost = distance_km * (1.0 + risk_penalty) + hazard_penalty
        graph[a].append((b, cost, distance_km))
        graph[b].append((a, cost, distance_km))
    return graph


def _dijkstra(graph: dict, start: str, goal: str):
    dist = {start: 0.0}
    prev: dict[str, str] = {}
    real_km = {start: 0.0}
    heap = [(0.0, start)]
    while heap:
        cost, node = heapq.heappop(heap)
        if node == goal:
            break
        if cost > dist.get(node, float("inf")):
            continue
        for nxt, edge_cost, km in graph.get(node, []):
            new_cost = cost + edge_cost
            if new_cost < dist.get(nxt, float("inf")):
                dist[nxt] = new_cost
                real_km[nxt] = real_km[node] + km
                prev[nxt] = node
                heapq.heappush(heap, (new_cost, nxt))
    if goal not in dist:
        return None
    path, node = [goal], goal
    while node != start:
        node = prev[node]
        path.append(node)
    return list(reversed(path)), round(real_km[goal], 1), round(dist[goal], 2)


def _gmaps_url(points: list[dict]) -> str:
    """Google Maps directions link following the safe waypoints exactly."""
    from urllib.parse import quote
    origin = f"{points[0]['lat']},{points[0]['lng']}"
    dest = f"{points[-1]['lat']},{points[-1]['lng']}"
    mid = "|".join(f"{p['lat']},{p['lng']}" for p in points[1:-1])
    url = (f"https://www.google.com/maps/dir/?api=1&origin={origin}"
           f"&destination={dest}&travelmode=driving")
    if mid:
        url += f"&waypoints={quote(mid)}"
    return url


def safest_route(start: str, goal: str, scenario: dict,
                 extra_hazards: dict | None = None) -> dict:
    assessed = assess_all(scenario, extra_hazards)
    by_id = {s["id"]: s for s in assessed}
    if start not in by_id or goal not in by_id:
        return {"ok": False, "error": "Unknown start or destination"}
    if start == goal:
        seg = by_id[start]
        return {"ok": True, "path": [start], "names": [seg["name"]],
                "distance_km": 0.0, "max_risk_on_route": seg["risk_score"],
                "segments": [{"id": start, "name": seg["name"], "lat": seg["lat"],
                              "lng": seg["lng"], "risk_score": seg["risk_score"],
                              "risk_level": seg["risk_level"]}],
                "waypoints": [{"lat": seg["lat"], "lng": seg["lng"]}],
                "google_maps_url": _gmaps_url([seg, seg]),
                "warning": None}

    found = _dijkstra(_graph(assessed, allow_critical=False), start, goal)
    warning = None
    if found is None:  # every way through is critical: say so loudly
        found = _dijkstra(_graph(assessed, allow_critical=True), start, goal)
        warning = ("No fully safe route exists right now. This is the least-risk "
                   "option — travel only if essential and follow official advisories.")
    if found is None:
        return {"ok": False, "error": "No route found"}

    path, distance_km, cost = found
    return {
        "ok": True,
        "path": path,
        "names": [by_id[p]["name"] for p in path],
        "distance_km": distance_km,
        "risk_weighted_cost": cost,
        "max_risk_on_route": max(by_id[p]["risk_score"] for p in path),
        "segments": [{"id": p, "name": by_id[p]["name"],
                      "lat": by_id[p]["lat"], "lng": by_id[p]["lng"],
                      "risk_score": by_id[p]["risk_score"],
                      "risk_level": by_id[p]["risk_level"]} for p in path],
        "waypoints": [{"lat": by_id[p]["lat"], "lng": by_id[p]["lng"]} for p in path],
        "google_maps_url": _gmaps_url([by_id[p] for p in path]),
        "warning": warning,
    }


def shortest_route(start: str, goal: str, scenario: dict,
                   extra_hazards: dict | None = None) -> dict:
    """Shortest-by-distance route (the naive baseline).

    Used only for honest comparison against the risk-weighted route:
    it shows exactly how much peak risk the safest route avoids.
    """
    assessed = assess_all(scenario, extra_hazards)
    by_id = {s["id"]: s for s in assessed}
    if start not in by_id or goal not in by_id:
        return {"ok": False, "error": "Unknown start or destination"}
    if start == goal:
        return safest_route(start, goal, scenario, extra_hazards)
    graph: dict[str, list] = {s["id"]: [] for s in assessed}
    for a, b, distance_km, _road_type in EDGES:
        graph[a].append((b, distance_km, distance_km))
        graph[b].append((a, distance_km, distance_km))
    found = _dijkstra(graph, start, goal)
    if found is None:
        return {"ok": False, "error": "No route found"}
    path, distance_km, _cost = found
    return {
        "ok": True,
        "path": path,
        "names": [by_id[p]["name"] for p in path],
        "distance_km": distance_km,
        "max_risk_on_route": max(by_id[p]["risk_score"] for p in path),
        "segments": [{"id": p, "name": by_id[p]["name"],
                      "lat": by_id[p]["lat"], "lng": by_id[p]["lng"],
                      "risk_score": by_id[p]["risk_score"],
                      "risk_level": by_id[p]["risk_level"]} for p in path],
        "waypoints": [{"lat": by_id[p]["lat"], "lng": by_id[p]["lng"]} for p in path],
        "google_maps_url": _gmaps_url([by_id[p] for p in path]),
        "warning": None,
    }
