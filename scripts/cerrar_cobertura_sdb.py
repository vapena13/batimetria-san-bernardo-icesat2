from pathlib import Path
import json
import numpy as np,pandas as pd,geopandas as gpd,rasterio as rio,joblib
from rasterio.features import geometry_mask
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1');O=R/'resultados/sdb_cobertura'
old=pd.read_csv(R/'resultados/sdb_despejado/muestras_todas.csv');new=pd.read_csv(O/'muestras_todas.csv');sz=new.groupby('fecha').size();new=new[new.fecha.isin(sz[sz>=50].index)]
def cells(df,size=250):return set(zip((df.x//size).astype(int),(df.y//size).astype(int)))
before,after=cells(old),cells(new);records=[]
for cx,cy in sorted(before|after):records.append(dict(x=(cx+.5)*250,y=(cy+.5)*250,antes=int((cx,cy) in before),ahora=int((cx,cy) in after)))
g=gpd.GeoDataFrame(records,geometry=gpd.points_from_xy([x['x'] for x in records],[x['y'] for x in records]),crs=32618);g.to_file(O/'cobertura_muestras.gpkg',layer='celdas_250m',driver='GPKG')
report={'fechas_antes':int(old.fecha.nunique()),'fechas_ahora':int(new.fecha.nunique()),'escenas_distintas':int(new.escena.nunique()),'muestras_antes':len(old),'muestras_ahora':len(new),'celdas_antes':len(before),'celdas_ahora':len(after),'celdas_nuevas':len(after-before),'porcentaje_incremento_celdas':100*(len(after)/len(before)-1)}
aoi=gpd.read_file(R/'datos/area_estudio.geojson').to_crs(32618)
fig,axes=plt.subplots(1,2,figsize=(10,6),layout='constrained')
for ax,c,title in zip(axes,[before,after],['Antes: cuatro fechas','Ampliación por cobertura']):
 aoi.boundary.plot(ax=ax,color='#aaa',linewidth=.6);ax.scatter([(x+.5)*250 for x,y in c],[(y+.5)*250 for x,y in c],marker='s',s=7,color='#147d92');ax.set_title(f'{title}\n{len(c)} celdas con muestras ópticas válidas');ax.set_xlabel('Este UTM 18N (m)');ax.set_ylabel('Norte (m)');ax.tick_params(labelsize=7)
fig.savefig(O/'cobertura_antes_despues.png',dpi=180);plt.close(fig)
# Aplicar el modelo multifecha a una sola imagen, sin mezclar superficies raster.
base=O/'2026-04-04';models=joblib.load(O/'modelos.joblib')
with rio.open(base/'blue.tif') as src:profile=src.profile.copy();tr=src.transform;sh=(src.height,src.width)
arr=np.stack([rio.open(base/f'{b}.tif').read(1) for b in ['blue','green','red','nir']]).astype('float32')*.0001;scl=rio.open(base/'scl.tif').read(1)
valid=geometry_mask(aoi.geometry,sh,tr,invert=True)&(scl==6)&(arr[1]>arr[3])&np.all(arr>0,axis=0)&np.all(arr<1,axis=0)&(arr[0]>.0011)&(arr[1]>.0011)
rr,cc=np.where(valid);v=arr[:,rr,cc].T;X=np.column_stack([v,np.log(1000*v[:,0])/np.log(1000*v[:,1]),(v[:,1]-v[:,3])/(v[:,1]+v[:,3])]);train=new[['blue','green','red','nir','ratio','ndwi']].to_numpy()
gx,gy=rio.transform.xy(tr,rr,cc);distance,_=cKDTree(new[['x','y']]).query(np.column_stack([gx,gy]));support=(distance<=500)&np.all((X>=train.min(0))&(X<=train.max(0)),axis=1)
profile.update(dtype='float32',nodata=-9999,compress='deflate',count=1);extent=[tr.c,tr.c+sh[1]*10,tr.f-sh[0]*10,tr.f]
fig,axes=plt.subplots(1,2,figsize=(11,6),layout='constrained')
for ax,(key,model) in zip(axes,models.items()):
 out=np.full(sh,-9999,dtype='float32');pv=model.predict(X[support] if key=='rf' else X[support,4:5]);ok=(pv>=.5)&(pv<=20);out[rr[support][ok],cc[support][ok]]=pv[ok]
 with rio.open(O/f'profundidad_20260331_{key}.tif','w',**profile) as dst:dst.write(out,1)
 im=ax.imshow(np.ma.masked_equal(out,-9999),extent=extent,cmap='viridis_r',vmin=.5,vmax=20);ax.set_title('Random Forest' if key=='rf' else 'Razón azul-verde');ax.set_xlabel('Este UTM 18N (m)');ax.set_ylabel('Norte (m)');ax.tick_params(labelsize=7);report['mapa_'+key+'_km2']=float(ok.sum()*.0001)
fig.colorbar(im,ax=axes.ravel().tolist(),label='Profundidad estimada (m)',shrink=.75);fig.suptitle('Sentinel-2: 31 marzo 2026 · calibración multifecha\nDominio restringido: agua, rango espectral y ≤500 m de muestras históricas');fig.savefig(O/'profundidad_referencia.png',dpi=180);plt.close(fig)
report['interpretacion']='Mapa de una imagen con calibración multifecha; supone estabilidad local del fondo, no levantamiento simultáneo ni mosaico de profundidades de distintos días.'
(O/'cierre.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8');print(report)
