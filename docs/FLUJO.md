# Flujo vigente: dominio continuo

Ejecutar desde la raíz del repositorio, con el entorno Python de análisis activado. No es necesario ejecutar todos los scripts.

## Adquisición y entradas

`buscar_atl24_nube.py` consulta y extrae ATL24. `revisar_perfiles_nube.py` y `comparar_cobertura_nube.py` examinan las extracciones. Las rutas de datos originales se configuran localmente; consultar `datos/README.md`.

## Superficies finales

```powershell
python scripts/flujo_sector_continuo.py area
python scripts/flujo_sector_continuo.py preparar
# En Python de ArcGIS Pro, con Spatial Analyst:
python scripts/flujo_sector_continuo.py interpolar
# De nuevo en el entorno de análisis:
python scripts/flujo_sector_continuo.py figuras
```

El área utiliza `datos/area_estudio.gpkg`, capa `area_escogida`, con corte norte UTM 1.090.000 m. No usa buffers alrededor de ATL24. Revisar el polígono antes de continuar. Preparar reutiliza bandas Sentinel-2 descargadas y separa entrenamiento y reserva antes del ajuste. Los productos vigentes están en `resultados/sector_continuo/fusion/`.

No ejecutar `recortar_sector_sur.py` ni `repetir_radar_sector_sur.py` para sustituir este flujo: son alternativas anteriores. `amep_fusion_idw_kriging.py` y `graficar_amep_kriging.py` son dependencias del coordinador; ejecutarlos solos puede utilizar rutas de productos antiguos.

## Evaluación y tablas

```powershell
python scripts/auditar_radar_final.py
python scripts/completar_estadisticas_finales.py
python scripts/evaluar_errores_profundidad.py
python scripts/cruzar_atl24_unidades_bioticas.py
```

Salidas: `resultados/sector_continuo/revision_radar/` y `resultados/sector_continuo/cruce_biotico/`. El cruce conserva tablas y un GeoPackage de apoyo al reconocimiento, sin confirmar turbidez ni idoneidad de parcelas.

## Informe

```powershell
./renderizar.ps1
```

Actualizar manualmente las cifras del texto si cambian los datos o parámetros. Recalcular no modifica por sí solo las tablas escritas en Quarto.
