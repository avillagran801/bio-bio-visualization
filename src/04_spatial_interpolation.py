"""Population-weighted spatial interpolation of 2020 crimes onto 2024 UVs (Gran Concepción)."""

import argparse
import unicodedata
import webbrowser
from pathlib import Path

import geopandas as gpd
import pandas as pd

TARGET_CRS = "EPSG:32719"  # UTM Zone 19S (metric)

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

CRIME_COLS = ["Robos", "Homicidios", "Violaciones", "Lesiones", "Hurtos"]

COLUMN_RENAME_MAP = {
    "ID_UV": "ID UNIDAD VECINAL",
    "NOMBRE_UV": "NOMBRE UNIDAD VECINAL",
    "n_per": "N° PERSONAS",
    "n_hog": "N° HOGARES",
    "n_estab_educ": "N° ESTABLECIMIENTOS EDUCACIONALES",
    "n_estab_salud": "N° ESTABLECIMIENTOS DE SALUD",
    "n_parques_plazas": "N° PARQUES Y PLAZAS",
    "superf_areas_verdes": "SUPERFICIE ÁREAS VERDES (M2)",
    "n_paraderos_transp_pub": "N° PARADEROS",
    "n_est_efe": "N° ESTACIONES EFE",
    "n_supermercados": "N° SUPERMERCADOS",
    "n_farmacias": "N° FARMACIAS",
    "n_ferias_libres": "N° FERIAS LIBRES",
    "n_cuart_carabineros": "N° CUARTELES DE CARABINEROS",
    "n_cuart_bomberos": "N° CUARTELES DE BOMBEROS",
    "n_unid_PDI": "N° UNIDADES PDI",
    "Robos": "N° ROBOS",
    "Homicidios": "N° HOMICIDIOS",
    "Violaciones": "N° VIOLACIONES",
    "Lesiones": "N° LESIONES",
    "Hurtos": "N° HURTOS",
    "total_crimes": "TOTAL CRÍMENES",
}

ESRI_TILES = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Street_Map/MapServer/tile/{z}/{y}/{x}"
)


def normalize_city(text: str) -> str:
    """Uppercase, strip whitespace, and remove accents for reliable matching."""
    if pd.isna(text):
        return ""
    text = str(text).strip().upper()
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def rename_columns(
    gdf: gpd.GeoDataFrame,
    rename_map: dict[str, str] = COLUMN_RENAME_MAP,
) -> gpd.GeoDataFrame:
    """Rename columns using rename_map, skipping any keys not present in gdf."""
    missing_keys = [k for k in rename_map if k not in gdf.columns]
    if missing_keys:
        print(f"Warning: rename_map keys not found in DataFrame (skipped): {missing_keys}")

    active_map = {k: v for k, v in rename_map.items() if k in gdf.columns and k != v}
    if not active_map:
        return gdf

    return gdf.rename(columns=active_map)


