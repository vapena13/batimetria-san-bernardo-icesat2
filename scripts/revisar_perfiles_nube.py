"""Perfiles exploratorios; no elimina observaciones ni mezcla adquisiciones."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'resultados_nube/79f4d4484ba8'
OUT=BASE/'revision_perfiles'
OUT.mkdir(exist_ok=True)
plt.rcParams.update({'font.size':9,'savefig.dpi':150})
beams={10:'gt1l',20:'gt1r',30:'gt2l',40:'gt2r',50:'gt3l',60:'gt3r'}
parts=[];summary=[];bins=[]
for f in sorted(BASE.glob('ATL24_*/fondo_confianza_090.parquet')):
    d=gpd.read_parquet(f)
    if d.empty:continue
    projected=d.to_crs(32618)
    d['x']=projected.geometry.x.to_numpy();d['y']=projected.geometry.y.to_numpy()
    d['fecha']=d.archivo.str[6:14];d['haz']=d['gt'].map(beams)
    d['profundidad_m']=d.surface_h.astype('float64')-d.ortho_h.astype('float64')
    for beam,v in d.groupby('haz'):
        v=v.sort_index().copy()
        step=np.r_[0,np.hypot(np.diff(v.x),np.diff(v.y))]
        v['distancia_m']=np.cumsum(step);v['tramo']=(step>100).cumsum()
        agg=[]
        for seg,z in v.groupby('tramo'):
            z=z.copy();z['bin']=np.floor((z.distancia_m-z.distancia_m.min())/20).astype(int)
            for b,q in z.groupby('bin'):
                if len(q)<3:continue
                agg.append(dict(archivo=q.archivo.iloc[0],fecha=q.fecha.iloc[0],haz=beam,tramo=int(seg),bin=int(b),n=len(q),distancia_m=q.distancia_m.median(),mediana=q.profundidad_m.median(),p25=q.profundidad_m.quantile(.25),p75=q.profundidad_m.quantile(.75)))
        a=pd.DataFrame(agg);jumps=0
        if len(a):
            for _,z in a.groupby('tramo'):
                jumps+=int(((z.mediana.diff().abs()>3)&(z.distancia_m.diff()<=60)).sum())
            bins.extend(agg)
        summary.append(dict(archivo=v.archivo.iloc[0],fecha=v.fecha.iloc[0],haz=beam,n=len(v),mediana_m=v.profundidad_m.median(),p95_m=v.profundidad_m.quantile(.95),max_m=v.profundidad_m.max(),puntos_mayores_25m=int((v.profundidad_m>25).sum()),extension_m=step.sum(),vacio_max_m=step.max(),tramos=int(v.tramo.nunique()),bins_20m=len(a),saltos_revision=jumps))
        parts.append(v)
data=pd.concat(parts);stats=pd.DataFrame(summary);agg=pd.DataFrame(bins)
stats.to_csv(OUT/'resumen_perfiles.csv',index=False);agg.to_csv(OUT/'medianas_20m.csv',index=False)
deep=data.loc[data.profundidad_m>25].copy()
deep['lon']=deep.geometry.x;deep['lat']=deep.geometry.y
deep[['archivo','haz','index_ph','lon','lat','profundidad_m','confidence','sigma_tvu','distancia_m','tramo']].to_csv(OUT/'puntos_mayores_25m_revision.csv',index=False)
def panel(ax,v,a):
    ax.scatter(v.distancia_m/1000,v.profundidad_m,s=3,alpha=.25,color='#277c8e',rasterized=True)
    if len(a):
        ax.errorbar(a.distancia_m/1000,a.mediana,yerr=np.vstack([a.mediana-a.p25,a.p75-a.mediana]),fmt='.',markersize=3,elinewidth=.6,color='#103d50',alpha=.8)
    ax.set_ylim(42,0);ax.set_xlabel('Distancia desde primer retorno (km)');ax.set_ylabel('Profundidad (m)');ax.grid(alpha=.2)
links=[]
for name,d in data.groupby('archivo'):
    fig,axes=plt.subplots(3,2,figsize=(12,9),layout='constrained')
    for ax,beam in zip(axes.flat,beams.values()):
        v=d[d.haz==beam];a=agg[(agg.archivo==name)&(agg.haz==beam)]
        panel(ax,v,a);ax.set_title(f'{beam} · n={len(v):,}')
        if v.empty:ax.text(.5,.5,'Sin puntos seleccionados',ha='center',transform=ax.transAxes)
    date=f'{name[6:10]}-{name[10:12]}-{name[12:14]}'
    fig.suptitle(f'{date} · {name[21:29]}\nPuntos: confianza ≥0,90 · Mediana e IQR: 20 m, ≥3 fotones · Vacíos >100 m separan tramos',fontsize=12)
    file=Path(name).stem+'.png';fig.savefig(OUT/file);plt.close(fig)
    links.append((date,file,len(d)))
top=stats.sort_values(['max_m','n'],ascending=False).head(6)
fig,axes=plt.subplots(3,2,figsize=(12,9),layout='constrained')
for ax,r in zip(axes.flat,top.to_dict('records')):
    v=data[(data.archivo==r['archivo'])&(data.haz==r['haz'])];a=agg[(agg.archivo==r['archivo'])&(agg.haz==r['haz'])]
    panel(ax,v,a);ax.set_title(f"{r['fecha']} · {r['haz']} · máx. {r['max_m']:.2f} m")
fig.suptitle('Perfiles con mayor profundidad: revisión visual, sin exclusión automática')
fig.savefig(OUT/'perfiles_profundos.png');plt.close(fig)
stats.to_csv(OUT/'resumen_perfiles.csv',index=False)
html='''<!doctype html><html lang="es"><meta charset="utf-8"><title>Revisión de perfiles ATL24</title><style>body{font:17px system-ui;max-width:1200px;margin:30px auto;padding:20px;color:#163643}img{width:100%}section{border-top:1px solid #abc;margin-top:30px}a{color:#175b80}</style><h1>Perfiles ATL24 · San Bernardo</h1><p>Revisión exploratoria por adquisición y haz. No se han eliminado puntos. Profundidad relativa a la superficie local del agua, no al datum de carta náutica. No se unen vacíos con líneas.</p><p>Escala vertical común: 0–42 m. La distancia horizontal comienza en el primer retorno de cada haz; los ejes horizontales tienen extensiones distintas. Barras: intervalo intercuartílico, no incertidumbre de la profundidad. Las fechas no representan cambios batimétricos sin control espacial y temporal.</p><p>Indicadores de revisión: profundidad &gt;25 m y cambio de medianas &gt;3 m entre bins separados ≤60 m dentro de un tramo. Son umbrales exploratorios, no reglas de rechazo ni prueba de error.</p><h2>Prioridad: retornos más profundos</h2><img src="perfiles_profundos.png"><h2>Índice de adquisiciones</h2>'''
html+=''.join(f'<a href="#{i}">{date} ({n:,})</a> · ' for i,(date,file,n) in enumerate(links))
html+=''.join(f'<section id="{i}"><h2>{date} · {n:,} puntos</h2><img loading="lazy" src="{file}"></section>' for i,(date,file,n) in enumerate(links))
(OUT/'perfiles.html').write_text(html+'</html>',encoding='utf-8')
report={'puntos':len(data),'adquisiciones':len(links),'perfiles':len(stats),'bins_20m':len(agg),'puntos_mayores_25m':len(deep),'perfiles_con_profundidad_mayor25':int((stats.max_m>25).sum()),'perfiles_menos_30_puntos':int((stats.n<30).sum()),'perfiles_con_saltos_revision':int((stats.saltos_revision>0).sum())}
(OUT/'resumen.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(report)
print(top[['fecha','haz','n','max_m','vacio_max_m','saltos_revision']].to_string(index=False))
