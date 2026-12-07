# Datos y productos

## Incluidos en Git

| Archivo | Función |
|---|---|
| datos/area_estudio.geojson | Área de consulta original |
| datos/area_estudio.gpkg | Entrada del coordinador; capa area_escogida |
| datos/area_final.geojson | Dominio final continuo, 236,20 km²; exportación del resultado usado |
| datos/unidades_bioticas/unidades_bioticas.gpkg | Cartografía biótica suministrada; metadatos en su README |

## Entradas y productos locales excluidos

Las extracciones ATL24/ATL03, bandas Sentinel-2, ETOPO y modelos ajustados se obtienen mediante los scripts y servicios descritos en la metodología. La descarga requiere conexión y, para Earthdata, autenticación personal. No se publican tokens ni archivos satelitales completos.

| Directorio | Contenido |
|---|---|
| resultados_nube/ | Inventarios y extracciones ATL24 |
| resultados_atl03/ | Fotones del piloto y detecciones |
| resultados/puntos/ | Puntos seleccionados y alertas |
| resultados/sdb_cobertura/ | Imágenes y correspondencias ópticas multifecha |
| resultados/sector_continuo/fusion/ | RF, interpolaciones y predicciones reservadas |
| resultados/sector_continuo/revision_radar/ | Estadísticas, métricas y figuras de auditoría |
| resultados/sector_continuo/cruce_biotico/ | Tablas por unidad y GeoPackage de apoyo al reconocimiento |

## Variables derivadas

- profundidad_m: separación positiva entre superficie local y fondo, en metros; no sonda reducida a datum de carta.
- confidence: confianza de clasificación ATL24; no exactitud hidrográfica.
- fecha, archivo, haz, index_ph: trazabilidad del retorno.
- Sesgo: predicción menos profundidad ATL24 reservada.
- RMSE/MAE: discrepancia frente a la referencia de evaluación especificada.
- candidata_somera: celda con mediana observada menor de 10 m dentro del cruce biótico; no parcela confirmada.
- turbidez_verificada: falso en el producto exploratorio; no se midió turbidez en ese cruce.

Los 88.994 retornos pertenecen al dominio original; 88.930, a la selección final. Las evaluaciones previas y la reserva final no comparten necesariamente las mismas particiones.
