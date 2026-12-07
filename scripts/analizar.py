"""Análisis local ATL24 V003. No modifica insumos ni descarga datos.
Ejecutar desde cualquier carpeta; parámetros en config.json.
"""
from pathlib import Path
import json, hashlib, re, sys
import numpy as np
import pandas as pd
import geopandas as gpd
import h5py
import shapely
from shapely.geometry import box
from pyproj import Transformer
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
cfg = json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
if (ROOT/'config.local.json').exists():
    cfg.update(json.loads((ROOT/'config.local.json').read_text(encoding='utf-8')))
for key in ('datos','parque'):
    location = Path(cfg[key])
    cfg[key] = str(location if location.is_absolute() else ROOT/location)

OUT=ROOT/'resultados'; FIG=ROOT/'figuras'
for d in [OUT,FIG]: d.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':220})
parque=gpd.read_file('zip://'+cfg['parque']).to_crs(4326)
aoi=parque.geometry.union_all().intersection(box(*cfg['ventana']))
assert not aoi.is_empty and aoi.is_valid
area=gpd.GeoSeries([aoi],crs=4326).to_crs(32618).area.iloc[0]/1e6
keys=['lat_ph','lon_ph','class_ph','quality_ph','confidence','surface_h','ortho_h','sigma_tvu','sigma_thu','index_ph','delta_time','segment_id','night_flag']
tables=[]; audits=[]; manifest=[]
def read(ds,sl):
    v=ds[sl]
    if np.issubdtype(v.dtype,np.floating):
        v=v.astype(float)
        for k in ['_FillValue','missing_value']:
            if k in ds.attrs:
                for fill in np.atleast_1d(ds.attrs[k]): v[v==fill]=np.nan
        v[np.abs(v)>1e30]=np.nan
    return v
for name in cfg['archivos']:
    path=Path(cfg['datos'])/name
    sha=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''): sha.update(chunk)
    manifest.append({'archivo':name,'bytes':path.stat().st_size,'sha256':sha.hexdigest()})
    fecha=f'{name[6:10]}-{name[10:12]}-{name[12:14]}'
    with h5py.File(path,'r') as h:
        for beam in sorted(k for k in h if re.fullmatch(r'gt[123][lr]',k)):
            g=h[beam];n=len(g['lat_ph'])
            counts={'fecha':fecha,'archivo':name,'haz':beam,'total_archivo':n,'en_AOI':0,'fondo_40':0,'calidad_0':0,'validos':0,'positivos':0}
            for start in range(0,n,250000):
                sl=slice(start,min(n,start+250000));lon=read(g['lon_ph'],sl);lat=read(g['lat_ph'],sl)
                w,s,e,no=aoi.bounds
                m=np.isfinite(lon)&np.isfinite(lat)&(lon>=w)&(lon<=e)&(lat>=s)&(lat<=no)
                ids=np.flatnonzero(m);m[ids]=shapely.intersects_xy(aoi,lon[ids],lat[ids])
                counts['en_AOI']+=int(m.sum())
                if not m.any():continue
                df=pd.DataFrame({k:read(g[k],sl)[m] for k in keys})
                df['profundidad_m']=df.surface_h-df.ortho_h
                tests=[('fondo_40',df.class_ph.eq(40)),('calidad_0',df.quality_ph.eq(0)),
                    ('validos',np.isfinite(df[['surface_h','ortho_h','confidence','sigma_tvu','sigma_thu']]).all(axis=1)&df.confidence.between(0,1)&df.sigma_tvu.ge(0)&df.sigma_thu.ge(0)),('positivos',df.profundidad_m.gt(0))]
                keep=np.ones(len(df),bool)
                for key,test in tests:
                    keep &= np.asarray(test);counts[key]+=int(keep.sum())
                if keep.any():
                    df=df.loc[keep].copy();df['fecha']=fecha;df['haz']=beam;df['archivo']=name;tables.append(df)
            audits.append(counts)
    print(fecha,'procesada',flush=True)
