"""Construit un tracé représentatif + couleur officielle par route_id depuis le GTFS (shapes.txt)."""
import csv, json, os
from collections import defaultdict

GTFS_DIR = "gtfs_shapes_new"
OUT = "gtfs_export"
os.makedirs(OUT, exist_ok=True)

# ---- routes.txt : couleur + type officiels ----
routes = {}
with open(os.path.join(GTFS_DIR, "routes.txt"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        routes[r["route_id"]] = {
            "nom": r["route_long_name"],
            "color": r["route_color"] or "009EE0",
            "type": int(r["route_type"]),  # 1=métro, 3=bus
        }
print(f"routes.txt : {len(routes):,} lignes")

# ---- shapes.txt : points groupés par shape_id, triés par séquence ----
shape_pts = defaultdict(list)
with open(os.path.join(GTFS_DIR, "shapes.txt"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        shape_pts[r["shape_id"]].append(
            (int(r["shape_pt_sequence"]), float(r["shape_pt_lat"]), float(r["shape_pt_lon"]))
        )
for sid in shape_pts:
    shape_pts[sid].sort(key=lambda t: t[0])
print(f"shapes.txt : {len(shape_pts):,} tracés uniques")

# ---- trips.txt : route_id -> shape_id, on garde le tracé le plus long par route ----
best_shape = {}  # route_id -> (npts, shape_id)
with open(os.path.join(GTFS_DIR, "trips.txt"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        rid, sid = r["route_id"], r["shape_id"]
        if sid not in shape_pts:
            continue
        n = len(shape_pts[sid])
        if rid not in best_shape or n > best_shape[rid][0]:
            best_shape[rid] = (n, sid)

def simplify(points, step):
    if len(points) <= 2:
        return points
    out = points[::step]
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out

lignes = []
total_before = total_after = 0
for rid, (n, sid) in best_shape.items():
    pts = [(lat, lon) for _, lat, lon in shape_pts[sid]]
    total_before += len(pts)
    step = max(1, len(pts) // 150)
    reduced = simplify(pts, step)
    total_after += len(reduced)
    meta = routes.get(rid, {"nom": rid, "color": "009EE0", "type": 3})
    lignes.append({
        "route": rid,
        "nom": meta["nom"],
        "color": meta["color"],
        "metro": 1 if meta["type"] == 1 else 0,
        "path": [[round(lat, 5), round(lon, 5)] for lat, lon in reduced],
    })

lignes.sort(key=lambda l: (-l["metro"], l["route"]))
print(f"Lignes retenues : {len(lignes):,}")
print(f"Points {total_before:,} -> {total_after:,} (réduction {100*(1-total_after/total_before):.0f}%)")

n_metro = sum(l["metro"] for l in lignes)
print(f"  dont {n_metro} lignes de métro, {len(lignes)-n_metro} lignes de bus")

path = os.path.join(OUT, "gtfs_shapes_data.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump({"lignes": lignes}, f, ensure_ascii=False, separators=(",", ":"))
print(f"\n✅ {path} ({os.path.getsize(path)/1024:.0f} Ko)")
