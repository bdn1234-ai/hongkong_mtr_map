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
# Lớp giả lập GraphData để dùng chung cho các Node Ảo mà không cần sửa code thuật toán
class DynamicGraphWrapper:
    def __init__(self, base_data, dynamic_dict, s_coords, g_coords):
        self.base = base_data
        self.graph = dynamic_dict
        self.s_coords = s_coords
        self.g_coords = g_coords

    def has_node(self, node):
        # Kiểm tra xem node có trong đồ thị động không
        return node in self.graph
        
    def get_nodes(self):
        # Trả về danh sách tất cả các node
        return list(self.graph.keys())

    def get_neighbors(self, node):
        return self.graph.get(node, [])

    def get_cost(self, u, v):
        for neighbor, cost in self.graph.get(u, []):
            if neighbor == v:
                return cost
        return float("inf")

    def get_coord(self, node):
        if node == 'V_START' and self.s_coords: return (self.s_coords['lat'], self.s_coords['lng'])
        if node == 'V_GOAL' and self.g_coords: return (self.g_coords['lat'], self.g_coords['lng'])
        return self.base.get_coord(node)
        
    def heuristic(self, a, b):
        coord_a = self.get_coord(a)
        coord_b = self.get_coord(b)
        if not coord_a or not coord_b: return 0
        return self.base.haversine(coord_a[0], coord_a[1], coord_b[0], coord_b[1])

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