base=pd.concat(tables,ignore_index=True).drop_duplicates(['archivo','haz','index_ph'])
base.to_csv(OUT/'fondo_control_basico.csv',index=False)
pd.DataFrame(audits).to_csv(OUT/'auditoria_filtros.csv',index=False)
sens=[]
for date in [f'{n[6:10]}-{n[10:12]}-{n[12:14]}' for n in cfg['archivos']]:
    d=base.loc[base.fecha.eq(date)]
    for t in cfg['umbrales']:
        z=d.loc[d.confidence.ge(t)]
        sens.append({'fecha':date,'confianza_min':t,'n':len(z),'retencion_pct':100*len(z)/len(d) if len(d) else 0,'prof_mediana_m':z.profundidad_m.median(),'prof_p95_m':z.profundidad_m.quantile(.95),'tvu_mediana_m':z.sigma_tvu.median()})
sens=pd.DataFrame(sens);sens.to_csv(OUT/'sensibilidad_confianza.csv',index=False)
fondo=base.loc[base.confidence.ge(cfg['confianza_principal'])].copy()
assert len(fondo)>0 and not fondo.duplicated(['archivo','haz','index_ph']).any()
assert np.allclose(fondo.profundidad_m,fondo.surface_h-fondo.ortho_h)
tr=Transformer.from_crs(4326,32618,always_xy=True)
fondo['este_m'],fondo['norte_m']=tr.transform(fondo.lon_ph.to_numpy(),fondo.lat_ph.to_numpy())
fondo.to_csv(OUT/'fondo_confianza_090.csv',index=False)
pts=gpd.GeoDataFrame(fondo,geometry=gpd.points_from_xy(fondo.lon_ph,fondo.lat_ph),crs=4326)
gpkg=OUT/'san_bernardo_ATL24.gpkg'
if gpkg.exists(): gpkg.unlink() # sólo salida generada por este script, nunca insumos
pts.to_file(gpkg,layer='fondo',driver='GPKG')
gpd.GeoDataFrame({'nombre':['Ventana exploratoria San Bernardo']},geometry=[aoi],crs=4326).to_file(gpkg,layer='area',driver='GPKG',mode='a')
summary=fondo.groupby(['fecha','haz']).agg(n=('profundidad_m','size'),min_m=('profundidad_m','min'),p05_m=('profundidad_m',lambda s:s.quantile(.05)),mediana_m=('profundidad_m','median'),p95_m=('profundidad_m',lambda s:s.quantile(.95)),max_m=('profundidad_m','max'),tvu_mediana_m=('sigma_tvu','median'),thu_mediana_m=('sigma_thu','median')).reset_index()
summary.to_csv(OUT/'resumen_fecha_haz.csv',index=False)
# Distancia acumulada en orden temporal por haz. Los vacíos >100 m separan tramos.
# No se usa x_atc como distancia global: está referida a segmentos del producto.
ag=[];gaps=[];profile_parts=[]
for (date,beam),d in fondo.groupby(['fecha','haz']):
    d=d.sort_values(['delta_time','index_ph']).copy()
    step=np.r_[0,np.hypot(np.diff(d.este_m),np.diff(d.norte_m))]
    d['distancia_m']=np.cumsum(step);d['tramo']=(step>cfg['salto_tramo_m']).cumsum()
    gaps.append({'fecha':date,'haz':beam,'n':len(d),'extension_trayectoria_m':float(step.sum()),'paso_mediano_m':float(np.median(step[1:])) if len(step)>1 else None,'salto_max_m':float(step.max()),'saltos_mayores_100m':int((step>100).sum())})
    for segment,seg in d.groupby('tramo'):
        seg=seg.copy();seg['bin']=np.floor((seg.distancia_m-seg.distancia_m.min())/cfg['agregacion_m']).astype(int)
        for bin_,v in seg.groupby('bin'):
            if len(v)<cfg['min_fotones_bin']:continue
            ag.append({'fecha':date,'haz':beam,'tramo':int(segment),'bin':int(bin_),'n':len(v),'distancia_m':v.distancia_m.median(),'lon':v.lon_ph.median(),'lat':v.lat_ph.median(),'prof_mediana_m':v.profundidad_m.median(),'prof_p25_m':v.profundidad_m.quantile(.25),'prof_p75_m':v.profundidad_m.quantile(.75)})
    profile_parts.append(d)
