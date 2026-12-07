# Entradas locales

Los datos originales y derivados no se publican automáticamente con el código.

| Entrada | Uso |
|---|---|
| area_estudio.geojson | ventana de consulta original; incluida en Git |
| area_estudio.gpkg / area_escogida | polígono seleccionado para el dominio final; local |
| Unidadesbiótic_recorte.shp y archivos asociados | contexto biótico; capa suministrada, local |
| resultados/puntos/atl24_seleccion.gpkg | observaciones seleccionadas del dominio original |
| resultados_nube/ | extracciones ATL24 y metadatos de adquisición |
| resultados_atl03/ | datos del piloto de detección |
| resultados/sdb_cobertura/2026-04-04/ | bandas de la escena óptica del 31/03/2026 utilizadas por el flujo |
| resultados/caracterizacion/etopo2022.tif | contraste regional |

Copiar `config.local.example.json` a `config.local.json` y adaptar las rutas requeridas. Nunca incluir tokens, contraseñas, `.netrc` ni cookies en el repositorio. La configuración pública `config.json` documenta parámetros; no reemplaza las entradas locales.

Los productos de ICESat-2, Sentinel-2, ETOPO y la cartografía de terceros conservan sus atribuciones. El informe documenta procedencia, versiones, selección y limitaciones. El cruce biótico describe coincidencia espacial con cartografía histórica; no acredita cobertura actual.
