from pathlib import Path
import json, shutil
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
import rasterio as rio
from rasterio.features import geometry_mask
import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

R=Path(__file__).resolve().parents[1] if Path(__file__).resolve().parent.name=='scripts' else Path(r'C:/Users/Viviana/Documents/Maestria/radar_informe1')
O=R/'resultados/sector_continuo/revision_radar';O.mkdir(parents=True,exist_ok=True)
F=R/'resultados/sector_continuo/fusion'
A=gpd.read_file(R/'resultados/sector_continuo/area_sector_continuo.gpkg',layer='area').to_crs(32618)
geom=A.geometry.union_all()
d=gpd.GeoDataFrame(pd.concat([gpd.read_parquet(p) for p in (R/'resultados_nube/79f4d4484ba8').glob('ATL24_*/fondo_confianza_090.parquet')],ignore_index=True),crs=4326).to_crs(32618)
d=d.drop_duplicates(['archivo','gt','index_ph'])
d['fecha']=pd.to_datetime(d.archivo.str[6:14]).dt.strftime('%Y-%m-%d')
d['haz']=d['gt'].map({10:'gt1l',20:'gt1r',30:'gt2l',40:'gt2r',50:'gt3l',60:'gt3r'})
d=d.loc[shapely.covers(geom,d.geometry.to_numpy())].copy()
old=gpd.read_file(R/'resultados/area_final_radar_sector_sur/atl24_sector_sur.gpkg').to_crs(32618)
same=set(zip(d.archivo,d.haz,d.index_ph))==set(zip(old.archivo,old.haz,old.index_ph))
def stats(z):
 return dict(n=len(z),p05=float(z.quantile(.05)),mediana=float(z.median()),p95=float(z.quantile(.95)),min=float(z.min()),max=float(z.max()))
cfg=json.loads((R/'config.json').read_text(encoding='utf-8-sig'))
initial=d[d.archivo.isin(cfg['archivos'])]
summary={'area_km2':geom.area/1e6,'puntos':len(d),'fechas':int(d.fecha.nunique()),'mismos_puntos_sector_anterior':same,'inicial':len(initial),'profundidad':stats(d.profundidad_m)}
pd.DataFrame([dict(fecha=str(day),**stats(z.profundidad_m)) for day,z in d.groupby('fecha')]).to_csv(O/'profundidades_fecha.csv',index=False)
cov=[]
for size in [100,250,500]:
 for label,z in [('Inicial',initial),('Ampliado',d)]:
  keys=set(zip(np.floor(z.geometry.x/size).astype(int),np.floor(z.geometry.y/size).astype(int)))
  area=sum(shapely.box(x*size,y*size,(x+1)*size,(y+1)*size).intersection(geom).area for x,y in keys)/1e6
  cov.append(dict(celda_m=size,conjunto=label,celdas=len(keys),area_km2=area,porcentaje=100*area/summary['area_km2']))
pd.DataFrame(cov).to_csv(O/'cobertura.csv',index=False)
plt.rcParams.update({'font.size':9,'savefig.dpi':220})
def axis(ax):
 A.boundary.plot(ax=ax,color='#565c60',linewidth=.65)
 ax.set_xlim(geom.bounds[0]-500,geom.bounds[2]+500);ax.set_ylim(geom.bounds[1]-500,geom.bounds[3]+500)
 ax.set_aspect('equal');ax.set_xlabel('Este UTM 18N (km)');ax.set_ylabel('Norte (km)')
 ax.xaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x/1000:.0f}'));ax.yaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x/1000:.0f}'))
def save(fig,name):
 fig.savefig(O/f'{name}.png',bbox_inches='tight');fig.savefig(O/f'{name}.pdf',bbox_inches='tight');plt.close(fig)
