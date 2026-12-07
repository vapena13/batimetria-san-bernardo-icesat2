from pathlib import Path
import numpy as np
import rasterio as rio
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap,BoundaryNorm
from matplotlib.patches import Patch
O=Path('C:/Users/Viviana/Documents/Maestria/radar_informe1/resultados/sdb_cobertura')
fig,axes=plt.subplots(1,2,figsize=(11,7),layout='constrained')
for ax,name in zip(axes,['distancia_muestras_20260331.tif','dominio_prediccion_20260331.tif']):
    with rio.open(O/name) as src:
        a=src.read(1,masked=True);b=src.bounds
    ext=[b.left,b.right,b.bottom,b.top]
    if name.startswith('distancia'):
        im=ax.imshow(a/1000,extent=ext,cmap='magma_r',vmin=0)
        fig.colorbar(im,ax=ax,label='Distancia a muestra más cercana (km)',shrink=.7)
        ax.set_title('Distancia a la calibración ATL24')
    else:
        colors=['#2a9d8f','#e9c46a','#457b9d','#e76f51']
        im=ax.imshow(a,extent=ext,cmap=ListedColormap(colors),norm=BoundaryNorm([.5,1.5,2.5,3.5,4.5],4))
        labels=['Hasta 500 m; dentro del rango','Más de 500 m; dentro del rango','Hasta 500 m; fuera del rango','Más de 500 m; fuera del rango']
        ax.legend(handles=[Patch(color=c,label=l) for c,l in zip(colors,labels)],loc='lower center',bbox_to_anchor=(.5,-.28),fontsize=8,frameon=False)
        ax.set_title('Distancia y rango espectral marginal')
    ax.set(xlabel='Este UTM 18N (m)',ylabel='Norte (m)');ax.tick_params(labelsize=8)
fig.suptitle('Dominio de aplicación · Sentinel-2, 31 marzo 2026\nBlanco: fuera del agua válida; diagnósticos sin equivalencia a error vertical')
fig.savefig(O/'diagnostico_dominio.png',dpi=180);plt.close(fig)