def _run_algorithm(algorithm: str, start: str, goal: str, start_coords: dict = None, goal_coords: dict = None) -> dict:
    """
    Run one algorithm, measure time, return a normalised result dict.
    If Virtual Nodes are used, start_coords and goal_coords must be provided.
    """
    algo_name, algo_func = ALGORITHMS[algorithm]

    # Kiểm tra xem có đang dùng Virtual Nodes hay không
    is_virtual = start_coords is not None or goal_coords is not None
    graph_to_use = _data # Mặc định dùng đồ thị tĩnh (MTR only)

    if is_virtual:
        # Xử lý tọa độ Start Node / Goal Node
        s_coords = start_coords if start_coords else {"lat": _data.get_coord(start)[0], "lng": _data.get_coord(start)[1]}
        g_coords = goal_coords if goal_coords else {"lat": _data.get_coord(goal)[0], "lng": _data.get_coord(goal)[1]}
        
        # Sinh ra dict đồ thị tạm (động)
        dynamic_dict = _data.build_dynamic_graph(s_coords, g_coords)
        
        # Bọc dict này vào class Wrapper để tương thích hoàn toàn với thuật toán
        graph_to_use = DynamicGraphWrapper(_data, dynamic_dict, s_coords, g_coords)

    t0 = time.perf_counter()
    # Các thuật toán giờ đây sẽ chạy trên graph_to_use một cách trơn tru
    result = algo_func(graph_to_use, start, goal) 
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

    # Sửa tính khoảng cách thực tế bằng graph_to_use thay vì _data tĩnh
    if algorithm == "bfs":
        real_cost = 0.0
        for i in range(len(path) - 1):
            real_cost += graph_to_use.get_cost(path[i], path[i + 1])
        real_cost = round(real_cost, 4)
    else:
        real_cost = original_cost

    # Coordinates for map rendering (Phải dùng graph_to_use mới lấy được tọa độ điểm Ảo)
    path_coords = [graph_to_use.get_coord(s) for s in path]
    explored_coords = [graph_to_use.get_coord(s) for s in explored if graph_to_use.get_coord(s)]

    # Per-segment info for path coloring
    path_segments = []
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        
        # Xử lý màu sắc riêng cho nét đứt đi bộ
        if "V_START" in [u, v] or "V_GOAL" in [u, v]:
            line_name = "Walk"
            line_color = "#8b5cf6"  # Màu tím hiển thị ở frontend
        else:
            line_name = _line_data.get_edge_line(u, v)
            line_color = _line_data.get_edge_color(u, v)

        path_segments.append({
            "from": u,
            "to": v,
            "cost_km": round(graph_to_use.get_cost(u, v), 4),
            "line": line_name,
            "color": line_color,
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

# ═══════════════════════════════════════════════════════════════════════════════
# API 3: GET /api/pathfind
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/pathfind", summary="Tìm đường bằng 1 thuật toán")
def pathfind(
    start: str = Query(..., description="Tên ga đi, VD: Central hoặc V_START"),
    goal:  str = Query(..., description="Tên ga đến, VD: Tung Chung hoặc V_GOAL"),
    algorithm: str = Query("astar", description="Thuật toán: bfs | ucs | greedy | astar"),
    slat: float = Query(None, description="Vĩ độ điểm Start (nếu dùng V_START)"),
    slng: float = Query(None, description="Kinh độ điểm Start (nếu dùng V_START)"),
    glat: float = Query(None, description="Vĩ độ điểm Goal (nếu dùng V_GOAL)"),
    glng: float = Query(None, description="Kinh độ điểm Goal (nếu dùng V_GOAL)")
):
    """
    Tìm đường ngắn nhất giữa 2 điểm bằng thuật toán được chọn. Hỗ trợ Virtual Nodes.
    """
    algorithm = algorithm.lower()
    if algorithm not in ALGORITHMS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown algorithm '{algorithm}'. Valid: {list(ALGORITHMS.keys())}",
        )
        
    start_coords = {"lat": slat, "lng": slng} if slat and slng else None
    goal_coords = {"lat": glat, "lng": glng} if glat and glng else None

    # Check node tồn tại chỉ áp dụng với trạm thật
    if start != "V_START" and not _data.has_node(start):
        raise HTTPException(status_code=404, detail=f"Station '{start}' not found")
    if goal != "V_GOAL" and not _data.has_node(goal):
        raise HTTPException(status_code=404, detail=f"Station '{goal}' not found")

    return _run_algorithm(algorithm, start, goal, start_coords, goal_coords)


# ═══════════════════════════════════════════════════════════════════════════════
# API 4: GET /api/compare
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/compare", summary="So sánh cả 4 thuật toán")
def compare(
    start: str = Query(..., description="Tên ga đi"),
    goal:  str = Query(..., description="Tên ga đến"),
    slat: float = Query(None), slng: float = Query(None),
    glat: float = Query(None), glng: float = Query(None)
):
    start_coords = {"lat": slat, "lng": slng} if slat and slng else None
    goal_coords = {"lat": glat, "lng": glng} if glat and glng else None

    # Bỏ check cứng nếu đó là node ảo
    if start != "V_START" and not _data.has_node(start):
        raise HTTPException(status_code=404, detail=f"Station '{start}' not found")
    if goal != "V_GOAL" and not _data.has_node(goal):
        raise HTTPException(status_code=404, detail=f"Station '{goal}' not found")

    results = {}
    for key in ALGORITHMS:
        # Truyền thêm tham số coords vào _run_algorithm
        results[key] = _run_algorithm(key, start, goal, start_coords, goal_coords)

    found_costs = [r["cost"] for r in results.values() if r.get("found")]
    best_cost = min(found_costs) if found_costs else None
    # ... (giữ nguyên phần code summary bên dưới của bạn) ...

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

@app.get("/api/pathfind/metrics", summary="So sánh metrics 4 thuật toán")
def pathfind_metrics(
    start: str = Query(..., description="Tên ga đi"),
    goal:  str = Query(..., description="Tên ga đến"),
    slat: float = Query(None), slng: float = Query(None),
    glat: float = Query(None), glng: float = Query(None)
):
    start_coords = {"lat": slat, "lng": slng} if slat and slng else None
    goal_coords = {"lat": glat, "lng": glng} if glat and glng else None

    if start != "V_START" and not _data.has_node(start):
        raise HTTPException(status_code=404, detail=f"Station '{start}' not found")
    if goal != "V_GOAL" and not _data.has_node(goal):
        raise HTTPException(status_code=404, detail=f"Station '{goal}' not found")

    # Truyền thêm tham số coords vào _run_algorithm
    results = {key: _run_algorithm(key, start, goal, start_coords, goal_coords) for key in ALGORITHMS}
    # ... (giữ nguyên phần tính toán metrics bên dưới) ...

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
