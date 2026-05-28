import urllib.request, json

tests = [
    ("API 8: /api/lines", "http://127.0.0.1:8000/api/lines"),
    ("API 9: /api/pathfind/metrics", "http://127.0.0.1:8000/api/pathfind/metrics?start=Central&goal=Tung+Chung"),
    ("API 10: /api/station/Central", "http://127.0.0.1:8000/api/station/Central"),
    ("Root: /", "http://127.0.0.1:8000/"),
]

for name, url in tests:
    try:
        r = urllib.request.urlopen(url)
        body = r.read()
        if url.endswith("/"):
            print(f"  OK  {name}: HTML ({len(body)} bytes)")
        else:
            d = json.loads(body)
            if "lines" in d and "total" in d:
                print(f"  OK  {name}: {d['total']} lines")
                for l in d['lines']:
                    print(f"      {l['name']}: {l['station_count']} stations")
            elif "metrics" in d:
                print(f"  OK  {name}: best_cost={d['best_cost']}")
                for m in d['metrics']:
                    print(f"      {m['algorithm_key']:8s}: cost={m['cost']}, explored={m['explored_count']}, time={m['execution_time_ms']}ms, optimal={m['is_optimal']}, efficiency={m['efficiency_ratio']}, overhead={m['cost_overhead_pct']}%")
            elif "neighbors" in d:
                print(f"  OK  {name}: {d['neighbor_count']} neighbors")
                for n in d['neighbors']:
                    print(f"      -> {n['name']} ({n['cost_km']}km, {n['line']})")
    except Exception as e:
        print(f"  FAIL {name}: {e}")
