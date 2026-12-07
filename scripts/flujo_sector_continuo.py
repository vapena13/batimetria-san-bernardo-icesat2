"""Entrada vigente: dominio sur sin buffers -> S2 en vacios -> IDW/kriging.
Ejecutar fases area, preparar, interpolar, figuras. Ver EJECUTAR_SECTOR_CONTINUO.md.
"""
from pathlib import Path
import argparse, importlib.util, json, shutil
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'resultados/sector_continuo'
SOURCE = ROOT / 'resultados/sdb_cobertura'
AREA_GPKG = ROOT / 'datos/area_estudio.gpkg'
AREA_LAYER = 'area_escogida'

def module(name):
    spec=importlib.util.spec_from_file_location(name, ROOT/'scripts'/f'{name}.py')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def area(norte):
    import geopandas as gpd
    from shapely.geometry import box
    g=gpd.read_file(AREA_GPKG, layer=AREA_LAYER).to_crs(32618)
    geom=g.geometry.union_all();xmin,ymin,xmax,ymax=geom.bounds
    geom=geom.intersection(box(xmin,ymin,xmax,min(ymax,norte)))
    if geom.is_empty or not geom.is_valid:raise ValueError('Dominio vacio o invalido')
    OUT.mkdir(parents=True,exist_ok=True)
    a=gpd.GeoDataFrame({'criterio':['Limite original intersectado con sector sur; sin buffers ATL24'],'norte_max':[norte]},geometry=[geom],crs=32618)
    a.to_file(OUT/'area_sector_continuo.gpkg',layer='area',driver='GPKG')
    a.to_crs(4326).to_file(OUT/'area_sector_continuo.geojson',driver='GeoJSON')
    print('Area:',OUT/'area_sector_continuo.gpkg', 'km2:',geom.area/1e6)
    print('El limite norte conserva la aproximacion anterior. Revisar en QGIS. Tierra/nubes se excluyen con SCL en preparar.')

def preparar():
    import geopandas as gpd
    import pandas as pd
    import numpy as np
    import rasterio as rio
    from rasterio.features import geometry_mask
    import shapely
    area_path=OUT/'area_sector_continuo.gpkg'
    if not area_path.exists():raise FileNotFoundError('Ejecute fase area primero')
    a=gpd.read_file(area_path, layer='area').to_crs(32618);geom=a.geometry.union_all()
    work=OUT/'insumos';work.mkdir(parents=True,exist_ok=True)
    df=pd.read_csv(SOURCE/'muestras_todas.csv')
    df=df.loc[shapely.covers(geom,shapely.points(df.x,df.y))].copy()
    if len(df)<100:raise ValueError('Muy pocas muestras en el dominio')
    df.to_csv(work/'muestras_todas.csv',index=False)
    base=SOURCE/'2026-04-04'
    selected=json.loads((base/'escena_elegida.json').read_text(encoding='utf-8-sig'))
    date=selected['properties']['datetime'][:10]
    if date!='2026-03-31':raise ValueError(f'La escena cacheada es {date}, no 2026-03-31')
    arrays=[]
    with rio.open(base/'blue.tif') as src:profile=src.profile.copy();shape=src.shape;transform=src.transform
    if profile['crs'].to_epsg()!=32618:raise ValueError('Se esperaba UTM18N')
    for name in ['blue','green','red','nir','scl']:
        with rio.open(base/f'{name}.tif') as src:
            if src.shape!=shape or src.transform!=transform or src.crs!=profile['crs']:raise ValueError('Bandas desalineadas')
            arrays.append(src.read(1))
    reflectance=np.stack(arrays[:4]).astype('float32')*.0001
    valid=geometry_mask(a.geometry,shape,transform,invert=True)&(arrays[4]==6)&(reflectance[1]>reflectance[3])&np.all(reflectance>0,axis=0)&np.all(reflectance<1,axis=0)&(reflectance[0]>.0011)&(reflectance[1]>.0011)
    if not valid.any():raise ValueError('No hay agua opticamente valida')
    profile.update(dtype='float32',nodata=-9999,count=1,compress='deflate')
    # Compatibilidad con el modulo de fusion: solo lee >=0 como mascara; no son distancias.
    with rio.open(work/'distancia_muestras_20260331.tif','w',**profile) as dst:
        dst.write(np.where(valid,1,-9999).astype('float32'),1)
        dst.update_tags(descripcion='Mascara binaria, NO distancia. Sin buffer ATL24.')
    cache=work/'2026-04-04';cache.mkdir(exist_ok=True)
    for name in ['blue','green','red','nir']:
        shutil.copy2(base/f'{name}.tif',cache/f'{name}.tif')
    m=module('amep_fusion_idw_kriging');m.SOURCE=work;m.OUT=OUT/'fusion';m.preparar()
    (OUT/'procedencia.json').write_text(json.dumps({'area':str(area_path.relative_to(ROOT)),'escena':selected.get('id'),'fecha':date,'n_muestras_opticas':len(df),'agua_valida_km2':float(valid.sum()*abs(transform.a*transform.e)/1e6),'sin_buffer_atl24':True,'observaciones':'Fusion usa el subconjunto ATL24 emparejado con S2, no todos los fotones. Reserva espacial previa al RF. Pseudoobservaciones cada 200 m y >=100 m de entrenamiento. Excluye predicciones fuera de rango espectral; no garantiza cubrir todos los vacios.'},indent=2,ensure_ascii=False),encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('fase',choices=['area','preparar','interpolar','figuras'])
    p.add_argument('--norte-max',type=float,default=1090000)
    args=p.parse_args()
    if args.fase=='area':area(args.norte_max)
    elif args.fase=='preparar':preparar()
    elif args.fase=='interpolar':
        m=module('amep_fusion_idw_kriging');m.OUT=OUT/'fusion';m.interpolar()
    else:
        m=module('graficar_amep_kriging');m.OUT=OUT/'fusion';m.main()
