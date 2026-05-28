import csv
import os
from collections import defaultdict


class LineData:
    """Provides MTR line metadata: colors, station-line mapping, edge-line mapping."""

    LINE_COLORS = {
        "Kwun Tong": "#1C934A",
        "Tsuen Wan": "#ED1C24",
        "Island": "#0079C2",
        "South Island": "#B2D235",
        "Tseung Kwan O": "#9900AA",
        "Tung Chung": "#F57D14",
        "Disneyland Resort": "#F86CAE",
        "East Rail": "#00A1E9",
        "Tuen Ma": "#AD6738",
        "Airport Express": "#009999",
    }

    def __init__(self, csv_path=None):
        if csv_path is None:
            csv_path = os.path.join(
                os.path.dirname(__file__), "raw_data", "MTR_Edges_Data.csv"
            )

        self.station_lines = defaultdict(set)   # station -> {lines}
        self.edge_lines = {}                     # (u, v) sorted -> line
        self.station_names_canto = {}            # eng -> canto

        self._parse(csv_path)

    def _edge_key(self, u, v):
        return tuple(sorted((u, v)))

    def _parse(self, csv_path):
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                u = row["start_eng"].strip()
                v = row["end_eng"].strip()
                line = row["line"].strip()

                self.station_lines[u].add(line)
                self.station_lines[v].add(line)

                key = self._edge_key(u, v)
                if key not in self.edge_lines:
                    self.edge_lines[key] = line

                if u not in self.station_names_canto:
                    self.station_names_canto[u] = row.get("start_canto", "").strip()
                if v not in self.station_names_canto:
                    self.station_names_canto[v] = row.get("end_canto", "").strip()

    def get_station_lines(self, station):
        """Return list of lines this station belongs to."""
        return list(self.station_lines.get(station, []))

    def get_line_color(self, line):
        """Return hex color for the given line name."""
        return self.LINE_COLORS.get(line, "#888888")

    def get_edge_line(self, u, v):
        """Return line name for an edge."""
        return self.edge_lines.get(self._edge_key(u, v), None)

    def get_edge_color(self, u, v):
        """Return color for an edge based on its line."""
        line = self.get_edge_line(u, v)
        return self.get_line_color(line) if line else "#888888"

    def get_all_lines(self):
        """Return dict of line_name -> color."""
        return dict(self.LINE_COLORS)

    def get_canto_name(self, station):
        """Return Cantonese name of a station."""
        return self.station_names_canto.get(station, "")

    def get_line_stations_ordered(self):
        """Return dict: line_name -> [stations in order along the line].

        Builds an adjacency chain from the directed edges stored in
        ``self.edge_lines``.  For each line we find a terminus (degree-1 node)
        and walk the chain from there.  Circular / branching lines fall back to
        returning the node set in arbitrary order.
        """
        # Collect undirected edges per line
        line_edges: dict[str, list[tuple[str, str]]] = {}
        for (u, v), line in self.edge_lines.items():
            line_edges.setdefault(line, []).append((u, v))

        result: dict[str, list[str]] = {}
        for line, edges in line_edges.items():
            # Build undirected adjacency for this line
            adj: dict[str, list[str]] = {}
            for u, v in edges:
                adj.setdefault(u, []).append(v)
                adj.setdefault(v, []).append(u)

            # Termini have degree 1
            endpoints = [n for n, nbrs in adj.items() if len(nbrs) == 1]
            if not endpoints:
                # Circular or complex topology — return nodes in arbitrary order
                result[line] = list(adj.keys())
                continue

            # Walk from the first terminus to the other
            start = endpoints[0]
            visited: list[str] = [start]
            prev: str | None = None
            current = start
            while True:
                nexts = [n for n in adj.get(current, []) if n != prev]
                if not nexts:
                    break
                nxt = nexts[0]
                visited.append(nxt)
                prev = current
                current = nxt

            result[line] = visited
        return result
