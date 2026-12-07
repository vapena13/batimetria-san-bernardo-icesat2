"""AMEP: ATL24 + pseudoobservaciones S2 en huecos -> IDW y kriging.

1) panzenu-nisar: python amep_fusion_idw_kriging.py preparar
2) Python de ArcGIS Pro (Spatial Analyst):
   %run scripts/amep_fusion_idw_kriging.py interpolar

Piloto con reserva espacial fija. NO usa el raster RF ajustado con todos los puntos.
Los parametros son iniciales, no optimizados. No equivale a validacion de campo.
"""
from pathlib import Path
import argparse
import json

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'resultados/sdb_cobertura'
OUT=ROOT/'resultados/amep_fusion'
FEATURES=['blue','green','red','nir','ratio','ndwi']
CONFIG=dict(seed=42,test_fraction=.2,block_m=1000,buffer_m=100,
            pseudo_spacing_m=200,pseudo_gap_m=100,cell_m=10,
            neighbors=12,search_m=1000,idw_power=2,
            variogram='SPHERICAL',lag_m=100,reference_scene='2026-03-31')

def preparar():
    import numpy as np
    import pandas as pd
    import rasterio as rio
    from scipy.spatial import cKDTree
    from sklearn.model_selection import GroupShuffleSplit
    from sklearn.ensemble import RandomForestRegressor
    import joblib
    OUT.mkdir(parents=True,exist_ok=True)
    df=pd.read_csv(SOURCE/'muestras_todas.csv')
    sizes=df.groupby('fecha').size();df=df[df.fecha.isin(sizes[sizes>=50].index)].copy().reset_index(drop=True)
    assert np.isfinite(df[FEATURES+['x','y','depth']].to_numpy()).all()
    df['block']=(df.x//CONFIG['block_m']).astype(int).astype(str)+'_'+(df.y//CONFIG['block_m']).astype(int).astype(str)
    tr,te=next(GroupShuffleSplit(n_splits=1,test_size=CONFIG['test_fraction'],random_state=CONFIG['seed']).split(df,groups=df.block))
    test=df.iloc[te].copy();train=df.iloc[tr].copy()
    d,_=cKDTree(test[['x','y']]).query(train[['x','y']]);train=train.loc[d>=CONFIG['buffer_m']].copy()
    assert len(train)>100 and len(test)>20
    assert set(train.block).isdisjoint(test.block)
    assert cKDTree(test[['x','y']]).query(train[['x','y']])[0].min()>=CONFIG['buffer_m']
    train.to_csv(OUT/'entrenamiento_optico.csv',index=False)
    test.to_csv(OUT/'evaluacion_reservada.csv',index=False)
    model=RandomForestRegressor(n_estimators=200,min_samples_leaf=5,random_state=CONFIG['seed'],n_jobs=2)
    model.fit(train[FEATURES].to_numpy(),train.depth.to_numpy());joblib.dump(model,OUT/'rf_solo_entrenamiento.joblib')
    # Mediana entre fechas por posicion para evitar coordenadas duplicadas en kriging.
    observed=train.groupby(['x','y'],as_index=False).agg(depth=('depth','median'),n=('depth','size'))
    observed['origen']='ATL24';observed.to_csv(OUT/'puntos_atl24_entrenamiento.csv',index=False)
    base=SOURCE/'2026-04-04'
    with rio.open(SOURCE/'distancia_muestras_20260331.tif') as src:
        # Solo se reutiliza la mascara optica (nodata), nunca sus distancias a todos los puntos.
        valid=src.read(1)>=0;profile=src.profile.copy();transform=src.transform
        assert src.crs.to_epsg()==32618
    arr=[]
    for band in ['blue','green','red','nir']:
        with rio.open(base/f'{band}.tif') as src:
            assert src.transform==transform and src.shape==valid.shape
            arr.append(src.read(1).astype('float32')*.0001)
    arr=np.stack(arr);rr,cc=np.where(valid);v=arr[:,rr,cc].T
    X=np.column_stack([v,np.log(1000*v[:,0])/np.log(1000*v[:,1]),(v[:,1]-v[:,3])/(v[:,1]+v[:,3])])
    pred=np.empty(len(rr),dtype='float32')
    for start in range(0,len(rr),100000):pred[start:start+100000]=model.predict(X[start:start+100000])
    inside=np.all((X>=train[FEATURES].min().to_numpy())&(X<=train[FEATURES].max().to_numpy()),axis=1)
    good=np.isfinite(pred)&(pred>=.5)&(pred<=20)&inside
    profile.update(dtype='float32',nodata=-9999,count=1,compress='deflate')
    raster=np.full(valid.shape,-9999,dtype='float32');raster[rr[good],cc[good]]=pred[good]
    with rio.open(OUT/'s2_prediccion_sin_test.tif','w',**profile) as dst:dst.write(raster,1)
    # Mascara comun: tierra/nube excluidas; no limita a proximidad de ATL24.
    mask=np.where(valid,1,-9999).astype('float32')
    with rio.open(OUT/'mascara_agua.tif','w',**profile) as dst:dst.write(mask,1)
    stride=max(1,round(CONFIG['pseudo_spacing_m']/abs(transform.a)))
    chosen=good&(rr%stride==0)&(cc%stride==0)
    x,y=rio.transform.xy(transform,rr[chosen],cc[chosen])
    pseudo=pd.DataFrame({'x':x,'y':y,'depth':pred[chosen]})
    dist,_=cKDTree(observed[['x','y']]).query(pseudo[['x','y']])
    pseudo=pseudo.loc[dist>=CONFIG['pseudo_gap_m']].copy()
    pseudo['n']=0;pseudo['origen']='S2_ESTIMADO'
    pseudo.to_csv(OUT/'pseudoobservaciones_s2.csv',index=False)
    combined=pd.concat([observed,pseudo],ignore_index=True)
    assert not combined.duplicated(['x','y']).any()
    combined.to_csv(OUT/'puntos_combinados.csv',index=False)
    # No se excluyen pseudoobservaciones del bloque test: se predicen sin sus etiquetas.
    # Es precisamente la capacidad del flujo optico para rellenar ese bloque lo evaluado.
    meta=dict(CONFIG,n_train=len(train),n_test=len(test),n_atl24_unique=len(observed),n_s2=len(pseudo),
              note='Reserva por bloques antes del RF. Pseudoobservaciones dependientes del RF, sin pesos de calidad en IDW/kriging. Profundidades multifecha sin correccion de marea. Un piloto, no validacion cruzada de cinco particiones.')
    (OUT/'config.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf8')
    print(json.dumps(meta,indent=2,ensure_ascii=True))

def interpolar():
    import arcpy
    import numpy as np
    import csv
    from arcpy.sa import Idw,Kriging,KrigingModelOrdinary,RadiusVariable,ExtractMultiValuesToPoints
    if not (OUT/'config.json').exists():raise RuntimeError('Ejecute preparar en panzenu-nisar primero.')
    cfg=json.loads((OUT/'config.json').read_text(encoding='utf8'))
    if arcpy.CheckExtension('Spatial')!='Available':raise RuntimeError('Se requiere licencia Spatial Analyst disponible.')
    arcpy.CheckOutExtension('Spatial')
    try:
        arcpy.env.overwriteOutput=True
        gdb=OUT/'fusion.gdb'
        if not arcpy.Exists(str(gdb)):arcpy.management.CreateFileGDB(str(OUT),gdb.name)
        sr=arcpy.SpatialReference(32618)
        def points(csvname,name):
            dst=str(gdb/name);arcpy.management.XYTableToPoint(str(OUT/csvname),dst,'x','y',coordinate_system=sr);return dst
        combined=points('puntos_combinados.csv','puntos_combinados')
        observed=points('puntos_atl24_entrenamiento.csv','atl24_train')
        test=points('evaluacion_reservada.csv','atl24_test')
        arcpy.env.outputCoordinateSystem=sr
        arcpy.env.snapRaster=str(OUT/'mascara_agua.tif')
        arcpy.env.extent=str(OUT/'mascara_agua.tif')
        arcpy.env.mask=str(OUT/'mascara_agua.tif')
        arcpy.env.cellSize=cfg['cell_m']
        rasters=[]
        for label,fc in [('fusion',combined),('atl24',observed)]:
            radius=RadiusVariable(cfg['neighbors'],cfg['search_m'])
            idwpath=str(OUT/f'idw_{label}.tif')
            Idw(fc,'depth',cfg['cell_m'],cfg['idw_power'],radius).save(idwpath)
            kmodel=KrigingModelOrdinary(cfg['variogram'],cfg['lag_m'])
            # Alcance, meseta parcial y pepita: estimacion interna ArcGIS con entrenamiento.
            variance=str(OUT/f'varianza_kriging_{label}.tif')
            kp=str(OUT/f'kriging_{label}.tif')
            Kriging(fc,'depth',kmodel,cfg['cell_m'],radius,variance).save(kp)
            rasters.extend([(idwpath,'idw_'+label),(kp,'kr_'+label)])
            (OUT/f'log_kriging_{label}.txt').write_text(arcpy.GetMessages(),encoding='utf8')
        rasters.append((str(OUT/'s2_prediccion_sin_test.tif'),'s2_directo'))
        ExtractMultiValuesToPoints(test,rasters,'NONE')
        fields=['x','y','depth']+[name for _,name in rasters]
        data=list(arcpy.da.SearchCursor(test,fields))
        with (OUT/'predicciones_test.csv').open('w',newline='',encoding='utf8') as f:
            w=csv.writer(f);w.writerow(fields);w.writerows(data)
        a=np.array([[np.nan if x is None else x for x in row] for row in data],dtype=float)
        a[a==-9999]=np.nan
        common=np.isfinite(a[:,2:]).all(axis=1);rows=[]
        for j,(_,name) in enumerate(rasters,3):
            for population,keep in [('disponible',np.isfinite(a[:,2])&np.isfinite(a[:,j])),('comun',common)]:
                y=a[keep,2];v=a[keep,j];err=v-y
                rows.append(dict(modelo=name,soporte=population,n=len(y),n_reservados=len(a),cobertura=float(len(y)/len(a)),MAE=float(np.mean(abs(err))) if len(y) else None,RMSE=float(np.sqrt(np.mean(err**2))) if len(y) else None,sesgo=float(np.mean(err)) if len(y) else None,R2=float(1-np.sum(err**2)/np.sum((y-y.mean())**2)) if len(y)>1 and np.var(y)>0 else None))
        with (OUT/'metricas_test.csv').open('w',newline='',encoding='utf8') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
        (OUT/'version_arcgis.json').write_text(json.dumps(arcpy.GetInstallInfo(),indent=2),encoding='utf8')
        print('Listo:',OUT,'\nRevisar semivariograma, cobertura comun y residuos antes de concluir.')
    finally:arcpy.CheckInExtension('Spatial')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fase',choices=['preparar','interpolar'])
    args=parser.parse_args()
    (preparar if args.fase=='preparar' else interpolar)()