fig,axs=plt.subplots(1,3,figsize=(12,5),layout='constrained')
for ax,z,title in zip(axs,[initial,d,d],['Muestra inicial','Muestra multifecha','Profundidad ATL24']):
 axis(ax)
 if ax==axs[2]:
  xx=(d.geometry.x//250).astype(int);yy=(d.geometry.y//250).astype(int)
  c=d.assign(cx=xx,cy=yy).groupby(['cx','cy']).profundidad_m.median().reset_index()
  im=ax.scatter((c.cx+.5)*250,(c.cy+.5)*250,c=c.profundidad_m,cmap='viridis_r',vmin=.5,vmax=20,s=8,marker='s');fig.colorbar(im,ax=ax,label='Mediana (m)',shrink=.65,extend='max')
 else:ax.scatter(z.geometry.x,z.geometry.y,s=.1,color='#146a89')
 ax.set_title(title)
save(fig,'cobertura_profundidad')

# Contraste al soporte nativo ETOPO y en altura ortometrica comun.
with rio.open(R/'resultados/caracterizacion/etopo2022.tif') as src:
 ll=d.to_crs(src.crs);rows,cols=rio.transform.rowcol(src.transform,ll.geometry.x.to_numpy(),ll.geometry.y.to_numpy());rows=np.asarray(rows);cols=np.asarray(cols)
 elev=src.read(1);d['erow']=rows;d['ecol']=cols;d['etopo_elev']=elev[rows,cols];et=src.transform
c=d.groupby(['erow','ecol']).agg(atl24=('profundidad_m','median'),etopo_elev=('etopo_elev','first'),fondo_ortho=('ortho_h','median'),superficie=('surface_h','median'),n=('profundidad_m','size'),fechas=('fecha','nunique')).reset_index()
c['etopo']=-c.etopo_elev;c['delta_profundidad']=c.atl24-c.etopo;c['delta_altura']=c.fondo_ortho-c.etopo_elev
x,y=rio.transform.xy(et,c.erow,c.ecol);cells=gpd.GeoDataFrame(c,geometry=gpd.points_from_xy(x,y),crs=4326).to_crs(32618)
c.to_csv(O/'etopo_celdas.csv',index=False)
m=c[c.etopo>0]
def metric(e):return dict(n=len(e),sesgo=float(e.mean()),MAE=float(e.abs().mean()),RMSE=float(np.sqrt((e**2).mean())),mediana=float(e.median()),p05=float(e.quantile(.05)),p95=float(e.quantile(.95)))
eto={'total_celdas':len(c),'no_marinas':int((c.etopo<=0).sum()),'profundidad':metric(m.delta_profundidad),'altura_ortho':metric(m.delta_altura),'superficie':stats(m.superficie),'atl24':stats(m.atl24),'etopo':stats(m.etopo)}
pd.DataFrame([dict(grupo=label,**metric(z.delta_profundidad)) for label,z in [('Todas',m),('Al menos 10 fotones',m[m.n>=10]),('Al menos 2 fechas',m[m.fechas>=2])]]).to_csv(O/'etopo_sensibilidad.csv',index=False)
fig,axs=plt.subplots(1,3,figsize=(12,4.5),layout='constrained')
z=cells[cells.etopo>0];axis(axs[0]);im=axs[0].scatter(z.geometry.x,z.geometry.y,c=z.delta_profundidad,s=12,marker='s',cmap='RdBu_r',vmin=-80,vmax=80);axs[0].set_title('ATL24 − ETOPO');fig.colorbar(im,ax=axs[0],label='Diferencia (m)',shrink=.7,extend='both')
axs[1].scatter(m.etopo,m.atl24,s=7,alpha=.6,color='#15677b');lim=max(m.etopo.max(),m.atl24.max());axs[1].plot([0,lim],[0,lim],'k--',lw=.8);axs[1].set(xlabel='Profundidad ETOPO (m)',ylabel='Mediana ATL24 (m)',title='Comparación por celda')
axs[2].hist(m.delta_profundidad,bins=24,color='#217f94');axs[2].axvline(0,color='black',ls='--');axs[2].set(xlabel='ATL24 − ETOPO (m)',ylabel='Celdas',title='Distribución de diferencias')
save(fig,'etopo_diagnostico')

# Entrada optica y mapas finales sobre el mismo dominio.
base=R/'resultados/sdb_cobertura/2026-04-04'
with rio.open(base/'blue.tif') as src:tr=src.transform;sh=src.shape;ext=[src.bounds.left,src.bounds.right,src.bounds.bottom,src.bounds.top]
bands=[]
for b in ['blue','green','red','nir','scl']:
 with rio.open(base/f'{b}.tif') as src:bands.append(src.read(1))
inside=geometry_mask(A.geometry,sh,tr,invert=True)
rgb=np.stack([bands[2],bands[1],bands[0]],axis=-1).astype(float)*.0001
usable=inside & np.all(rgb>0,axis=2)
lo,hi=np.percentile(rgb[usable],[2,98])
rgb=np.clip((rgb-lo)/max(hi-lo,1e-6),0,1)**.75
rgb[~usable]=1
with rio.open(F/'mascara_agua.tif') as src:mask=src.read(1)>0
fig,axs=plt.subplots(1,2,figsize=(10,5),layout='constrained')
axs[0].imshow(rgb,extent=ext);axis(axs[0]);axs[0].set_title('Sentinel-2 · 31 marzo 2026\nRGB B4/B3/B2, realce visual')
axs[1].imshow(np.ma.masked_where(~mask,mask),extent=ext,cmap='Blues',vmin=0,vmax=1);axis(axs[1]);axs[1].set_title('Máscara óptica de agua')
save(fig,'sentinel2_entrada')
areas={}
fig,axs=plt.subplots(1,3,figsize=(12,5),layout='constrained')
for ax,name,title in zip(axs,['s2_prediccion_sin_test','idw_fusion','kriging_fusion'],['Sentinel-2 / Random Forest','IDW: ATL24 + S2','Kriging: ATL24 + S2']):
 with rio.open(F/f'{name}.tif') as src:
  a=src.read(1,masked=True);valid=(~np.ma.getmaskarray(a))&np.isfinite(a.data);areas[name]=float(valid.sum()*abs(src.transform.a*src.transform.e)/1e6);e=[src.bounds.left,src.bounds.right,src.bounds.bottom,src.bounds.top]
  im=ax.imshow(a,extent=e,cmap='viridis_r',vmin=.5,vmax=20)
 axis(ax);ax.set_title(title)
fig.colorbar(im,ax=axs,label='Profundidad estimada (m)',shrink=.65,extend='both');save(fig,'superficies_finales')
pred=pd.read_csv(F/'predicciones_test.csv');v=pred[(pred.s2_directo.notna())&(pred.s2_directo!=-9999)]
model=joblib.load(F/'rf_solo_entrenamiento.joblib');features=['B2','B3','B4','B8','Razón azul-verde','NDWI'];importance=model.feature_importances_
pd.DataFrame({'variable':features,'importancia_impureza':importance}).to_csv(O/'rf_importancias.csv',index=False)
fig,axs=plt.subplots(1,2,figsize=(10,4),layout='constrained');hb=axs[0].hexbin(v.depth,v.s2_directo,gridsize=40,mincnt=1,cmap='viridis');fig.colorbar(hb,ax=axs[0],label='Registros por celda',shrink=.75);axs[0].plot([0,20],[0,20],'r--',lw=.8);axs[0].set(xlabel='ATL24 reservado (m)',ylabel='RF estimado (m)',title='Reserva espacial: 1.988 registros')
order=np.argsort(importance);axs[1].barh(np.array(features)[order],importance[order],color='#217f94');axs[1].set(xlabel='Importancia por reducción de impureza',title='Predictores del Random Forest');save(fig,'rf_evaluacion')
summary.update(etopo=eto,areas_predichas=areas,agua_valida_km2=float(mask.sum()*abs(tr.a*tr.e)/1e6))
(O/'resumen.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
dest=R/'documentos/radar/recursos/final';dest.mkdir(parents=True,exist_ok=True)
for f in O.glob('*.png'):shutil.copy2(f,dest/f.name)
print(json.dumps(summary,indent=2,ensure_ascii=True))
