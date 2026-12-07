"""Evaluacion por profundidad de referencia; no reajusta modelos ni usa entrenamiento."""
from pathlib import Path
import json,shutil
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];O=R/'resultados/sector_continuo/revision_radar';F=R/'resultados/sector_continuo/fusion'
d=pd.read_csv(F/'predicciones_test.csv');models=['s2_directo','idw_fusion','kr_fusion','idw_atl24','kr_atl24'];d[models]=d[models].replace(-9999,np.nan)
labels=['0–5','>5–10','>10–20'];d['estrato']=pd.cut(d.depth,[0,5,10,20],labels=labels,right=True)
common=np.isfinite(d[['depth']+models]).all(axis=1)
rows=[]
for support in ['comun','disponible']:
 for model in models:
  keep=common if support=='comun' else np.isfinite(d[['depth',model]]).all(axis=1)
  for label in labels:
   z=d[keep & (d.estrato==label)];e=z[model]-z.depth
   rows.append(dict(soporte=support,modelo=model,estrato=label,n=len(z),n_reservados=int((d.estrato==label).sum()),sesgo=e.mean(),RMSE=np.sqrt((e**2).mean()),MAE=e.abs().mean()))
t=pd.DataFrame(rows);t.to_csv(O/'errores_por_profundidad.csv',index=False)
# Evaluaciones previas independientes de la reserva final.
p=pd.read_csv(R/'resultados/sdb_cobertura/predicciones_validacion.csv');p['estrato']=pd.cut(p.depth,[0,5,10,20],labels=labels);rr=[]
for scheme,z in p.groupby('evaluacion'):
 for model in ['Random Forest','Razon azul-verde']:
  for label in labels:
   v=z[(z.estrato==label)&np.isfinite(z[model])];e=v[model]-v.depth
   rr.append(dict(evaluacion=scheme,modelo=model,estrato=label,n=len(v),sesgo=e.mean(),RMSE=np.sqrt((e**2).mean())))
pd.DataFrame(rr).to_csv(O/'errores_por_profundidad_cv.csv',index=False)
train=pd.read_csv(F/'entrenamiento_optico.csv');train['estrato']=pd.cut(train.depth,[0,5,10,20],labels=labels)
counts=pd.DataFrame([dict(estrato=l,entrenamiento=int((train.estrato==l).sum()),reserva_total=int((d.estrato==l).sum()),reserva_comun=int(((d.estrato==l)&common).sum())) for l in labels]);counts.to_csv(O/'soporte_por_profundidad.csv',index=False)
names={'s2_directo':'RF directo','idw_fusion':'IDW integrado','kr_fusion':'Kriging integrado'}
fig,axs=plt.subplots(1,2,figsize=(10,4),layout='constrained');x=np.arange(3)
for k,(model,name) in enumerate(names.items()):
 z=t[(t.soporte=='comun')&(t.modelo==model)].set_index('estrato').loc[labels]
 for ax,metric in zip(axs,['sesgo','RMSE']):ax.bar(x+(k-1)*.24,z[metric],width=.24,label=name)
for ax in axs:
 ax.set_xticks(x,[f'{l} m\nn={n}' for l,n in zip(labels,counts.reserva_comun)]);ax.set_xlabel('Estrato según ATL24 reservado');ax.axhline(0,color='black',lw=.6);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
axs[0].set_ylabel('Sesgo: predicción − ATL24 (m)');axs[1].set_ylabel('RMSE (m)');axs[0].legend(fontsize=8)
fig.savefig(O/'errores_profundidad.png',dpi=220,bbox_inches='tight');fig.savefig(O/'errores_profundidad.pdf',bbox_inches='tight');plt.close(fig)
shutil.copy2(O/'errores_profundidad.png',R/'documentos/radar/recursos/final/errores_profundidad.png')
print(t[(t.soporte=='comun')&t.modelo.isin(names)].to_string(index=False));print(counts.to_string(index=False))
