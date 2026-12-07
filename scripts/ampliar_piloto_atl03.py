"""Dos ventanas de la misma adquisición: detector fijo y refracción de interfaz plana."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import geopandas as gpd
import h5py
from shapely.geometry import box
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sliderule import sliderule
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'resultados_atl03/comparacion';OUT.mkdir(exist_ok=True)
cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
cfg.update(json.loads((ROOT/'config.local.json').read_text(encoding='utf-8')))
query=json.loads((ROOT/'resultados_atl03/consulta.json').read_text(encoding='utf-8'))
name=query['referencia'];ref=gpd.read_parquet(ROOT/'resultados_nube/79f4d4484ba8'/Path(name).stem/'fondo_confianza_090.parquet')
ref=ref[ref['gt']==10].copy();ref['ventana']=np.floor(ref.x_atc/1000).astype(int)
win=ref.groupby('ventana').agg(n=('index_ph','size'),p10=('profundidad_m',lambda s:s.quantile(.1)),p90=('profundidad_m',lambda s:s.quantile(.9)))
win['rango_p90_p10']=win.p90-win.p10
easy=int(query['ventana_x_atc_m'][0]/1000)
eligible=win[(win.n>=80)&(win.index!=easy)]
hard=int(eligible.rango_p90_p10.idxmax())
win.to_csv(OUT/'seleccion_ventanas.csv')
with h5py.File(Path(cfg['datos'])/name,'r') as f:
    b=f['gt1l'];labels=pd.DataFrame({'ph_index':b['index_ph'][:],'ref_class':b['class_ph'][:],'ref_confidence':b['confidence'][:],'prof_atl24':b['surface_h'][:].astype(float)-b['ortho_h'][:].astype(float)})

def detector(d):
    # Parámetros iguales al piloto original: 20 m, tolerancia 0,40 m.
    h=d.height.to_numpy();edges=np.arange(np.quantile(h,.01)-.25,np.quantile(h,.99)+.25,.15)
    hist,_=np.histogram(h,edges);sm=gaussian_filter1d(hist.astype(float),1)
    surface0=float((edges[:-1]+edges[1:])[np.argmax(sm)]/2)
    pred=np.zeros(len(d),bool);surface=np.full(len(d),np.nan)
    groups=np.floor(d.s.to_numpy()/20).astype(int)
    for group in np.unique(groups):
        ids=np.flatnonzero(groups==group);height=h[ids];water=height[np.abs(height-surface0)<=.8]
        if len(water)<3:continue
        level=float(np.median(water));surface[ids]=level
        edges=np.arange(level-20,level-1+.15,.15);counts,_=np.histogram(height,edges)
        peaks,_=find_peaks(gaussian_filter1d(counts.astype(float),1),prominence=.5)
        if not len(peaks):continue
        sm=gaussian_filter1d(counts.astype(float),1);k=peaks[np.argmax(sm[peaks])];bottom=(edges[k]+edges[k+1])/2
        near=np.abs(height-bottom)<=.4
        if near.sum()>=3:pred[ids[near]]=True
    return pred,surface

def error_metrics(delta):
    a=np.asarray(delta,dtype=float);a=a[np.isfinite(a)]
    return {'n':len(a),'sesgo_m':float(a.mean()) if len(a) else None,'mae_m':float(np.abs(a).mean()) if len(a) else None,'rmse_m':float(np.sqrt((a*a).mean())) if len(a) else None}

results=[];allmatched=[];session=False
fig,axes=plt.subplots(2,2,figsize=(14,9),layout='constrained')
for row,(case,chosen) in enumerate([('favorable',easy),('variable',hard)]):
    v=ref[ref.ventana==chosen];bounds=v.to_crs(32618).total_bounds
    polygon=gpd.GeoSeries([box(bounds[0]-80,bounds[1]-80,bounds[2]+80,bounds[3]+80)],crs=32618).to_crs(4326).iloc[0]
    path=OUT/f'{case}.parquet'
    parms={'poly':[{'lon':float(x),'lat':float(y)} for x,y in polygon.exterior.coords],
           'beams':['gt1l'],'srt':1,'cnf':[-2,-1,0,1,2,3,4],'quality_ph':[0],
           'atl03_geo_fields':['ref_elev'],
           'output':{'path':path.as_posix(),'format':'geoparquet','open_on_complete':True}}
    if path.exists():d=gpd.read_parquet(path)
    else:
        if not session:sliderule.init(rethrow=True);session=True
        d=sliderule.run('atl03x',parms,resources=[query['recurso']])
    if d is None or d.empty:raise RuntimeError(f'Sin datos para {case}')
    if 'ref_elev' not in d:raise RuntimeError(f'No llegó ref_elev: {list(d.columns)}')
    d=d[(d.x_atc>=chosen*1000)&(d.x_atc<(chosen+1)*1000)].sort_values('x_atc').copy()
    assert not d.ph_index.duplicated().any()
    d['s']=d.x_atc-chosen*1000
    pred,surface=detector(d)
    d['detectado']=pred;d['superficie']=surface
    # Snell + tiempo de vuelo, superficie horizontal y agua homogénea.
    # Índices fijos ilustrativos, no temperatura/salinidad observadas.
    theta1=np.pi/2-d.ref_elev.astype(float)
    if not np.isfinite(theta1).all() or (theta1.abs()>np.deg2rad(10)).any():
        raise RuntimeError('Ángulo inesperado: verificar unidades y geometría antes de corregir.')
    ratio=1.00029/1.34116
    theta2=np.arcsin(ratio*np.sin(theta1))
    factor=ratio*np.cos(theta2)/np.cos(theta1)
    d['prof_aparente']=d.superficie-d.height
    d['prof_corregida']=d.prof_aparente*factor
    d=d.merge(labels,on='ph_index',how='left',validate='one_to_one')
    valid=d.ref_class.notna();truth=d.ref_class.eq(40);pred=d.detectado
    tp=int((pred&truth&valid).sum());fp=int((pred&~truth&valid).sum());fn=int((~pred&truth&valid).sum())
    matched=d[pred&truth&valid].copy();matched['bin']=np.floor(matched.s/20).astype(int)
    perbin=matched.groupby('bin').agg(n=('ph_index','size'),aparente=('prof_aparente','median'),corregida=('prof_corregida','median'),referencia=('prof_atl24','median'))
    perbin=perbin[perbin.n>=3];perbin.to_csv(OUT/f'{case}_bins.csv')
    record={'caso':case,'ventana_km':chosen,'fotones':len(d),'tp':tp,'fp':fp,'fn':fn,'sin_referencia':int((~valid).sum()),'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,'f1':2*tp/(2*tp+fp+fn),'incidencia_grados_mediana':float(np.rad2deg(theta1).median()),'aparente_fotones':error_metrics(matched.prof_aparente-matched.prof_atl24),'corregida_fotones':error_metrics(matched.prof_corregida-matched.prof_atl24),'aparente_bins':error_metrics(perbin.aparente-perbin.referencia),'corregida_bins':error_metrics(perbin.corregida-perbin.referencia)}
    results.append(record)
    matched['caso']=case;allmatched.append(matched)
    d.drop(columns='geometry').to_csv(OUT/f'{case}_fotones.csv',index=False)
    (OUT/f'{case}_consulta.json').write_text(json.dumps({'ventana_km':chosen,'recurso':query['recurso'],'parametros':parms},indent=2),encoding='utf-8')
    ax=axes[row,0];ax.scatter(d.s,d.height,s=3,c='#b3bcc0',alpha=.5);ax.scatter(d.loc[truth,'s'],d.loc[truth,'height'],s=8,c='#1785a4',label='Fondo ATL24 en altura ATL03');ax.scatter(d.loc[pred,'s'],d.loc[pred,'height'],s=4,c='#a0316e',label='Detector fijo');ax.set_ylim(-28,2);ax.set_xlim(0,1000);ax.set(xlabel='Distancia dentro de ventana (m)',ylabel='Altura elipsoidal ATL03 (m)',title=f'{case} · recuperación {record["recall"]:.1%}');ax.legend(fontsize=8)
    ax=axes[row,1];ax.scatter(perbin.referencia,perbin.aparente,s=12,label='Sin refracción',c='#bd7c32');ax.scatter(perbin.referencia,perbin.corregida,s=12,label='Con refracción plana',c='#17798d');maxv=max(perbin.aparente.max(),perbin.referencia.max())+1;ax.plot([0,maxv],[0,maxv],c='gray',ls='--');ax.set(xlabel='Profundidad ATL24 (m)',ylabel='Profundidad estimada (m)',title=f'{case} · medianas en {len(perbin)} bins de 20 m');ax.legend(fontsize=8)
    print(json.dumps(record),flush=True)
fig.suptitle('Prueba de transferencia del detector y efecto de refracción\nMisma fecha y haz; comparación condicional a fotones de fondo coincidentes, no validación independiente')
fig.savefig(OUT/'comparacion_dos_tramos.png',dpi=160);plt.close(fig)
(OUT/'metricas.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
html='''<!doctype html><html lang="es"><meta charset="utf-8"><title>Dos tramos ATL03</title><style>body{font:17px system-ui;max-width:1200px;margin:30px auto;padding:20px}img{width:100%}td,th{padding:8px;border-bottom:1px solid #ddd}</style><h1>Dos tramos, detector fijo y corrección por refracción</h1><p>Se conserva el detector del piloto (20 m; ±0,40 m). La segunda ventana se elige por mayor rango P90–P10 de profundidad ATL24 entre ventanas de 1 km con al menos 80 retornos, excluyendo la primera. Es una prueba dirigida dentro de la misma fecha y haz; no representa validación espacial aleatoria ni ajuste de parámetros.</p><img src="comparacion_dos_tramos.png"><p>En el segundo tramo hay menor densidad y mayor variación vertical. El detector pierde retornos dispersos y también excluye, por diseño, candidatos más de 20 m bajo la superficie aparente: no toda omisión implica que ATL24 esté equivocado. No se ajustaron estos parámetros para mejorar la puntuación del segundo tramo.</p><h2>Detección</h2>'''
html+=pd.DataFrame([{k:r[k] for k in ['caso','fotones','tp','fp','fn','sin_referencia','precision','recall','f1']} for r in results]).round(3).to_html(index=False)
html+='''<h2>Profundidad</h2><p>Para una superficie plana y horizontal y agua homogénea: θ₁=π/2−ref_elev; θ₂=arcsin[(nₐ/nw)sinθ₁]; Dcor=Daparente(nₐ/nw)cosθ₂/cosθ₁. Daparente se calcula con la superficie estimada de ATL03, sin usar la superficie de ATL24. Se adoptan nₐ=1,00029 y nw=1,34116 como constantes de literatura; no son mediciones locales. No se corrigen aquí las coordenadas horizontales ni la pendiente de olas.</p><p>Se comparan solo fotones detectados que también son fondo en ATL24. Las siguientes métricas usan medianas de esos mismos fotones en bins de 20 m con ≥3 coincidencias; no incluyen las omisiones del detector. El sesgo se define como estimación menos ATL24. Los bins no se presumen independientes.</p>'''
table=[]
for r in results:
    for state in ['aparente_bins','corregida_bins']:table.append({'caso':r['caso'],'tratamiento':state,**r[state]})
html+=pd.DataFrame(table).round(3).to_html(index=False)
html+='''<p>Una reducción del RMSE frente a ATL24 demuestra mayor concordancia con ese producto, no exactitud hidrográfica. ATL24 y este ejercicio utilizan los mismos fotones. La corrección implementada es un modelo simplificado de interfaz plana; no reproduce todos los componentes ni el índice de refracción espacialmente variable de ATL24.</p><p>Fuentes: <a href="https://github.com/ICESat2-Bathymetry/Information">Grupo de trabajo de batimetría ICESat-2: refracción</a>; <a href="https://ntrs.nasa.gov/api/citations/20210026864/downloads/HSU-reprint.pdf">Hsü et al.: índices de refracción</a>; <a href="https://nsidc.org/sites/default/files/documents/technical-reference/icesat2_atl24_atbd_v003.pdf">ATBD ATL24 V003</a>.</p></html>'''
(OUT/'comparacion.html').write_text(html,encoding='utf-8')