profiles=pd.concat(profile_parts);agg=pd.DataFrame(ag)
agg.to_csv(OUT/'perfiles_agregados_20m.csv',index=False);pd.DataFrame(gaps).to_csv(OUT/'muestreo_y_vacios.csv',index=False)
dates=sorted(set(x['fecha'] for x in audits));colors=['#176b8c','#be7836','#71649a']
fig,axes=plt.subplots(1,3,figsize=(12,4.8),sharex=True,sharey=True)
for ax,date in zip(axes,dates):
    gpd.GeoSeries([aoi],crs=4326).plot(ax=ax,color='#eef2f3',edgecolor='#67727b',linewidth=.8)
    d=fondo.loc[fondo.fecha.eq(date)]
    sc=ax.scatter(d.lon_ph,d.lat_ph,c=d.profundidad_m,s=5,cmap='viridis_r',vmin=0,vmax=fondo.profundidad_m.max(),rasterized=True)
    ax.set_title(f'{date}\nn = {len(d):,}'.replace(',','.'));ax.set_xlabel('Longitud');ax.set_aspect(1/np.cos(np.deg2rad(9.8)))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{abs(x):.2f}° O'));ax.yaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x:.2f}° N'));ax.tick_params(axis='x',rotation=30)
    if d.empty:ax.text(.5,.5,'Sin retornos retenidos',transform=ax.transAxes,ha='center')
axes[0].set_ylabel('Latitud');fig.tight_layout(rect=[0,.12,1,1]);cax=fig.add_axes([.28,.08,.44,.025]);fig.colorbar(sc,cax=cax,orientation='horizontal',label='Profundidad (m)');fig.savefig(FIG/'01_distribucion.png');plt.close(fig)
# Mapa principal con localizador del parque. No se interpreta el límite como máscara marina.
fig,(ax0,ax)=plt.subplots(1,2,figsize=(10.5,6),gridspec_kw={'width_ratios':[1,2]})
parque.plot(ax=ax0,color='#e8edf0',edgecolor='#6b7880',linewidth=.8)
gpd.GeoSeries([aoi],crs=4326).boundary.plot(ax=ax0,color='#ba5a35',linewidth=1.2)
ax0.set_title('Parque y ventana de análisis');ax0.set_xlabel('Longitud');ax0.set_ylabel('Latitud')
gpd.GeoSeries([aoi],crs=4326).plot(ax=ax,color='#f1f4f5',edgecolor='#6b7880',linewidth=.8)
primary=dates[0];d=fondo.loc[fondo.fecha.eq(primary)]
sc=ax.scatter(d.lon_ph,d.lat_ph,c=d.profundidad_m,s=8,cmap='viridis_r',rasterized=True)
fig.colorbar(sc,ax=ax,label='Profundidad respecto a superficie local (m)',shrink=.75)
ax.set_title(f'Retornos de fondo · {primary}');ax.set_xlabel('Longitud');ax.set_ylabel('Latitud')
for aa in (ax0,ax):
    aa.xaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{abs(x):.2f}° O'));aa.yaxis.set_major_formatter(FuncFormatter(lambda x,p:f'{x:.2f}° N'));aa.tick_params(axis='x',rotation=30)
fig.tight_layout();fig.savefig(FIG/'02_localizacion.png');plt.close(fig)
fig,axes=plt.subplots(3,2,figsize=(10.5,8),sharey=True)
for ax,beam in zip(axes.flat,sorted(profiles.haz.unique())):
    d=profiles.loc[profiles.fecha.eq(primary)&profiles.haz.eq(beam)]
    ax.scatter(d.distancia_m/1000,d.profundidad_m,s=3,alpha=.25,color='#769ba6',rasterized=True)
    a=agg.loc[agg.fecha.eq(primary)&agg.haz.eq(beam)]
    for _,v in a.groupby('tramo'):
        ax.scatter(v.distancia_m/1000,v.prof_mediana_m,s=9,color='#15536b')
    ax.set_title(beam);ax.set_xlabel('Distancia acumulada desde primer retorno (km)');ax.set_ylabel('Profundidad (m)');ax.grid(alpha=.15)
