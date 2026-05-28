"""
Hong Kong MTR Shortest Path Finder — FastAPI Backend
=====================================================
API 1:  GET  /api/stations          — Danh sách tất cả ga
API 2:  GET  /api/graph             — Toàn bộ đồ thị (nodes + edges)
API 3:  GET  /api/pathfind          — Tìm đường bằng 1 thuật toán
API 4:  GET  /api/compare           — So sánh cả 4 thuật toán
API 5:  POST /api/block             — Khoá một đoạn đường
API 6:  POST /api/unblock           — Mở khóa một đoạn đường
API 7:  GET  /api/blocked           — Xem danh sách đang khoá
API 8:  GET  /api/lines             — Danh sách tuyến + ga theo thứ tự
API 9:  GET  /api/pathfind/metrics  — So sánh metrics 4 thuật toán (lightweight)
API 10: GET  /api/station/{name}    — Chi tiết 1 ga
"""

import sys
import os
import time

# ── Ensure project root is importable ────────────────────────────────────────
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from fastapi import FastAPI, Query, HTTPException, Body, Path
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from data.data_loader import GraphData
from data.line_data import LineData
from algorithms.bfs.bfs import bfs as _bfs_raw
from algorithms.ucs.ucs import ucs as _ucs_raw
from algorithms.greedy.greedy import greedy as _greedy_raw
from algorithms.astar.astar import astar as _astar_raw

# ── Normalise algorithm signatures ───────────────────────────────────────────
# bfs(data, start, goal) ✓  ucs/greedy use (data, src, des) → wrap to uniform API

def bfs(data, start, goal):
    result = _bfs_raw(data, start, goal)
    # bfs.py returns bare list [start] for start==goal (not a dict) — normalise here
    if isinstance(result, list):
        return {"path": result, "cost": 0, "explored": []}
    return result

def ucs(data, start, goal):
    return _ucs_raw(data, start, goal)

def greedy(data, start, goal):
    return _greedy_raw(data, start, goal)

def astar(data, start, goal):
    return _astar_raw(data, start, goal)

# ── Init ─────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Hong Kong MTR Pathfinder API",
    description="Find shortest paths across the Hong Kong MTR network using BFS, UCS, Greedy, A*",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load data once at startup (singleton pattern)
_data = GraphData()
_line_data = LineData()

# Algorithm registry
ALGORITHMS = {
    "bfs":    ("BFS (Breadth-First Search)", bfs),
    "ucs":    ("UCS (Uniform Cost Search)",  ucs),
    "greedy": ("Greedy Best-First Search",   greedy),
    "astar":  ("A* Search",                  astar),
}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _build_station(name: str) -> dict:
    coord = _data.get_coord(name)
    return {
        "name": name,
        "name_canto": _line_data.get_canto_name(name),
        "lat": coord[0] if coord else None,
        "lng": coord[1] if coord else None,
        "lines": _line_data.get_station_lines(name),
    }


def _compute_real_cost(path: list[str]) -> float:
    """Always compute true km cost from edge weights (handles BFS hop cost)."""
    cost = 0.0
    for i in range(len(path) - 1):
        cost += _data.get_cost(path[i], path[i + 1])
    return round(cost, 4)


