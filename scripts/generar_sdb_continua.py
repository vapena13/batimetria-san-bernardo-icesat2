from pathlib import Path
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio as rio
from rasterio.features import geometry_mask
from scipy.spatial import cKDTree
import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

R=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1')
O=R/'resultados/sdb_cobertura'; B=O/'2026-04-04'
df=pd.read_csv(O/'muestras_todas.csv'); sizes=df.groupby('fecha').size()
df=df[df.fecha.isin(sizes[sizes>=50].index)]
models=joblib.load(O/'modelos.joblib')
with rio.open(B/'blue.tif') as src:
    profile=src.profile.copy(); tr=src.transform; sh=src.shape
bands=[]
for name in ['blue','green','red','nir','scl']:
    with rio.open(B/f'{name}.tif') as src:
        assert src.shape==sh and src.transform==tr and src.crs==profile['crs']
        bands.append(src.read(1))
arr=np.stack(bands[:4]).astype('float32')*.0001; scl=bands[4]
aoi=gpd.read_file(R/'datos/area_estudio.geojson').to_crs(profile['crs'])
valid=geometry_mask(aoi.geometry,sh,tr,invert=True)&(scl==6)&(arr[1]>arr[3])&np.all(arr>0,axis=0)&np.all(arr<1,axis=0)&(arr[0]>.0011)&(arr[1]>.0011)
rr,cc=np.where(valid); v=arr[:,rr,cc].T
X=np.column_stack([v,np.log(1000*v[:,0])/np.log(1000*v[:,1]),(v[:,1]-v[:,3])/(v[:,1]+v[:,3])])
train=df[['blue','green','red','nir','ratio','ndwi']].to_numpy()
spectral=np.all((X>=train.min(0))&(X<=train.max(0)),axis=1)
x,y=rio.transform.xy(tr,rr,cc)
dist,_=cKDTree(df[['x','y']]).query(np.column_stack([x,y]))
profile.update(dtype='float32',nodata=-9999,compress='deflate',count=1)
def save(name,values):
    out=np.full(sh,-9999,dtype='float32');out[rr,cc]=values
    with rio.open(O/name,'w',**profile) as dst: dst.write(out,1)
    return out
save('distancia_muestras_20260331.tif',dist)
# Diagnostic classes, not an uncertainty estimate: 1 close/in-range, 2 far/in-range,
# 3 close/out-of-range, 4 far/out-of-range.
save('dominio_prediccion_20260331.tif',1+(dist>500).astype(int)+2*(~spectral).astype(int))
fig,axes=plt.subplots(1,2,figsize=(11,7),layout='constrained')
extent=[tr.c,tr.c+sh[1]*tr.a,tr.f+sh[0]*tr.e,tr.f]
area=abs(tr.a*tr.e)/1e6
report={'fecha_S2':'2026-03-31','agua_valida_km2':len(rr)*area,'sin_limite_distancia':True,'modelo_reentrenado':False,'clases_dominio':{'1':'<=500 m, dentro del rango marginal','2':'>500 m, dentro del rango marginal','3':'<=500 m, fuera del rango marginal','4':'>500 m, fuera del rango marginal'}}
for ax,key in zip(axes,['rf','razon']):
    model=models[key]; pv=np.empty(len(X))
    for start in range(0,len(X),100000):
        stop=start+100000; data=X[start:stop] if key=='rf' else X[start:stop,4:5]
        pv[start:stop]=model.predict(data)
    ok=np.isfinite(pv)&(pv>=.5)&(pv<=20)
    out=save(f'profundidad_continua_20260331_{key}.tif',np.where(ok,pv,-9999))
    report[key]={'area_km2':float(ok.sum()*area),'mas_500m_km2':float((ok&(dist>500)).sum()*area),'fuera_rango_espectral_km2':float((ok&~spectral).sum()*area)}
    im=ax.imshow(np.ma.masked_equal(out,-9999),extent=extent,cmap='viridis_r',vmin=.5,vmax=20)
    ax.set(title='Random Forest' if key=='rf' else 'Razón azul-verde',xlabel='Este UTM 18N (m)',ylabel='Norte (m)')
fig.colorbar(im,ax=axes.tolist(),label='Profundidad estimada (m)',shrink=.7)
fig.suptitle('Estimación óptica extendida · Sentinel-2, 31 marzo 2026\nAgua válida, sin recorte por distancia a ATL24; incluye extrapolación')
fig.savefig(O/'profundidad_continua.png',dpi=180);plt.close(fig)
report['alcance']='Predicción exploratoria sobre agua ópticamente válida, no mapa validado de todo el fondo. Se conservan máscaras de tierra, nubes y profundidad 0.5–20 m. Las métricas previas no validan las áreas adicionales. No se rellenan vacíos de observación.'
(O/'continuidad.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
print(json.dumps(report,ensure_ascii=True))
