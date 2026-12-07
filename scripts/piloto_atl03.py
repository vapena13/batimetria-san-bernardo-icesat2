from pathlib import Path
import json
import geopandas as gpd
import numpy as np
from shapely.geometry import box
from sliderule import sliderule
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'resultados_atl03';OUT.mkdir(exist_ok=True)
name='ATL24_20260404101254_03093101_007_01_003_01.h5'
ref=gpd.read_parquet(ROOT/'resultados_nube/79f4d4484ba8'/Path(name).stem/'fondo_confianza_090.parquet')
ref=ref[ref['gt']==10].copy()
ref['ventana']=np.floor(ref.x_atc/1000).astype(int)
chosen=int(ref.groupby('ventana').size().idxmax())
v=ref[ref.ventana==chosen]
bounds=v.to_crs(32618).total_bounds
poly=gpd.GeoSeries([box(bounds[0]-80,bounds[1]-80,bounds[2]+80,bounds[3]+80)],crs=32618).to_crs(4326).iloc[0]
polygon=[{'lon':float(x),'lat':float(y)} for x,y in poly.exterior.coords]
parms={'poly':polygon,'beams':['gt1l'],'srt':1,'cnf':[-2,-1,0,1,2,3,4],'quality_ph':[0],
       'output':{'path':(OUT/'atl03.parquet').as_posix(),'format':'geoparquet','open_on_complete':True}}
resource='ATL03_20260404101254_03093101_007_01.h5'
(OUT/'consulta.json').write_text(json.dumps({'recurso':resource,'referencia':name,'haz':'gt1l','ventana_x_atc_m':[chosen*1000,(chosen+1)*1000],'criterio':'Ventana de 1 km con mayor número de fotones ATL24 retenidos en gt1l; selección favorable, no representativa ni validación independiente.','parametros':parms},indent=2),encoding='utf-8')
if (OUT/'atl03.parquet').exists():
    d=gpd.read_parquet(OUT/'atl03.parquet')
else:
    sliderule.init(rethrow=True)
    d=sliderule.run('atl03x',parms,resources=[resource])
    if d is None or d.empty:raise RuntimeError('ATL03 no devolvió fotones; revisar registro del servicio.')
print('Fotones',len(d),'columnas',list(d.columns))
print('Altura',d.height.quantile([0,.01,.1,.5,.9,.99,1]).to_dict())
print('Referencia',len(v),'ventana',chosen,'profundidad',v.profundidad_m.quantile([0,.5,1]).to_dict())
