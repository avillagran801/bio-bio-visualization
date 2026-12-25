"""Clean and merge Biobío Unidades Vecinales (2024 Equipment + Census GDBs)."""

import argparse
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

TARGET_CRS = "EPSG:32719"  # UTM Zone 19S (metric)
REGION_CODE = 8            # Biobío

EQUIPMENT_COLS = [
    "COMUNA",
    "ID_UV",
    "NOMBRE_UV",
    "n_estab_educ",
    "n_estab_salud",
    "n_parques_plazas",
    "superf_areas_verdes",
    "n_paraderos_transp_pub",
    "n_est_efe",
    "n_supermercados",
    "n_farmacias",
    "n_ferias_libres",
    "n_cuart_carabineros",
    "n_cuart_bomberos",
    "n_unid_PDI",
    "geometry",
]

CENSUS_COLS = ["ID_UV", "n_per", "n_hog"]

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


def normalize_city(text: str) -> str:
    """Uppercase, strip whitespace, and remove accents for reliable filtering."""
    if pd.isna(text):
        return ""
    text = str(text).strip().upper()
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def load_equipment(gdb_path: Path, region_code: int = REGION_CODE) -> gpd.GeoDataFrame:
    """Load UV equipment layer, filter to Biobío, and keep selected columns."""
    layer = pyogrio.list_layers(gdb_path)[0][0]
    gdf = gpd.read_file(gdb_path, layer=layer)

    gdf = gdf[gdf["COD_REGION"] == region_code][EQUIPMENT_COLS].copy()
    gdf["ID_UV"] = gdf["ID_UV"].astype("int32")
    return gdf


def load_census(gdb_path: Path, region_code: int = REGION_CODE) -> pd.DataFrame:
    """Load UV 2024 census layer, filter to Biobío, and drop rows with missing counts."""
    layer = pyogrio.list_layers(gdb_path)[0][0]
    df = gpd.read_file(gdb_path, layer=layer, ignore_geometry=True)

    df = df[df["COD_REGION"] == region_code][CENSUS_COLS].copy()
    df["ID_UV"] = df["ID_UV"].astype("int32")
    return df.dropna().reset_index(drop=True)


def merge_uv_datasets(
    equipment_gdf: gpd.GeoDataFrame,
    census_df: pd.DataFrame,
    only_gran_concepcion: bool = False,
    target_crs: str = TARGET_CRS,
) -> gpd.GeoDataFrame:
    """Merge equipment GeoDataFrame with census DataFrame on ID_UV and reproject."""
    # Keep equipment_gdf on the left so the result stays a GeoDataFrame with its CRS
    merged = equipment_gdf.merge(census_df, on="ID_UV", how="inner", validate="1:1")

    if only_gran_concepcion:
        merged = merged[
            merged["COMUNA"].apply(normalize_city).isin(GRAN_CONCEPCION)
        ].copy()

    merged = merged.to_crs(target_crs)
    merged["geometry"] = merged.geometry.make_valid()
    merged["area_m2"] = merged.geometry.area

    front_cols = ["COMUNA", "ID_UV", "n_per", "n_hog", "area_m2"]
    other_cols = [c for c in merged.columns if c not in front_cols + ["geometry"]]
    return merged[front_cols + other_cols + ["geometry"]].reset_index(drop=True)


def run(
    equipment_path: str | Path = "data/raw/UUVV_Nacional_Equipamiento.gdb",
    census_path: str | Path = "data/raw/UUVV_Nacional_Censo2024.gdb",
    output_path: str | Path = "data/interim/uv_gran_concepcion.parquet",
    only_gran_concepcion: bool = True,
) -> gpd.GeoDataFrame:
    """Pipeline step: clean and merge UV equipment + 2024 census data."""
    equipment_gdf = load_equipment(Path(equipment_path))
    census_df = load_census(Path(census_path))

    uv_gdf = merge_uv_datasets(
        equipment_gdf,
        census_df,
        only_gran_concepcion=only_gran_concepcion,
    )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    uv_gdf.to_parquet(output_path)
    print(f"Saved {output_path} | shape: {uv_gdf.shape} | CRS: {uv_gdf.crs}")
    return uv_gdf


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Clean and merge Biobío Unidades Vecinales (Equipment + Census 2024)."
    )
    parser.add_argument(
        "--equipment-path",
        type=Path,
        default=Path("data/raw/UUVV_Nacional_Equipamiento.gdb"),
        help="Path to UUVV_Nacional_Equipamiento.gdb.",
    )
    parser.add_argument(
        "--census-path",
        type=Path,
        default=Path("data/raw/UUVV_Nacional_Censo2024.gdb"),
        help="Path to UUVV_Nacional_Censo2024.gdb.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/interim/uv_gran_concepcion.parquet"),
        help="Output GeoParquet path.",
    )
    parser.add_argument(
        "--all-biobio",
        action="store_true",
        help="Keep all Biobío comunas instead of filtering to the 8 Gran Concepción comunas.",
    )
    args = parser.parse_args()

    run(
        equipment_path=args.equipment_path,
        census_path=args.census_path,
        output_path=args.output,
        only_gran_concepcion=not args.all_biobio,
    )
