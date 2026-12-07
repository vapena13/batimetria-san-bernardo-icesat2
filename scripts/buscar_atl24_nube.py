"""Inventario CMR y extracción ATL24 con SlideRule; originales intactos.

python scripts/buscar_atl24_nube.py
python scripts/buscar_atl24_nube.py --extraer --limite 1
python scripts/buscar_atl24_nube.py --extraer --limite 0
La extracción inicia el flujo de autenticación de SlideRule en el navegador.
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
import earthaccess
import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def nombre_archivo(value):
    """Extraer nombre HDF5 sin alterar adquisición ni versión del producto."""
    from urllib.parse import unquote, urlsplit
    leaf = unquote(urlsplit(value).path).rsplit('/', 1)[-1]
    match = re.fullmatch(r'(ATL24_\d{14}_\d{8}_\d{3}_\d{2}_\d{3}_\d{2}\.h5)(?:_[A-Za-z0-9]+)?', leaf)
    if not match:
        raise ValueError(f'Identificador ATL24 no reconocido: {leaf}')
    return match.group(1)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inicio', default='2018-10-14')
    p.add_argument('--fin', default='2026-12-01')
    p.add_argument('--extraer', action='store_true')
    p.add_argument('--diagnostico', action='store_true', help='Comparar catálogos sin extraer fotones')
    p.add_argument('--limite', type=int, default=1, help='0: todas; 1: prueba conocida primero')
    args = p.parse_args()
    if args.limite < 0:
        p.error('limite debe ser >= 0')
    cfg = json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
    aoi = gpd.read_file(ROOT/cfg['aoi']).to_crs(4326).geometry.union_all()
    query = dict(short_name='ATL24', version='003', bounding_box=tuple(cfg['ventana']),
                 temporal=(args.inicio,args.fin), count=-1)
    signature = hashlib.sha256((json.dumps(query,sort_keys=True)+aoi.wkt).encode()).hexdigest()[:12]
    out = ROOT/'resultados_nube'/signature
    out.mkdir(parents=True, exist_ok=True)
    hits = earthaccess.search_data(**query)
    records = []
    for hit in hits:
        umm = hit['umm']
        records.append({'archivo':nombre_archivo(umm['GranuleUR']),
                        'granule_ur':umm['GranuleUR'],
                        'concept_id':hit['meta']['concept-id'],
                        'tiempo':umm.get('TemporalExtent',{}),
                        'enlaces':hit.data_links()})
    (out/'catalogo.json').write_text(json.dumps(records,indent=2,ensure_ascii=False),encoding='utf-8')
    pd.DataFrame([{'archivo':r['archivo'],'concept_id':r['concept_id']} for r in records]).to_csv(out/'catalogo.csv',index=False)
    manifest = {'consulta':query,'fecha_utc':datetime.now(timezone.utc).isoformat(),
                'candidatos':len(records),'estado':'inventario; extracción pendiente',
                'aoi_sha256':hashlib.sha256(aoi.wkb).hexdigest()}
    def save():
        (out/'consulta.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
    save()
    print(f'{len(records)} archivos candidatos V003. Inventario: {out}',flush=True)
    if not (args.extraer or args.diagnostico):
        return
    from sliderule import sliderule, earthdata
    # Autenticación oficial interactiva. No solicitar ni guardar tokens en el cuaderno.
    sliderule.init(rethrow=True)
    w,s,e,n = cfg['ventana']
    poly = [{'lon':x,'lat':y} for x,y in [(w,s),(e,s),(e,n),(w,n),(w,s)]]
    # AMS puede ofrecer otra versión: comparar nombres exactos con el catálogo NASA.
    available = earthdata.ams(short_name='ATL24',polygon=poly,
        time_start=args.inicio+'T00:00:00Z',time_end=args.fin+'T23:59:59Z')
    if not isinstance(available,list) or not all(isinstance(x,str) for x in available):
        raise RuntimeError('Formato AMS inesperado: revisar antes de extraer.')
    (out/'catalogo_ams.json').write_text(json.dumps(available,indent=2),encoding='utf-8')
    normalized_ams = {nombre_archivo(value) for value in available}
    names = {r['archivo'] for r in records}
    resources = sorted(names.intersection(normalized_ams))
    known = cfg['archivos'][0]
    resources.sort(key=lambda x:(x!=known,x))
    manifest['compatibles_ams'] = len(resources)
    manifest['no_disponibles_ams'] = sorted(names-set(resources))
    manifest['total_ams'] = len(available)
    print(f'Coincidencias CMR/AMS V003: {len(resources)} de {len(names)}', flush=True)
    save()
    if not resources:
        raise RuntimeError('No hay archivos V003 coincidentes tras normalizar nombres. Revisar catalogo_ams.json y consulta.json; no mezclar versiones.')
    if args.diagnostico:
        return
    if args.limite:
        resources = resources[:args.limite]
    journal = []
    for resource in resources:
        stem = Path(resource).stem
        if not re.fullmatch(r'ATL24_[A-Za-z0-9_]+',stem):
            raise ValueError('Nombre de recurso inesperado')
        folder = out/stem
        folder.mkdir(exist_ok=True)
        marker = folder/'completo.json'
        if marker.exists():
            journal.append(json.loads(marker.read_text(encoding='utf-8')))
            continue
        try:
            parms = {'poly':poly,
                     'atl24':{'class_ph':[40], 'compact':False,
                              'anc_fields':['index_ph']},
                     # Rutas POSIX para evitar escapes inválidos en metadatos JSON.
                     'output':{'path':(out/('sr_'+hashlib.sha256(resource.encode()).hexdigest()[:12]+'.parquet')).resolve().as_posix(),
                               'format':'geoparquet', 'open_on_complete':True}}
            frame = sliderule.run('atl24x',parms,resources=[resource])
            if frame is None:
                raise RuntimeError('Respuesta nula: no equivale a cero observaciones.')
            if frame.empty:
                row = {'archivo':resource,'estado':'sin_retornos','n':0}
            else:
                frame.to_parquet(folder/'respuesta.parquet')
                required = {'class_ph','confidence','quality_ph','index_ph','gt','ortho_h','surface_h','sigma_tvu','sigma_thu'}
                missing = required-set(frame.columns)
                if missing:
                    raise RuntimeError(f'Esquema incompatible: faltan {sorted(missing)}. Respuesta conservada.')
                if frame.crs is None:
                    raise RuntimeError('Respuesta sin CRS: no asignar uno por suposición.')
                frame = frame.to_crs(4326)
                frame = frame.loc[frame.geometry.intersects(aoi)].copy()
                frame['profundidad_m'] = frame.surface_h-frame.ortho_h
                finite = np.isfinite(frame[['confidence','ortho_h','surface_h','sigma_tvu','sigma_thu','profundidad_m']]).all(axis=1)
                valid = finite & (frame.class_ph==40) & (frame.quality_ph==0) & frame.confidence.between(0,1) & (frame.sigma_tvu>=0) & (frame.sigma_thu>=0) & (frame.profundidad_m>0)
                frame = frame.loc[valid].drop_duplicates(['gt','index_ph']).copy()
                frame['archivo'] = resource
                frame.to_parquet(folder/'fondo_control_basico.parquet')
                selected = frame.loc[frame.confidence>=cfg['confianza_principal']].copy()
                selected.to_parquet(folder/'fondo_confianza_090.parquet')
                row = {'archivo':resource,'estado':'extraido_pendiente_comparacion_local',
                       'n_basico':len(frame),'n':len(selected), 'crs':str(frame.crs)}
            marker.write_text(json.dumps(row,indent=2),encoding='utf-8')
            journal.append(row)
        except Exception as exc:
            journal.append({'archivo':resource,'estado':'error','error':str(exc)})
        pd.DataFrame(journal).to_csv(out/'balance_extraccion.csv',index=False)
        print(journal[-1],flush=True)
    manifest['estado'] = 'extracción ejecutada; revisar balance y compatibilidad antes de integrar'
    save()

if __name__=='__main__':
    main()
