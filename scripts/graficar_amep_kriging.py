"""Genera figuras comparativas para los productos de kriging AMEP."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio as rio

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "resultados" / "amep_fusion"
DEPTH_LIMITS = (0.5, 20)
VARIANCE_LIMITS = (0, 8.5)


def save_figure(fig: plt.Figure, name: str) -> None:
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)


def read_raster(name: str) -> tuple[np.ndarray, list[float]]:
    with rio.open(OUT / name) as src:
        data = src.read(1, masked=True)
        bounds = src.bounds
        extent = [bounds.left, bounds.right, bounds.bottom, bounds.top]
    data = np.ma.masked_invalid(data).filled(np.nan)
    return data, extent


def plot_kriging_maps() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 7), constrained_layout=True)
    for ax, name, title in zip(
        axes,
        ["kriging_atl24.tif", "kriging_fusion.tif"],
        ["Kriging con ATL24", "Kriging con fusión ATL24 + Sentinel-2"],
    ):
        data, extent = read_raster(name)
        image = ax.imshow(
            data,
            extent=extent,
            origin="upper",
            cmap="viridis_r",
            vmin=DEPTH_LIMITS[0],
            vmax=DEPTH_LIMITS[1],
            interpolation="nearest",
        )
        ax.set_title(title)
        ax.set_xlabel("Este UTM 18N (m)")
        ax.set_ylabel("Norte UTM 18N (m)")
        ax.set_aspect("equal")
        ax.ticklabel_format(style="plain", axis="both", useOffset=False)
    fig.suptitle(
        "Profundidad estimada por kriging ordinario\n"
        "Referencia óptica: 31 de marzo de 2026; entradas ATL24 multifecha",
        fontsize=14,
    )
    colorbar = fig.colorbar(image, ax=axes, shrink=0.82)
    colorbar.set_label("Profundidad estimada (m)")
    fig.text(
        0.5,
        -0.02,
        "La fusión incorpora pseudoobservaciones Sentinel-2 estimadas; "
        "la continuidad del ráster no implica validación en toda el área.",
        ha="center",
        fontsize=9,
    )
    save_figure(fig, "mapas_kriging")


def plot_kriging_variances() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 7), constrained_layout=True)
    for ax, name, title in zip(
        axes,
        ["varianza_kriging_atl24.tif", "varianza_kriging_fusion.tif"],
        ["Varianza: kriging con ATL24", "Varianza: kriging con fusión"],
    ):
        data, extent = read_raster(name)
        image = ax.imshow(
            data,
            extent=extent,
            origin="upper",
            cmap="magma",
            vmin=VARIANCE_LIMITS[0],
            vmax=VARIANCE_LIMITS[1],
            interpolation="nearest",
        )
        ax.set_title(title)
        ax.set_xlabel("Este UTM 18N (m)")
        ax.set_ylabel("Norte UTM 18N (m)")
        ax.set_aspect("equal")
        ax.ticklabel_format(style="plain", axis="both", useOffset=False)
    fig.suptitle(
        "Varianza de kriging\n"
        "Diagnóstico condicional del interpolador, no incertidumbre batimétrica total",
        fontsize=14,
    )
    colorbar = fig.colorbar(image, ax=axes, shrink=0.82)
    colorbar.set_label("Varianza de kriging (m²)")
    fig.text(
        0.5,
        -0.02,
        "No incluye el error de las pseudoobservaciones Sentinel-2 ni la "
        "incertidumbre de la calibración óptica.",
        ha="center",
        fontsize=9,
    )
    save_figure(fig, "varianzas_kriging")


def plot_validation_metrics() -> None:
    metrics = pd.read_csv(OUT / "metricas_test.csv")
    common = metrics[metrics["soporte"] == "comun"].set_index("modelo")
    available = metrics[metrics["soporte"] == "disponible"].set_index("modelo")
    models = [
        ("s2_directo", "Sentinel-2\n directo"),
        ("idw_atl24", "IDW\nATL24"),
        ("kr_atl24", "Kriging\nATL24"),
        ("idw_fusion", "IDW\nfusión"),
        ("kr_fusion", "Kriging\nfusión"),
    ]
    labels = [label for _, label in models]
    names = [name for name, _ in models]
    rmse = [float(common.loc[name, "RMSE"]) for name in names]
    coverage = [float(available.loc[name, "cobertura"]) * 100 for name in names]

    fig, axes = plt.subplots(
        2, 1, figsize=(11, 8), sharex=True, constrained_layout=True,
        gridspec_kw={"height_ratios": [1.35, 1]},
    )
    colors = ["#2a9d8f", "#648fff", "#4267ac", "#e9a23b", "#bb5b44"]
    bars = axes[0].bar(labels, rmse, color=colors)
    axes[0].bar_label(bars, fmt="%.2f m", padding=3, fontsize=9)
    axes[0].set_ylabel("RMSE en soporte común (m)")
    axes[0].set_ylim(0, max(rmse) * 1.22)
    axes[0].set_title("Error en los puntos reservados por bloques espaciales")
    axes[0].grid(axis="y", alpha=0.25)

    bars = axes[1].bar(labels, coverage, color=colors)
    axes[1].bar_label(bars, fmt="%.1f%%", padding=3, fontsize=9)
    axes[1].set_ylabel("Cobertura de puntos reservados")
    axes[1].set_ylim(0, 105)
    axes[1].set_xlabel("Método")
    axes[1].grid(axis="y", alpha=0.25)
    fig.suptitle(
        "Evaluación piloto: reserva espacial fija por bloques de 1 km",
        fontsize=14,
    )
    fig.text(
        0.5,
        -0.02,
        "RMSE calculado sobre soporte común; cobertura sobre los 2.354 puntos "
        "reservados. Una partición; ATL24 no es referencia hidrográfica independiente.",
        ha="center",
        fontsize=9,
    )
    save_figure(fig, "metricas_validacion_kriging")


def main() -> None:
    required = [
        "kriging_atl24.tif",
        "kriging_fusion.tif",
        "varianza_kriging_atl24.tif",
        "varianza_kriging_fusion.tif",
        "metricas_test.csv",
    ]
    missing = [name for name in required if not (OUT / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Faltan productos requeridos en {OUT}: {missing}")
    plot_kriging_maps()
    plot_kriging_variances()
    plot_validation_metrics()
    print(f"Figuras guardadas en {OUT}")


if __name__ == "__main__":
    main()
