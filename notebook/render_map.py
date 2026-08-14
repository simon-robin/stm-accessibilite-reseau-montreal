"""Exécute les cellules du notebook pour produire des PNG de contrôle visuel.

On n'a pas stop_times.txt (trop gros) dans ce bac à sable : les cellules qui
en dépendent (chargement GTFS_DIR live + reconstruction du calendrier) sont
remplacées par un chargement des CSV déjà extraits (service_by_stop.csv,
service_hourly.csv), qui contiennent exactement le même résultat -- calculé
avec la même logique corrigée, sur la machine de l'utilisateur.
"""
import json, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

nb = json.load(open('Accessibilite_reseau_STM.ipynb', encoding='utf-8'))
cc = [c for c in nb['cells'] if c['cell_type'] == 'code']
ns = {}
counter = {'n': 0}
def save():
    counter['n'] += 1
    plt.savefig('nb_fig_%d.png' % counter['n'], bbox_inches='tight', facecolor='#15171b', dpi=110)
    plt.close()
ns['save'] = save

# Cellules à ignorer (magic IPython, non exécutable hors notebook) ou à remplacer.
SKIP = {0}  # %pip install
REPLACE = {
    11: None,  # chargement trips/stop_times/poids -- remplacé ci-dessous
    12: None,  # reconstruction du calendrier -- remplacé ci-dessous
    14: """
import pandas as pd
sbs = pd.read_csv('service_by_stop.csv')
service = sbs[['stop_code', 'passages', 'h_min', 'h_max']].copy()
service['stop_code'] = pd.to_numeric(service['stop_code'], errors='coerce')
service = service.groupby('stop_code', as_index=False).agg(
    passages=('passages', 'sum'), h_min=('h_min', 'min'), h_max=('h_max', 'max'))

a = arrets.copy()
a['stop_code'] = pd.to_numeric(a['stop_code'], errors='coerce')

croise = a.merge(service[['stop_code', 'passages', 'h_min', 'h_max']],
                 on='stop_code', how='inner')
croise['amplitude'] = croise['h_max'] - croise['h_min']

print(f'{len(croise):,} arrêts appariés entre SIG et GTFS')
print(f"Taux d'appariement : {100*len(croise)/len(arrets):.1f} %")
""",
}
# Cellule 13 (graphique horaire) : remplace 'st.groupby(...)' par une lecture directe du CSV
REPLACE[13] = """
import pandas as pd
horaire = pd.read_csv('service_hourly.csv').set_index('hour')['passages']

fig, ax = plt.subplots(figsize=(10, 3.4))
ax.fill_between(horaire.index, horaire.values, color=ACC, alpha=.25)
ax.plot(horaire.index, horaire.values, color=ACC, linewidth=2)

for h in [7, 8, 16, 17]:
    if h in horaire.index:
        ax.axvline(h, color='#333841', linewidth=1, linestyle='--', zorder=0)

ax.set_xlabel("Heure de la journée"); ax.set_ylabel('Passages (pondérés)')
ax.set_title('La respiration du réseau sur 24 heures', loc='left', pad=14, fontsize=12)
ax.spines[['top', 'right']].set_visible(False)
ax.grid(True, alpha=.2); ax.set_axisbelow(True)
ax.set_xticks(range(0, 24, 2))
plt.tight_layout(); save()
"""

for i in range(len(cc)):
    if i in SKIP:
        continue
    if i in REPLACE and REPLACE[i] is not None:
        src = REPLACE[i]
    elif i in REPLACE:
        continue
    else:
        src = ''.join(cc[i]['source']).replace("'./stm_sig/'", "'stm_sig/'")
        src = src.replace('plt.show()', 'save()')
    exec(compile(src, '<c%d>' % i, 'exec'), ns)
print("OK — figures:", counter['n'])
