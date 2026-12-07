from pathlib import Path
import json
import geopandas as gpd
import shapely
import rasterio as rio
from rasterio.mask import mask
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
R=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1')
S=R/'resultados/area_final_radar';O=R/'resultados/area_final_radar_sector_sur';O.mkdir(exist_ok=True)
g=gpd.read_file(S/'area_estudio_final.gpkg',layer='area_final_500m')
geom=shapely.intersection(g.geometry.iloc[0],shapely.box(0,0,1000000,1090000))
pts=gpd.read_file(R/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados').to_crs(32618)
keep=shapely.covers(geom,pts.geometry.to_numpy())
area=gpd.GeoDataFrame({'nombre':['Sector central-sur proximo a ATL24'],'norte_max_m':[1090000],'buffer_m':[500],'area_km2':[geom.area/1e6]},geometry=[geom],crs=32618)
area.to_file(O/'area_sector_sur.gpkg',layer='area_sector_sur',driver='GPKG')
area.to_crs(4326).to_file(O/'area_sector_sur.geojson',driver='GeoJSON')
pts.loc[keep].to_file(O/'atl24_sector_sur.gpkg',layer='atl24_sector_sur',driver='GPKG')
report={'norte_max_utm_m':1090000,'nota':'Limite operativo aproximado a partir de anotacion del usuario. Mantiene buffer de 500 m y vacios internos. Estadisticas originales no recalculadas para este subconjunto.','area_km2':geom.area/1e6,'puntos_incluidos':int(keep.sum()),'puntos_excluidos':int((~keep).sum()),'rasters':{}}
fig,axs=plt.subplots(1,2,figsize=(11,7),layout='constrained')
area.plot(ax=axs[0],color='#b9e1e4',edgecolor='#267b84',linewidth=.4)
pts.loc[keep].plot(ax=axs[0],color='#183b65',markersize=.15)
axs[0].set_title('Sector central y sur · buffer de 500 m')
for f in S.glob('*.tif'):
 with rio.open(f) as ds:
  a,tr=mask(ds,[geom],crop=True,nodata=-9999);pr=ds.profile.copy();pr.update(height=a.shape[1],width=a.shape[2],transform=tr,nodata=-9999)
 with rio.open(O/f.name,'w',**pr) as ds:ds.write(a)
 good=np.isfinite(a[0])&(a[0]!=-9999)
 report['rasters'][f.name]={'area_valida_km2':float(good.sum()*abs(tr.a*tr.e)/1e6)}
 if f.name.endswith('_rf.tif'):
  ext=[tr.c,tr.c+a.shape[2]*tr.a,tr.f+a.shape[1]*tr.e,tr.f]
  im=axs[1].imshow(np.ma.masked_equal(a[0],-9999),extent=ext,cmap='viridis_r',vmin=.5,vmax=20)
  fig.colorbar(im,ax=axs[1],label='Profundidad estimada (m)',shrink=.8)
axs[1].set_title('Random Forest · 31 marzo 2026')
for ax in axs:ax.set(xlabel='Este UTM 18N (m)',ylabel='Norte (m)');ax.ticklabel_format(style='plain',useOffset=False);ax.tick_params(labelsize=8)
fig.savefig(O/'revision_sector_sur.png',dpi=150)
(O/'resumen.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True))
