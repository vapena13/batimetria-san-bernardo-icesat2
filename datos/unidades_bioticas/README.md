# Unidades bióticas

`unidades_bioticas.gpkg`, capa `unidades_bioticas`: conversión del Shapefile `Unidadesbiótic_recorte` suministrado para el trabajo. Contiene 769 elementos en EPSG:3857. Se comprobaron el número de elementos, las geometrías y todos los atributos frente al archivo original. No se reclasificaron unidades ni se actualizaron límites.

Procedencia temática: cartografía de áreas coralinas atribuida a INVEMAR. El campo `Origen` declara Áreas coralinas de Colombia (Díaz et al., 2000); las fechas de compilación y de actualización administrativa no acreditan vigencia ecológica. En el dominio final los atributos indican escala 1:20.000 e incertidumbre Alta. La capa completa puede contener otros valores.

Algunos textos de origen presentan caracteres de sustitución en el archivo recibido. Se conservaron sin inferir nombres nuevos. El GeoPackage no incluye los fotones ATL24.

Los datos conservan su autoría y condiciones de uso originales; esta copia para reproducir el ejercicio no implica una licencia nueva ni una actualización oficial. La coincidencia espacial no demuestra cobertura coralina actual, baja turbidez o idoneidad de una parcela.

## Campos principales

| Campo | Descripción |
|---|---|
| U_Biotica | Unidad biótica cartografiada; variable usada en el cruce |
| U_Geomorfo / U_Ecologic | Unidades geomorfológica y ecológica |
| Incertidum | Incertidumbre declarada en la fuente |
| Escala | Escala de la cartografía fuente |
| Origen / AreaCorali / Sectores | Procedencia y contexto geográfico |
| Area__ha / area_geo_h / area_eco_h | Superficies originales; no equivalen automáticamente al área del recorte final |
| AP_ID / NOMBRE / ORG / FECHAACT | Atributos del área protegida superpuesta |

El análisis transforma la geometría a EPSG:32618 y la recorta al dominio final. Los originales permanecen localmente para conservar proyectos SIG existentes.