def interpolate_crimes_to_uv(
    uv_gdf: gpd.GeoDataFrame,
    cuad_gdf: gpd.GeoDataFrame,
    crime_cols: list[str] = CRIME_COLS,
    min_cuad_share: float = 0.01,
) -> gpd.GeoDataFrame:
    """Distribute cuadrante crimes into UVs assuming uniform population density per UV.

    Parameters
    ----------
    min_cuad_share : float, default 0.01
        Minimum fraction of a cuadrante's total area (e.g., 0.01 = 1%) that an
        intersecting UV fragment must cover to be kept. Filtering happens before
        weight normalization so 100% of each cuadrante's crimes remain conserved.
    """
    uv = uv_gdf.to_crs(TARGET_CRS).copy()
    cuad = cuad_gdf.to_crs(TARGET_CRS).copy()

    # Standardize comuna keys and filter both layers to Gran Concepción
    uv["comuna_key"] = uv["COMUNA"].apply(normalize_city)
    cuad["comuna_key"] = cuad["Ciudad"].apply(normalize_city)

    uv = uv[uv["comuna_key"].isin(GRAN_CONCEPCION)].copy()
    cuad = cuad[cuad["comuna_key"].isin(GRAN_CONCEPCION)].copy()

    # Ensure metric areas and unique cuadrante ID exist
    if "area_m2" not in uv.columns:
        uv["area_m2"] = uv.geometry.area
    cuad["cuad_area_m2"] = cuad.geometry.area
    cuad["cuad_uid"] = cuad["comuna_key"] + "__" + cuad["Cuadrante"].astype(str)

    # 1. Intersect UVs and Cuadrantes
    uv_slim = uv[["ID_UV", "comuna_key", "area_m2", "n_per", "geometry"]]
    cuad_slim = cuad[["cuad_uid", "comuna_key", "cuad_area_m2"] + crime_cols + ["geometry"]]

    inter = gpd.overlay(uv_slim, cuad_slim, how="intersection", keep_geom_type=False)

    # Keep only overlaps within the same comuna to prevent border-sliver leakage
    inter = inter[inter["comuna_key_1"] == inter["comuna_key_2"]].copy()
    inter["overlap_area_m2"] = inter.geometry.area
    inter = inter[inter["overlap_area_m2"] > 0].copy()

    # 2. Filter out insignificant overlaps below min_cuad_share of the cuadrante's area
    inter["area_frac_of_cuad"] = inter["overlap_area_m2"] / inter["cuad_area_m2"]
    n_frags_before = len(inter)
    inter = inter[inter["area_frac_of_cuad"] >= min_cuad_share].copy()
    print(
        f"Filtered fragments < {min_cuad_share:.1%} of cuadrante area: "
        f"{n_frags_before} -> {len(inter)} (removed {n_frags_before - len(inter)} slivers)"
    )

    # 3. Uniform population density assumption: pop_overlap = n_per * (area_overlap / area_uv)
    inter["area_frac_of_uv"] = (inter["overlap_area_m2"] / inter["area_m2"]).clip(upper=1.0)
    inter["overlap_pop"] = inter["n_per"] * inter["area_frac_of_uv"]

    # 4. Compute each fragment's weight within its cuadrante (re-normalized after filtering)
    cuad_pop_sum = inter.groupby("cuad_uid")["overlap_pop"].transform("sum")
    cuad_area_sum = inter.groupby("cuad_uid")["overlap_area_m2"].transform("sum")

    inter["weight"] = (inter["overlap_pop"] / cuad_pop_sum).where(
        cuad_pop_sum > 0, inter["overlap_area_m2"] / cuad_area_sum
    )

    # 5. Distribute crimes and aggregate back to UV level
    for col in crime_cols:
        inter[col] = inter[col] * inter["weight"]

    uv_crimes = inter.groupby("ID_UV", as_index=False)[crime_cols].sum()
    uv_crimes["total_crimes"] = uv_crimes[crime_cols].sum(axis=1)

    # 6. Inner join drops UVs that had no qualifying overlap with any crime cuadrante
    n_before = len(uv)
    result = uv.merge(uv_crimes, on="ID_UV", how="inner")

    result = result[result["total_crimes"] > 0].drop(columns=["comuna_key"]).reset_index(drop=True)
    n_dropped = n_before - len(result)
    print(f"UVs before: {n_before} | After dropping empty/sliver UVs: {len(result)} (dropped {n_dropped})")

    # 7. Conservation check (before vs. after interpolation for matched cuadrantes)
    matched_cuads = cuad[cuad["cuad_uid"].isin(inter["cuad_uid"].unique())]
    print("\n=== Conservation Check (Before vs. After Interpolation) ===")
    for col in crime_cols:
        before = matched_cuads[col].sum()
        after = result[col].sum()
        diff = abs(before - after)
        print(f"{col:12s} | Before: {before:8.2f} | After: {after:8.2f} | Diff: {diff:.6f}")

    return result


