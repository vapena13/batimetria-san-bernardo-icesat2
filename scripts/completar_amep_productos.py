"""IDW final y figuras AMEP; mismos parámetros y registros que la evaluación."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import rasterio as rio
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
R=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1'); O=R/'resultados/sdb_cobertura'
df=pd.read_csv(O/'muestras_todas.csv');sz=df.groupby('fecha').size();df=df[df.fecha.isin(sz[sz>=50].index)].reset_index(drop=True)
with rio.open(O/'distancia_muestras_20260331.tif') as src:
    distance=src.read(1);profile=src.profile.copy();tr=src.transform;b=src.bounds
mask=(distance>=0)&(distance<=500)
rr,cc=np.where(mask);x,y=rio.transform.xy(tr,rr,cc)
tree=cKDTree(df[['x','y']]);d,idx=tree.query(np.column_stack([x,y]),k=12)
w=1/np.maximum(d,1)**2
z=(w*df.depth.to_numpy()[idx]).sum(1)/w.sum(1)
assert np.isfinite(z).all() and z.min()>=.5 and z.max()<=20
out=np.full(mask.shape,-9999,dtype='float32');out[rr,cc]=z
with rio.open(O/'profundidad_idw_multifecha.tif','w',**profile) as dst:dst.write(out,1)
extent=[b.left,b.right,b.bottom,b.top]
fig,axes=plt.subplots(1,3,figsize=(13,6),layout='constrained')
for ax,name,title in zip(axes,['profundidad_idw_multifecha.tif','profundidad_continua_20260331_razon.tif','profundidad_continua_20260331_rf.tif'],['IDW: 12 vecinos, potencia 2','Razón azul-verde','Random Forest']):
    with rio.open(O/name) as src:a=src.read(1)
    a=np.ma.masked_where((a==-9999)|(~mask),a)
    im=ax.imshow(a,extent=extent,cmap='viridis_r',vmin=.5,vmax=20)
    ax.set(title=title,xlabel='Este UTM 18N (m)',ylabel='Norte (m)');ax.tick_params(labelsize=7)
fig.colorbar(im,ax=axes.tolist(),label='Profundidad estimada (m)',shrink=.7)
fig.suptitle('Comparación cartográfica en agua válida a ≤500 m de muestras\nIDW multifecha; modelos ópticos aplicados al 31 de marzo de 2026')
fig.savefig(O/'comparacion_idw_optica.png',dpi=180);plt.close(fig)
report={'n_pixeles_fecha':len(df),'n_ubicaciones':len(df.groupby(['x','y'])),'pixeles_mapa':len(z),'area_km2':len(z)*abs(tr.a*tr.e)/1e6,'k':12,'potencia':2,'distancia_minima_m':1,'radio_representacion_m':500,'profundidad_min':float(z.min()),'profundidad_max':float(z.max()),'duplicados_temporales':'Se mantienen registros pixel-fecha como en la evaluacion; varias fechas de una ubicacion pueden ocupar vecinos. No se atribuye exactitud de interpolacion en puntos coincidentes.'}
(O/'idw_manifest.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
print(json.dumps(report,ensure_ascii=True))

def diagram(filename,labels,footer):
    fig,ax=plt.subplots(figsize=(10,7));ax.set(xlim=(0,10),ylim=(0,8));ax.axis('off')
    for i,(heading,body) in enumerate(labels):
        y=6.5-i*1.65
        ax.add_patch(FancyBboxPatch((.6,y),8.8,1.25,boxstyle='round,pad=.12',facecolor=['#e5f1f4','#e8efe4','#fff0d4','#eee7f5'][i],edgecolor='#24566a'))
        ax.text(5,y+.91,heading,ha='center',va='center',weight='bold',fontsize=12)
        ax.text(5,y+.40,body,ha='center',va='center',fontsize=10)
        if i<3:ax.annotate('',xy=(5,y-.38),xytext=(5,y-.12),arrowprops={'arrowstyle':'->','lw':1.5})
    ax.text(5,.1,footer,ha='center',va='bottom',fontsize=9)
    fig.savefig(O/filename,dpi=180,bbox_inches='tight');plt.close(fig)
diagram('sistema_amep.png',[
 ('I. Modelo conceptual','Problema: muestreo por trayectorias y vacíos espaciales\nSistema: fondo somero, columna de agua y observación satelital'),
 ('II. Formulación cuantitativa','ATL24 + Sentinel-2 → registros píxel-fecha\nIDW por distancia; razón azul-verde y Random Forest por reflectancia'),
 ('III. Evaluación','Bloques espaciales de 1 km + separación de 100 m\nReserva de una escena óptica completa; comparación con ATL24'),
 ('IV. Uso del modelo','Mapas exploratorios y diagnóstico de soporte\nIdentificar vacíos y orientar observaciones futuras')],
 'Adaptación del enfoque de Grant et al. (2001); modelo espacial empírico, no simulación dinámica.')
diagram('validacion_amep.png',[
 ('Datos comunes','14.453 registros píxel-fecha; 11 fechas ATL24 y 10 escenas Sentinel-2'),
 ('Dos pruebas separadas','Espacial: cinco particiones por bloques de 1 km\nTemporal: dejar una escena completa fuera'),
 ('Ajustar solo con entrenamiento','Espacial: excluir entrenamiento a <100 m de puntos reservados\nTemporal: agrupar fechas lidar que comparten escena'),
 ('Predecir registros reservados','Media, IDW, razón azul-verde y Random Forest\nMAE, RMSE, sesgo y R²; ponderación igual por registro')],
 'La prueba temporal permite coincidencia espacial. ATL24 no es una referencia hidrográfica independiente.')
