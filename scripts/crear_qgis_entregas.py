import os,json
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
from qgis.core import (QgsApplication,QgsProject,QgsVectorLayer,QgsCoordinateReferenceSystem,Qgis,QgsMarkerSymbol,QgsFillSymbol,QgsGraduatedSymbolRenderer,QgsRendererRange,QgsMapSettings,QgsMapRendererParallelJob,QgsReferencedRectangle)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor
app=QgsApplication([],False);app.initQgis()
root=Path(__file__).resolve().parents[1]
p=QgsProject.instance();p.setCrs(QgsCoordinateReferenceSystem(32618));p.setFilePathStorage(Qgis.FilePathType.Relative)
p.setTitle('San Bernardo | Caracterización lidar y análisis espacial')
tree=p.layerTreeRoot()
groups={name:tree.addGroup(name) for name in ['01 Área de estudio','02 ATL24 seleccionado','03 Calidad y perfiles','04 Cobertura del muestreo','05 Tramos ATL03','06 Interpolación AMEP — pendiente']}
def add(path,name,group,layer=None,visible=True):
    uri=str(root/path)+(f'|layername={layer}' if layer else '')
    v=QgsVectorLayer(uri,name,'ogr')
    if not v.isValid():raise RuntimeError(uri)
    p.addMapLayer(v,False);node=groups[group].addLayer(v);node.setItemVisibilityChecked(visible)
    return v
a=add('datos/area_estudio.geojson','Área de consulta (no máscara marina)','01 Área de estudio')
a.renderer().setSymbol(QgsFillSymbol.createSimple({'color':'242,245,246,255','outline_color':'78,96,108,255','outline_width':'.35'}))
points=add('resultados/puntos/atl24_seleccion.gpkg','ATL24 — 88.994 puntos; profundidad (m)','02 ATL24 seleccionado','puntos_seleccionados')
ranges=[]
for lo,hi,color in [(0,5,'#eff3ff'),(5,10,'#bdd7e7'),(10,15,'#6baed6'),(15,25,'#3182bd'),(25,40,'#08519c')]:
    symbol=QgsMarkerSymbol.createSimple({'name':'circle','color':color,'outline_style':'no','size':'1.0'})
    ranges.append(QgsRendererRange(lo,hi,symbol,f'{lo}–{hi} m'))
points.setRenderer(QgsGraduatedSymbolRenderer('profundidad_m',ranges))
old=add('resultados/puntos/atl24_seleccion.gpkg','Muestra inicial — 7.085 puntos','02 ATL24 seleccionado','muestra_inicial',False)
old.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name':'circle','color':'#e6a532','size':'1.2','outline_style':'no'}))
alerts=add('resultados/puntos/atl24_seleccion.gpkg','Revisar >25 m — no excluidos','03 Calidad y perfiles','alertas_profundidad',False)
alerts.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name':'circle','color':'255,255,255,0','outline_color':'#cf2949','outline_width':'.5','size':'3'}))
grid=add('resultados/cobertura/cobertura.gpkg','Celdas 250 m con observaciones','04 Cobertura del muestreo','cuadricula_250m',False);grid.setSubsetString('"ampliado" = 1')
grid.renderer().setSymbol(QgsFillSymbol.createSimple({'color':'31,151,139,110','outline_style':'no'}))
tr=add('resultados/lidar/tramos.gpkg','Referencia ATL24 de los dos tramos ATL03','05 Tramos ATL03','referencia_atl24_tramos',False)
tr.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name':'circle','color':'#a0316e','size':'1.8','outline_style':'no'}))
from qgis.core import QgsCoordinateTransform
extent=QgsCoordinateTransform(a.crs(),p.crs(),p).transformBoundingBox(a.extent());extent.scale(1.08)
p.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(extent,p.crs()))
tree.setHasCustomLayerOrder(True);tree.setCustomLayerOrder([alerts,tr,points,old,grid,a])
target=root/'qgis/San_Bernardo.qgz'
if not p.write(str(target)):raise RuntimeError('No se pudo guardar QGIS')
settings=QgsMapSettings();settings.setLayers([points,a]);settings.setDestinationCrs(p.crs());settings.setExtent(extent);settings.setOutputSize(QSize(1100,1000));settings.setBackgroundColor(QColor('white'))
job=QgsMapRendererParallelJob(settings);job.start();job.waitForFinished();job.renderedImage().save(str(root/'qgis/vista_previa.png'))
p.clear()
assert p.read(str(target))
check={v.name():{'valida':v.isValid(),'objetos':v.featureCount()} for v in p.mapLayers().values()}
assert all(x['valida'] for x in check.values())
(root/'qgis/verificacion.json').write_text(json.dumps(check,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(check,ensure_ascii=False))
p.clear();app.exitQgis()
