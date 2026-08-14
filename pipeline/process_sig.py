"""Traite les shapefiles SIG de la STM : reprojection + agrégations + export JSON."""
import shapefile
import json
import os
from pyproj import Transformer
from collections import Counter, defaultdict

SIG_DIR = "stm_sig"
OUT = "gtfs_export"
os.makedirs(OUT, exist_ok=True)

# NAD83 MTM zone 8 (EPSG:32188) -> WGS84 lat/lon
transformer = Transformer.from_crs("EPSG:32188", "EPSG:4326", always_xy=True)

def to_wgs84(x, y):
    lon, lat = transformer.transform(x, y)
    return round(lat, 5), round(lon, 5)

# ============ ARRÊTS ============
sf = shapefile.Reader(os.path.join(SIG_DIR, "stm_arrets_sig"))
fields = [f[0] for f in sf.fields[1:]]

stops = []
for sr in sf.iterShapeRecords():
    rec = dict(zip(fields, sr.record))
    if not sr.shape.points:
        continue
    x, y = sr.shape.points[0]
    lat, lon = to_wgs84(x, y)

    routes_str = str(rec.get("route_id") or "").strip()
    routes_list = [r.strip() for r in routes_str.split(",") if r.strip()]

    stops.append({
        "id": str(rec.get("stop_id")),
        "code": rec.get("stop_code"),
        "nom": str(rec.get("stop_name") or "")[:70],
        "lat": lat,
        "lon": lon,
        # wheelchair: 1 = accessible, 2 = non accessible (convention GTFS STM)
        "acces": 1 if rec.get("wheelchair") == 1 else 0,
        "abri": 1 if rec.get("shelter") == 1 else 0,
        "nb_lignes": len(routes_list),
        "lignes": routes_list[:8],
        "loc_type": rec.get("loc_type"),
    })

# On garde les vrais arrêts (loc_type 0), pas les entrées de station (loc_type 2)
stops_main = [s for s in stops if s["loc_type"] == 0]

print(f"Arrêts totaux      : {len(stops):,}")
print(f"Arrêts principaux  : {len(stops_main):,}")

# ============ LIGNES (géométrie) ============
sfl = shapefile.Reader(os.path.join(SIG_DIR, "stm_lignes_sig"))
lfields = [f[0] for f in sfl.fields[1:]]

# Une ligne a plusieurs tracés (directions, variantes) — on garde le plus long par route_id
best_shape = {}
for sr in sfl.iterShapeRecords():
    rec = dict(zip(lfields, sr.record))
    rid = str(rec.get("route_id"))
    pts = sr.shape.points
    if not pts:
        continue
    if rid not in best_shape or len(pts) > len(best_shape[rid]["points"]):
        best_shape[rid] = {
            "route_id": rid,
            "nom": str(rec.get("route_name") or "")[:60],
            "headsign": str(rec.get("headsign") or "")[:60],
            "points": pts,
        }

def simplify(points, step):
    """Échantillonnage régulier, garde toujours le premier et le dernier point."""
    if len(points) <= 2:
        return points
    out = points[::step]
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out

lignes = []
total_before = total_after = 0
for rid, sh in best_shape.items():
    pts = sh["points"]
    total_before += len(pts)
    step = max(1, len(pts) // 150)  # ~150 points max par ligne
    reduced = simplify(pts, step)
    total_after += len(reduced)
    path = [list(to_wgs84(x, y)) for x, y in reduced]
    lignes.append({
        "route": rid,
        "nom": sh["nom"],
        "dest": sh["headsign"],
        "path": path,
    })

print(f"Lignes retenues    : {len(lignes):,}")
print(f"Points  {total_before:,} -> {total_after:,}  (réduction {100*(1-total_after/total_before):.0f}%)")

# ============ MÉTRIQUES ============
n = len(stops_main)
n_acces = sum(s["acces"] for s in stops_main)
n_abri  = sum(s["abri"] for s in stops_main)
n_both  = sum(1 for s in stops_main if s["acces"] and s["abri"])
n_none  = sum(1 for s in stops_main if not s["acces"] and not s["abri"])

# Accessibilité par ligne
par_ligne = defaultdict(lambda: {"total": 0, "acces": 0, "abri": 0})
for s in stops_main:
    for l in s["lignes"]:
        par_ligne[l]["total"] += 1
        par_ligne[l]["acces"] += s["acces"]
        par_ligne[l]["abri"]  += s["abri"]

lignes_stats = []
for l, v in par_ligne.items():
    if v["total"] >= 10:
        lignes_stats.append({
            "route": l,
            "total": v["total"],
            "acces": v["acces"],
            "abri": v["abri"],
            "pct_acces": round(100 * v["acces"] / v["total"], 1),
            "pct_abri":  round(100 * v["abri"]  / v["total"], 1),
        })
lignes_stats.sort(key=lambda x: x["pct_acces"])

# Densité de correspondance
hubs = sorted(stops_main, key=lambda s: s["nb_lignes"], reverse=True)[:25]

metrics = {
    "nb_arrets": n,
    "nb_accessibles": n_acces,
    "pct_accessibles": round(100 * n_acces / n, 1),
    "nb_abris": n_abri,
    "pct_abris": round(100 * n_abri / n, 1),
    "nb_acces_et_abri": n_both,
    "pct_acces_et_abri": round(100 * n_both / n, 1),
    "nb_ni_ni": n_none,
    "pct_ni_ni": round(100 * n_none / n, 1),
    "nb_lignes_geo": len(lignes),
}

print("\n=== MÉTRIQUES CLÉS ===")
for k, v in metrics.items():
    print(f"  {k:22} : {v}")

print("\n=== 10 LIGNES LES MOINS ACCESSIBLES (>=10 arrêts) ===")
for l in lignes_stats[:10]:
    print(f"  Ligne {l['route']:>4} : {l['pct_acces']:>5.1f}% accessibles  |  {l['pct_abri']:>5.1f}% abris  ({l['total']} arrêts)")

print("\n=== 10 LIGNES LES PLUS ACCESSIBLES ===")
for l in lignes_stats[-10:]:
    print(f"  Ligne {l['route']:>4} : {l['pct_acces']:>5.1f}% accessibles  |  {l['pct_abri']:>5.1f}% abris  ({l['total']} arrêts)")

# ============ EXPORT ============
payload = {
    "meta": {
        "source": "Données ouvertes SIG — Société de transport de Montréal",
        "projection_origine": "NAD83 MTM zone 8 (EPSG:32188)",
        "projection_sortie": "WGS84 (EPSG:4326)",
    },
    "metrics": metrics,
    "stops": [
        {"n": s["nom"], "la": s["lat"], "lo": s["lon"],
         "a": s["acces"], "b": s["abri"], "nl": s["nb_lignes"], "c": s["code"],
         "m": 1 if any(l in {"1", "2", "4", "5"} for l in s["lignes"]) else 0}
        for s in stops_main
    ],
    "lignes": lignes,
    "lignes_stats": lignes_stats,
    "hubs": [{"nom": h["nom"], "nb_lignes": h["nb_lignes"], "acces": h["acces"]} for h in hubs],
}

path = os.path.join(OUT, "stm_sig_data.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

print(f"\n✅ Export : {path}  ({os.path.getsize(path)/1024/1024:.2f} Mo)")
