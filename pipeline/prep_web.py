"""Prépare les données optimisées pour la page web."""
import json, os

with open("gtfs_export/stm_sig_data.json", encoding="utf-8") as f:
    d = json.load(f)

# --- Tracés : GTFS officiel (shapes.txt) si disponible, sinon repli sur le SIG.
# Le GTFS apporte en prime la couleur officielle de chaque ligne (route_color).
def simplify(path, step):
    if len(path) <= 3:
        return path
    out = path[::step]
    if out[-1] != path[-1]:
        out.append(path[-1])
    return out

gtfs_shapes_path = "gtfs_export/gtfs_shapes_data.json"
if os.path.exists(gtfs_shapes_path):
    with open(gtfs_shapes_path, encoding="utf-8") as f:
        source_lignes = json.load(f)["lignes"]
    src_name = "GTFS (shapes.txt)"
else:
    source_lignes = [{**l, "color": None, "metro": 0} for l in d["lignes"]]
    src_name = "SIG (repli)"

lignes_web = []
before = after = 0
for l in source_lignes:
    p = l["path"]
    before += len(p)
    step = max(1, len(p) // 60)   # ~60 points max par tracé
    sp = simplify(p, step)
    after += len(sp)
    lignes_web.append({
        "r": l["route"],
        "n": l["nom"],
        "c": l.get("color") or "009EE0",
        "m": l.get("metro", 0),
        "p": [[round(a, 4), round(b, 4)] for a, b in sp],
    })

print(f"Tracés ({src_name}) : {before:,} -> {after:,} points ({100*(1-after/before):.0f}% réduction)")

# --- Classification métro / bus
METRO_ROUTES = {"1", "2", "4", "5"}
METRO_NAMES = {"1": "Verte", "2": "Orange", "4": "Jaune", "5": "Bleue"}

stats = d["lignes_stats"]
metro = [s for s in stats if s["route"] in METRO_ROUTES]
bus   = [s for s in stats if s["route"] not in METRO_ROUTES]

def agg(rows):
    t = sum(r["total"] for r in rows)
    a = sum(r["acces"] for r in rows)
    b = sum(r["abri"] for r in rows)
    return {"total": t, "acces": a, "abri": b,
            "pct_acces": round(100*a/t, 1) if t else 0,
            "pct_abri": round(100*b/t, 1) if t else 0}

comp = {
    "metro": agg(metro),
    "bus": agg(bus),
    "metro_lignes": [
        {**m, "nom": METRO_NAMES.get(m["route"], m["route"])} for m in metro
    ],
}

print("\n=== MÉTRO vs BUS ===")
print("Métro :", comp["metro"])
print("Bus   :", comp["bus"])
print("\nDétail métro :")
for m in comp["metro_lignes"]:
    print(f"  Ligne {m['nom']:<8} {m['pct_acces']:>5.1f}% accessibles ({m['acces']}/{m['total']})")

# --- Top lignes bus les moins accessibles (>= 20 arrêts pour la robustesse)
bus_solid = [b for b in bus if b["total"] >= 20]
bus_solid.sort(key=lambda x: x["pct_acces"])
worst = bus_solid[:12]

print(f"\n=== 12 LIGNES BUS LES MOINS ACCESSIBLES (>=20 arrêts) ===")
for b in worst:
    print(f"  {b['route']:>4} : {b['pct_acces']:>5.1f}%  ({b['acces']}/{b['total']})")

# --- Croisement accessibilité x abri
stops = d["stops"]
cross = {
    "acces_abri":  sum(1 for s in stops if s["a"] and s["b"]),
    "acces_seul":  sum(1 for s in stops if s["a"] and not s["b"]),
    "abri_seul":   sum(1 for s in stops if not s["a"] and s["b"]),
    "ni_ni":       sum(1 for s in stops if not s["a"] and not s["b"]),
}
print("\n=== CROISEMENT ACCESSIBILITÉ × ABRI ===")
for k, v in cross.items():
    print(f"  {k:12} : {v:>5,}  ({100*v/len(stops):.1f}%)")

with open("geo_analysis.json", encoding="utf-8") as f:
    geo = json.load(f)

temporal_path = "temporal_data.json"
temporal_meta = None
n_horaire = 0
if os.path.exists(temporal_path):
    with open(temporal_path, encoding="utf-8") as f:
        tmeta = json.load(f)["meta"]
    temporal_meta = {
        "date": tmeta["date_reference"],
        "total": tmeta["total_departs"],
        "nb_metro": tmeta["nb_stations_metro"],
    }
    n_horaire = sum(1 for s in stops if "h" in s)
    print(f"\n=== PROFIL HORAIRE ===")
    print(f"  {n_horaire:,} / {len(stops):,} arrêts avec un profil horaire ({tmeta['date_reference']})")

payload = {
    "meta": d["meta"],
    "metrics": d["metrics"],
    "cross": cross,
    "comp": comp,
    "worst": worst,
    "hubs": d["hubs"][:12],
    "stops": [[s["la"], s["lo"], s["a"], s["b"], s["nl"], s["n"], s.get("h"), s.get("m", 0)] for s in stops],
    "lignes": lignes_web,
    "geo": geo,
    "temporal": temporal_meta,
}

path = "gtfs_export/web_data.json"
with open(path, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
print(f"\n✅ {path} — {os.path.getsize(path)/1024/1024:.2f} Mo")
