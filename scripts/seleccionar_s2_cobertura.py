"""Seleccion por calidad local, nunca por profundidad ni error del modelo."""
from pathlib import Path
from datetime import datetime,timedelta
import os,json
import requests,numpy as np,pandas as pd,geopandas as gpd,rasterio as rio
from rasterio.vrt import WarpedVRT
from rasterio.transform import from_origin,rowcol
from rasterio.features import geometry_mask
from rasterio.enums import Resampling
from shapely.geometry import shape
R=Path(__file__).resolve().parents[1];O=R/'resultados/sdb_cobertura';O.mkdir(exist_ok=True)
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_TIMEOUT='40',GDAL_HTTP_CONNECTTIMEOUT='15')
aoi=gpd.read_file(R/'datos/area_estudio.geojson').to_crs(32618);pts=gpd.read_file(R/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados')
l,b,r,t=aoi.total_bounds;tr=from_origin(np.floor(l/100)*100,np.ceil(t/100)*100,100,100);w=int(np.ceil((r-tr.c)/100));h=int(np.ceil((tr.f-b)/100));inside=geometry_mask(aoi.geometry,(h,w),tr,invert=True)
records=[]
for date in json.loads((R/'datos/fechas_sdb_cierre.json').read_text()):
 dest=O/date;dest.mkdir(exist_ok=True);day=datetime.fromisoformat(date);p=pts[pts.fecha==date];ll=p.to_crs(4326);pr,pc=rowcol(tr,p.geometry.x,p.geometry.y);unique=np.unique(np.column_stack([pr,pc]),axis=0);pr,pc=unique.T
 cache=dest/'busqueda_15dias.json'
 if cache.exists():j=json.loads(cache.read_text())
 else:
  body={'collections':['sentinel-2-l2a'],'bbox':[-75.95,9.65,-75.6,9.95],'datetime':(day-timedelta(days=15)).strftime('%Y-%m-%dT00:00:00Z')+'/'+(day+timedelta(days=15)).strftime('%Y-%m-%dT23:59:59Z'),'limit':100}
  res=requests.post('https://earth-search.aws.element84.com/v1/search',json=body,timeout=60);res.raise_for_status();j=res.json();seen=set()
  while any(x.get('rel')=='next' for x in j.get('links',[])):
   nxt=next(x for x in j['links'] if x.get('rel')=='next');key=json.dumps(nxt,sort_keys=True)
   if key in seen:raise RuntimeError('Cursor repetido')
   seen.add(key);res=requests.request(nxt.get('method','GET'),nxt['href'],json=nxt.get('body') if nxt.get('method')=='POST' else None,timeout=60);res.raise_for_status();pg=res.json();j['features']+=pg.get('features',[]);j['links']=pg.get('links',[])
  cache.write_text(json.dumps(j))
 candidates=[]
 for f in j['features']:
  if f['properties'].get('earthsearch:boa_offset_applied') is not True or not all(x in f['assets'] for x in ['blue','green','red','nir','scl']):continue
  if ll.intersects(shape(f['geometry'])).mean()<.95:continue
  sf=dest/(f['id']+'_scl100.npy')
  try:
   if sf.exists():arr=np.load(sf)
   else:
    with rio.open(f['assets']['scl']['href']) as src:
     with WarpedVRT(src,crs=32618,transform=tr,width=w,height=h,resampling=Resampling.nearest) as vrt:arr=vrt.read(1)
    np.save(sf,arr)
   water=float((arr[pr,pc]==6).mean());clear=float(np.isin(arr[inside],[4,5,6,7]).mean());cloud=float(np.isin(arr[inside],[3,8,9,10]).mean());days=abs((datetime.fromisoformat(f['properties']['datetime'].replace('Z','+00:00')).date()-day.date()).days)
   score=.5*water+.5*clear;row=dict(fecha_atl24=date,escena=f['id'],fecha_s2=f['properties']['datetime'],dias=days,agua_en_celdas_muestras=water,area_despejada=clear,nubes_sombras=cloud,puntuacion=score);records.append(row);candidates.append((score,-days,f,row))
   print(date,f['id'],'agua',round(water,3),'despejado',round(clear,3),flush=True)
  except Exception as e:records.append(dict(fecha_atl24=date,escena=f['id'],error=str(e)));print('Error candidato',f['id'],str(e)[:100],flush=True)
 if not candidates:
  print('Sin candidatos',date,flush=True);continue
 top=max(x[0] for x in candidates);best=sorted([x for x in candidates if x[0]>=top-.005],key=lambda x:(x[1],x[0]),reverse=True)[0];(dest/'escena_elegida.json').write_text(json.dumps(best[2],indent=2));(dest/'seleccion.json').write_text(json.dumps(best[3],indent=2));print('ELEGIDA',best[3],flush=True)
 pd.DataFrame(records).to_csv(O/'auditoria_seleccion.csv',index=False)

