"""Reanalisis aislado con AOI sur; mismas escenas y parametros para comparar."""
from pathlib import Path
import json,shutil,subprocess,sys
import geopandas as gpd
import pandas as pd
import numpy as np
import shapely
R=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1')
W=R/'resultados/reanalisis_sector_sur'
for d in ['scripts','datos','resultados/puntos','resultados/caracterizacion','resultados/perfiles','resultados/sdb_cobertura','resultados_nube/79f4d4484ba8']:(W/d).mkdir(parents=True,exist_ok=True)
area=gpd.read_file(R/'resultados/area_final_radar_sector_sur/area_sector_sur.gpkg').to_crs(4326)
geom=area.geometry.union_all()
area.to_file(W/'datos/area_estudio.geojson',driver='GeoJSON')
pts=gpd.read_file(R/'resultados/area_final_radar_sector_sur/atl24_sector_sur.gpkg')
pts.to_file(W/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados',driver='GPKG')
for f in ['config.json','datos/fechas_sdb_cierre.json']:shutil.copy2(R/f,W/f)
counts=[]
for src in (R/'resultados_nube/79f4d4484ba8').glob('ATL24_*/*.parquet'):
 if src.name not in ['fondo_control_basico.parquet','fondo_confianza_090.parquet']:continue
 d=gpd.read_parquet(src);keep=shapely.covers(geom,d.to_crs(4326).geometry.to_numpy());out=d.loc[keep].copy()
 dest=W/src.relative_to(R);dest.parent.mkdir(parents=True,exist_ok=True);out.to_parquet(dest)
 counts.append({'archivo':src.parent.name,'tabla':src.name,'antes':len(d),'despues':len(out)})
pd.DataFrame(counts).to_csv(W/'balance_recorte.csv',index=False)
print('Recorte parquet completado',flush=True)
# Copias de imagenes cacheadas: no se repite descarga ni se cambia seleccion.
S=R/'resultados/sdb_cobertura';O=W/'resultados/sdb_cobertura'
for day in json.loads((W/'datos/fechas_sdb_cierre.json').read_text()):
 src=S/day;dest=O/day;dest.mkdir(exist_ok=True)
 for name in ['blue.tif','green.tif','red.tif','nir.tif','scl.tif','escena_elegida.json','escena.json']:
  if (src/name).exists():shutil.copy2(src/name,dest/name)
shutil.copy2(R/'resultados/caracterizacion/etopo2022.tif',W/'resultados/caracterizacion/etopo2022.tif')
scripts=['revisar_perfiles_nube.py','comparar_cobertura_nube.py','caracterizar_profundidad_radar.py','contraste_etopo.py','modelar_sdb_cobertura.py','preparar_sdb_cobertura.py','generar_sdb_continua.py','graficar_dominio_sdb.py']
for name in scripts:
 t=(R/'scripts'/name).read_text(encoding='utf-8-sig')
 if name=='caracterizar_profundidad_radar.py':t=t.replace('assert len(d)==88994',f'assert len(d)=={len(pts)}')
 if name=='preparar_sdb_cobertura.py':t=t.replace("rio.open(f['assets']['blue']['href'])","rio.open(dest/'blue.tif')")
 t=t.replace("Path('C:/Users/Viviana/Documents/Maestria/radar_informe1')",f"Path({str(W).replace(chr(92),'/')!r})")
 if name=='graficar_dominio_sdb.py':t=t.replace("C:/Users/Viviana/Documents/Maestria/radar_informe1/resultados/sdb_cobertura",str(O).replace(chr(92),'/'))
 (W/'scripts'/name).write_text(t,encoding='utf-8')
def run(name):
 print('EJECUTANDO',name,flush=True)
 with (W/(name+'.log')).open('w',encoding='utf-8') as log:
  subprocess.run([sys.executable,str(W/'scripts'/name)],cwd=W,stdout=log,stderr=subprocess.STDOUT,check=True)
 print('TERMINADO',name,flush=True)
run('revisar_perfiles_nube.py')
for f in (W/'resultados_nube/79f4d4484ba8/revision_perfiles').glob('*'):
 if f.is_file():shutil.copy2(f,W/'resultados/perfiles'/f.name)
run('comparar_cobertura_nube.py');run('caracterizar_profundidad_radar.py');run('contraste_etopo.py')
# Preparar invoca modelar al terminar: reajuste y evaluacion completa.
run('preparar_sdb_cobertura.py');run('generar_sdb_continua.py');run('graficar_dominio_sdb.py')
old=pd.read_csv(S/'metricas.csv');new=pd.read_csv(O/'metricas.csv')
cmp=old.merge(new,on=['evaluacion','modelo'],suffixes=('_original','_sur'))
for col in ['RMSE_m','MAE_m','R2','sesgo_m']:cmp['cambio_'+col]=cmp[col+'_sur']-cmp[col+'_original']
cmp.to_csv(W/'comparacion_metricas.csv',index=False)
a=pd.read_csv(S/'muestras_todas.csv');b=pd.read_csv(O/'muestras_todas.csv')
def used(d):
 n=d.groupby('fecha').size();return d[d.fecha.isin(n[n>=50].index)].sort_values(['fecha','row','col']).reset_index(drop=True)
a,b=used(a),used(b);cols=['x','y','depth','blue','green','red','nir','ratio','ndwi']
identical=len(a)==len(b) and np.allclose(a[cols],b[cols],rtol=0,atol=1e-10)
report={'n_atl24_sur':len(pts),'n_optico_original':len(a),'n_optico_sur':len(b),'muestras_opticas_identicas':bool(identical),'escenas':'Mismas escenas cacheadas para aislar efecto del dominio; no se repitio seleccion de imagenes.','evaluacion':'Mismos parametros; cinco particiones por bloques y leave-one-scene-out. No se ajusto dominio buscando mejor RMSE.','advertencia':'Area delimitada a partir de presencia de puntos: ocupacion de celdas no comparable como mejora de cobertura independiente.'}
(W/'comparacion_resumen.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True),flush=True)
print(cmp[['evaluacion','modelo','RMSE_m_original','RMSE_m_sur','cambio_RMSE_m']].to_string(index=False),flush=True)
