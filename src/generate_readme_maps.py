"""Generate static portfolio map images for the README.

Exports two high-resolution PNG figures into assets/images/:
  1. 01_original_cuadrantes_vs_uvs.png
     - Left: Original Police Quadrants (Plan Cuadrante 2018) vs. 2024 Neighborhood Units (UVs)
       across the 8 Gran Concepción comunas.
     - Right: Zoomed-in view of Concepción showing boundary misalignment between both layers.
  2. 02_before_after_interpolation.png
     - Left: Raw Total Crimes (2020) aggregated at the original Police Quadrant level.
     - Right: Interpolated Crime Rate per 10,000 inhabitants at the 2024 UV level.
"""

import argparse
import unicodedata
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd

TARGET_CRS = "EPSG:32719"

GRAN_CONCEPCION = {
    "CONCEPCION",
    "TALCAHUANO",
    "HUALPEN",
    "CHIGUAYANTE",
    "CORONEL",
    "PENCO",
    "TOME",
    "LOTA",
}

RAW_CRIME_COLS = ["Robos", "Homicidios", "Violaciones", "Lesiones", "Hurtos"]


def normalize_city(text: str) -> str:
    if pd.isna(text):
        return ""
    text = str(text).strip().upper()
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def style_map_axis(ax, title: str, subtitle: str = "") -> None:
    ax.set_axis_off()
    full_title = f"{title}\n{subtitle}" if subtitle else title
    ax.set_title(full_title, fontsize=11.5, fontweight="bold", pad=10, color="#0f172a")


