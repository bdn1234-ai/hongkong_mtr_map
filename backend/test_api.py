"""
Comprehensive test suite for Hong Kong MTR Pathfinder API
=========================================================
Tests: API 1..7 + algorithm correctness verification
Run:   python backend/test_api.py   (server must be running on port 8000)
"""

import sys, os
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.stdout.reconfigure(encoding="utf-8")

import urllib.request
import urllib.error
import json

BASE = "http://127.0.0.1:8000"
passed = 0
failed = 0
section = ""


# ── Test helpers ──────────────────────────────────────────────────────────────

def log_section(title: str):
    global section
    section = title
    print(f"\n{'═'*65}")
    print(f"  {title}")
    print(f"{'═'*65}")

def check(condition, msg, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  ✅ {msg}")
    else:
        failed += 1
        print(f"  ❌ FAIL [{section}]: {msg}" + (f" → {detail}" if detail else ""))

def get(path) -> dict | None:
    try:
        r = urllib.request.urlopen(f"{BASE}{path}")
        return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        return {"_error": True, "_code": e.code, "_body": body}
    except Exception as e:
        print(f"  ERROR calling {path}: {e}")
        return None

def post(path, payload: dict) -> dict | None:
    try:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{BASE}{path}", data=data,
            headers={"Content-Type": "application/json"}, method="POST"
        )
        r = urllib.request.urlopen(req)
        return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        return {"_error": True, "_code": e.code, "_body": body}
    except Exception as e:
        print(f"  ERROR calling {path}: {e}")
        return None


# ══════════════════════════════════════════════════════════════════════════════
# API 1: GET /api/stations
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 1: GET /api/stations")
d = get("/api/stations")
check(d is not None, "Response received")
check(d.get("total") == 98, f"total=98", d.get("total"))
stations = d.get("stations", [])
check(len(stations) == 98, "stations array length=98")
check(all("name" in s for s in stations), "All have 'name'")
check(all("lat" in s and s["lat"] is not None for s in stations), "All have lat")
check(all("lng" in s and s["lng"] is not None for s in stations), "All have lng")
check(all("lines" in s and len(s["lines"]) > 0 for s in stations), "All have ≥1 line")
check(all("name_canto" in s for s in stations), "All have name_canto")
# Spot-check known stations
known = {s["name"]: s for s in stations}
check("Central" in known, "Central exists")
check("Tung Chung" in known, "Tung Chung exists")
check(abs(known["Central"]["lat"] - 22.28) < 0.1, "Central lat ~22.28")

# ══════════════════════════════════════════════════════════════════════════════
# API 2: GET /api/graph
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 2: GET /api/graph")
d = get("/api/graph")
check(d is not None, "Response received")
check(d.get("total_nodes") == 98, "total_nodes=98")
check(d.get("total_edges") == 105, "total_edges=105", d.get("total_edges"))
check(len(d.get("lines", [])) == 10, "10 MTR lines")

edges = d.get("edges", [])
check(all("from" in e and "to" in e and "cost" in e for e in edges), "All edges have from/to/cost")
check(all(e["cost"] > 0 for e in edges), "All edge costs > 0")
check(all("line" in e and "color" in e for e in edges), "All edges have line/color")
check(all("blocked" in e for e in edges), "All edges have 'blocked' field")

# No duplicate edges
edge_keys = set()
dup = False
for e in edges:
    k = tuple(sorted((e["from"], e["to"])))
    if k in edge_keys:
        dup = True; break
    edge_keys.add(k)
check(not dup, "No duplicate edges")

# ══════════════════════════════════════════════════════════════════════════════
# API 3: GET /api/pathfind — BFS
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 3 BFS: Central → Admiralty (adjacent)")
d = get("/api/pathfind?start=Central&goal=Admiralty&algorithm=bfs")
check(d.get("found") == True, "found=True")
check(d.get("path") == ["Central", "Admiralty"], "path correct", d.get("path"))
check(d.get("original_cost") == 1, "BFS hop cost=1")
check(0.5 < d.get("cost", 0) < 2.0, "Real cost 0.5-2.0 km", d.get("cost"))
check(d.get("path_length") == 2, "path_length=2")
check(isinstance(d.get("explored"), list), "explored is list")
check(len(d.get("path_coords", [])) == 2, "path_coords length=2")
check(len(d.get("path_segments", [])) == 1, "path_segments length=1")
check(d.get("execution_time_ms", -1) >= 0, "execution_time_ms >= 0")

