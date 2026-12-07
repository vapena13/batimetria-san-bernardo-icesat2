from pathlib import Path
import json,shutil
import pandas as pd,numpy as np,geopandas as gpd,shapely
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];O=R/'resultados/sector_continuo/revision_radar'
A=gpd.read_file(R/'resultados/sector_continuo/area_sector_continuo.gpkg').to_crs(32618).geometry.union_all()
parts=[]
for p in (R/'resultados_nube/79f4d4484ba8').glob('ATL24_*/fondo_control_basico.parquet'):
 q=gpd.read_parquet(p).to_crs(32618);parts.append(q.loc[shapely.covers(A,q.geometry.to_numpy())])
base=pd.concat(parts).drop_duplicates(['archivo','gt','index_ph']);base['fecha']=pd.to_datetime(base.archivo.str[6:14]).dt.strftime('%Y-%m-%d');base['profundidad_m']=base.surface_h.astype(float)-base.ortho_h.astype(float)
d=base[base.confidence>=.9].copy();d['haz']=d['gt'].map({10:'gt1l',20:'gt1r',30:'gt2l',40:'gt2r',50:'gt3l',60:'gt3r'})
def stats(x):return dict(n=len(x),p05=x.quantile(.05),mediana=x.median(),p95=x.quantile(.95),max=x.max())
sens=pd.DataFrame([dict(umbral=t,fechas=z.fecha.nunique(),**stats(z.profundidad_m)) for t in [.5,.7,.9,.95,.99] for z in [base[base.confidence>=t]]]);sens.to_csv(O/'sensibilidad.csv',index=False)
d['energia']=np.where(d.spot.isin([1,3,5]),'Fuerte','Débil');d['iluminacion']=np.where(d.night_flag==1,'Solar <5°','Solar ≥5°')
phy=pd.DataFrame([dict(energia=e,iluminacion=i,**stats(z.profundidad_m)) for (e,i),z in d.groupby(['energia','iluminacion'])]);phy.to_csv(O/'energia.csv',index=False)
perdate=pd.DataFrame([dict(fecha=day,**stats(z.profundidad_m)) for day,z in d.groupby('fecha')]);perdate.to_csv(O/'profundidades_fecha.csv',index=False)
plt.rcParams.update({'font.size':9,'savefig.dpi':220})
fig,axs=plt.subplots(1,2,figsize=(11,4),layout='constrained');axs[0].hist(d.profundidad_m,bins=np.arange(0,35,1),weights=np.full(len(d),100/len(d)),color='#207d91');axs[0].set(xlabel='Profundidad (m)',ylabel='Fotones (%)',title='Distribución de retornos');x=np.arange(len(perdate));axs[1].vlines(x,perdate.p05,perdate.p95,color='#8fc4cc');axs[1].scatter(x,perdate.mediana,s=12,color='#17495c');axs[1].set_xticks(x[::4],perdate.fecha.iloc[::4],rotation=55,ha='right');axs[1].invert_yaxis();axs[1].set(ylabel='Profundidad (m)',title='Mediana y P05–P95 por adquisición');fig.savefig(O/'distribucion_profundidad.png',bbox_inches='tight');plt.close(fig)
profiles=[];bins=[];groups={}
for (file,beam),v in d.groupby(['archivo','haz']):
 v=v.sort_values('index_ph').copy();step=np.r_[0,np.hypot(np.diff(v.geometry.x),np.diff(v.geometry.y))];v['distancia_m']=np.cumsum(step);v['tramo']=(step>100).cumsum();agg=[]
 for seg,z in v.groupby('tramo'):
  z=z.assign(bin=np.floor((z.distancia_m-z.distancia_m.min())/20).astype(int))
  for _,q in z.groupby('bin'):
   if len(q)<3:continue
   agg.append(dict(archivo=file,haz=beam,tramo=seg,n=len(q),distancia_m=q.distancia_m.median(),mediana=q.profundidad_m.median(),p25=q.profundidad_m.quantile(.25),p75=q.profundidad_m.quantile(.75)))
 profiles.append(dict(archivo=file,haz=beam,fecha=v.fecha.iloc[0],n=len(v),bins=len(agg),mediana=v.profundidad_m.median()));bins.extend(agg);groups[(file,beam)]=v
ps=pd.DataFrame(profiles);bs=pd.DataFrame(bins);ps.to_csv(O/'perfiles.csv',index=False);bs.to_csv(O/'medianas_20m.csv',index=False)
eligible=ps[(ps.n>=300)&(ps.bins>=20)].copy();chosen=[]
for q in [.25,.5,.75]:
 target=eligible.mediana.quantile(q);idx=(eligible.mediana-target).abs().idxmin();chosen.append(eligible.loc[idx]);eligible=eligible.drop(idx)
fig,axs=plt.subplots(3,1,figsize=(10,7),layout='constrained')
for ax,r in zip(axs,chosen):
 v=groups[(r.archivo,r.haz)];b=bs[(bs.archivo==r.archivo)&(bs.haz==r.haz)]
 ax.scatter(v.distancia_m/1000,v.profundidad_m,s=2,alpha=.3,color='#218198');ax.errorbar(b.distancia_m/1000,b.mediana,yerr=[b.mediana-b.p25,b.p75-b.mediana],fmt='.',markersize=2,elinewidth=.5,color='#153747');ax.set(ylim=(25,0),xlabel='Distancia desde primer retorno (km)',ylabel='Profundidad (m)',title=f'{r.fecha} · {r.haz} · n={r.n}');ax.grid(alpha=.15)
fig.savefig(O/'perfiles_representativos.png',bbox_inches='tight');plt.close(fig)
kd=d.kd[np.isfinite(d.kd)&(d.kd>0)&(d.kd<1e20)]
summary={'base':len(base),'perfiles':len(ps),'bins':len(bs),'perfiles_menos30':int((ps.n<30).sum()),'profundos25':int((d.profundidad_m>25).sum()),'kd':stats(kd),'p25':d.profundidad_m.quantile(.25),'p75':d.profundidad_m.quantile(.75)}
(O/'estadisticas_extra.json').write_text(json.dumps(summary,indent=2,default=float),encoding='utf-8')
for f in O.glob('*.png'):shutil.copy2(f,R/'documentos/radar/recursos/final'/f.name)
print(json.dumps(summary,indent=2,default=float))