def plot_original_areas(
    uv_gdf: gpd.GeoDataFrame,
    cuad_gdf: gpd.GeoDataFrame,
    out_path: Path,
) -> None:
    """Plot full Gran Concepción overlay + Concepción zoom to illustrate boundary mismatch."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 7), dpi=200)
    fig.patch.set_facecolor("#ffffff")

    # Left panel: Full Gran Concepción
    ax_full = axes[0]
    uv_gdf.plot(
        ax=ax_full,
        facecolor="#dbeafe",
        edgecolor="#64748b",
        linewidth=0.45,
        alpha=0.85,
    )
    cuad_gdf.plot(
        ax=ax_full,
        facecolor="none",
        edgecolor="#dc2626",
        linewidth=1.25,
    )
    style_map_axis(
        ax_full,
        "Gran Concepción: Original Spatial Layers",
        f"{len(cuad_gdf)} Police Quadrants vs. {len(uv_gdf)} Neighborhood Units (UVs)",
    )

    # Right panel: Zoomed-in Concepción
    ax_zoom = axes[1]
    uv_conce = uv_gdf[uv_gdf["COMUNA"].apply(normalize_city) == "CONCEPCION"]
    cuad_conce = cuad_gdf[cuad_gdf["Ciudad"].apply(normalize_city) == "CONCEPCION"]

    uv_conce.plot(
        ax=ax_zoom,
        facecolor="#dbeafe",
        edgecolor="#475569",
        linewidth=0.65,
        alpha=0.85,
    )
    cuad_conce.plot(
        ax=ax_zoom,
        facecolor="none",
        edgecolor="#dc2626",
        linewidth=1.6,
    )
    if len(cuad_conce) > 0:
        minx, miny, maxx, maxy = cuad_conce.total_bounds
        pad_x = (maxx - minx) * 0.06
        pad_y = (maxy - miny) * 0.06
        ax_zoom.set_xlim(minx - pad_x, maxx + pad_x)
        ax_zoom.set_ylim(miny - pad_y, maxy + pad_y)

    style_map_axis(
        ax_zoom,
        "Zoom: Comuna de Concepción",
        "Non-nested boundaries require areal/population-weighted interpolation",
    )

    # Shared legend
    uv_patch = mpatches.Patch(
        facecolor="#dbeafe", edgecolor="#475569", label="2024 Neighborhood Units (INE)"
    )
    cuad_patch = mpatches.Patch(
        facecolor="none", edgecolor="#dc2626", linewidth=1.6, label="2018 Police Quadrants (Carabineros)"
    )
    fig.legend(
        handles=[uv_patch, cuad_patch],
        loc="lower center",
        ncol=2,
        frameon=True,
        facecolor="#f8fafc",
        edgecolor="#cbd5e1",
        fontsize=10,
        bbox_to_anchor=(0.5, 0.02),
    )

    plt.tight_layout(rect=[0, 0.07, 1, 1])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


def plot_before_after_interpolation(
    cuad_gdf: gpd.GeoDataFrame,
    final_uv_gdf: gpd.GeoDataFrame,
    out_path: Path,
) -> None:
    """Plot raw quadrant total crimes vs. interpolated UV crime rate per 10k inhabitants."""
    cuad = cuad_gdf.copy()
    uv = final_uv_gdf.copy()

    # Compute total crimes on quadrants if not already present
    available_raw = [c for c in RAW_CRIME_COLS if c in cuad.columns]
    cuad["total_crimes_raw"] = cuad[available_raw].sum(axis=1)

    # Compute crime rate per 10k on final UVs
    pop = uv["N° PERSONAS"].replace(0, np.nan)
    uv["crime_rate_10k"] = ((uv["TOTAL CRÍMENES"] / pop) * 10_000).fillna(0.0)

    fig, axes = plt.subplots(1, 2, figsize=(14, 7), dpi=200)
    fig.patch.set_facecolor("#ffffff")

    # Left: Original Quadrants (Total Crimes)
    cuad.plot(
        column="total_crimes_raw",
        ax=axes[0],
        cmap="YlOrRd",
        scheme="quantiles",
        k=6,
        edgecolor="#334155",
        linewidth=0.6,
        legend=True,
        legend_kwds={"loc": "lower left", "fontsize": 8, "title": "Total Crimes (Quantiles)"},
    )
    style_map_axis(
        axes[0],
        "Before: Original Police Quadrants (2020)",
        "Raw total crimes aggregated by Carabineros quadrant",
    )

    # Right: Interpolated UVs (Crime Rate per 10k)
    uv.plot(
        column="crime_rate_10k",
        ax=axes[1],
        cmap="YlOrRd",
        scheme="quantiles",
        k=6,
        edgecolor="#334155",
        linewidth=0.45,
        legend=True,
        legend_kwds={"loc": "lower left", "fontsize": 8, "title": "Crimes / 10k pop (Quantiles)"},
    )
    style_map_axis(
        axes[1],
        "After: Interpolated Neighborhood Units (2024)",
        "Population-weighted crime rate per 10,000 inhabitants",
    )

    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


def run(
    uv_interim_path: Path = Path("data/interim/uv_gran_concepcion.parquet"),
    cuad_interim_path: Path = Path("data/interim/cuadrantes_con_delitos_biobio.parquet"),
    uv_processed_path: Path = Path("data/processed/gran_concepcion_uv_crimenes.parquet"),
    output_dir: Path = Path("assets/images"),
) -> None:
    uv_gdf = gpd.read_parquet(uv_interim_path).to_crs(TARGET_CRS)
    cuad_gdf = gpd.read_parquet(cuad_interim_path).to_crs(TARGET_CRS)
    final_uv_gdf = gpd.read_parquet(uv_processed_path).to_crs(TARGET_CRS)

    # Filter both interim layers to the 8 Gran Concepción comunas
    uv_gdf = uv_gdf[uv_gdf["COMUNA"].apply(normalize_city).isin(GRAN_CONCEPCION)].copy()
    cuad_gdf = cuad_gdf[cuad_gdf["Ciudad"].apply(normalize_city).isin(GRAN_CONCEPCION)].copy()

    plot_original_areas(
        uv_gdf,
        cuad_gdf,
        output_dir / "01_original_cuadrantes_vs_uvs.png",
    )
    plot_before_after_interpolation(
        cuad_gdf,
        final_uv_gdf,
        output_dir / "02_before_after_interpolation.png",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate static README map figures.")
    parser.add_argument(
        "--uv-interim",
        type=Path,
        default=Path("data/interim/uv_gran_concepcion.parquet"),
    )
    parser.add_argument(
        "--cuad-interim",
        type=Path,
        default=Path("data/interim/cuadrantes_con_delitos_biobio.parquet"),
    )
    parser.add_argument(
        "--uv-processed",
        type=Path,
        default=Path("data/processed/gran_concepcion_uv_crimenes.parquet"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("assets/images"),
    )
    args = parser.parse_args()

    run(
        uv_interim_path=args.uv_interim,
        cuad_interim_path=args.cuad_interim,
        uv_processed_path=args.uv_processed,
        output_dir=args.output_dir,
    )
