from pathlib import Path
import json
import numpy as np
import pandas as pd
import h5py
import geopandas as gpd
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat as nb
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'resultados_atl03'
cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
cfg.update(json.loads((ROOT/'config.local.json').read_text(encoding='utf-8')))
query=json.loads((OUT/'consulta.json').read_text(encoding='utf-8'))
d=gpd.read_parquet(OUT/'atl03.parquet').sort_values('x_atc').copy()
lo,hi=query['ventana_x_atc_m'];d=d[(d.x_atc>=lo)&(d.x_atc<hi)].copy()
d['s']=d.x_atc-lo
# Primer modo de altura global; límites amplios por cuantiles, sin ATL24.
h=d.height.to_numpy();edges=np.arange(np.quantile(h,.01)-.25,np.quantile(h,.99)+.25,.15)
hist,_=np.histogram(h,bins=edges);smooth=gaussian_filter1d(hist.astype(float),1)
surface0=float((edges[:-1]+edges[1:])[np.argmax(smooth)]/2)
def detect(width,tolerance):
    pred=np.zeros(len(d),dtype=bool);surfaces=np.full(len(d),np.nan);bottoms=[]
    groups=np.floor(d.s.to_numpy()/width).astype(int)
    for group in np.unique(groups):
        ids=np.flatnonzero(groups==group);height=h[ids]
        water=height[np.abs(height-surface0)<=.8]
        if len(water)<3:continue
        surface=float(np.median(water));surfaces[ids]=surface
        edges=np.arange(surface-20,surface-1+.15,.15)
        counts,_=np.histogram(height,bins=edges)
        sm=gaussian_filter1d(counts.astype(float),1)
        peaks,_=find_peaks(sm,prominence=.5)
        if not len(peaks):continue
        k=peaks[np.argmax(sm[peaks])];bottom=float((edges[k]+edges[k+1])/2)
        near=np.abs(height-bottom)<=tolerance
        if near.sum()<3:continue
        pred[ids[near]]=True
        bottoms.append({'s_m':float(d.s.iloc[ids].median()),'superficie_elipsoidal_m':surface,'fondo_aparente_elipsoidal_m':bottom,'separacion_aparente_m':surface-bottom,'fotones':int(near.sum())})
    return pred,surfaces,pd.DataFrame(bottoms)
# La referencia entra solo DESPUÉS de definir el detector.
with h5py.File(Path(cfg['datos'])/query['referencia'],'r') as f:
    b=f['gt1l'];ref=pd.DataFrame({'ph_index':b['index_ph'][:],'ref_class':b['class_ph'][:],'ref_confidence':b['confidence'][:]})
assert not ref.ph_index.duplicated().any()
d=d.merge(ref,on='ph_index',how='left',validate='one_to_one')
metrics=[]
for width in (20,40):
    for tol in (.25,.4,.6):
        pred,_,_=detect(width,tol)
        valid=d.ref_class.notna().to_numpy();truth=(d.ref_class==40).to_numpy()
        tp=int((pred&truth&valid).sum());fp=int((pred&~truth&valid).sum());fn=int((~pred&truth&valid).sum());tn=int((~pred&~truth&valid).sum())
        precision=tp/(tp+fp) if tp+fp else np.nan;recall=tp/(tp+fn) if tp+fn else np.nan
        metrics.append(dict(bin_m=width,tolerancia_m=tol,tp=tp,fp=fp,fn=fn,tn=tn,precision=precision,recall=recall,f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else np.nan,sin_etiqueta=int((~valid).sum())))
pred,surface,bottoms=detect(20,.4);d['detectado']=pred;d['superficie_estimada']=surface
d.drop(columns='geometry').to_csv(OUT/'fotones_comparados.csv',index=False)
bottoms.to_csv(OUT/'deteccion_20m.csv',index=False)
pd.DataFrame(metrics).to_csv(OUT/'sensibilidad_detector.csv',index=False)
fig,axes=plt.subplots(3,1,figsize=(12,10),sharex=True,sharey=True,layout='constrained')
for ax in axes:
    ax.scatter(d.s,d.height,s=3,c='#9aa4aa',alpha=.4)
    ax.set_ylim(surface0-15,surface0+3);ax.set_ylabel('Altura elipsoidal ATL03 (m)');ax.grid(alpha=.2)
