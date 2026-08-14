"""Joint temporal_data.json (GTFS, indexé par stop_id) aux arrêts SIG (indexés par stop_code)."""
import csv, json

# ---- stop_id -> stop_code, depuis le GTFS complet (shapes.zip) ----
id_to_code = {}
with open("gtfs_shapes_new/stops.txt", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["stop_code"]:
            id_to_code[r["stop_id"]] = r["stop_code"]

with open("temporal_data.json", encoding="utf-8") as f:
    temporal = json.load(f)

print("temporal_data.json:", temporal["meta"])

# ---- Agrège par stop_code (stations de correspondance = plusieurs stop_id) ----
by_code = {}
n_no_code = 0
for s in temporal["stops"]:
    code = id_to_code.get(s["id"])
    if not code:
        n_no_code += 1
        continue
    if code not in by_code:
        by_code[code] = [0] * 24
    for h in range(24):
        by_code[code][h] += s["h"][h]

print(f"{len(by_code):,} stop_code distincts avec profil horaire ({n_no_code} stop_id sans stop_code)")

with open("gtfs_export/stm_sig_data.json", encoding="utf-8") as f:
    sig = json.load(f)

matched = 0
for s in sig["stops"]:
    h = by_code.get(str(s.get("c")))
    if h:
        s["h"] = h
        matched += 1

print(f"{matched:,} / {len(sig['stops']):,} arrêts SIG appariés à un profil horaire")

with open("gtfs_export/stm_sig_data.json", "w", encoding="utf-8") as f:
    json.dump(sig, f, ensure_ascii=False, separators=(",", ":"))

print("✅ gtfs_export/stm_sig_data.json mis à jour avec les profils horaires")
