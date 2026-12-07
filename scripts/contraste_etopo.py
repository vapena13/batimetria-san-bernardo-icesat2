from pathlib import Path
import os,json
import numpy as np,pandas as pd,geopandas as gpd,rasterio as rio
from rasterio.windows import from_bounds
from scipy.spatial import cKDTree
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];O=R/'resultados/caracterizacion';url='https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/15s/15s_surface_elev_gtif/ETOPO_2022_v1_15s_N15W090_surface.tif'
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_TIMEOUT='25',GDAL_HTTP_CONNECTTIMEOUT='15')
path=O/'etopo2022.tif'
if not path.exists():
 with rio.open(url) as s:
  w=from_bounds(-75.97,9.63,-75.58,9.97,s.transform).round_offsets().round_lengths();a=s.read(1,window=w);p=s.profile.copy();p.update(width=a.shape[1],height=a.shape[0],transform=s.window_transform(w),compress='deflate')
  with rio.open(path,'w',**p) as dst:dst.write(a,1)
pts=gpd.read_file(R/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados').to_crs(4326)
with rio.open(path) as s:
 rows,cols=rio.transform.rowcol(s.transform,pts.geometry.x,pts.geometry.y);pts['row']=rows;pts['col']=cols;a=s.read(1);pts['etopo_m']=-a[rows,cols];transform=s.transform
cells=pts.groupby(['row','col']).agg(atl24=('profundidad_m','median'),etopo=('etopo_m','first'),n=('profundidad_m','size'),fechas=('fecha','nunique')).reset_index();cells.to_csv(O/'contraste_etopo.csv',index=False)
marine=cells[cells.etopo>0];e=marine.atl24-marine.etopo
summary={'fuente':url,'celdas':len(cells),'celdas_etopo_no_marino':int((cells.etopo<=0).sum()),'celdas_marinas':len(marine),'sesgo_atl24_menos_etopo':float(e.mean()),'MAE':float(e.abs().mean()),'RMSE':float(np.sqrt((e**2).mean())),'res_grados':transform.a}
(O/'etopo_resumen.json').write_text(json.dumps(summary,indent=2));print(summary)
fig,ax=plt.subplots(figsize=(6,5),layout='constrained');ax.scatter(marine.etopo,marine.atl24,s=14,alpha=.7);lim=max(marine.etopo.max(),marine.atl24.max());ax.plot([0,lim],[0,lim],'k--');ax.set(xlabel='Profundidad ETOPO 2022 (m)',ylabel='Mediana ATL24 por celda ETOPO (m)',title='Contraste regional: soportes y referencias diferentes');ax.grid(alpha=.2);fig.savefig(O/'contraste_etopo.png',dpi=180);plt.close(fig)