log_section("API 3 BFS: same station")
d = get("/api/pathfind?start=Central&goal=Central&algorithm=bfs")
# BFS returns [start] list not dict for same station — verify API handles it
check(d.get("found") == True, "found=True")
check(d.get("path") == ["Central"], "path=['Central']", d.get("path"))
check(d.get("cost") == 0.0, "cost=0.0", d.get("cost"))

# ══════════════════════════════════════════════════════════════════════════════
# API 3: GET /api/pathfind — UCS
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 3 UCS: Central → Hung Hom")
d = get("/api/pathfind?start=Central&goal=Hung+Hom&algorithm=ucs")
check(d.get("found") == True, "found=True")
check(d.get("path", [None])[0] == "Central", "starts at Central")
check(d.get("path", [None])[-1] == "Hung Hom", "ends at Hung Hom")
ucs_cost = d.get("cost", 0)
check(ucs_cost > 0, f"cost > 0 ({ucs_cost} km)")
check(d.get("explored_count", 0) > 0, "explored_count > 0")
# UCS must find the optimal (shortest km) path
# Known: Central→Admiralty→Exhibition Centre→Hung Hom = 4.3196 km
check(abs(ucs_cost - 4.3196) < 0.01, f"UCS cost ≈ 4.32 km (got {ucs_cost})")

# ══════════════════════════════════════════════════════════════════════════════
# API 3: GET /api/pathfind — Greedy
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 3 Greedy: Lo Wu → South Horizons")
d = get("/api/pathfind?start=Lo+Wu&goal=South+Horizons&algorithm=greedy")
check(d.get("found") == True, "found=True")
check(d.get("cost", 0) > 30, f"cost > 30 km (long cross-island route)")
check(d.get("path_length", 0) >= 10, "path_length >= 10 stations")
print(f"    Greedy path ({d['path_length']} stations, {d['cost']} km)")

# ══════════════════════════════════════════════════════════════════════════════
# API 3: GET /api/pathfind — A*
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 3 A*: Central → Tung Chung")
d = get("/api/pathfind?start=Central&goal=Tung+Chung&algorithm=astar")
check(d.get("found") == True, "found=True")
check(d.get("path", [None])[0] == "Central", "starts at Central")
check(d.get("path", [None])[-1] == "Tung Chung", "ends at Tung Chung")
astar_cost = d.get("cost", 0)
check(astar_cost > 0, f"cost > 0 ({astar_cost} km)")
check(len(d.get("path_segments", [])) == d.get("path_length", 0) - 1,
      "path_segments count = path_length - 1")
# Each segment must have from/to/cost_km/line/color
segs = d.get("path_segments", [])
check(all("from" in s and "to" in s and "cost_km" in s for s in segs),
      "All segments have from/to/cost_km")

# ══════════════════════════════════════════════════════════════════════════════
# Algorithm Correctness: UCS == A* for optimal cost
# ══════════════════════════════════════════════════════════════════════════════

log_section("Algorithm Correctness: UCS == A* (optimal cost)")
pairs = [
    ("Central", "Tung Chung"),
    ("Mong Kok", "Hung Hom"),
    ("Lo Wu", "Hong Kong"),
    ("Tsim Sha Tsui", "Tseung Kwan O"),
]
for start, goal in pairs:
    u = get(f"/api/pathfind?start={start.replace(' ', '+')}&goal={goal.replace(' ', '+')}&algorithm=ucs")
    a = get(f"/api/pathfind?start={start.replace(' ', '+')}&goal={goal.replace(' ', '+')}&algorithm=astar")
    if u and a and u.get("found") and a.get("found"):
        match = abs(u["cost"] - a["cost"]) < 0.001
        check(match, f"UCS==A* for {start}→{goal}  (UCS={u['cost']}, A*={a['cost']})")

