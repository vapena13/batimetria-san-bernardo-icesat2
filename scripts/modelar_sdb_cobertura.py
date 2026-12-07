"""Modelos prefijados y dos evaluaciones complementarias, sin ajuste al test."""
from pathlib import Path
import json
import numpy as np,pandas as pd,geopandas as gpd,rasterio as rio
from rasterio.features import geometry_mask
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold,LeaveOneGroupOut
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'resultados/sdb_cobertura'
df=pd.read_csv(OUT/'muestras_todas.csv');sizes=df.groupby('fecha').size();df=df[df.fecha.isin(sizes[sizes>=50].index)].reset_index(drop=True)
if df.fecha.nunique()<3:raise RuntimeError('Menos de tres fechas con 50 pixeles; no ejecutar prueba temporal.')
features=['blue','green','red','nir','ratio','ndwi'];X=df[features].to_numpy();y=df.depth.to_numpy();xy=df[['x','y']].to_numpy()
df['block']=(df.x//1000).astype(int).astype(str)+'_'+(df.y//1000).astype(int).astype(str)
names=['Media','IDW','Razon azul-verde','Random Forest']
def rf():return RandomForestRegressor(n_estimators=200,min_samples_leaf=5,random_state=42,n_jobs=2)
def metric(y,p):return dict(n=len(y),sesgo_m=float(np.mean(p-y)),MAE_m=mean_absolute_error(y,p),RMSE_m=float(np.sqrt(mean_squared_error(y,p))),R2=r2_score(y,p))
metrics=[];folds=[];predictions=[]
for scheme,split in [('Espacial',GroupKFold(5).split(X,y,df.block)),('Temporal',LeaveOneGroupOut().split(X,y,df.escena))]:
 preds={n:np.full(len(df),np.nan) for n in names};foldid=np.full(len(df),-1)
 for fold,(tr,te) in enumerate(split):
  if scheme=='Espacial':
   dd,_=cKDTree(xy[te]).query(xy[tr]);tr=tr[dd>=100]
  if len(tr)<30:raise RuntimeError('Menos de 30 muestras de entrenamiento')
  preds['Media'][te]=y[tr].mean()
  d,ii=cKDTree(xy[tr]).query(xy[te],k=12);w=1/np.maximum(d,1)**2;preds['IDW'][te]=(w*y[tr][ii]).sum(1)/w.sum(1)
  preds['Razon azul-verde'][te]=LinearRegression().fit(X[tr,4:5],y[tr]).predict(X[te,4:5]);preds['Random Forest'][te]=rf().fit(X[tr],y[tr]).predict(X[te])
  foldid[te]=fold
  for n in names:folds.append(dict(evaluacion=scheme,fold=fold,modelo=n,fechas_test=','.join(sorted(df.iloc[te].fecha.unique())),train=len(tr),distancia_min_m=float(d.min()),**metric(y[te],preds[n][te])))
 for n in names:metrics.append(dict(evaluacion=scheme,modelo=n,**metric(y,preds[n])))
 pp=df.copy();pp['evaluacion']=scheme;pp['fold']=foldid
 for n in names:pp[n]=preds[n]
 predictions.append(pp)
metrics=pd.DataFrame(metrics);metrics.to_csv(OUT/'metricas.csv',index=False);pd.DataFrame(folds).to_csv(OUT/'metricas_particiones.csv',index=False)
pred=pd.concat(predictions);pred.to_csv(OUT/'predicciones_validacion.csv',index=False);print(metrics.to_string(index=False),flush=True)
gpd.GeoDataFrame(df,geometry=gpd.points_from_xy(df.x,df.y),crs=32618).to_file(OUT/'muestras.gpkg',layer='pixeles_multifecha',driver='GPKG')
fig,axes=plt.subplots(2,3,figsize=(12,8),constrained_layout=True)
for row,scheme in enumerate(['Espacial','Temporal']):
 p=pred[pred.evaluacion==scheme]
 for ax,n in zip(axes[row],names[1:]):
  ax.scatter(p.depth,p[n],s=3,alpha=.25);ax.plot([0,20],[0,20],'k--',lw=1);m=metrics[(metrics.evaluacion==scheme)&(metrics.modelo==n)].iloc[0]
  ax.set(title=f'{scheme}: {n}\nRMSE {m.RMSE_m:.2f} m; R² {m.R2:.2f}',xlabel='ATL24 reservado (m)',ylabel='Predicción (m)',xlim=(0,20),ylim=(0,20));ax.grid(alpha=.2)
fig.savefig(OUT/'evaluacion_multifecha.png',dpi=180);plt.close(fig)
models={'rf':rf().fit(X,y),'razon':LinearRegression().fit(X[:,4:5],y)};area=[]
import joblib;joblib.dump(models,OUT/'modelos.joblib')
aoi=gpd.read_file(ROOT/'datos/area_estudio.geojson').to_crs(32618)
fig,axes=plt.subplots(2,4,figsize=(16,8),constrained_layout=True)
for col,date in enumerate(sorted(df.fecha.unique())):
 dest=OUT/date
 with rio.open(dest/'blue.tif') as src:profile=src.profile.copy();trans=src.transform;sh=(src.height,src.width)
 arr=np.stack([rio.open(dest/f'{b}.tif').read(1) for b in ['blue','green','red','nir']]).astype('float32')*.0001;scl=rio.open(dest/'scl.tif').read(1)
 valid=geometry_mask(aoi.geometry,sh,trans,invert=True)&(scl==6)&(arr[1]>arr[3])&np.all(arr>0,axis=0)&np.all(arr<1,axis=0)&(arr[0]>.0011)&(arr[1]>.0011)
 rr,cc=np.where(valid);vals=arr[:,rr,cc].T;xx=np.column_stack([vals,np.log(1000*vals[:,0])/np.log(1000*vals[:,1]),(vals[:,1]-vals[:,3])/(vals[:,1]+vals[:,3])])
 gx,gy=rio.transform.xy(trans,rr,cc)
 extent=[trans.c,trans.c+sh[1]*10,trans.f-sh[0]*10,trans.f]
 profile.update(dtype='float32',nodata=-9999,compress='deflate',count=1)
 for row,(key,model) in enumerate(models.items()):
  out=np.full(sh,-9999,dtype='float32');pv=model.predict(xx if key=='rf' else xx[:,4:5]);ok=(pv>=.5)&(pv<=20);out[rr[ok],cc[ok]]=pv[ok]
  with rio.open(dest/f'profundidad_{key}.tif','w',**profile) as dst:dst.write(out,1)
  ax=axes[row,col%4];
  if col>=4:ax.clear()
  im=ax.imshow(np.ma.masked_equal(out,-9999),extent=extent,cmap='viridis_r',vmin=.5,vmax=20);ax.set_title(f'{date} | {key}');ax.tick_params(labelsize=6);ax.set_xlabel('Este UTM 18N (m)');ax.set_ylabel('Norte (m)');area.append(dict(fecha=date,modelo=key,area_km2=float(ok.sum()*.0001)))
 print('Mapa',date,flush=True)
fig.colorbar(im,ax=axes.ravel().tolist(),label='Profundidad estimada (m)',shrink=.7);fig.savefig(OUT/'mapas_multifecha.png',dpi=160);plt.close(fig)
pd.DataFrame(area).to_csv(OUT/'areas_mapas.csv',index=False)
manifest={'fechas':sorted(df.fecha.unique()),'n_pixeles_fecha':len(df),'pixeles_unicos_xy':int(df.groupby(['x','y']).ngroups),'features':features,'validacion_espacial':'5 particiones por bloques UTM de 1 km; buffer 100 m; todas las fechas de una ubicacion quedan juntas','validacion_temporal':'dejar una escena Sentinel-2 completa fuera; agrupa fechas ATL24 que comparten imagen; puede existir coincidencia espacial','rf':models['rf'].get_params(),'razon_coef':float(models['razon'].coef_[0]),'razon_intercepto':float(models['razon'].intercept_),'mapas':'ajuste con todos los datos; prediccion por pixel en toda la ventana del area de estudio para todos los pixeles validos de agua; sin limite de distancia a las muestras ni filtro por rango espectral; mapas separados por fecha, no mapa de cambios','limitaciones':['sin campo','sin correccion de marea','sin correccion atmosferica acuatica especifica ni sunglint','L2A puede conservar efectos atmosfericos y de superficie','misma escena puede tener pixeles espacialmente dependientes','la prediccion cubre pixeles validos de agua; nubes, tierra, pixeles invalidos y predicciones fuera de 0.5-20 m quedan enmascarados','las zonas alejadas de las muestras tienen menor soporte de calibracion y deben interpretarse con cautela']}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
