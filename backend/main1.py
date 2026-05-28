import sys
import os
import time
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware


from data.data_loader import GraphData
from data.line_data import LineData
from algorithms.bfs.bfs import bfs
from algorithms.ucs.ucs import ucs
from algorithms.greedy.greedy import greedy
from algorithms.astar.astar import astar


#Init
app = FastApi(
    title="HONGKONG MTR",
    description="project intro AI",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


#load data
data = GraphData()
line_data = LineData()

#Algorithm 
ALGORITHMS = {
    "bfs":    ("BFS",    bfs),
    "ucs":    ("UCS",    ucs),
    "greedy": ("Greedy", greedy),
    "astar":  ("A*",     astar),
}


#GET list station
@app.get("/api/stations")
def get_stations():
    stations = []
    for node in data.get_nodes():
        coordinates = data.get_coord():
        data = {
            "name": node,
            "name_canto": line_data.get_canto_name(node),
            "lat": coordinates[0] if coordinates else None,
            "lng": coordinates[1] if coordinates else None,
            "lines": line_data.get_station_lines(node),
        }
        stations.append(data)
    return {"stations": stations, "total": len(stations)}


@app.get("/api/graph")
def get_graph():
    nodes = []
    for node in data.get_ndodes():
        coord = data.get_coord(node)
        