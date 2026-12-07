"""Consulta y recorta una escena por fecha ATL24, sin elegir por desempeno."""
import os,json
from pathlib import Path
from datetime import datetime,timedelta
import requests,numpy as np,pandas as pd,geopandas as gpd,rasterio as rio
from rasterio.windows import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from shapely.geometry import shape
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'resultados/sdb_multifecha';OUT.mkdir(exist_ok=True)
DATES=['2026-04-04','2024-07-07','2023-01-05','2024-12-31']
os.environ['GDAL_DISABLE_READDIR_ON_OPEN']='EMPTY_DIR';os.environ['CPL_VSIL_CURL_ALLOWED_EXTENSIONS']='.tif'
points=gpd.read_file(ROOT/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados')
aoi=gpd.read_file(ROOT/'datos/area_estudio.geojson').to_crs(32618)
allframes=[];counts=[]
for date in DATES:
 dest=OUT/date;dest.mkdir(exist_ok=True);pts=points[points.fecha==date].copy();day=datetime.fromisoformat(date)
 if (dest/'busqueda.json').exists():j=json.loads((dest/'busqueda.json').read_text())
 else:
  interval=(day-timedelta(days=3)).strftime('%Y-%m-%dT00:00:00Z')+'/'+(day+timedelta(days=3)).strftime('%Y-%m-%dT23:59:59Z')
  response=requests.post('https://earth-search.aws.element84.com/v1/search',json={'collections':['sentinel-2-l2a'],'bbox':[-75.95,9.65,-75.6,9.95],'datetime':interval,'limit':100},timeout=90);response.raise_for_status();j=response.json();(dest/'busqueda.json').write_text(json.dumps(j))
 seen=set()
 while any(l.get('rel')=='next' for l in j.get('links',[])):
  link=next(l for l in j['links'] if l.get('rel')=='next');key=json.dumps(link,sort_keys=True)
  if key in seen:raise RuntimeError('Cursor repetido')
  seen.add(key)
  if link.get('method','GET')=='POST':response=requests.post(link['href'],json=link.get('body',{}),timeout=90)
  else:response=requests.get(link['href'],timeout=90)
  response.raise_for_status();page=response.json();j['features'].extend(page.get('features',[]));j['links']=page.get('links',[])
 (dest/'busqueda.json').write_text(json.dumps(j))
 candidates=[];ll=pts.to_crs(4326)
 for f in j['features']:
  n=int(ll.intersects(shape(f['geometry'])).sum())
  if n>=.95*len(pts) and f['properties'].get('earthsearch:boa_offset_applied') is True and all(b in f['assets'] for b in ['blue','green','red','nir','scl']):
   days=abs((datetime.fromisoformat(f['properties']['datetime'].replace('Z','+00:00')).replace(tzinfo=None)-day).total_seconds())/86400
   candidates.append((days,f['properties']['eo:cloud_cover'],f))
 if not candidates:counts.append({'fecha':date,'estado':'sin escena compatible'});continue
 _,_,f=sorted(candidates,key=lambda c:(int(c[0]),c[1],c[0]))[0]
 (dest/'escena.json').write_text(json.dumps(f,indent=2));print(date,f['id'],flush=True)
 with rio.open(f['assets']['blue']['href']) as src:
  w=from_bounds(*aoi.total_bounds,src.transform).round_offsets().round_lengths();trans=src.window_transform(w);profile=src.profile.copy();profile.update(width=int(w.width),height=int(w.height),transform=trans,count=1,compress='deflate')
 for b in ['blue','green','red','nir','scl']:
  path=dest/f'{b}.tif'
  if path.exists():continue
  # Reutilizar el recorte de la primera prueba si coincide exactamente la escena.
  existing=ROOT/'resultados/sdb'
  if (existing/'escena.json').exists() and json.loads((existing/'escena.json').read_text())['id']==f['id']:
   import shutil;shutil.copy2(existing/f'{b}.tif',path);continue
  with rio.open(f['assets'][b]['href']) as src:
   with WarpedVRT(src,crs=32618,transform=trans,width=int(w.width),height=int(w.height),resampling=Resampling.nearest) as vrt:ar=vrt.read(1)
  pp=profile.copy();pp.update(dtype=ar.dtype,nodata=0)
  with rio.open(path,'w',**pp) as dst:dst.write(ar,1)
  print(' ',b,flush=True)
 with rio.open(dest/'blue.tif') as src:trans=src.transform;sh=(src.height,src.width)
 arr=np.stack([rio.open(dest/f'{b}.tif').read(1) for b in ['blue','green','red','nir']]).astype('float32')*.0001
 scl=rio.open(dest/'scl.tif').read(1);inside=geometry_mask(aoi.geometry,sh,trans,invert=True)
 valid=inside&(scl==6)&(arr[1]>arr[3])&np.all(arr>0,axis=0)&np.all(arr<1,axis=0)&(arr[0]>.0011)&(arr[1]>.0011)
 rows,cols=rio.transform.rowcol(trans,pts.geometry.x,pts.geometry.y);pts['row']=rows;pts['col']=cols
 pts=pts[(pts.row>=0)&(pts.row<sh[0])&(pts.col>=0)&(pts.col<sh[1])].copy();pts=pts[valid[pts.row,pts.col]].copy();nw=len(pts);pts=pts[pts.profundidad_m.between(.5,20)]
 df=pts.groupby(['row','col']).agg(depth=('profundidad_m','median'),n=('profundidad_m','size')).reset_index()
 df['x'],df['y']=rio.transform.xy(trans,df.row,df.col)
 for i,b in enumerate(['blue','green','red','nir']):df[b]=arr[i,df.row,df.col]
 df['ratio']=np.log(1000*df.blue)/np.log(1000*df.green);df['ndwi']=(df.green-df.nir)/(df.green+df.nir);df['fecha']=date;df['escena']=f['id'];df['fecha_s2']=f['properties']['datetime']
 df.to_csv(dest/'muestras.csv',index=False);allframes.append(df)
 counts.append({'fecha':date,'escena':f['id'],'fotones_iniciales':len(ll),'fotones_agua':nw,'fotones_rango':len(pts),'pixeles':len(df),'estado':'incluida' if len(df)>=50 else 'insuficiente'})
 pd.DataFrame(counts).to_csv(OUT/'conteos.csv',index=False);pd.concat(allframes).to_csv(OUT/'muestras_todas.csv',index=False)
 print(counts[-1],flush=True)
