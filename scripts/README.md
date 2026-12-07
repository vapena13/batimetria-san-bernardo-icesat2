# Catálogo de scripts

Se mantienen las rutas originales para conservar importaciones y llamadas entre archivos.

| Etapa | Archivos principales |
|---|---|
| Consulta ATL24 | buscar_atl24_nube.py |
| Perfiles y cobertura | revisar_perfiles_nube.py, comparar_cobertura_nube.py, caracterizar_profundidad_radar.py |
| Piloto ATL03 | piloto_atl03.py, evaluar_piloto_atl03.py, ampliar_piloto_atl03.py, comparar_dbscan_atl03.py |
| Selección óptica | seleccionar_s2_cobertura.py, preparar_sdb_cobertura.py, modelar_sdb_cobertura.py |
| Coordinador vigente | flujo_sector_continuo.py |
| Dependencias de interpolación y figuras | amep_fusion_idw_kriging.py, graficar_amep_kriging.py |
| Auditoría final | auditar_radar_final.py, completar_estadisticas_finales.py, evaluar_errores_profundidad.py |
| Contexto biótico y tesis | cruzar_atl24_unidades_bioticas.py |
| QGIS | crear_qgis_entregas.py |

Los demás archivos conservan ensayos y etapas anteriores. No constituyen una lista que deba ejecutarse de arriba abajo. La secuencia vigente está en `../docs/FLUJO.md`.
