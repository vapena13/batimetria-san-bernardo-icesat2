"""DBSCAN anisotrópico fijo: ajuste favorable y transferencia a ventana variable.
No reproduce AE-DBSCAN de Xie et al. (2024). No cambia datos ni correcciones.
"""
from pathlib import Path
import json,hashlib,itertools,platform
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import DBSCAN
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'resultados_atl03/comparacion'
OUT=ROOT/'resultados_atl03/dbscan';OUT.mkdir(exist_ok=True)

def detect_dbscan(observations,scale_x,scale_z,min_samples):
    """Entradas: solo distancia, altura y superficie estimada desde ATL03."""
    apparent=observations.superficie-observations.height
    eligible=np.isfinite(observations[['s','height','superficie']]).all(axis=1)&apparent.between(1,20)
    labels=np.full(len(observations),-2,dtype=int)
    if eligible.any():
        x=np.column_stack([observations.loc[eligible,'s']/scale_x,observations.loc[eligible,'height']/scale_z])
        labels[eligible]=DBSCAN(eps=1,min_samples=min_samples,metric='euclidean',algorithm='kd_tree',n_jobs=1).fit_predict(x)
    return labels>=0,labels,eligible.to_numpy()

def metrics(d,pred):
    truth=d.ref_class.eq(40).to_numpy();valid=d.ref_class.notna().to_numpy()
    tp=int((pred&truth&valid).sum());fp=int((pred&~truth&valid).sum());fn=int((~pred&truth&valid).sum());tn=int((~pred&~truth&valid).sum())
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=tp/(tp+fp) if tp+fp else 0.,recall=tp/(tp+fn) if tp+fn else 0.,f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.,sin_etiqueta=int((~valid).sum()),detectados_sin_etiqueta=int((pred&~valid).sum()))

# Solo el conjunto favorable se carga para seleccionar parámetros.
train=pd.read_csv(SOURCE/'favorable_fotones.csv').sort_values(['s','ph_index']).reset_index(drop=True)
assert not train.ph_index.duplicated().any()
search=[]
for a,b,m in itertools.product([10.,20.,40.],[.25,.5,1.],[3,5,8]):
    pred,_,_=detect_dbscan(train[['s','height','superficie']],a,b,m)
    search.append(dict(escala_x_m=a,escala_z_m=b,min_samples=m,**metrics(train,pred)))
grid=pd.DataFrame(search).sort_values(['f1','precision','recall','escala_x_m','escala_z_m','min_samples'],ascending=[False,False,False,True,True,True],kind='stable')
grid.to_csv(OUT/'ajuste_solo_favorable.csv',index=False)
best=grid.iloc[0];chosen=dict(escala_x_m=float(best.escala_x_m),escala_z_m=float(best.escala_z_m),min_samples=int(best.min_samples),eps=1.)
(OUT/'parametros_fijos.json').write_text(json.dumps(chosen,indent=2),encoding='utf-8')
# La ventana variable se carga DESPUÉS de congelar parámetros.
datasets={'favorable':train,'variable':pd.read_csv(SOURCE/'variable_fotones.csv').sort_values(['s','ph_index']).reset_index(drop=True)}
rows=[];depthrows=[];hashes={}
fig,axes=plt.subplots(2,2,figsize=(14,9),sharex=True,sharey=True,layout='constrained')
for ri,(case,d) in enumerate(datasets.items()):
    assert not d.ph_index.duplicated().any()
    assert d.quality_ph.eq(0).all()
    pred,labels,eligible=detect_dbscan(d[['s','height','superficie']],chosen['escala_x_m'],chosen['escala_z_m'],chosen['min_samples'])
    original=d.detectado.to_numpy(dtype=bool)
    hashes[case]=hashlib.sha256((SOURCE/f'{case}_fotones.csv').read_bytes()).hexdigest()
    for ci,(method,mask) in enumerate([('Histogramas',original),('DBSCAN',pred)]):
        stat=dict(caso=case,metodo=method,papel='ajuste/resustitución' if case=='favorable' else 'transferencia espacial dirigida',**metrics(d,mask))
        truth=d.ref_class.eq(40).to_numpy()
        stat['fondo_fuera_busqueda']=int((truth&~eligible).sum())
        stat['recall_dentro_busqueda']=int((mask&truth&eligible).sum())/int((truth&eligible).sum()) if (truth&eligible).any() else 0
        rows.append(stat)
        ax=axes[ri,ci]
        ax.scatter(d.s,d.height,s=3,c='#bac1c5',alpha=.5)
        ax.scatter(d.loc[truth,'s'],d.loc[truth,'height'],s=11,c='#1881a1',label='Fondo ATL24')
        ax.scatter(d.loc[mask,'s'],d.loc[mask,'height'],s=4,c='#ad2869',label=method)
        ax.set_title(f'{case} · {method}\nRecuperación {stat["recall"]:.1%} · Precisión {stat["precision"]:.1%} · F1 {stat["f1"]:.3f}')
        ax.set(xlim=(0,1000),ylim=(-28,2),xlabel='Distancia en la ventana (m)',ylabel='Altura elipsoidal ATL03 (m)');ax.grid(alpha=.15);ax.legend(fontsize=8,loc='lower right')
        # Misma superficie y corrección ya calculadas; se evalúan solo coincidencias.
        matched=d[mask&truth].copy();matched['bin20']=np.floor(matched.s/20).astype(int)
        agg=matched.groupby('bin20').agg(n=('ph_index','size'),pred=('prof_corregida','median'),ref=('prof_atl24','median'))
        agg=agg[agg.n>=3];delta=agg.pred-agg.ref
        depthrows.append(dict(caso=case,metodo=method,bins=len(agg),sesgo_m=float(delta.mean()),mae_m=float(delta.abs().mean()),rmse_m=float(np.sqrt((delta**2).mean()))))
    d['dbscan_detectado']=pred;d['dbscan_grupo']=labels;d['dentro_busqueda']=eligible
    d.to_csv(OUT/f'{case}_clasificado.csv',index=False)
