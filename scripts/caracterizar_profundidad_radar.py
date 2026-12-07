from pathlib import Path
import json,shutil
import numpy as np,pandas as pd,geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];O=R/'resultados/caracterizacion';O.mkdir(exist_ok=True)
parts=[]
for f in (R/'resultados_nube/79f4d4484ba8').glob('ATL24_*/fondo_control_basico.parquet'):
 d=gpd.read_parquet(f)
 if len(d):parts.append(d)
base=pd.concat(parts);base=base.drop_duplicates(['archivo','gt','index_ph']);base['fecha']=pd.to_datetime(base.archivo.str[6:14]).dt.strftime('%Y-%m-%d');base['profundidad_m']=base.surface_h.astype(float)-base.ortho_h.astype(float)
d=base[base.confidence>=.9].copy();assert len(d)==88994
def stats(s):return dict(n=len(s),min=float(s.min()),p05=float(s.quantile(.05)),p25=float(s.quantile(.25)),mediana=float(s.median()),p75=float(s.quantile(.75)),p95=float(s.quantile(.95)),max=float(s.max()))
globalstats=stats(d.profundidad_m)
summary=pd.DataFrame([dict(fecha=day,**stats(z.profundidad_m)) for day,z in d.groupby('fecha')]);summary.to_csv(O/'profundidad_por_fecha.csv',index=False)
sens=[]
for t in [.5,.7,.9,.95,.99]:
 z=base[base.confidence>=t];sens.append(dict(umbral=t,retencion_pct=100*len(z)/len(base),fechas=z.fecha.nunique(),**stats(z.profundidad_m)))
pd.DataFrame(sens).to_csv(O/'sensibilidad_global.csv',index=False)
d['energia']=np.where(d.spot.isin([1,3,5]),'Fuerte',np.where(d.spot.isin([2,4,6]),'Débil','Desconocida'))
d['iluminacion']=d.night_flag.map({0:'Solar >=5°',1:'Solar <5°'})
physics=pd.DataFrame([dict(energia=en,iluminacion=il,**stats(z.profundidad_m)) for (en,il),z in d.groupby(['energia','iluminacion'])]);physics.to_csv(O/'energia_iluminacion.csv',index=False)
kd=d.kd.to_numpy();kdvalid=kd[np.isfinite(kd)&(kd>0)&(kd<1e20)];kdsummary=stats(pd.Series(kdvalid)) if len(kdvalid) else {'n':0}
(O/'resumen.json').write_text(json.dumps({'global':globalstats,'base':len(base),'kd_positivo':kdsummary,'kd_valores':d.kd.value_counts().head(10).to_dict()},indent=2),encoding='utf8')
plt.rcParams.update({'font.size':9,'savefig.dpi':180})
fig,ax=plt.subplots(1,2,figsize=(12,5),layout='constrained')
ax[0].hist(d.profundidad_m,bins=np.arange(0,42,1),weights=np.full(len(d),100/len(d)),color='#167d9a');ax[0].axvline(globalstats['mediana'],color='#bb4935',ls='--',label=f"Mediana {globalstats['mediana']:.2f} m");ax[0].set(xlabel='Profundidad (m)',ylabel='Porcentaje de fotones',title='Distribución de observaciones');ax[0].legend()
x=np.arange(len(summary));ax[1].vlines(x,summary.p05,summary.p95,color='#66a9b8');ax[1].scatter(x,summary.mediana,s=12,color='#164c60');ax[1].set_xticks(x[::4],summary.fecha.iloc[::4],rotation=60,ha='right');ax[1].set(ylabel='Profundidad (m)',title='Mediana y P05–P95 por adquisición');ax[1].invert_yaxis();ax[1].grid(alpha=.2)
fig.savefig(O/'distribucion_profundidad.png');plt.close(fig)
# Mapa de observaciones agregadas, no interpolado.
pts=gpd.GeoDataFrame(d,geometry='geometry',crs=4326).to_crs(32618);pts['cx']=(pts.geometry.x//250).astype(int);pts['cy']=(pts.geometry.y//250).astype(int)
cells=pts.groupby(['cx','cy']).agg(profundidad=('profundidad_m','median'),n=('profundidad_m','size'),fechas=('fecha','nunique')).reset_index();grid=gpd.GeoDataFrame(cells,geometry=gpd.points_from_xy((cells.cx+.5)*250,(cells.cy+.5)*250),crs=32618).to_crs(4326);grid.to_file(O/'profundidad_celdas.gpkg',layer='medianas_250m',driver='GPKG')
aoi=gpd.read_file(R/'datos/area_estudio.geojson').to_crs(4326)
fig,ax=plt.subplots(figsize=(7,6),layout='constrained');aoi.boundary.plot(ax=ax,color='#777777',linewidth=.6);im=ax.scatter(grid.geometry.x,grid.geometry.y,c=grid.profundidad,s=8,marker='s',cmap='viridis_r',vmin=0,vmax=25);fig.colorbar(im,ax=ax,label='Mediana de profundidad (m)',extend='max');ax.set(xlabel='Longitud (°)',ylabel='Latitud (°)',title='Fondo observado: medianas por celda de 250 m\n2018–2026 · sin interpolación');ax.set_aspect(1/np.cos(np.deg2rad(9.8)));ax.ticklabel_format(useOffset=False);fig.savefig(O/'mapa_profundidad.png');plt.close(fig)
# Selección reproducible por cuartiles entre perfiles con respaldo suficiente.
p=pd.read_csv(R/'resultados/perfiles/resumen_perfiles.csv');bins=pd.read_csv(R/'resultados/perfiles/medianas_20m.csv');eligible=p[(p.n>=300)&(p.bins_20m>=20)].copy();chosen=[]
for q in [.25,.5,.75]:
 target=eligible.mediana_m.quantile(q);row=eligible.iloc[(eligible.mediana_m-target).abs().argmin()];chosen.append(row);eligible=eligible.drop(row.name)
fig,axes=plt.subplots(3,1,figsize=(10,8),layout='constrained')
beammap={'gt1l':10,'gt1r':20,'gt2l':30,'gt2r':40,'gt3l':50,'gt3r':60}
for ax,r in zip(axes,chosen):
 z=pts[(pts.archivo==r.archivo)&(pts['gt']==beammap[r.haz])].sort_index();step=np.r_[0,np.hypot(np.diff(z.geometry.x),np.diff(z.geometry.y))];dist=np.cumsum(step)
 ax.scatter(dist/1000,z.profundidad_m,s=3,alpha=.25,color='#198da1');b=bins[(bins.archivo==r.archivo)&(bins.haz==r.haz)]
 ax.errorbar(b.distancia_m/1000,b.mediana,yerr=[b.mediana-b.p25,b.p75-b.mediana],fmt='.',markersize=3,elinewidth=.5,color='#163b53');ax.set(ylim=(25,0),xlabel='Distancia desde el primer retorno (km)',ylabel='Profundidad (m)',title=f'{r.fecha} | {r.haz} | n={r.n} | mediana={r.mediana_m:.2f} m');ax.grid(alpha=.2)
fig.savefig(O/'perfiles_representativos.png');plt.close(fig);pd.DataFrame(chosen).to_csv(O/'seleccion_perfiles.csv',index=False)
print(json.dumps(globalstats));print(pd.DataFrame(sens).to_string(index=False));print(physics.to_string(index=False));print('kd',kdsummary)
