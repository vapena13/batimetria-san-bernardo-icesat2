"""Prueba SDB reproducible: ATL24 del 04-04-2026 y Sentinel-2 del 05-04-2026.
Validacion por bloques de 1 km, buffer de 100 m; parametros prefijados.
"""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio as rio
from rasterio.features import geometry_mask
from scipy.spatial import cKDTree
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'resultados/sdb';OUT.mkdir(exist_ok=True)
bands=['blue','green','red','nir']
with rio.open(OUT/'blue.tif') as src:
 profile=src.profile.copy();transform=src.transform;shape=(src.height,src.width)
arr=np.stack([rio.open(OUT/f'{b}.tif').read(1) for b in bands]).astype('float32')*.0001
scl=rio.open(OUT/'scl.tif').read(1)
scene=json.loads((OUT/'escena.json').read_text())
assert scene['properties']['earthsearch:boa_offset_applied'] is True,'Revisar offset antes de continuar'
# Los COG ya tienen aplicado el offset BOA; no restar 0.1 por segunda vez.
aoi=gpd.read_file(ROOT/'datos/area_estudio.geojson').to_crs(profile['crs'])
inside=geometry_mask(aoi.geometry,shape,transform,invert=True)
ndwi=(arr[1]-arr[3])/(arr[1]+arr[3]+1e-9)
valid=inside&(scl==6)&(ndwi>0)&np.all(arr>0,axis=0)&(arr[0]>.0011)&(arr[1]>.0011)&np.all(arr<1,axis=0)
pts=gpd.read_file(ROOT/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados').to_crs(profile['crs'])
pts=pts[pts.fecha=='2026-04-04'].copy();counts={'fotones_fecha':len(pts)}
rows,cols=rio.transform.rowcol(transform,pts.geometry.x,pts.geometry.y);pts['row']=rows;pts['col']=cols
pts=pts[(pts.row>=0)&(pts.row<shape[0])&(pts.col>=0)&(pts.col<shape[1])].copy()
pts=pts[valid[pts.row,pts.col]].copy();counts['fotones_mascara']=len(pts)
pts=pts[pts.profundidad_m.between(.5,20)].copy();counts['fotones_05_20m']=len(pts)
df=pts.groupby(['row','col']).agg(depth=('profundidad_m','median'),n=('profundidad_m','size'),haz=('haz',lambda s:','.join(sorted(set(map(str,s)))))).reset_index()
df['x'],df['y']=rio.transform.xy(transform,df.row,df.col)
for i,b in enumerate(bands):df[b]=arr[i,df.row,df.col]
df['ratio']=np.log(1000*df.blue)/np.log(1000*df.green)
df['ndwi']=(df.green-df.nir)/(df.green+df.nir)
df['block']=(df.x//1000).astype(int).astype(str)+'_'+(df.y//1000).astype(int).astype(str)
counts.update(pixeles=len(df),bloques=df.block.nunique(),agua_km2=float(valid.sum()*.0001))
(OUT/'conteos.json').write_text(json.dumps(counts,indent=2))
print(counts,flush=True)
if len(df)<50 or df.block.nunique()<5:
 df.to_csv(OUT/'muestras.csv',index=False);raise RuntimeError('Soporte insuficiente para cinco particiones espaciales; revisar conteos.')
features=['blue','green','red','nir','ratio','ndwi'];X=df[features].to_numpy();y=df.depth.to_numpy();xy=df[['x','y']].to_numpy()
names=['Media','IDW','Razon azul-verde','Random Forest'];pred={n:np.full(len(df),np.nan) for n in names};df['fold']=-1;foldinfo=[]
def rf():return RandomForestRegressor(n_estimators=200,min_samples_leaf=5,random_state=42,n_jobs=2)
for fold,(train,test) in enumerate(GroupKFold(5).split(X,y,df.block)):
 d,_=cKDTree(xy[test]).query(xy[train]);train=train[d>=100]
 if len(train)<30:raise RuntimeError('Entrenamiento insuficiente tras buffer')
 df.loc[test,'fold']=fold
 pred['Media'][test]=y[train].mean()
 dist,idx=cKDTree(xy[train]).query(xy[test],k=min(12,len(train)))
 weights=1/np.maximum(dist,1)**2;pred['IDW'][test]=(weights*y[train][idx]).sum(axis=1)/weights.sum(axis=1)
 pred['Razon azul-verde'][test]=LinearRegression().fit(X[train,4:5],y[train]).predict(X[test,4:5])
 pred['Random Forest'][test]=rf().fit(X[train],y[train]).predict(X[test])
 foldinfo.append({'fold':fold,'train':len(train),'test':len(test),'distancia_minima_m':float(dist.min())})
metrics=[]
for n in names:
 p=pred[n];df[n]=p
 metrics.append({'modelo':n,'n':len(y),'sesgo_m':float(np.mean(p-y)),'MAE_m':mean_absolute_error(y,p),'RMSE_m':np.sqrt(mean_squared_error(y,p)),'R2':r2_score(y,p)})
pd.DataFrame(metrics).to_csv(OUT/'metricas.csv',index=False);df.to_csv(OUT/'muestras.csv',index=False)
gpd.GeoDataFrame(df,geometry=gpd.points_from_xy(df.x,df.y),crs=profile['crs']).to_file(OUT/'muestras.gpkg',layer='pixeles_evaluados',driver='GPKG')
print(pd.DataFrame(metrics).to_string(index=False),flush=True)
model=rf().fit(X,y);simple=LinearRegression().fit(X[:,4:5],y)
rr,cc=np.where(valid);vals=arr[:,rr,cc].T
ratio=np.log(1000*vals[:,0])/np.log(1000*vals[:,1]);nd=(vals[:,1]-vals[:,3])/(vals[:,1]+vals[:,3]);allX=np.column_stack([vals,ratio,nd])
gx,gy=rio.transform.xy(transform,rr,cc);dist,_=cKDTree(xy).query(np.column_stack([gx,gy]))
support=(dist<=500)&np.all((allX>=X.min(axis=0))&(allX<=X.max(axis=0)),axis=1)
pp=profile.copy();pp.update(dtype='float32',nodata=-9999,count=1,compress='deflate')
maps={}
for name,mod,xx in [('rf',model,allX),('razon',simple,allX[:,4:5])]:
 result=np.full(shape,-9999,dtype='float32');p=mod.predict(xx[support]);okay=(p>=.5)&(p<=20)
 sr,sc=rr[support][okay],cc[support][okay];result[sr,sc]=p[okay];maps[name]=result
 with rio.open(OUT/f'profundidad_{name}.tif','w',**pp) as dst:dst.write(result,1)
distmap=np.full(shape,-9999,dtype='float32');distmap[rr,cc]=dist
with rio.open(OUT/'distancia_muestras.tif','w',**pp) as dst:dst.write(distmap,1)
fig,axes=plt.subplots(1,3,figsize=(13,4),constrained_layout=True)
for ax,n in zip(axes,names[1:]):
 ax.scatter(y,pred[n],s=5,alpha=.5);ax.plot([0,20],[0,20],'k--',lw=1);ax.set(xlim=(0,20),ylim=(0,20),xlabel='ATL24 reservado (m)',ylabel='Predicción (m)',title=n);ax.set_aspect('equal');ax.grid(alpha=.2)
fig.suptitle('Evaluación espacial: bloques de 1 km y separación mínima de 100 m');fig.savefig(OUT/'evaluacion_sdb.png',dpi=180);plt.close(fig)
extent=[transform.c,transform.c+shape[1]*10,transform.f-shape[0]*10,transform.f]
fig,axes=plt.subplots(1,3,figsize=(13,5),constrained_layout=True)
rgb=np.clip(np.moveaxis(arr[[2,1,0]],0,-1)/.15,0,1)**.7
axes[0].imshow(rgb,extent=extent);axes[0].scatter(df.x,df.y,c=df.fold,s=3,cmap='tab10');axes[0].set_title('Sentinel-2 y particiones espaciales')
for ax,name,title in zip(axes[1:],['razon','rf'],['Razón azul-verde','Random Forest']):
 im=ax.imshow(np.ma.masked_equal(maps[name],-9999),extent=extent,cmap='viridis_r',vmin=.5,vmax=20);ax.set_title(title);fig.colorbar(im,ax=ax,label='Profundidad estimada (m)',shrink=.7)
for ax in axes:ax.set_xlabel('Este UTM 18N (m)');ax.set_ylabel('Norte (m)');ax.tick_params(labelsize=7);ax.set_aspect('equal')
fig.suptitle('Prueba exploratoria: agua válida, distancia ≤500 m y rango espectral observado');fig.savefig(OUT/'mapas_sdb.png',dpi=180);plt.close(fig)
manifest={'scene':scene['id'],'fecha_atl24':'2026-04-04','scale':.0001,'offset_aplicado_adicional':0,'mascara':'AOI, SCL=6, NDWI>0, reflectancias positivas; azul/verde>0.0011','profundidades':[.5,20],'agregacion':'mediana por pixel de 10 m','features':features,'validacion':foldinfo,'rf':model.get_params(),'razon_coef':float(simple.coef_[0]),'razon_intercepto':float(simple.intercept_),'area_rf_km2':float((maps['rf']!=-9999).sum()*.0001),'limite_distancia_m':500,'sin_correccion_acuatica_especifica':True,'sin_validacion_campo':True,'conteos':counts}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')

