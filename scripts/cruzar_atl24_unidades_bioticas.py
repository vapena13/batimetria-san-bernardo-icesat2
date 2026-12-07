from pathlib import Path
import geopandas as gpd
import pandas as pd
import numpy as np
import json
R=Path(__file__).resolve().parents[1]
O=R/'resultados/sector_continuo/cruce_biotico'; O.mkdir(parents=True,exist_ok=True)
a=gpd.read_file(R/'resultados/sector_continuo/area_sector_continuo.gpkg',layer='area').to_crs(32618)
d=gpd.read_file(R/'resultados/puntos/atl24_seleccion.gpkg',layer='puntos_seleccionados').to_crs(32618)
d=d[d.geometry.intersects(a.geometry.union_all())].reset_index(drop=True)
assert len(d)==88930,len(d)
d['pid']=d.index
u=gpd.read_file(R/'datos/unidades_bioticas/unidades_bioticas.gpkg',layer='unidades_bioticas').to_crs(32618)
u['geometry']=u.geometry.make_valid()
u=gpd.clip(u,a,keep_geom_type=True)
u['U_Biotica']=u.U_Biotica.str.strip()
units=u[['U_Biotica','geometry']].dissolve(by='U_Biotica',as_index=False)
j=gpd.sjoin(d,units,how='inner',predicate='intersects').drop_duplicates(['pid','U_Biotica'])
multi=j.groupby('pid').U_Biotica.nunique()
amb=set(multi[multi>1].index)
j=j[~j.pid.isin(amb)].copy()
def stats(z):
 return dict(n=len(z),fechas=z.fecha.nunique(),mediana=float(z.profundidad_m.median()),p05=float(z.profundidad_m.quantile(.05)),p95=float(z.profundidad_m.quantile(.95)),n_menor10=int((z.profundidad_m<10).sum()),pct_menor10=float((z.profundidad_m<10).mean()*100))
rows=[]
for name,z in j.groupby('U_Biotica'):
 rows.append(dict(unidad=name,area_km2=float(units.loc[units.U_Biotica==name].geometry.area.sum()/1e6),**stats(z)))
tab=pd.DataFrame(rows);tab.to_csv(O/'profundidad_por_unidad.csv',index=False,encoding='utf-8-sig')
coral_names=[x for x in units.U_Biotica if any(y in x.lower() for y in ['agaricia','orbicella','porites','corales mixtos','millepora'])]
c=j[j.U_Biotica.isin(coral_names)]
cells=c.assign(cx=(c.geometry.x//100).astype(int),cy=(c.geometry.y//100).astype(int)).groupby(['cx','cy']).agg(mediana=('profundidad_m','median'),n=('pid','size'),fechas=('fecha','nunique')).reset_index()
cells=gpd.GeoDataFrame(cells,geometry=gpd.points_from_xy((cells.cx+.5)*100,(cells.cy+.5)*100),crs=32618)
cells['candidata_somera']=cells.mediana<10
cells['turbidez_verificada']=False
cells.to_file(O/'contexto_tesis.gpkg',layer='celdas_100m_coral_cartografiado',driver='GPKG')
j.drop(columns='index_right').to_file(O/'contexto_tesis.gpkg',layer='atl24_unidades',driver='GPKG')
units.to_file(O/'contexto_tesis.gpkg',layer='unidades_dominio',driver='GPKG')
s={'n_final':len(d),'n_con_unidad':int(j.pid.nunique()),'n_ambiguos':len(amb),'n_sin_unidad':int(len(d)-multi.size),'clases_coral':coral_names,'coral':stats(c),'celdas_coral_100m':len(cells),'celdas_mediana_menor10':int(cells.candidata_somera.sum()),'origenes':u.Origen.unique().tolist(),'escalas':u.Escala.unique().tolist(),'incertidumbre':u.Incertidum.value_counts().to_dict()}
(O/'resumen.json').write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(s,ensure_ascii=False,indent=2));print(tab.to_string(index=False))
