"""Clean and merge Biobío Plan Cuadrante polygons with 2020 DMCS crime counts."""

import argparse
import re
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd

TARGET_CRS = "EPSG:32719"  # UTM Zone 19S (metric)

# Comunas excluded because their 2020 cuadrante subdivisions postdate
# the public Plan Cuadrante shapefile (missing Cuadrante 7 in Los Ángeles
# and Cuadrantes 5-8 in San Pedro de la Paz).
EXCLUDE_COMUNAS = {"SAN PEDRO DE LA PAZ", "LOS ANGELES"}

CRIME_COLS = ["Robos", "Homicidios", "Violaciones", "Lesiones", "Hurtos"]

ESRI_TILES = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Street_Map/MapServer/tile/{z}/{y}/{x}"
)


def normalize_city(text: str) -> str:
    """Uppercase, strip whitespace, and remove accents for key matching."""
    if pd.isna(text):
        return ""
    text = str(text).strip().upper()
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def normalize_cuadrante(text: str) -> int | str:
    """Extract numeric cuadrante ID when present; otherwise return stripped text."""
    if pd.isna(text):
        return ""
    match = re.search(r"(\d+)", str(text))
    return int(match.group(1)) if match else str(text).strip()


def load_and_clean_cuadrantes(cuad_path: Path) -> gpd.GeoDataFrame:
    """Load Plan Cuadrante polygons and filter to the Biobío region."""
    gdf = gpd.read_file(cuad_path)

    gdf = gdf[
        (gdf["ZONA"] == "BIO BIO") & (gdf["PREFECTURA"] != "PREF. ÑUBLE")
    ][["COMUNA", "CUA_DESCRI", "geometry"]].copy()

    gdf = gdf.rename(columns={"CUA_DESCRI": "CUADRANTE"})
    gdf["city_key"] = gdf["COMUNA"].apply(normalize_city)
    gdf["cuad_key"] = gdf["CUADRANTE"].apply(normalize_cuadrante)

    return gdf


def load_and_prepare_crimes(crime_path: Path) -> pd.DataFrame:
    """Load extracted Biobío crime counts and add normalized join keys."""
    df = pd.read_csv(crime_path)
    df["city_key"] = df["Ciudad"].apply(normalize_city)
    df["cuad_key"] = df["Cuadrante"].apply(normalize_cuadrante)
    return df


def merge_crimes_with_cuadrantes(
    cuad_gdf: gpd.GeoDataFrame,
    crimes_df: pd.DataFrame,
    exclude_comunas: set[str] = EXCLUDE_COMUNAS,
    target_crs: str = TARGET_CRS,
) -> gpd.GeoDataFrame:
    """Filter excluded comunas, validate 100% key match, and merge."""
    cuad_clean = cuad_gdf[~cuad_gdf["city_key"].isin(exclude_comunas)].copy()
    crimes_clean = crimes_df[~crimes_df["city_key"].isin(exclude_comunas)].copy()

    missing = set(zip(crimes_clean["city_key"], crimes_clean["cuad_key"])) - set(
        zip(cuad_clean["city_key"], cuad_clean["cuad_key"])
    )
    if missing:
        raise ValueError(f"Unmatched crime rows after filtering: {sorted(missing)}")

    merged = cuad_clean.merge(
        crimes_clean,
        on=["city_key", "cuad_key"],
        how="inner",
        validate="m:1",
    ).drop(columns=["city_key", "cuad_key", "COMUNA", "CUADRANTE"])

    merged = merged.to_crs(target_crs)
    merged["geometry"] = merged.geometry.make_valid()

    ordered_cols = ["Ciudad", "Cuadrante"] + CRIME_COLS + ["geometry"]
    other_cols = [c for c in merged.columns if c not in ordered_cols]
    return merged[ordered_cols + other_cols].reset_index(drop=True)


def save_interactive_map(
    gdf: gpd.GeoDataFrame,
    out_html: Path,
    column: str = "Robos",
) -> None:
    """Export an interactive Folium choropleth map using Esri World Street Map tiles."""
    m = gdf.explore(
        column=column,
        cmap="YlOrRd",
        tiles=ESRI_TILES,
        attr="Tiles &copy; Esri",
        legend=True,
        tooltip=["Ciudad", "Cuadrante"] + CRIME_COLS,
        style_kwds={"color": "black", "weight": 0.8, "fillOpacity": 0.6},
    )
    out_html.parent.mkdir(parents=True, exist_ok=True)
    m.save(out_html)


def run(
    cuad_path: str | Path = "data/raw/layer_cuadrantes_20220309024642",
    crime_path: str | Path = "data/interim/crimenes_biobio_2020.csv",
    output_path: str | Path = "data/interim/cuadrantes_con_delitos_biobio.parquet",
    map_html: str | Path | None = None,
) -> gpd.GeoDataFrame:
    """Pipeline step: clean Biobío cuadrantes, merge 2020 crimes, and export."""
    cuad_gdf = load_and_clean_cuadrantes(Path(cuad_path))
    crimes_df = load_and_prepare_crimes(Path(crime_path))

    merged_gdf = merge_crimes_with_cuadrantes(cuad_gdf, crimes_df)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    merged_gdf.to_parquet(output_path)
    print(f"Saved {output_path} | shape: {merged_gdf.shape} | CRS: {merged_gdf.crs}")

    if map_html is not None:
        save_interactive_map(merged_gdf, Path(map_html))
        print(f"Saved interactive map to {map_html}")

    return merged_gdf


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Clean and merge Biobío Plan Cuadrante polygons with 2020 crime data."
    )
    parser.add_argument(
        "--cuad-path",
        type=Path,
        default=Path("data/raw/layer_cuadrantes_20220309024642"),
        help="Path to the Plan Cuadrante shapefile folder or file.",
    )
    parser.add_argument(
        "--crime-path",
        type=Path,
        default=Path("data/interim/crimenes_biobio_2020.csv"),
        help="Path to the extracted Biobío crime CSV.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/interim/cuadrantes_con_delitos_biobio.parquet"),
        help="Output GeoParquet path.",
    )
    parser.add_argument(
        "--save-map",
        type=Path,
        default=None,
        help="Optional output path for the interactive HTML map (e.g., mapa_cuadrantes.html).",
    )
    args = parser.parse_args()

    run(
        cuad_path=args.cuad_path,
        crime_path=args.crime_path,
        output_path=args.output,
        map_html=args.save_map,
    )
