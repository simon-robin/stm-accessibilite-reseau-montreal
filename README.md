# Accessibilité du réseau de transport de Montréal (STM)

Analyse indépendante croisant les données ouvertes **SIG** et **GTFS** de la Société de transport de
Montréal : où sont les manques d'accessibilité en fauteuil roulant, et sont-ils aussi les arrêts les
moins bien desservis ?

**TL;DR (EN):** An independent analysis crossing STM's (Montreal transit) open GIS and GTFS data —
wheelchair accessibility per stop/line, geographic gaps, and whether under-accessible stops are also
under-served. Ships a reproducible Jupyter notebook and a self-contained interactive map with an hourly
service heatmap. See [`carte/reseau_stm.html`](carte/reseau_stm.html) and
[`notebook/Accessibilite_reseau_STM.ipynb`](notebook/Accessibilite_reseau_STM.ipynb).

## Aperçu

| Vue | |
|---|---|
| Accessibilité, tracés officiels colorés | ![carte accessibilité](screenshots/shot_map.png) |
| Filtre métro seul (plan schématique) | ![métro seul](screenshots/shot_metro_only.png) |
| Heatmap horaire — pointe du matin (7h) | ![heatmap 7h](screenshots/shot_horaire_7h.png) |
| Heatmap horaire — creux de nuit (3h) | ![heatmap 3h](screenshots/shot_horaire_3h.png) |

## Ce que ça montre

- **90,8 %** des 8 629 arrêts sont accessibles en fauteuil roulant — mais le **métro plafonne à 41,4 %**,
  contre 92,6 % pour le bus. Le mode le plus rapide et le plus structurant du réseau est aussi le plus fermé.
- Une fracture géographique nette : l'extrême ouest de l'île décroche à 79,3 % d'accessibilité, contre
  90-96 % ailleurs.
- Croisée avec le niveau de service réel (départs pondérés par arrêt, GTFS), l'exposition des passagers à
  un arrêt non accessible reste proportionnelle à leur part dans le réseau (~9 %) — le déficit touche
  large plutôt que de se concentrer sur les arrêts les plus fréquentés.
- Une carte interactive : accessibilité / abribus / correspondances / **heatmap horaire du service**
  (0-23h, lecture automatique), avec filtre **Tout / Bus / Métro** et tracés officiels de chaque ligne
  dans leurs vraies couleurs STM.

## Un vrai piège méthodologique, documenté dans le notebook

Le GTFS de la STM ne définit pas un `service_id` unique partagé par tout le réseau pour « un jour de
semaine ». Chaque groupe de lignes de bus (par garage/secteur) a le sien, et le métro a les siens aussi
— près d'une centaine de `service_id` actifs **en parallèle** un jour donné. Prendre le plus chargé
isolément ne capture qu'un seul groupe de lignes et fait disparaître le reste, métro compris (première
extraction : 2 202 arrêts sur 8 880, **zéro** station de métro). La correction : reconstruire, via
`calendar.txt` + `calendar_dates.txt`, l'union des `service_id` réellement actifs à une date donnée, et
choisir cette date pour qu'elle maximise le volume de service — la bonne définition d'un « jour de
service chargé ». Détail dans `pipeline/extract_service.py` et la section 7 du notebook.

## Structure du dépôt

```
notebook/     Notebook Jupyter reproductible (accessibilité SIG × service GTFS) + script générateur
carte/        Carte interactive autonome (reseau_stm.html) + sources (HTML/JS) et script d'assemblage
pipeline/     Scripts de traitement : SIG → JSON, GTFS shapes → tracés colorés, service → CSV/JSON
data/         Sorties dérivées (petites) utilisées par la carte et le notebook
screenshots/  Captures d'écran pour ce README
```

## Sources de données (non incluses — trop volumineuses / à télécharger à part)

- **SIG** (arrêts, tracés de lignes, accessibilité, abribus) et **GTFS** (horaires, calendrier) : données
  ouvertes de la Société de transport de Montréal, sous leurs conditions d'utilisation —
  [donneesouvertes.stm.info](https://www.stm.info/fr/a-propos/developpeurs)
- `stop_times.txt` (GTFS) fait ~5 millions de lignes et n'est pas versionné ici. `pipeline/extract_service.py`
  et `pipeline/extract_temporal.py` le lisent localement et ne produisent en sortie que des résumés agrégés
  (`data/service_by_stop.csv`, `data/service_hourly.csv`, `data/temporal_data.json`) — c'est ce qui est versionné.

## Reproduire

```bash
pip install pandas matplotlib pyshp pyproj
python3 pipeline/extract_service.py  /chemin/vers/gtfs_stm/
python3 pipeline/extract_temporal.py /chemin/vers/gtfs_stm/
python3 pipeline/process_sig.py        # nécessite les shapefiles SIG (stm_arrets_sig, stm_lignes_sig)
python3 pipeline/process_shapes.py     # nécessite shapes.txt / trips.txt / routes.txt du GTFS
python3 pipeline/process_temporal.py
python3 pipeline/prep_web.py
python3 carte/assemble.py
python3 notebook/build_notebook.py
```

## Limites assumées

Les attributs d'accessibilité et d'abribus sont **déclaratifs** — ils décrivent l'équipement enregistré
dans la base, pas son état un mardi matin de février. C'est le sujet de la dernière section du notebook :
l'écart entre accessibilité théorique et accessibilité vécue est invisible dans ces fichiers.

## Stack

Python (pandas, pyshp, pyproj) pour le traitement · HTML/Canvas/JS vanilla pour la carte (pas de
dépendance externe, fonctionne en ouvrant le fichier) · Jupyter pour l'analyse reproductible.
