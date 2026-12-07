# Caracterización batimétrica de San Bernardo

Proyecto académico de Viviana Andrea Peña González: ICESat-2 ATL24, comparación con ATL03 y estimación experimental con Sentinel-2. Incluye la extensión de interpolación para AMEP.

## Entradas principales

- **Informe Radar vigente:** `documentos/radar/informe.qmd`.
- **Documento AMEP:** `documentos/amep/informe.qmd`.
- **Flujo vigente:** `scripts/flujo_sector_continuo.py`.
- **Cuadernos:** `cuadernos/` (sin resultados guardados ni credenciales).
- **Guía de ejecución:** [docs/FLUJO.md](docs/FLUJO.md).
- **Catálogo de código:** [scripts/README.md](scripts/README.md).
- **Datos necesarios:** [datos/README.md](datos/README.md).

## Estructura

```text
cuadernos/                 exploración y ejecución interactiva
scripts/                   adquisición, procesamiento y evaluación
datos/                     entradas locales; instrucciones y AOI versionados
documentos/radar/          informe Quarto y recursos de publicación
documentos/amep/           documento AMEP
documentos/compartido/     bibliografía y estilos compartidos
qgis/                     proyectos de visualización (requieren capas locales)
docs/                     instrucciones
resultados*/              productos locales, excluidos de Git
archivo_local/            versiones anteriores y respaldos, excluidos de Git
```

## Compilar el informe Radar

Requiere Quarto, PowerShell, XeLaTeX (por ejemplo TinyTeX) y Times New Roman. La extensión Elsevier se incluye en el proyecto.

```powershell
./renderizar.ps1
# Equivalente:
quarto render documentos/radar/informe.qmd --to elsevier-pdf
```

El PDF se genera en `documentos/radar/_salida/informe.pdf`. Las figuras usadas por el informe se conservan en el repositorio para permitir compilar sin descargar todos los datos. Compilar no vuelve a ejecutar los modelos ni actualiza automáticamente las cifras escritas.

## Ejecutar los análisis

Instalar las dependencias de `requirements.txt` en un entorno propio. Las interpolaciones con ArcPy requieren ArcGIS Pro y Spatial Analyst, fuera de esas dependencias. La adquisición remota requiere autenticación Earthdata personal. Consultar `docs/FLUJO.md` antes de ejecutar: hay etapas históricas que no deben sustituir el dominio final.

El dominio final contiene 88.930 retornos de 38 adquisiciones en 236,20 km². El conjunto original contiene 88.994 retornos. Las predicciones Sentinel-2 son experimentales y su evaluación usa ATL24 reservado, no batimetría independiente.

## Publicación en GitHub

La carpeta ya contiene un repositorio Git local; el remoto lo configura la autora. No se han creado commits ni publicado archivos durante esta organización.

Se excluyen credenciales, configuración personal, datos pesados, resultados, respaldos y compilaciones. Los JPG cartográficos y las figuras del artículo sí se incluyen. Los datos externos conservan sus condiciones de uso y atribuciones; este repositorio no les asigna una licencia nueva. Revisar `git status --short` antes del primer commit.

El proyecto conserva rutas locales en algunos scripts históricos. La compilación del informe usa rutas relativas; una reproducción completa requiere restituir las entradas descritas en `datos/README.md` y revisar la configuración. Las versiones de la raíz anteriores a esta organización se guardan en `archivo_local/raiz_anterior`.
