"""Prépare les fichiers BD RTM allégés pour la carte web.

Entrées : GeoJSON BD RTM (EPSG:4326). Sorties dans OUT :
  rtm/evenements.json        : tous les événements, attributs essentiels (vue d'ensemble)
  rtm/ev_<dept>.json         : détails textuels des événements, chargés au clic
  rtm/sites_<dept>.geojson   : sites (hors « territoire communal »), simplifiés
  rtm/ouvrages_<dept>.geojson
  rtm/dispositifs_<dept>.geojson
  rtm/index.json             : emprise de chaque département + effectifs
"""
import json, sys, os, collections
from shapely.geometry import shape, mapping
from shapely import set_precision

SRC, OUT = sys.argv[1], sys.argv[2]
F = {
    'ev': 'bdrtm_1225591949018019798.geojson',
    'si': 'bdrtm_4577118712363556248.geojson',
    'ou': 'bdrtm_-1705486518836006013.geojson',
    'di': '01253ed2-bdrtm_-2465258118578135071.geojson',
}
os.makedirs(os.path.join(OUT, 'rtm'), exist_ok=True)
bbox = collections.defaultdict(lambda: [999, 999, -999, -999])
counts = collections.defaultdict(collections.Counter)


def grow(dept, g):
    b = bbox[dept]
    x0, y0, x1, y1 = g.bounds
    b[0], b[1], b[2], b[3] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)


def rnd(c, n=5):
    if isinstance(c, (int, float)):
        return round(c, n)
    return [rnd(x, n) for x in c]


def dump(path, obj):
    with open(os.path.join(OUT, 'rtm', path), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def clean(v):
    if v is None:
        return None
    v = str(v).strip()
    return v or None


# ---------- Événements ----------
ev = json.load(open(os.path.join(SRC, F['ev'])))['features']
rows, detail = [], collections.defaultdict(dict)
for f in ev:
    p = f['properties']
    x, y = f['geometry']['coordinates']
    dept = p['ev_dept']
    grow(dept, shape(f['geometry']))
    counts[dept]['ev'] += 1
    an = clean(p['an_evt'])
    an = int(an) if an and an.isdigit() and 1000 <= int(an) <= 2100 else None
    i = clean(p['ev_intensi'])
    # [lon, lat, code, phénomène, intensité (0 = non évaluée), année, mois, jour, victimes, localisé, nom du site, dept]
    rows.append([round(x, 5), round(y, 5), p['ev_code'], p['ev_pheno'], int(i) if i and i.isdigit() else 0,
                 an, int(p['mois_evt']) if (clean(p['mois_evt']) or '').isdigit() else None,
                 int(p['jour_evt']) if (clean(p['jour_evt']) or '').isdigit() else None,
                 1 if p['victimes'] == 'O' else 0, 1 if p['ev_cartogr'] == 'O' else 0,
                 clean(p['si_nom']), dept, p['si_code']])
    detail[dept][p['ev_code']] = {k: v for k, v in {
        'nature': clean(p['ev_nature']), 'causes': clean(p['ev_causes']), 'duree': clean(p['ev_duree']),
        'depart': clean(p['ev_zone_de']), 'arrivee': clean(p['ev_zone_ar']), 'communes': clean(p['ev_liste_c']),
    }.items() if v}
dump('evenements.json', rows)
for d, v in detail.items():
    dump(f'ev_{d}.json', v)
print('événements', len(rows))


# ---------- Couches surfaciques ----------
def poly_layer(key, prefix, deptk, keep, tol, skip=None, point_if=None):
    feats = json.load(open(os.path.join(SRC, F[key])))['features']
    out = collections.defaultdict(list)
    for f in feats:
        p = f['properties']
        if skip and skip(p):
            continue
        g = shape(f['geometry'])
        if not g.is_valid:
            g = g.buffer(0)
        if point_if and point_if(p):
            g = g.representative_point() if g.geom_type != 'Point' else g
        else:
            g2 = g.simplify(tol, preserve_topology=True)
            g = g2 if not g2.is_empty else g
        dept = p[deptk]
        grow(dept, g)
        counts[dept][prefix] += 1
        gj = mapping(g)
        out[dept].append({'type': 'Feature',
                          'geometry': {'type': gj['type'], 'coordinates': rnd(json.loads(json.dumps(gj['coordinates'])))},
                          'properties': {k2: clean(p[k1]) if isinstance(p[k1], str) else p[k1] for k1, k2 in keep.items()}})
    tot = 0
    for d, fs in out.items():
        dump(f'{prefix}_{d}.geojson', {'type': 'FeatureCollection', 'features': fs})
        tot += os.path.getsize(os.path.join(OUT, 'rtm', f'{prefix}_{d}.geojson'))
    print(prefix, sum(len(v) for v in out.values()), f'{tot/1e6:.1f} Mo')


poly_layer('si', 'sites', 'si_dept',
           {'si_code': 'code', 'nom_site': 'nom', 'si_pheno': 'pheno', 'communes': 'communes',
            'caracteris': 'caracteristiques', 'nb_evts': 'nb_evts'},
           tol=0.00006, skip=lambda p: p['terr_commu'] == 'O')
poly_layer('ou', 'ouvrages', 'ou_dept',
           {'code': 'code', 'ou_nom': 'nom', 'ou_phen': 'pheno', 'ou_classe': 'classe', 'ou_type': 'type',
            'ou_annee_r': 'annee', 'ou_materia': 'materiaux', 'ou_importa': 'importance', 'ou_foncier': 'foncier',
            'ou_place': 'emplacement', 'di_code': 'dispositif', 'si_code': 'site'},
           tol=0.00001, point_if=lambda p: p['geometrie'] == 'P')
poly_layer('di', 'dispositifs', 'di_dept',
           {'code': 'code', 'di_nom': 'nom', 'di_pheno': 'pheno', 'di_classe': 'classe', 'di_vocatio': 'vocation',
            'si_code': 'site'},
           tol=0.00002, point_if=lambda p: p['geometrie'] == 'P')

dump('index.json', {d: {'bbox': [round(v, 4) for v in bbox[d]], 'n': dict(counts[d])} for d in sorted(bbox)})
print('départements', sorted(bbox))
