from pathlib import Path
import json
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import box
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'resultados_nube/79f4d4484ba8'
OUT=BASE/'revision_cobertura';OUT.mkdir(exist_ok=True)
aoi=gpd.read_file(ROOT/'datos/area_estudio.geojson').to_crs(32618).geometry.union_all()
pieces=[]
for f in BASE.glob('ATL24_*/fondo_confianza_090.parquet'):
    d=gpd.read_parquet(f)
    if not d.empty:pieces.append(d.to_crs(32618))
d=gpd.GeoDataFrame(pd.concat(pieces,ignore_index=True),crs=32618)
d['fecha']=d.archivo.str[6:14];d['x']=d.geometry.x;d['y']=d.geometry.y
d['profundidad_m']=d.surface_h.astype(float)-d.ortho_h.astype(float)
cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
old=d[d.archivo.isin(cfg['archivos'])].copy()
rows=[];grids={}
for size in (100,250,500):
    x0=np.floor(aoi.bounds[0]/size)*size;y0=np.floor(aoi.bounds[1]/size)*size
    def keys(z):return list(zip(np.floor((z.x-x0)/size).astype(int),np.floor((z.y-y0)/size).astype(int)))
    allkeys=keys(d);oldkeys=set(keys(old));occupied=set(allkeys)
    dates={}
    for key,date in zip(allkeys,d.fecha):dates.setdefault(key,set()).add(date)
    cells=[]
    for ix in range(int(np.ceil((aoi.bounds[2]-x0)/size))):
        for iy in range(int(np.ceil((aoi.bounds[3]-y0)/size))):
            g=box(x0+ix*size,y0+iy*size,x0+(ix+1)*size,y0+(iy+1)*size).intersection(aoi)
            if g.area<=0:continue
            key=(ix,iy)
            cells.append(dict(ix=ix,iy=iy,geometry=g,inicial=key in oldkeys,ampliado=key in occupied,fechas=len(dates.get(key,set()))))
    grid=gpd.GeoDataFrame(cells,crs=32618);grids[size]=grid
    for name,col in [('Inicial','inicial'),('Ampliado','ampliado')]:
        area=grid.loc[grid[col]].area.sum()/1e6
        rows.append(dict(celda_m=size,conjunto=name,celdas_ocupadas=int(grid[col].sum()),celdas_totales=len(grid),area_celdas_ocupadas_km2=area,porcentaje_area_celdas=100*area/(aoi.area/1e6)))
summary=pd.DataFrame(rows);summary.to_csv(OUT/'cobertura_por_resolucion.csv',index=False)
grid=grids[250];grid.to_file(OUT/'cobertura_250m.gpkg',layer='celdas',driver='GPKG')
plt.rcParams.update({'font.size':10,'savefig.dpi':160})
fig,axes=plt.subplots(1,3,figsize=(15,6),layout='constrained')
for ax in axes:
    gpd.GeoSeries([aoi],crs=32618).plot(ax=ax,color='#f4f5f4',edgecolor='#647782',linewidth=.7)
    ax.set_aspect('equal');ax.set_xlabel('Este UTM 18N (m)');ax.tick_params(axis='x',rotation=30)
