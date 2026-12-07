"""Prepara escenas en el area de estudio y genera el analisis continuo SDB."""
import os,json,subprocess,sys
from pathlib import Path
from datetime import datetime,timedelta
import requests,numpy as np,pandas as pd,geopandas as gpd,rasterio as rio
from rasterio.windows import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from shapely.geometry import shape
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'resultados/sdb_cobertura';OUT.mkdir(exist_ok=True)
DATES=json.loads((ROOT/'datos/fechas_sdb_cierre.json').read_text())
os.environ['GDAL_DISABLE_READDIR_ON_OPEN']='EMPTY_DIR';os.environ['CPL_VSIL_CURL_ALLOWED_EXTENSIONS']='.tif'
points=gpd.read_file(ROOT/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados')
aoi=gpd.read_file(ROOT/'datos/area_estudio.geojson').to_crs(32618)
allframes=[];counts=[]
for date in DATES:
 dest=OUT/date;dest.mkdir(exist_ok=True);pts=points[points.fecha==date].copy();ll=pts.to_crs(4326)
 if not (dest/'escena_elegida.json').exists():continue
 f=json.loads((dest/'escena_elegida.json').read_text())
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
if not allframes:raise RuntimeError('No se generaron muestras para el analisis continuo.')
print('Generando predicciones continuas para la ventana del area de estudio...',flush=True)
subprocess.run([sys.executable,str(ROOT/'scripts/modelar_sdb_cobertura.py')],cwd=ROOT,check=True)
