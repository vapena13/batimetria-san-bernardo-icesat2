"""Dominio final de Radar: buffer 500 m ATL24 intersectado con AOI original.
Conserva entradas, modelos y resultados extendidos. Ejecutar con panzenu-nisar.
"""
from pathlib import Path
import json
import numpy as np
import geopandas as gpd
import shapely
import rasterio as rio
from rasterio.mask import mask
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1')
OUT=ROOT/'resultados/area_final_radar'
OUT.mkdir(parents=True,exist_ok=True)
points=gpd.read_file(ROOT/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados').to_crs(32618)
aoi=gpd.read_file(ROOT/'datos/area_estudio.geojson').to_crs(32618)
original=shapely.make_valid(shapely.union_all(aoi.geometry.to_numpy()))
coords=np.unique(np.column_stack([points.geometry.x,points.geometry.y]),axis=0)
# Unión por lotes para limitar memoria, preservando corredores y vacíos.
chunks=[]
for i in range(0,len(coords),2000):
    geom=shapely.points(coords[i:i+2000])
    chunks.append(shapely.union_all(shapely.buffer(geom,500,quad_segs=16)))
    print('Buffer:',min(i+2000,len(coords)),'/',len(coords),flush=True)
final=shapely.make_valid(shapely.intersection(shapely.union_all(chunks),original))
assert not final.is_empty and final.is_valid
assert final.difference(original).area<.01
included=shapely.covers(final,points.geometry.to_numpy())
assert included.all(),f'{(~included).sum()} puntos quedaron fuera: revisar antes de continuar'
gdf=gpd.GeoDataFrame({'nombre':['Dominio proximo a observaciones ATL24'],'buffer_m':[500],'n_puntos':[len(points)],'area_km2':[final.area/1e6]},geometry=[final],crs=32618)
gdf.to_file(OUT/'area_estudio_final.gpkg',layer='area_final_500m',driver='GPKG')
gdf.to_crs(4326).to_file(OUT/'area_estudio_final.geojson',driver='GeoJSON')
gpd.GeoDataFrame({'nombre':['Dominio original de consulta']},geometry=[original],crs=32618).to_file(OUT/'area_estudio_final.gpkg',layer='dominio_original',driver='GPKG')
report={'criterio':'Union de buffers de 500 m de TODOS los puntos ATL24 seleccionados, intersectada con el AOI original. No es cobertura medida continua ni delimitacion exclusivamente marina.',
 'crs_calculo':'EPSG:32618','radio_m':500,'puntos_atl24':len(points),'posiciones_unicas':len(coords),'puntos_conservados':int(included.sum()),
 'area_original_km2':original.area/1e6,'area_final_km2':final.area/1e6,
 'modelo_reentrenado':False,'metricas_recalculadas':False,'rasters':{}}
source=ROOT/'resultados/sdb_cobertura'
files=['profundidad_continua_20260331_rf.tif','profundidad_continua_20260331_razon.tif','distancia_muestras_20260331.tif','dominio_prediccion_20260331.tif']
for name in files:
 with rio.open(source/name) as src:
  assert src.crs.to_epsg()==32618
  data,transform=mask(src,[final],crop=True,all_touched=False,nodata=-9999)
  profile=src.profile.copy();profile.update(height=data.shape[1],width=data.shape[2],transform=transform,nodata=-9999,compress='deflate')
 with rio.open(OUT/name,'w',**profile) as dst:dst.write(data)
 good=np.isfinite(data[0])&(data[0]!=-9999)
 pixel_area=abs(transform.a*transform.e)/1e6
 report['rasters'][name]={'pixeles_validos':int(good.sum()),'area_valida_km2':float(good.sum()*pixel_area)}
 if name.startswith('distancia'):
  report['rasters'][name]['nota']='Distancia a muestras de calibracion optica; distinta de distancia a todos los puntos ATL24 usada para delimitar el area.'
 if name.endswith('_rf.tif'):
  view=data[0];view_transform=transform
fig,axs=plt.subplots(1,2,figsize=(12,7),layout='constrained')
gpd.GeoSeries([original],crs=32618).boundary.plot(ax=axs[0],color='#777777',linewidth=.8)
gdf.plot(ax=axs[0],color='#b9e1e4',edgecolor='#267b84',linewidth=.4)
points.plot(ax=axs[0],markersize=.15,color='#183b65')
axs[0].set_title('Dominio final: proximidad de 500 m a ATL24')
ext=[view_transform.c,view_transform.c+view.shape[1]*view_transform.a,view_transform.f+view.shape[0]*view_transform.e,view_transform.f]
im=axs[1].imshow(np.ma.masked_equal(view,-9999),extent=ext,cmap='viridis_r',vmin=.5,vmax=20)
axs[1].set_title('Random Forest recortado · 31 marzo 2026')
fig.colorbar(im,ax=axs[1],label='Profundidad estimada (m)',shrink=.8)
for ax in axs:ax.set(xlabel='Este UTM 18N (m)',ylabel='Norte (m)');ax.ticklabel_format(style='plain',useOffset=False);ax.tick_params(labelsize=8)
fig.suptitle('El polígono indica proximidad; la predicción conserva la máscara óptica de agua')
fig.savefig(OUT/'revision_area_final.png',dpi=180);plt.close(fig)
(OUT/'resumen_area_final.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True,indent=2))
