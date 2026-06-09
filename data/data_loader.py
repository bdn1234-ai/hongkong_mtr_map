import json
import os
import math
import copy
from .traffic_manager import TrafficManager

class GraphData:
    def __init__(self, graph_path=None, coords_path=None):
        if graph_path is None:
            graph_path = os.path.join(os.path.dirname(__file__), "processed_data", "graph.json")
        if coords_path is None:
            coords_path = os.path.join(os.path.dirname(__file__), "processed_data", "coords.json")
        
        with open(graph_path, "r", encoding="utf-8") as f:
            self.graph = json.load(f)

        with open(coords_path, "r", encoding="utf-8") as f:
            self.coords = json.load(f)

        self.traffic = TrafficManager()

    def get_nodes(self):
        return list(self.graph.keys())
    
    def has_node(self, node):
        return node in self.graph
    
    def get_neighbors(self, node):
        all_neighbors = self.graph.get(node, [])
        return [
            [neighbor, cost] for neighbor, cost in all_neighbors 
            if not self.traffic.is_blocked(node, neighbor)
        ]

    def get_cost(self, u, v):
        for neighbor, cost in self.graph.get(u, []):
            if neighbor == v:
                return cost
        return float("inf")

    
    def get_coord(self, node):
        return self.coords.get(node, None)

    
    @staticmethod
    def haversine(lat1, lon1, lat2, lon2):
        """Hàm tính khoảng cách bằng tọa độ độc lập (km)"""
        R = 6371.0  
        lat1, lon1 = math.radians(lat1), math.radians(lon1)
        lat2, lon2 = math.radians(lat2), math.radians(lon2)

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))
        return R * c

    def heuristic(self, a, b):
        """Hệ số heuristic cho thuật toán A*"""
        coord_a = self.get_coord(a)
        coord_b = self.get_coord(b)
        
        # Xử lý trường hợp node ảo V_START, V_GOAL chưa có trong file coords.json
        if not coord_a or not coord_b:
            return 0 
            
        return self.haversine(coord_a[0], coord_a[1], coord_b[0], coord_b[1])

    def get_all_edges(self):
        """Return all edges as a list of (u, v, cost) without duplicates."""
        edges = []
        seen = set()
        for u, neighbors in self.graph.items():
            for v, cost in neighbors:
                edge_key = tuple(sorted((u, v)))
                if edge_key not in seen:
                    seen.add(edge_key)
                    edges.append((u, v, cost))
        return edges

    def get_blocked_edges(self):
        """Return list of currently blocked edges."""
        return [list(edge) for edge in self.traffic.blocked_edges]

    def block_station_path(self, u, v):
        self.traffic.block(u, v)

    def unblock_station_path(self, u, v):
        self.traffic.unblock(u, v)
    
    def build_dynamic_graph(self, start_coords, goal_coords, max_walk_km=5.0):
        """
        Tạo đồ thị tạm thời (Dynamic Graph) chứa Virtual Nodes.
        - start_coords, goal_coords: dict {'lat': float, 'lng': float}
        Trả về một object đồ thị mới kết hợp cả MTR và đường đi bộ.
        """
        # Deepcopy đồ thị tĩnh để không làm hỏng dữ liệu gốc
        dynamic_graph = copy.deepcopy(self.graph)
        
        # Khởi tạo 2 node ảo
        dynamic_graph['V_START'] = []
        dynamic_graph['V_GOAL'] = []
        
        # Tọa độ điểm đầu cuối
        lat1, lon1 = start_coords['lat'], start_coords['lng']
        lat2, lon2 = goal_coords['lat'], goal_coords['lng']
        
        # 1. Kiểm tra đi bộ trực tiếp Start -> Goal
        direct_dist = self.haversine(lat1, lon1, lat2, lon2)
        if direct_dist <= max_walk_km:
            # Format chuẩn của graph: [neighbor, cost]
            dynamic_graph['V_START'].append(['V_GOAL', direct_dist * 1.5])
            
        # Duyệt qua tọa độ toàn bộ các trạm trong self.coords
        for station_name, coords in self.coords.items():
            s_lat, s_lon = coords[0], coords[1] # Cấu trúc JSON thường là [lat, lng]
            
            # 2. Tìm trạm lên tàu (Start -> Station)
            dist_to_start = self.haversine(lat1, lon1, s_lat, s_lon)
            if dist_to_start <= max_walk_km:
                dynamic_graph['V_START'].append([station_name, dist_to_start * 1.5])
                
            # 3. Tìm trạm xuống tàu (Station -> Goal)
            dist_to_goal = self.haversine(lat2, lon2, s_lat, s_lon)
            if dist_to_goal <= max_walk_km:
                # Đảm bảo trạm tồn tại trong graph
                if station_name not in dynamic_graph:
                    dynamic_graph[station_name] = []
                dynamic_graph[station_name].append(['V_GOAL', dist_to_goal * 1.5])
                
        return dynamic_graph