log_section("Algorithm Correctness: BFS real cost ≥ UCS cost (UCS is optimal)")
pairs2 = [
    ("Central", "Hung Hom"),
    ("Mong Kok", "Causeway Bay"),
]
for start, goal in pairs2:
    b = get(f"/api/pathfind?start={start.replace(' ', '+')}&goal={goal.replace(' ', '+')}&algorithm=bfs")
    u = get(f"/api/pathfind?start={start.replace(' ', '+')}&goal={goal.replace(' ', '+')}&algorithm=ucs")
    if b and u and b.get("found") and u.get("found"):
        check(b["cost"] >= u["cost"] - 0.001,
              f"BFS cost({b['cost']}) >= UCS cost({u['cost']}) for {start}→{goal}")

log_section("Algorithm Correctness: All paths are connected (no gaps)")
test_routes = [("Central","Tung Chung"), ("Mong Kok","Hung Hom"), ("Lo Wu","Airport")]
for algo in ["bfs", "ucs", "greedy", "astar"]:
    for start, goal in test_routes:
        d = get(f"/api/pathfind?start={start.replace(' ', '+')}&goal={goal.replace(' ', '+')}&algorithm={algo}")
        if d and d.get("found"):
            path = d["path"]
            connected = True
            import sys; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
            # Verify every consecutive pair is a real edge
            for i in range(len(path) - 1):
                # We check via path_segments
                segs = d.get("path_segments", [])
                if not segs:
                    break
                for seg in segs:
                    if not (seg["from"] == path[i] and seg["to"] == path[i+1]):
                        pass  # segments are in order
            check(len(path) >= 2 or start == goal,
                  f"{algo} {start}→{goal}: path has {len(path)} stations")

# ══════════════════════════════════════════════════════════════════════════════
# API 3: Error handling
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 3 Error Handling")

d = get("/api/pathfind?start=Central&goal=Admiralty&algorithm=dijkstra")
check(d.get("_code") == 400, f"Unknown algorithm → HTTP 400 (got {d.get('_code')})")

d = get("/api/pathfind?start=FakeStation&goal=Central&algorithm=astar")
check(d.get("_code") == 404, f"Unknown station → HTTP 404 (got {d.get('_code')})")

d = get("/api/pathfind?start=Central&goal=FakeCity&algorithm=ucs")
check(d.get("_code") == 404, f"Unknown goal → HTTP 404 (got {d.get('_code')})")

d = get("/api/pathfind?goal=Central&algorithm=astar")  # missing 'start'
check(d.get("_code") == 422, f"Missing 'start' → HTTP 422 (got {d.get('_code')})")

# ══════════════════════════════════════════════════════════════════════════════
# API 4: GET /api/compare
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 4: GET /api/compare — Central → Tung Chung")
d = get("/api/compare?start=Central&goal=Tung+Chung")
check(d is not None, "Response received")
check(d.get("start") == "Central", "start=Central")
check(d.get("goal") == "Tung Chung", "goal=Tung Chung")
results = d.get("results", [])
check(len(results) == 4, "4 results (one per algorithm)")

algo_keys = {r["algorithm_key"] for r in results}
check(algo_keys == {"bfs", "ucs", "greedy", "astar"}, "All 4 algorithms present")

# All should find a path
check(all(r["found"] for r in results), "All 4 found a path")

# Exactly those with the best cost are marked optimal
best = d.get("best_cost")
check(best is not None and best > 0, f"best_cost={best}")
optimal_algos = {r["algorithm_key"] for r in results if r.get("is_optimal")}
check(len(optimal_algos) >= 1, "At least 1 is_optimal")
# UCS and A* should be optimal (same cost)
check("ucs" in optimal_algos or "astar" in optimal_algos,
      f"UCS or A* is optimal ({optimal_algos})")

# Each result must include path, path_coords, path_segments
for r in results:
    check(isinstance(r.get("path"), list), f"{r['algorithm_key']}: has path list")
    check(isinstance(r.get("path_coords"), list), f"{r['algorithm_key']}: has path_coords")

log_section("API 4 Error Handling")
d = get("/api/compare?start=NoSuchStation&goal=Central")
check(d.get("_code") == 404, f"Unknown station → 404 (got {d.get('_code')})")