def _run_algorithm(algorithm: str, start: str, goal: str) -> dict:
    """
    Run one algorithm, measure time, return a normalised result dict.
    Returns dict with keys: found, path, cost, original_cost, explored,
    explored_count, path_length, execution_time_ms, path_coords,
    explored_coords, path_segments, algorithm, algorithm_key, start, goal.
    """
    algo_name, algo_func = ALGORITHMS[algorithm]

    t0 = time.perf_counter()
    result = algo_func(_data, start, goal)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)

    base = {
        "algorithm": algo_name,
        "algorithm_key": algorithm,
        "start": start,
        "goal": goal,
        "execution_time_ms": elapsed_ms,
    }

    if result is None:
        return {**base, "found": False, "error": "No path found (edges may be blocked)"}

    path: list[str] = result["path"]
    explored: list[str] = result["explored"]
    original_cost = result["cost"]

    # BFS returns hop count; recalculate real km distance
    real_cost = _compute_real_cost(path) if algorithm == "bfs" else original_cost

    # Coordinates for map rendering
    path_coords = [_data.get_coord(s) for s in path]
    explored_coords = [_data.get_coord(s) for s in explored if _data.get_coord(s)]

    # Per-segment info for path coloring
    path_segments = []
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        path_segments.append({
            "from": u,
            "to": v,
            "cost_km": round(_data.get_cost(u, v), 4),
            "line": _line_data.get_edge_line(u, v),
            "color": _line_data.get_edge_color(u, v),
        })

    return {
        **base,
        "found": True,
        "path": path,
        "path_length": len(path),
        "cost": real_cost,
        "original_cost": original_cost,
        "explored": explored,
        "explored_count": len(explored),
        "path_coords": path_coords,
        "explored_coords": explored_coords,
        "path_segments": path_segments,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 1: GET /api/stations
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/stations", summary="Danh sách tất cả ga")
def get_stations():
    """
    Trả về danh sách 98 ga MTR cùng tọa độ, tên tiếng Trung, và tuyến.
    Frontend dùng để render dropdown + marker trên bản đồ.
    """
    stations = [_build_station(n) for n in _data.get_nodes()]
    return {"stations": stations, "total": len(stations)}


# ═══════════════════════════════════════════════════════════════════════════════
# API 2: GET /api/graph
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/graph", summary="Toàn bộ đồ thị MTR")
def get_graph():
    """
    Trả về nodes, edges (không trùng lặp), và legend tuyến màu sắc.
    Frontend dùng để vẽ toàn bộ mạng lưới trên Leaflet/Mapbox.
    Edges đang bị blocked sẽ được đánh dấu `blocked: true`.
    """
    nodes = [_build_station(n) for n in _data.get_nodes()]

    blocked_set = set(tuple(e) for e in _data.get_blocked_edges())

    edges = []
    for u, v, cost in _data.get_all_edges():
        edge_key = tuple(sorted((u, v)))
        edges.append({
            "from": u,
            "to": v,
            "cost": round(cost, 4),
            "line": _line_data.get_edge_line(u, v),
            "color": _line_data.get_edge_color(u, v),
            "blocked": edge_key in blocked_set,
        })

    lines = [{"name": n, "color": c} for n, c in _line_data.get_all_lines().items()]

    return {
        "nodes": nodes,
        "edges": edges,
        "lines": lines,
        "total_nodes": len(nodes),
        "total_edges": len(edges),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 3: GET /api/pathfind
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/pathfind", summary="Tìm đường bằng 1 thuật toán")
def pathfind(
    start: str = Query(..., description="Tên ga đi, VD: Central"),
    goal:  str = Query(..., description="Tên ga đến, VD: Tung Chung"),
    algorithm: str = Query("astar", description="Thuật toán: bfs | ucs | greedy | astar"),
):
    """
    Tìm đường ngắn nhất giữa 2 ga bằng thuật toán được chọn.

    **Trả về:**
    - `path`: danh sách ga theo thứ tự đi
    - `cost`: tổng km thực tế
    - `explored`: các ga đã duyệt (để visualize)
    - `path_segments`: từng đoạn với màu tuyến
    - `execution_time_ms`: thời gian chạy (ms)
    """
    algorithm = algorithm.lower()
    if algorithm not in ALGORITHMS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown algorithm '{algorithm}'. Valid: {list(ALGORITHMS.keys())}",
        )
    if not _data.has_node(start):
        raise HTTPException(status_code=404, detail=f"Station '{start}' not found")
    if not _data.has_node(goal):
        raise HTTPException(status_code=404, detail=f"Station '{goal}' not found")

    return _run_algorithm(algorithm, start, goal)


# ═══════════════════════════════════════════════════════════════════════════════
# API 4: GET /api/compare
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/compare", summary="So sánh cả 4 thuật toán")
def compare(
    start: str = Query(..., description="Tên ga đi"),
    goal:  str = Query(..., description="Tên ga đến"),
):
    """
    Chạy cả 4 thuật toán trên cùng cặp ga, trả về bảng so sánh:
    - cost (km), explored_count, path_length, execution_time_ms
    - is_optimal: true nếu cost = cost tốt nhất trong 4 thuật toán
    """
    if not _data.has_node(start):
        raise HTTPException(status_code=404, detail=f"Station '{start}' not found")
    if not _data.has_node(goal):
        raise HTTPException(status_code=404, detail=f"Station '{goal}' not found")

    results = {}
    for key in ALGORITHMS:
        results[key] = _run_algorithm(key, start, goal)

    # Find best cost among found paths
    found_costs = [r["cost"] for r in results.values() if r.get("found")]
    best_cost = min(found_costs) if found_costs else None

    summary = []
    for key, r in results.items():
        entry = {
            "algorithm": r["algorithm"],
            "algorithm_key": key,
            "found": r.get("found", False),
            "cost": r.get("cost"),
            "path_length": r.get("path_length"),
            "explored_count": r.get("explored_count"),
            "execution_time_ms": r.get("execution_time_ms"),
            "is_optimal": (r.get("cost") == best_cost) if r.get("found") else False,
            "path": r.get("path"),
            "path_coords": r.get("path_coords"),
            "explored_coords": r.get("explored_coords"),
            "path_segments": r.get("path_segments"),
        }
        summary.append(entry)

    return {
        "start": start,
        "goal": goal,
        "best_cost": best_cost,
        "results": summary,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 5: POST /api/block
# ═══════════════════════════════════════════════════════════════════════════════

class EdgeRequest(BaseModel):
    station_a: str
    station_b: str

@app.post("/api/block", summary="Khoá một đoạn đường")
def block_edge(body: EdgeRequest):
    """
    Khoá đoạn đường giữa `station_a` và `station_b`.
    Sau khi khoá, các thuật toán sẽ không đi qua đoạn này.
    """
    if not _data.has_node(body.station_a):
        raise HTTPException(status_code=404, detail=f"Station '{body.station_a}' not found")
    if not _data.has_node(body.station_b):
        raise HTTPException(status_code=404, detail=f"Station '{body.station_b}' not found")
    if _data.get_cost(body.station_a, body.station_b) == float("inf"):
        raise HTTPException(
            status_code=400,
            detail=f"No direct edge between '{body.station_a}' and '{body.station_b}'"
        )
    _data.block_station_path(body.station_a, body.station_b)
    return {
        "message": f"Edge '{body.station_a}' ↔ '{body.station_b}' blocked",
        "blocked_edges": _data.get_blocked_edges(),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 6: POST /api/unblock
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/unblock", summary="Mở khoá một đoạn đường")
def unblock_edge(body: EdgeRequest):
    """
    Mở khoá đoạn đường giữa `station_a` và `station_b`.
    """
    if not _data.has_node(body.station_a):
        raise HTTPException(status_code=404, detail=f"Station '{body.station_a}' not found")
    if not _data.has_node(body.station_b):
        raise HTTPException(status_code=404, detail=f"Station '{body.station_b}' not found")
    _data.unblock_station_path(body.station_a, body.station_b)
    return {
        "message": f"Edge '{body.station_a}' ↔ '{body.station_b}' unblocked",
        "blocked_edges": _data.get_blocked_edges(),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 7: GET /api/blocked
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/blocked", summary="Danh sách đoạn đang bị khoá")
def get_blocked():
    """
    Trả về danh sách tất cả các cạnh đang bị khoá.
    """
    blocked = _data.get_blocked_edges()
    return {
        "blocked_edges": [{"station_a": e[0], "station_b": e[1]} for e in blocked],
        "total": len(blocked),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 8: GET /api/lines
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/lines", summary="Danh sách tuyến MTR theo thứ tự ga")
def get_lines():
    """
    Trả về 10 tuyến MTR với danh sách ga theo thứ tự dọc tuyến,
    màu sắc tuyến. Dùng để vẽ sơ đồ tuyến và legend.
    """
    ordered = _line_data.get_line_stations_ordered()
    lines = []
    for name, color in _line_data.get_all_lines().items():
        stations = ordered.get(name, [])
        lines.append({
            "name": name,
            "color": color,
            "stations": stations,
            "station_count": len(stations),
        })
    return {"lines": lines, "total": len(lines)}


# ═══════════════════════════════════════════════════════════════════════════════
# API 9: GET /api/pathfind/metrics
# ═══════════════════════════════════════════════════════════════════════════════

TOTAL_STATIONS = 98  # fixed for HK MTR network

@app.get("/api/pathfind/metrics", summary="So sánh metrics 4 thuật toán (lightweight)")
def pathfind_metrics(
    start: str = Query(..., description="Tên ga đi"),
    goal:  str = Query(..., description="Tên ga đến"),
):
    """
    Chạy cả 4 thuật toán và trả về bảng so sánh metrics:
    - cost (km), path_length, explored_count, execution_time_ms
    - is_optimal, efficiency_ratio, exploration_rate, cost_overhead

    Không trả về coords/segments để nhẹ hơn /api/compare.
    """
    if not _data.has_node(start):
        raise HTTPException(status_code=404, detail=f"Station '{start}' not found")
    if not _data.has_node(goal):
        raise HTTPException(status_code=404, detail=f"Station '{goal}' not found")

    results = {key: _run_algorithm(key, start, goal) for key in ALGORITHMS}

    found_costs = [r["cost"] for r in results.values() if r.get("found") and r.get("cost") is not None]
    best_cost = min(found_costs) if found_costs else None

    metrics = []
    for key, r in results.items():
        cost = r.get("cost")
        explored = r.get("explored_count", 0)
        path_len = r.get("path_length", 0)

        # efficiency_ratio: high = found path quickly with few node expansions
        efficiency = round(path_len / explored, 4) if explored > 0 else None
        # exploration_rate: % of total MTR nodes expanded
        expl_rate = round(explored / TOTAL_STATIONS * 100, 2)
        # cost_overhead: how much longer than optimal (only meaningful if found)
        overhead = None
        if cost is not None and best_cost and best_cost > 0:
            overhead = round((cost - best_cost) / best_cost * 100, 2)

        metrics.append({
            "algorithm": r["algorithm"],
            "algorithm_key": key,
            "found": r.get("found", False),
            "cost": cost,
            "path_length": path_len,
            "explored_count": explored,
            "execution_time_ms": r.get("execution_time_ms"),
            "is_optimal": (cost == best_cost) if (r.get("found") and best_cost is not None) else False,
            "efficiency_ratio": efficiency,
            "exploration_rate": expl_rate,
            "cost_overhead_pct": overhead,
        })

    return {
        "start": start,
        "goal": goal,
        "best_cost": best_cost,
        "total_stations": TOTAL_STATIONS,
        "metrics": metrics,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# API 10: GET /api/stations/{station_name}
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/station/{station_name}", summary="Chi tiết 1 ga MTR")
def get_station_detail(
    station_name: str = Path(..., description="Tên ga, VD: Central")
):
    """
    Trả về thông tin chi tiết một ga:
    - tọa độ, tên tiếng Trung, tuyến
    - danh sách ga lân cận (kèm km, tuyến, màu)
    - danh sách lân cận đang bị chặn
    """
    if not _data.has_node(station_name):
        raise HTTPException(status_code=404, detail=f"Station '{station_name}' not found")

    coord = _data.get_coord(station_name)
    all_raw_neighbors = _data.graph.get(station_name, [])  # all, including blocked
    active_neighbor_names = {n for n, _ in _data.get_neighbors(station_name)}

    neighbors = []
    blocked_neighbors = []
    for nbr_name, cost in all_raw_neighbors:
        entry = {
            "name": nbr_name,
            "name_canto": _line_data.get_canto_name(nbr_name),
            "cost_km": round(cost, 4),
            "line": _line_data.get_edge_line(station_name, nbr_name),
            "color": _line_data.get_edge_color(station_name, nbr_name),
        }
        if nbr_name in active_neighbor_names:
            neighbors.append(entry)
        else:
            blocked_neighbors.append(entry)

    return {
        "name": station_name,
        "name_canto": _line_data.get_canto_name(station_name),
        "lat": coord[0] if coord else None,
        "lng": coord[1] if coord else None,
        "lines": _line_data.get_station_lines(station_name),
        "neighbors": neighbors,
        "neighbor_count": len(neighbors),
        "blocked_neighbors": blocked_neighbors,
    }


# ─── Serve frontend ───────────────────────────────────────────────────────────
FRONTEND_DIR = os.path.join(ROOT, "frontend")

@app.get("/", response_class=HTMLResponse)
def serve_index():
    """Serve the frontend app."""
    index = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index):
        with open(index, "r", encoding="utf-8") as f:
            return f.read()
    return HTMLResponse("<h1>Frontend not found. Place index.html in /frontend/</h1>", status_code=404)


# ═══════════════════════════════════════════════════════════════════════════════
# Entry Point
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