axes[0,0].invert_yaxis();fig.tight_layout();fig.savefig(FIG/'03_perfiles.png');plt.close(fig)
fig,axes=plt.subplots(1,2,figsize=(10.5,4.4))
for date,color in zip(dates,colors):
    s=sens.loc[sens.fecha.eq(date)]
    axes[0].plot(s.confianza_min,s.n,'o-',label=date,color=color)
    z=fondo.loc[fondo.fecha.eq(date)]
    if len(z):axes[1].scatter(z.profundidad_m,z.sigma_tvu,s=6,alpha=.35,label=date,color=color,rasterized=True)
axes[0].set(xlabel='Umbral de confianza de clasificación',ylabel='Número de retornos retenidos');axes[0].legend(fontsize=8)
axes[1].set(xlabel='Profundidad (m)',ylabel='Incertidumbre vertical del fotón, 1σ (m)')
fig.tight_layout();fig.savefig(FIG/'04_calidad.png');plt.close(fig)
def mdtable(df,cols,heads):
    d=df[cols].copy();d.columns=heads
    def fmt(x):
        if pd.isna(x):return '—'
        if isinstance(x,(float,np.floating)):return f'{x:.2f}'
        return str(x)
    return '| '+' | '.join(heads)+' |\n| '+' | '.join(['---']*len(heads))+' |\n'+'\n'.join('| '+' | '.join(fmt(x) for x in row)+' |' for row in d.itertuples(index=False,name=None))+'\n'
bydate=fondo.groupby('fecha').agg(n=('profundidad_m','size'),min_m=('profundidad_m','min'),mediana_m=('profundidad_m','median'),p95_m=('profundidad_m',lambda x:x.quantile(.95)),max_m=('profundidad_m','max'),tvu=('sigma_tvu','median')).reindex(dates).reset_index();bydate['n']=bydate.n.fillna(0).astype(int)
bydate.to_csv(OUT/'resumen_fechas.csv',index=False)
audit=pd.DataFrame(audits).groupby('fecha')[['en_AOI','fondo_40','calidad_0','validos','positivos']].sum().reset_index()
audit['confianza_090']=[int((fondo.fecha==date).sum()) for date in audit.fecha]
(OUT/'tabla_filtros.md').write_text(mdtable(audit,['fecha','en_AOI','fondo_40','positivos','confianza_090'],['Fecha','En ventana','Clase fondo','Control básico','Confianza ≥0,90']),encoding='utf-8')
(OUT/'tabla_fechas.md').write_text(mdtable(bydate,['fecha','n','min_m','mediana_m','p95_m','max_m'],['Fecha','Retornos','Mín. (m)','Mediana (m)','P95 (m)','Máx. (m)']),encoding='utf-8')
(OUT/'tabla_haces.md').write_text(mdtable(summary.loc[summary.fecha.eq(primary)],['haz','n','mediana_m','p95_m','tvu_mediana_m'],['Haz','Retornos','Mediana (m)','P95 (m)','TVU mediana (m)']),encoding='utf-8')
wide=sens.loc[sens.fecha.isin([dates[0],dates[2]])].pivot(index='confianza_min',columns='fecha',values=['n','retencion_pct'])
wide.columns=['_'.join(c) for c in wide.columns];wide=wide.reset_index()
(OUT/'tabla_sensibilidad.md').write_text(mdtable(wide,['confianza_min','n_'+dates[0],'retencion_pct_'+dates[0],'n_'+dates[2],'retencion_pct_'+dates[2]],['Confianza','n (4 abril)','Ret. abril (%)','n (3 mayo)','Ret. mayo (%)']),encoding='utf-8')
stats={'area_ventana_km2':area,'n_basicos':len(base),'n_principales':len(fondo),'n_agregados':len(agg),'n_agregados_principal':int(agg.fecha.eq(primary).sum()),'fecha_principal':primary,'archivos':manifest,'config':cfg,'python':sys.version,'paquetes':{p:m.__version__ for p,m in [('numpy',np),('pandas',pd),('geopandas',gpd),('h5py',h5py),('matplotlib',matplotlib)]}}
(OUT/'manifest.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False),encoding='utf-8')
print(bydate.to_string(index=False));print('Agregados:',len(agg),'Área:',area)
