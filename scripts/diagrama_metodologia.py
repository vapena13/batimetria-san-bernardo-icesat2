from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch

R=Path(__file__).resolve().parents[1]
O=R/'documentos/radar/recursos/metodologia';O.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'pdf.fonttype':42,'svg.fonttype':'none'})
fig,ax=plt.subplots(figsize=(14,14));fig.subplots_adjust(0,0,1,1);ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
blue='#17617b';orange='#9b5b16';purple='#694385';gray='#43505b'
def box(x,y,w,h,text,color=gray,fill='#f4f6f8',fs=11,bold=False):
 ax.add_patch(FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle='round,pad=0.006,rounding_size=0.009',linewidth=1.2,edgecolor=color,facecolor=fill,zorder=3))
 ax.text(x,y,text,ha='center',va='center',fontsize=fs,color='#172b38',weight='bold' if bold else 'normal',linespacing=1.3,zorder=4)
def arrow(x,y,xx,yy,color=gray,dash=False):
 ax.add_patch(FancyArrowPatch((x,y),(xx,yy),arrowstyle='-|>',mutation_scale=12,lw=1.25,color=color,linestyle='--' if dash else '-',zorder=2))
def line(points,color=gray,dash=False):
 ax.plot(*zip(*points),color=color,lw=1.25,ls='--' if dash else '-',zorder=1)

box(.5,.953,.76,.052,'DELIMITACIÓN DEL ESTUDIO\nSan Bernardo · dominio continuo · sistema de referencia',bold=True)
box(.5,.875,.76,.052,'ADQUISICIÓN MULTIFECHA ATL24 V003\nConsulta CMR → coincidencia AMS → extracción SlideRule',bold=True)
box(.5,.792,.76,.060,'SELECCIÓN Y CONTROL DE CALIDAD\nRecorte espacial · fondo · calidad · confianza ≥ 0,90 · duplicados\nProfundidad = altura de superficie − altura de fondo',fs=11,bold=True)
arrow(.5,.921,.5,.907);arrow(.5,.843,.5,.828)
xs=[.175,.5,.825]
line([(.5,.756),(.5,.735),(.175,.735)]);line([(.5,.735),(.825,.735)])
for x in xs:arrow(x,.735,x,.714)
for x,title,c in zip(xs,['A · EVIDENCIA DIRECTA','B · EVIDENCIA CONCORDANTE','C · EVIDENCIA EXPERIMENTAL'],[blue,orange,purple]):
 box(x,.691,.298,.033,title,c,fs=10.5,bold=True)

left=[(.617,.080,'CARACTERIZACIÓN ATL24\nCobertura por celdas · profundidades\nP05, mediana, P95 · perfiles'),(.505,.080,'SENSIBILIDAD Y ADQUISICIÓN\nUmbrales de confianza\nHaces · iluminación · diagnóstico Kd'),(.391,.080,'CONTRASTE REGIONAL\nATL24 frente a ETOPO\nAgregación al soporte de sus celdas'),(.277,.080,'CONTEXTO BIÓTICO\nCruce con unidades cartografiadas\nProfundidad por unidad y celda')]
mid=[(.617,.080,'FOTONES ATL03\nDos ventanas de 1 km\nMisma fecha y haz'),(.505,.080,'DETECCIÓN DEL FONDO\nHistogramas y DBSCAN\nAjuste y transferencia entre ventanas'),(.391,.080,'CONCORDANCIA CON ATL24\nRecuperación · precisión · F1\nCoincidencias y omisiones'),(.277,.080,'COMPROBACIÓN DE REFRACCIÓN\nAlturas aparentes y corregidas\nComparación de fotones coincidentes')]
for x,items,c in [(.175,left,blue),(.5,mid,orange)]:
 prev=.668
 for y,h,txt in items:
  box(x,y,.285,h,txt,c,fs=10.7)
  arrow(x,prev,x,y+h/2+.007,c);prev=y-h/2-.007

box(.825,.615,.29,.085,'SENTINEL-2 L2A + ATL24\nFechas próximas · máscara de agua\nB2, B3, B4, B8, razón azul-verde, NDWI\nCorrespondencias por píxel y fecha',purple,fs=10.3)
arrow(.825,.668,.825,.664,purple)
box(.825,.513,.29,.065,'EVALUACIONES PREVIAS\nRF y regresión de razón de bandas\nBloques espaciales / reserva por escena',purple,fs=10.3)
arrow(.825,.566,.825,.552,purple)
box(.825,.428,.29,.052,'ENSAYO FINAL: SEPARAR DATOS\nBloques de 1 km · exclusión de 100 m',purple,fs=10.3,bold=True)
arrow(.825,.474,.825,.460,purple)
box(.746,.351,.135,.047,'ENTRENAMIENTO\nAjustar RF',purple,fs=9.7)
box(.906,.351,.125,.047,'RESERVA ATL24\nSolo evaluación',purple,fill='#f1e9f7',fs=9.5,bold=True)
line([(.825,.396),(.825,.386),(.746,.386)],purple);line([(.825,.386),(.906,.386)],purple)
arrow(.746,.386,.746,.381,purple);arrow(.906,.386,.906,.381,purple)
box(.746,.260,.135,.088,'RF → mapa S2\n31/03/2026\nPseudoobservaciones\n+ ATL24 de ajuste\n→ IDW / kriging',purple,fs=9.6)
arrow(.746,.321,.746,.310,purple)
box(.825,.155,.29,.072,'EVALUACIÓN FINAL COMÚN\nSesgo · MAE · RMSE · R²\nPor profundidad ATL24: 0–5, >5–10, >10–20 m',purple,fs=10)
arrow(.746,.210,.746,.197,purple)
arrow(.906,.321,.906,.197,purple,dash=True)
ax.text(.945,.257,'Sin entrar\nal ajuste',ha='center',va='center',fontsize=8.5,color=purple)

line([(.175,.231),(.175,.095),(.5,.095)],blue)
line([(.5,.231),(.5,.095)],orange)
line([(.825,.113),(.825,.095),(.5,.095)],purple)
arrow(.5,.095,.5,.080)
box(.5,.048,.89,.048,'SÍNTESIS: HALLAZGOS, LIMITACIONES Y APLICACIONES\nCaracterización somera · apoyo al reconocimiento de parcelas · necesidades de verificación',fs=11,bold=True)
for ext in ['png','pdf','svg']:fig.savefig(O/f'flujo_metodologico.{ext}',dpi=250,facecolor='white',bbox_inches='tight',pad_inches=.10)
plt.close(fig)
print(O)