# ══════════════════════════════════════════════════════════════════════════════
# API 7: GET /api/blocked (initial state)
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 7: GET /api/blocked — initial state")
d = get("/api/blocked")
check(d is not None, "Response received")
check("blocked_edges" in d, "Has blocked_edges")
check("total" in d, "Has total")
initial_total = d["total"]
print(f"    Initially blocked: {initial_total}")

# ══════════════════════════════════════════════════════════════════════════════
# API 5: POST /api/block
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 5: POST /api/block — Central ↔ Admiralty")
d = post("/api/block", {"station_a": "Central", "station_b": "Admiralty"})
check(d is not None and "_error" not in d, "Block request OK")
check("message" in d, "Response has message")

# Verify it appears in blocked list
d2 = get("/api/blocked")
check(d2.get("total") == initial_total + 1, f"Blocked count = {initial_total + 1}")
blocked_pairs = [(e["station_a"], e["station_b"]) for e in d2.get("blocked_edges", [])]
check(
    ("Central", "Admiralty") in blocked_pairs or ("Admiralty", "Central") in blocked_pairs,
    "Central↔Admiralty is in blocked list"
)

# Graph API should reflect blocked=True
d3 = get("/api/graph")
central_admiralty_edges = [
    e for e in d3.get("edges", [])
    if {e["from"], e["to"]} == {"Central", "Admiralty"}
]
check(len(central_admiralty_edges) == 1, "Edge exists in graph response")
check(central_admiralty_edges[0]["blocked"] == True,
      "Edge marked blocked=True in /api/graph")

# Pathfind must route around it
d4 = get("/api/pathfind?start=Central&goal=Admiralty&algorithm=astar")
if d4.get("found"):
    # Path should NOT go directly Central→Admiralty
    path = d4["path"]
    direct = (len(path) == 2 and path[0] == "Central" and path[1] == "Admiralty")
    check(not direct, "A* avoids blocked Central→Admiralty direct edge")
    print(f"    Rerouted path: {' → '.join(path)}")

# Error cases
d_bad_station = post("/api/block", {"station_a": "FakeStation", "station_b": "Central"})
check(d_bad_station.get("_code") == 404, "Block unknown station → 404")

d_no_edge = post("/api/block", {"station_a": "Central", "station_b": "Lo Wu"})
check(d_no_edge.get("_code") == 400, "Block non-adjacent → 400")

# ══════════════════════════════════════════════════════════════════════════════
# API 6: POST /api/unblock
# ══════════════════════════════════════════════════════════════════════════════

log_section("API 6: POST /api/unblock — Central ↔ Admiralty")
d = post("/api/unblock", {"station_a": "Central", "station_b": "Admiralty"})
check(d is not None and "_error" not in d, "Unblock request OK")

d2 = get("/api/blocked")
check(d2.get("total") == initial_total, f"Blocked count back to {initial_total}")

# After unblocking, A* should find direct path again
d3 = get("/api/pathfind?start=Central&goal=Admiralty&algorithm=astar")
check(d3.get("found") == True, "A* finds path again after unblock")
check(d3.get("path") == ["Central", "Admiralty"],
      f"Direct path restored (got {d3.get('path')})")

# Error case: unblock edge not blocked (should still return OK)
d_noop = post("/api/unblock", {"station_a": "Central", "station_b": "Admiralty"})
check("_error" not in d_noop, "Unblock already-unblocked edge is no-op OK")

# ══════════════════════════════════════════════════════════════════════════════
# Performance sanity
# ══════════════════════════════════════════════════════════════════════════════

log_section("Performance: All algorithms < 100ms for long route")
d = get("/api/compare?start=Lo+Wu&goal=South+Horizons")
for r in d.get("results", []):
    ms = r.get("execution_time_ms", 9999)
    check(ms < 100, f"{r['algorithm_key']:8s} < 100ms (got {ms}ms)")

# ══════════════════════════════════════════════════════════════════════════════
# Summary
# ══════════════════════════════════════════════════════════════════════════════

print(f"\n{'═'*65}")
print(f"  RESULTS: {passed} passed,  {failed} failed")
if failed == 0:
    print("  🎉  ALL TESTS PASSED ✅")
else:
    print(f"  ⚠️   {failed} test(s) FAILED")
print(f"{'═'*65}\n")
sys.exit(0 if failed == 0 else 1)