def save_map(
    gdf: gpd.GeoDataFrame,
    out_html: Path,
    column: str = "total_crimes",
    rename_map: dict[str, str] = COLUMN_RENAME_MAP,
) -> None:
    """Export an interactive Esri choropleth map of interpolated UV crime counts."""
    plot_gdf = gdf.copy()

    # Resolve column names automatically if they were renamed via rename_map
    mapped_crime_cols = [rename_map.get(c, c) for c in CRIME_COLS]
    mapped_total_col = rename_map.get("total_crimes", "total_crimes")
    target_col = rename_map.get(column, column)

    for col in mapped_crime_cols + [mapped_total_col]:
        if col in plot_gdf.columns:
            plot_gdf[col] = plot_gdf[col].round(2)

    base_tooltip = [
        rename_map.get(c, c) for c in ["COMUNA", "ID_UV", "n_per", "total_crimes"]
    ]
    tooltip_cols = [c for c in base_tooltip + mapped_crime_cols if c in plot_gdf.columns]

    m = plot_gdf.explore(
        column=target_col,
        cmap="YlOrRd",
        tiles=ESRI_TILES,
        attr="Tiles &copy; Esri",
        legend=True,
        name="Unidades Vecinales (Crímenes Interpolados)",
        tooltip=tooltip_cols,
        style_kwds={"color": "black", "weight": 0.6, "fillOpacity": 0.65},
    )

    out_path = out_html.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    m.save(out_path)
    print(f"Saved interactive map to {out_path}")


def run(
    uv_path: str | Path = "data/interim/uv_gran_concepcion.parquet",
    cuad_path: str | Path = "data/interim/cuadrantes_con_delitos_biobio.parquet",
    output_parquet: str | Path = "data/processed/gran_concepcion_uv_crimenes.parquet",
    output_csv: str | Path = "data/processed/gran_concepcion_uv_crimenes.csv",
    map_html: str | Path | None = None,
    min_cuad_share: float = 0.01,
    rename_map: dict[str, str] = COLUMN_RENAME_MAP,
) -> gpd.GeoDataFrame:
    """Pipeline step: interpolate crimes to UVs, rename columns, export, and map."""
    uv_gdf = gpd.read_parquet(uv_path)
    cuad_gdf = gpd.read_parquet(cuad_path)

    result = interpolate_crimes_to_uv(uv_gdf, cuad_gdf, min_cuad_share=min_cuad_share)
    result = rename_columns(result, rename_map=rename_map)

    output_parquet = Path(output_parquet)
    output_parquet.parent.mkdir(parents=True, exist_ok=True)
    result.to_parquet(output_parquet)

    output_csv = Path(output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    result.drop(columns="geometry").to_csv(output_csv, index=False)

    print(f"\nSaved {output_parquet} | shape: {result.shape} | CRS: {result.crs}")
    print(f"Saved {output_csv}")

    if map_html is not None:
        save_map(
            result,
            Path(map_html),
            rename_map=rename_map,
        )

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Population-weighted spatial interpolation of crimes to UVs (Gran Concepción)."
    )
    parser.add_argument(
        "--uv-path",
        type=Path,
        default=Path("data/interim/uv_gran_concepcion.parquet"),
        help="Path to cleaned UV GeoParquet.",
    )
    parser.add_argument(
        "--cuad-path",
        type=Path,
        default=Path("data/interim/cuadrantes_con_delitos_biobio.parquet"),
        help="Path to cleaned cuadrantes + crimes GeoParquet.",
    )
    parser.add_argument(
        "--output-parquet",
        type=Path,
        default=Path("data/processed/gran_concepcion_uv_crimenes.parquet"),
        help="Output processed GeoParquet path.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=Path("data/processed/gran_concepcion_uv_crimenes.csv"),
        help="Output processed CSV path (without geometry).",
    )
    parser.add_argument(
        "--min-cuad-share",
        type=float,
        default=0.01,
        help="Minimum fraction of a cuadrante's area required to keep an overlap (e.g., 0.01 = 1%%).",
    )
    args = parser.parse_args()

    run(
        uv_path=args.uv_path,
        cuad_path=args.cuad_path,
        output_parquet=args.output_parquet,
        output_csv=args.output_csv,
        min_cuad_share=args.min_cuad_share,
    )