fig.suptitle('Comparación de detectores ATL03 con referencia ATL24\nDBSCAN: parámetros ajustados solo en el tramo favorable; sin reajuste en el variable',fontsize=13)
fig.savefig(OUT/'comparacion_detectores.png',dpi=160);plt.close(fig)
table=pd.DataFrame(rows);table.to_csv(OUT/'metricas_detectores.csv',index=False)
depth=pd.DataFrame(depthrows);depth.to_csv(OUT/'profundidad_condicional.csv',index=False)
manifest=dict(parametros=chosen,candidatos=27,seleccion='F1 favorable máximo; desempate precisión, recuperación, escalas menores y min_samples menor',entradas_sha256=hashes,sklearn=sklearn.__version__,python=platform.python_version(),alcance='Dos ventanas dirigidas, misma fecha y haz. No es AE-DBSCAN ni validación hidrográfica independiente.')
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
html='''<!doctype html><html lang="es"><meta charset="utf-8"><title>Histogramas y DBSCAN</title><style>body{font:17px system-ui;max-width:1250px;margin:30px auto;padding:20px;color:#183b48}img{width:100%}td,th{padding:8px;border-bottom:1px solid #ddd}table{border-collapse:collapse;font-size:14px}</style><h1>Histogramas locales frente a DBSCAN</h1><p>Se conservan los fotones, estimación de superficie y corrección por refracción del ejercicio anterior. DBSCAN opera sobre (distancia/a, altura/b) con eps=1. La vecindad equivale a una elipse de semiejes a y b en las unidades originales; no es el procedimiento adaptativo de Xie et al. (2024). Todos los grupos encontrados debajo de la superficie se consideran candidatos de fondo: la densidad por sí sola no demuestra su naturaleza.</p><p>Para ambos métodos se mantiene como dominio de búsqueda aproximadamente 1–20 m de separación aparente bajo la superficie. DBSCAN aplica exactamente ese recorte; la tolerancia alrededor del pico del histograma puede alcanzar levemente sus bordes. Los puntos fuera de búsqueda siguen contando como omisiones en la recuperación total.</p>'''
html+=f'<h2>Parámetros fijados</h2><p>a={chosen["escala_x_m"]:g} m; b={chosen["escala_z_m"]:g} m; min_samples={chosen["min_samples"]}; eps=1. Se examinaron 27 combinaciones solo en la ventana favorable. El mínimo incluye el propio punto. Se seleccionó el mayor F1 y se aplicaron los parámetros sin cambios a la ventana variable.</p>'
html+='<p>Las métricas favorables son de ajuste y no una prueba independiente. La ventana variable es una transferencia dirigida dentro de la misma fecha y haz; no fue una prueba ciega y su selección ya se conocía. La inferencia queda restringida a estas ventanas.</p><img src="comparacion_detectores.png"><h2>Concordancia de detección</h2>'
html+=table.round(3).to_html(index=False)
html+='<h2>Profundidad: comparación condicional</h2><p>Mismas fórmulas, superficie e índices de refracción que antes. Solo se evalúan medianas de fotones que ambos, detector y ATL24, consideran fondo, en bins de 20 m con ≥3 coincidencias. Los métodos pueden seleccionar conjuntos distintos; estos errores no son una comparación de exactitud sobre una muestra común, ni incorporan las omisiones.</p>'
html+=depth.round(4).to_html(index=False)
html+='''<h2>Limitaciones</h2><p>ATL24 procede de los mismos fotones. Sin etiqueta ATL24 no se computa acierto ni error. No hay referencia hidrográfica independiente, corrección de marea ni validación sobre todo San Bernardo. Los parámetros óptimos aquí no se deben extrapolar a todo el conjunto.</p><p>Antecedente: Xie et al. (2024), <a href="https://doi.org/10.3390/rs16030511">Nearshore Bathymetry from ICESat-2 LiDAR and Sentinel-2 Imagery Datasets Using Physics-Informed CNN</a>. Implementación: <a href="https://scikit-learn.org/stable/modules/generated/sklearn.cluster.DBSCAN.html">scikit-learn DBSCAN</a>. No se implementó su red PI-CNN, su adaptación automática de parámetros ni su corrección de marea.</p></html>'''
(OUT/'comparacion.html').write_text(html,encoding='utf-8')
print('PARAMETROS',chosen);print(table[['caso','metodo','tp','fp','fn','precision','recall','f1','fondo_fuera_busqueda']].to_string(index=False));print(depth.to_string(index=False))
