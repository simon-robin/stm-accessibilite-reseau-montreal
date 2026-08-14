"""
Extrait l'intensité de service PAR ARRÊT ET PAR HEURE depuis le GTFS de la STM.

v2 — Corrige un bug de sélection du calendrier : le GTFS de la STM ne définit PAS
un service_id unique partagé par tout le réseau pour "un jour de semaine". Chaque
groupe de lignes (par garage/secteur) a son propre service_id (ex. H56S000S,
H58U000S...), et le métro a les siens (GLOBAUX-01/02/04/05) — une centaine de
service_id actifs en parallèle. Prendre "le service_id le plus chargé" isolé ne
capture qu'UN groupe de lignes et fait disparaître tout le reste, métro compris.
La bonne approche : reconstruire, via calendar.txt + calendar_dates.txt, l'UNION
des service_id actifs pour une date réelle donnée, et choisir la date (parmi les
mardis couverts par le calendrier) qui maximise le volume de voyages.

Détection du métro via route_type == 1 (code standard GTFS "Subway/Metro").

Usage:
    pip install pandas
    python3 extract_temporal.py ./gtfs_stm/

Sortie : temporal_data.json (à renvoyer)
"""
import sys, os, json
import pandas as pd

WEEKDAY_COLS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

def to_seconds(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)

def load_calendar(gtfs_dir):
    cal = pd.read_csv(os.path.join(gtfs_dir, "calendar.txt"), dtype={"service_id": str})
    cal["start_date"] = cal["start_date"].astype(int)
    cal["end_date"] = cal["end_date"].astype(int)
    cd_path = os.path.join(gtfs_dir, "calendar_dates.txt")
    if os.path.exists(cd_path):
        cal_dates = pd.read_csv(cd_path, dtype={"service_id": str})
        cal_dates["date"] = cal_dates["date"].astype(int)
    else:
        cal_dates = pd.DataFrame(columns=["service_id", "date", "exception_type"])
    return cal, cal_dates

def active_service_ids(date, cal, cal_dates):
    date_int = int(date.strftime("%Y%m%d"))
    wd_col = WEEKDAY_COLS[date.weekday()]
    base = cal[(cal["start_date"] <= date_int) & (cal["end_date"] >= date_int) & (cal[wd_col] == 1)]
    active = set(base["service_id"])
    today_ex = cal_dates[cal_dates["date"] == date_int]
    removed = set(today_ex.loc[today_ex["exception_type"] == 2, "service_id"])
    added = set(today_ex.loc[today_ex["exception_type"] == 1, "service_id"])
    return (active - removed) | added

def pick_busiest_weekday(trips, cal, cal_dates):
    span_start = pd.to_datetime(cal["start_date"], format="%Y%m%d").min()
    span_end = pd.to_datetime(cal["end_date"], format="%Y%m%d").max()
    candidates = pd.date_range(span_start, span_end, freq="W-TUE")
    best_date, best_n, best_ids = None, -1, None
    for d in candidates:
        ids = active_service_ids(d, cal, cal_dates)
        n = trips[trips["service_id"].isin(ids)].shape[0]
        if n > best_n:
            best_date, best_n, best_ids = d, n, ids
    return best_date, best_ids