axes[0].set_title('ATL03 nominal · gris: fotones originales (vista limitada en altura)')
axes[1].scatter(d.loc[d.ref_class==40,'s'],d.loc[d.ref_class==40,'height'],s=5,c='#137eab',label='Etiqueta ATL24: fondo')
axes[1].scatter(d.loc[d.ref_class==41,'s'],d.loc[d.ref_class==41,'height'],s=5,c='#c58c14',label='Etiqueta ATL24: superficie')
axes[1].legend();axes[1].set_title('Referencia ATL24 aplicada por índice a las alturas originales ATL03')
axes[2].scatter(d.loc[pred,'s'],d.loc[pred,'height'],s=7,c='#a13673',label='Fondo detectado')
axes[2].plot(d.s,surface,c='#c58c14',lw=1,label='Superficie estimada');axes[2].legend()
axes[2].set_title('Detector exploratorio · histogramas locales de 20 m · tolerancia ±0,40 m')
axes[2].set_xlabel('Distancia a lo largo de la trayectoria dentro de la ventana (m)')
fig.suptitle('Piloto lidar · 2026-04-04 · gt1l\nDetección de fotones; alturas submarinas ATL03 aún sin corrección por refracción')
fig.savefig(OUT/'comparacion_detector.png',dpi=160);plt.close(fig)
baseline=metrics[1];report={'n_fotones':len(d),'superficie_global_elipsoidal_m':surface0,'baseline':baseline,'tramos_con_deteccion':len(bottoms),'advertencia':'Concordancia respecto a ATL24, no validación independiente. Sector elegido con ATL24. Clasificación sobre fotones nominales retornados; no extrapolar al área completa. Sin corrección por refracción ni RMSE de profundidad.'}
(OUT/'evaluacion.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
html='''<!doctype html><html lang="es"><meta charset="utf-8"><title>Piloto ATL03</title><style>body{font:17px system-ui;max-width:1100px;margin:30px auto;padding:20px}img{width:100%}td,th{padding:8px;border-bottom:1px solid #ddd}</style><h1>Detección de fondo en ATL03 y contraste con ATL24</h1><p>Ventana de 1 km, 4 de abril de 2026, haz gt1l. Selección favorable mediante densidad de ATL24; prueba de factibilidad, no muestra representativa.</p><h2>Método</h2><p>Solo fotones de calidad nominal. El modo global de altura aproxima la superficie; cada ventana de 20 m estima su superficie como mediana de fotones a ±0,8 m del modo. Se buscan picos de un histograma suavizado (paso 0,15 m, sigma 1) entre 1 y 20 m debajo de esa superficie. Se selecciona el pico más alto con prominencia ≥0,5 y al menos tres fotones a ±0,40 m. No se usan etiquetas ATL24 en el detector. Son parámetros exploratorios predefinidos; el pico dominante no garantiza ser el fondo.</p><img src="comparacion_detector.png"><h2>Concordancia y sensibilidad</h2><p>Referencia: class_ph=40 en el ATL24 local, enlazado por índice de fotón del mismo haz y adquisición. Precision: proporción de detecciones que ATL24 etiqueta como fondo; recall: fracción del fondo ATL24 recuperada. Negativos: otras etiquetas disponibles. Fotones sin referencia se excluyen de las métricas. La configuración base es 20 m y ±0,40 m; no se seleccionó la combinación con mejor puntuación.</p>'''
html+=pd.DataFrame(metrics).round(3).to_html(index=False)
html+='''<h2>Alcance</h2><p>ATL24 se deriva de los mismos fotones y no sustituye mediciones hidrográficas independientes. Esta comparación evalúa concordancia de detecciones, no exactitud batimétrica. La separación superficie-fondo de ATL03 es aparente: falta corrección por refracción antes de compararla con profundidades corregidas ATL24. No se ha calculado RMSE de profundidad ni presentado un mapa batimétrico validado.</p><p>Documentación: <a href="https://docs.slideruleearth.io/user-guide/icesat2">SlideRule ICESat-2</a>; <a href="https://nsidc.org/data/atl24/versions/3">ATL24 V003</a>.</p></html>'''
(OUT/'piloto.html').write_text(html,encoding='utf-8')
book=nb.v4.new_notebook(cells=[nb.v4.new_markdown_cell('# Piloto lidar ATL03 / ATL24\nAbrir desde la raíz del proyecto y seleccionar panzenu-nisar. Consulta de un recorte y evaluación reproducible. El informe interactivo queda en resultados_atl03/piloto.html. No es validación independiente ni profundidad corregida.'),nb.v4.new_code_cell('%run scripts/piloto_atl03.py'),nb.v4.new_code_cell('%run scripts/evaluar_piloto_atl03.py'),nb.v4.new_code_cell("from IPython.display import Image, display\ndisplay(Image('resultados_atl03/comparacion_detector.png'))"),nb.v4.new_code_cell("import pandas as pd\npd.read_csv('resultados_atl03/sensibilidad_detector.csv')")])
book.metadata.kernelspec={'display_name':'Python (panzenu-nisar)','language':'python','name':'python3'}
if not (ROOT/'ATL03_deteccion_fondo.ipynb').exists():
    nb.write(book,ROOT/'ATL03_deteccion_fondo.ipynb')
print(json.dumps(report,indent=2));print(pd.DataFrame(metrics).to_string(index=False))