axes[0].scatter(old.x,old.y,s=.35,color='#166a8c');axes[0].set_title(f'Inicial · {len(old):,} puntos · {old.fecha.nunique()} fechas')
axes[1].scatter(d.x,d.y,s=.35,color='#166a8c');axes[1].set_title(f'Ampliado · {len(d):,} puntos · {d.fecha.nunique()} fechas')
grid[grid.ampliado].plot(ax=axes[2],column='fechas',cmap='viridis',legend=True,legend_kwds={'label':'Fechas distintas por celda','shrink':.6})
axes[2].set_title('Celdas de 250 m con observaciones');axes[0].set_ylabel('Norte UTM 18N (m)')
fig.suptitle('Cobertura del muestreo: los espacios sin puntos no están medidos\nÁrea de referencia: ventana recortada al parque; incluye tierra y agua',fontsize=12)
fig.savefig(OUT/'comparacion_cobertura.png');plt.close(fig)
# Contraste espacial entre fechas: vecinos ≤50 m, profundidad relativa a superficie local.
xy=d[['x','y']].to_numpy();tree=cKDTree(xy)
deep=d[d.profundidad_m>25];checks=[]
for idx,r in deep.iterrows():
    ids=tree.query_ball_point([r.x,r.y],50)
    v=d.iloc[ids];v=v[v.fecha!=r.fecha].copy()
    if len(v):
        v['dist']=np.hypot(v.x-r.x,v.y-r.y)
        nearest=v.loc[v.dist.idxmin()]
        # Igual peso para cada fecha, evitando que una pasada densa domine.
        med=v.groupby('fecha').profundidad_m.median().median()
        dist=float(nearest.dist);diff=r.profundidad_m-med
    else:med=dist=diff=np.nan
    checks.append(dict(archivo=r.archivo,gt=r['gt'],index_ph=r.index_ph,fecha=r.fecha,profundidad_m=r.profundidad_m,vecinos_50m=len(v),fechas_vecinas=v.fecha.nunique(),distancia_min_m=dist,mediana_entre_fechas_m=med,diferencia_m=diff))
checks=pd.DataFrame(checks);checks.to_csv(OUT/'contraste_extremos_50m.csv',index=False)
perdate=d.groupby('fecha').agg(n=('archivo','size'),mediana_m=('profundidad_m','median'),max_m=('profundidad_m','max')).reset_index()
perdate.to_csv(OUT/'resumen_fechas.csv',index=False)
info={'area_aoi_km2':aoi.area/1e6,'fechas':int(d.fecha.nunique()),'puntos':len(d),'puntos_iniciales':len(old),'extremos':len(checks),'extremos_con_vecinos_otra_fecha_50m':int((checks.fechas_vecinas>0).sum()),'extremos_sin_vecinos_50m':int((checks.fechas_vecinas==0).sum())}
(OUT/'resumen.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
html='''<!doctype html><html lang="es"><meta charset="utf-8"><title>Cobertura espacial ATL24</title><style>body{font:17px system-ui;max-width:1250px;margin:30px auto;padding:20px;color:#163643}img{width:100%}td,th{padding:8px;border-bottom:1px solid #ddd}table{border-collapse:collapse;font-size:14px}</style><h1>Cobertura espacial y contraste entre fechas</h1><p>Se compara el muestreo local inicial con todos los puntos retenidos de la extracción. La cuadrícula está anclada a múltiplos de su tamaño en UTM 18N.</p><img src="comparacion_cobertura.png"><h2>Ocupación de celdas</h2><p>El porcentaje expresa el área de las celdas que contienen al menos un punto, recortadas al AOI. No es porcentaje de fondo marino medido ni superficie apta para interpolación. Aumenta al usar celdas mayores. El AOI incluye tierra y agua; falta una máscara marina independiente.</p>'''
html+=summary.round(3).to_html(index=False)
html+='''<h2>Retornos mayores de 25 m: contexto de otras fechas</h2><p>Se buscan observaciones seleccionadas de otras fechas a ≤50 m. La referencia es la mediana de las medianas por fecha. Ausencia de vecinos no demuestra error. Las diferencias pueden reflejar posición, pendiente, variación temporal o clasificación; este contraste no sustituye validación hidrográfica y no se eliminó ningún punto.</p>'''
html+=checks.round(3).to_html(index=False)
(OUT/'cobertura.html').write_text(html+'</html>',encoding='utf-8')
print(info);print(summary.to_string(index=False));print(checks[['fecha','profundidad_m','fechas_vecinas','mediana_entre_fechas_m','diferencia_m']].to_string(index=False))