def main(gtfs_dir):
    print("Chargement...")
    stops = pd.read_csv(os.path.join(gtfs_dir, "stops.txt"),
                        usecols=["stop_id", "stop_lat", "stop_lon", "stop_name"],
                        dtype={"stop_id": str})
    routes = pd.read_csv(os.path.join(gtfs_dir, "routes.txt"),
                         usecols=["route_id", "route_type"],
                         dtype={"route_id": str})
    trips = pd.read_csv(os.path.join(gtfs_dir, "trips.txt"),
                        usecols=["trip_id", "route_id", "service_id"], dtype=str)
    stop_times = pd.read_csv(os.path.join(gtfs_dir, "stop_times.txt"),
                             usecols=["trip_id", "stop_id", "arrival_time"],
                             dtype={"trip_id": str, "stop_id": str})

    print(f"  stops       : {len(stops):,}")
    print(f"  routes      : {len(routes):,}")
    print(f"  stop_times  : {len(stop_times):,}")
    print(f"  types de route rencontrés : {sorted(routes['route_type'].unique().tolist())}")

    # ---- Détection du métro via route_type (standard GTFS) ----
    METRO_ROUTE_IDS = set(routes.loc[routes["route_type"] == 1, "route_id"])
    print(f"  {len(METRO_ROUTE_IDS)} lignes détectées comme métro (route_type=1) : "
          f"{sorted(METRO_ROUTE_IDS)}")
    if not METRO_ROUTE_IDS:
        print("  ⚠ Aucune ligne route_type=1 trouvée. Vérifie les valeurs de route_type ci-dessus.")

    # ---- Correction service à fréquence ----
    freq_path = os.path.join(gtfs_dir, "frequencies.txt")
    multiplicateur = {}
    if os.path.exists(freq_path):
        freq = pd.read_csv(freq_path, dtype={"trip_id": str})
        if len(freq) > 0:
            freq["n_departs"] = (
                (freq["end_time"].apply(to_seconds) - freq["start_time"].apply(to_seconds))
                / freq["headway_secs"]
            ).round().clip(lower=1).astype(int)
            multiplicateur = freq.groupby("trip_id")["n_departs"].sum().to_dict()
            print(f"  frequencies.txt : {len(multiplicateur):,} trip_id à fréquence corrigés")
    else:
        print("  Pas de frequencies.txt.")

    # ---- Choix du calendrier : UNION des service_id actifs un jour donné ----
    print("\n  Recherche du mardi le plus chargé dans calendar.txt...")
    cal, cal_dates = load_calendar(gtfs_dir)
    best_date, active_ids = pick_busiest_weekday(trips, cal, cal_dates)
    print(f"  Date retenue       : {best_date.date()} ({best_date.strftime('%A')})")
    print(f"  service_id actifs  : {len(active_ids)}")

    st = stop_times.merge(trips, on="trip_id", how="left")
    st["poids"] = st["trip_id"].map(multiplicateur).fillna(1).astype(int)
    st = st[st["service_id"].isin(active_ids)].copy()
    print(f"  -> {len(st):,} lignes stop_times, {int(st['poids'].sum()):,} départs pondérés")

    st["heure"] = st["arrival_time"].str.split(":").str[0].astype(int) % 24

    # ---- Tag métro vs bus ----
    metro_stops = set(st.loc[st["route_id"].isin(METRO_ROUTE_IDS), "stop_id"])
    print(f"  {len(metro_stops):,} arrêts identifiés comme stations de métro")

    # ---- Agrégation : départs par arrêt PAR HEURE ----
    print("\nAgrégation par arrêt et par heure...")
    grille = st.groupby(["stop_id", "heure"])["poids"].sum().unstack(fill_value=0)
    for h in range(24):
        if h not in grille.columns:
            grille[h] = 0
    grille = grille[sorted(grille.columns)]
    grille["total"] = grille.sum(axis=1)
    grille = grille[grille["total"] > 0]
    grille = grille.merge(stops, on="stop_id", how="left").dropna(subset=["stop_lat", "stop_lon"])

    print(f"  {len(grille):,} arrêts avec service ce jour-là")
    print(f"  Total départs (pondérés) : {int(grille['total'].sum()):,}")

    # ---- Export ----
    out = []
    for _, r in grille.iterrows():
        hourly = [int(r[h]) for h in range(24)]
        out.append({
            "id": str(r["stop_id"]),
            "n": str(r["stop_name"])[:60],
            "la": round(float(r["stop_lat"]), 5),
            "lo": round(float(r["stop_lon"]), 5),
            "m": 1 if r["stop_id"] in metro_stops else 0,
            "h": hourly,
        })

    payload = {
        "meta": {
            "date_reference": str(best_date.date()),
            "nb_service_id_actifs": len(active_ids),
            "nb_arrets": len(out),
            "nb_stations_metro": len(metro_stops),
            "total_departs": int(grille["total"].sum()),
        },
        "stops": out,
    }

    path = "temporal_data.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    size_mb = os.path.getsize(path) / 1024 / 1024
    print(f"\n✅ {path}  ({size_mb:.2f} Mo, {len(out):,} arrêts)")
    if size_mb > 4:
        print("⚠ Fichier volumineux — augmente le seuil 'total > 0' à 'total > 5' si besoin.")

    par_heure = st.groupby("heure")["poids"].sum()
    print("\n  Total réseau par heure :")
    for h in range(24):
        v = int(par_heure.get(h, 0))
        bar = "█" * int(40 * v / par_heure.max()) if par_heure.max() else ""
        print(f"    {h:>2}h {bar} {v:>7,}")

    print(f"\n👉 Renvoie-moi {path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 extract_temporal.py <dossier_gtfs>")
        sys.exit(1)
    main(sys.argv[1])
