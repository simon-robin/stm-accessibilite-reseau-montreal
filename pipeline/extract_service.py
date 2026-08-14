"""
Extrait les métriques de SERVICE depuis le GTFS de la STM.

v2 — Corrige un bug de sélection du calendrier : le GTFS de la STM ne définit PAS
un service_id unique partagé par tout le réseau pour "un jour de semaine". Chaque
groupe de lignes (par garage/secteur) a son propre service_id (ex. H56S000S,
H58U000S...), et le métro a les siens (GLOBAUX-01/02/04/05) — une centaine de
service_id actifs en parallèle. Prendre "le service_id le plus chargé" isolé ne
capture qu'UN groupe de lignes (ex. 42 lignes de bus) et fait disparaître tout le
reste, métro compris. La bonne approche : reconstruire, via calendar.txt +
calendar_dates.txt, l'UNION des service_id actifs pour une date réelle donnée, et
choisir la date (parmi les mardis couverts par le calendrier) qui maximise le
volume de voyages — c'est la définition correcte d'un "jour de service chargé".

Usage:
    pip install pandas
    python3 extract_service.py ./gtfs_stm/

Sortie : service_by_stop.csv, service_hourly.csv (faciles à renvoyer)
"""
import sys, os
import pandas as pd

WEEKDAY_COLS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

def to_seconds(t):
    """'25:10:00' -> secondes depuis minuit (GTFS autorise > 24h)."""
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
    """Union des service_id actifs à une date donnée (calendar + exceptions)."""
    date_int = int(date.strftime("%Y%m%d"))
    wd_col = WEEKDAY_COLS[date.weekday()]
    base = cal[(cal["start_date"] <= date_int) & (cal["end_date"] >= date_int) & (cal[wd_col] == 1)]
    active = set(base["service_id"])
    today_ex = cal_dates[cal_dates["date"] == date_int]
    removed = set(today_ex.loc[today_ex["exception_type"] == 2, "service_id"])
    added = set(today_ex.loc[today_ex["exception_type"] == 1, "service_id"])
    return (active - removed) | added

def pick_busiest_weekday(trips, cal, cal_dates):
    """Essaie chaque mardi couvert par le calendrier, garde celui au plus fort volume de voyages."""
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
    trips = pd.read_csv(os.path.join(gtfs_dir, "trips.txt"),
                        usecols=["trip_id", "route_id", "service_id"],
                        dtype=str)
    stop_times = pd.read_csv(os.path.join(gtfs_dir, "stop_times.txt"),
                             usecols=["trip_id", "stop_id", "arrival_time"],
                             dtype={"trip_id": str, "stop_id": str})
    stops = pd.read_csv(os.path.join(gtfs_dir, "stops.txt"),
                        usecols=["stop_id", "stop_code", "stop_name"],
                        dtype={"stop_id": str})

    print(f"  stop_times : {len(stop_times):,}")

    # ===== Gestion du service à fréquence (frequencies.txt) =====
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
            print(f"  frequencies.txt : {len(freq):,} lignes, "
                  f"{len(multiplicateur):,} trip_id à fréquence "
                  f"({sum(multiplicateur.values()):,} départs équivalents)")
        else:
            print("  frequencies.txt présent mais vide.")
    else:
        print("  Pas de frequencies.txt — tous les trips sont à horaire explicite.")

    # ===== Choix du calendrier : UNION des service_id actifs un jour donné =====
    print("\n  Recherche du mardi le plus chargé dans calendar.txt...")
    cal, cal_dates = load_calendar(gtfs_dir)
    best_date, active_ids = pick_busiest_weekday(trips, cal, cal_dates)
    print(f"  Date retenue       : {best_date.date()} ({best_date.strftime('%A')})")
    print(f"  service_id actifs  : {len(active_ids)}")

    st = stop_times.merge(trips, on="trip_id", how="left")
    st["poids"] = st["trip_id"].map(multiplicateur).fillna(1).astype(int)
    st = st[st["service_id"].isin(active_ids)].copy()
    print(f"  -> {len(st):,} lignes stop_times, {int(st['poids'].sum()):,} départs pondérés, "
          f"{st['stop_id'].nunique():,} arrêts desservis")

    n_freq_rows = (st["poids"] > 1).sum()
    if n_freq_rows:
        print(f"  {n_freq_rows:,} lignes stop_times appartiennent à un trip à fréquence "
              f"(poids moyen ×{st.loc[st['poids']>1,'poids'].mean():.1f})")

    # --- Heure (GTFS autorise > 24h)
    st["hour"] = st["arrival_time"].str.split(":").str[0].astype(int) % 24

    POINTE = [7, 8, 9, 16, 17, 18]
    st["pointe"] = st["hour"].isin(POINTE)

    # ===== Agrégation par arrêt — pondérée par 'poids' =====
    agg = st.groupby("stop_id").agg(
        passages=("poids", "sum"),              # <- pondéré, pas un simple count
        nb_lignes_gtfs=("route_id", "nunique"),
        h_min=("hour", "min"),
        h_max=("hour", "max"),
    ).reset_index()

    p = st.groupby(["stop_id", "pointe"])["poids"].sum().unstack(fill_value=0)
    p.columns = ["hors_pointe" if c is False else "pointe" for c in p.columns]
    agg = agg.merge(p.reset_index(), on="stop_id", how="left").fillna(0)

    for c in ["pointe", "hors_pointe"]:
        if c not in agg.columns:
            agg[c] = 0

    agg["amplitude_h"] = agg["h_max"] - agg["h_min"]
    agg = agg.merge(stops, on="stop_id", how="left")

    # --- Distribution horaire globale, pondérée aussi
    hourly = st.groupby("hour")["poids"].sum().reset_index(name="passages")
    hourly.to_csv("service_hourly.csv", index=False)

    cols = ["stop_id", "stop_code", "stop_name", "passages",
            "nb_lignes_gtfs", "pointe", "hors_pointe", "h_min", "h_max", "amplitude_h"]
    agg[cols].to_csv("service_by_stop.csv", index=False)

    print(f"\n✅ service_by_stop.csv  ({os.path.getsize('service_by_stop.csv')/1024:.0f} Ko, {len(agg):,} arrêts)")
    print(f"✅ service_hourly.csv   ({os.path.getsize('service_hourly.csv')/1024:.1f} Ko)")

    print("\n=== APERÇU (pondéré fréquence, calendrier reconstruit) ===")
    print(f"  Passages/jour médian par arrêt : {agg['passages'].median():.0f}")
    print(f"  Arrêt le plus desservi         : {agg['passages'].max():,} passages")
    print(f"  Amplitude horaire médiane      : {agg['amplitude_h'].median():.0f} h")
    print("\n  Distribution horaire :")
    for _, r in hourly.iterrows():
        bar = "█" * int(40 * r["passages"] / hourly["passages"].max())
        print(f"    {int(r['hour']):>2}h {bar} {int(r['passages']):>7,}")

    print("\n👉 Renvoie-moi service_by_stop.csv et service_hourly.csv")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 extract_service.py <dossier_gtfs>")
        sys.exit(1)
    main(sys.argv[1])
