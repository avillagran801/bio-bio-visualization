# Gran Concepción: Crime & Urban Infrastructure Analysis

An end-to-end geospatial data engineering and visualization pipeline that maps official Carabineros de Chile crime statistics (aggregated by _Plan Cuadrante_) onto 2024 INE Neighborhood Units (_Unidades Vecinales_) across Gran Concepción, Biobío Region, Chile, using population-weighted spatial interpolation.

> **Project Background:** This repository is a refactoring project based on an earlier Data Analysis project originally developed for a university course in 2025. It restructures the original analysis into a modular, reproducible Python geospatial pipeline with an interactive web dashboard.

🔗 **Live Interactive Dashboard:** [https://avillagran801.github.io/bio-bio-visualization/](https://avillagran801.github.io/bio-bio-visualization/)

---

## Project Overview

Official crime statistics in Chile are reported at the Police Quadrant (_Cuadrante Policial_) level, while socioeconomic, demographic, and urban infrastructure indicators are published at the Neighborhood Unit (_Unidad Vecinal_, UV) level. Because these two administrative geographies do not share aligned boundaries, direct tabular joins are impossible.

This project solves that spatial mismatch through a reproducible Python pipeline that:

1. Extracts and cleans 2020 crime tables from Carabineros PDF reports and merges them with Biobío _Plan Cuadrante_ geometries.
2. Cleans and merges 2024 INE Census and Urban Equipment geodatabases (`.gdb`) for Gran Concepción.
3. Redistributes quadrant-level crimes into neighborhood units using population-weighted areal interpolation while conserving 100% of crime counts.
4. Builds a self-contained static web dashboard (Leaflet + Plotly.js) hosted on GitHub Pages to explore spatial patterns and correlations between urban infrastructure and crime rates.

---

## Visual Comparison: Original Layers vs. Interpolated Output

### 1. Boundary Mismatch Between Police Quadrants and Neighborhood Units

![Original Police Quadrants vs. 2024 Neighborhood Units](assets/images/01_original_cuadrantes_vs_uvs.png)

### 2. Crime Distribution Before and After Spatial Interpolation

![Before and After Spatial Interpolation](assets/images/02_before_after_interpolation.png)

---

## Data Sources

| Dataset                                 | Source                                                                                             | Granularity            | Notes                                                                         |
| :-------------------------------------- | :------------------------------------------------------------------------------------------------- | :--------------------- | :---------------------------------------------------------------------------- |
| **Plan Cuadrante Geometries (2018)**    | [Geoportal de Chile — Plan Cuadrante](https://geoportal.cl/geoportal/catalog/35002/plan-cuadrante) | Police Quadrant        | Official polygon boundaries for Biobío Region                                 |
| **Crime Statistics (Q4 2020)**          | Carabineros de Chile — Glosa N° 19 (`glosa_n_19(4to_trim_2020).pdf`)                               | Police Quadrant        | Original URL is no longer live; PDF archived locally in `data/raw/`           |
| **Population & Urban Equipment (2024)** | [Dato Vecino — INE](https://datovecino.ine.gob.cl/)                                                | Neighborhood Unit (UV) | 2024 Census (`n_per`, `n_hog`) and urban infrastructure geodatabases (`.gdb`) |

**Crime categories analyzed:** `Robos`, `Hurtos`, `Lesiones`, `Violaciones`, `Homicidios`, plus derived `TOTAL CRÍMENES` and `TASA CRÍMENES (POR 10K HAB)`.

---

## Methodology

### 1. Coordinate Reference System & Geometry Validation

All geospatial layers are reprojected to EPSG:32719 (WGS 84 / UTM Zone 19S) so that area calculations are performed in square meters ($m^2$). Invalid geometries are repaired with `make_valid()` prior to spatial overlays.

### 2. Population-Weighted Spatial Interpolation

To transfer crime counts from Police Quadrants ($q$) to Neighborhood Units ($u$), the pipeline assumes uniform population density within each Neighborhood Unit:

1. **Same-City Intersection:** Compute the geometric intersection $f = u \cap q$ between UVs and Quadrants, restricting pairs to the same city (`COMUNA == Ciudad`) to prevent cross-border sliver leakage.
2. **Sliver Filtering:** Remove insignificant overlap fragments covering less than 1% of a quadrant's total area:
   $$\frac{\text{Area}(u \cap q)}{\text{Area}(q)} < 0.01$$
3. **Fragment Population Estimation:** Estimate the population residing in each qualifying fragment $f$:
   $$P_{u,q} = P_u \times \frac{\text{Area}(u \cap q)}{\text{Area}(u)}$$
4. **Weight Normalization (100% Conservation):** Compute each fragment's weight within its quadrant after sliver filtering so weights sum to $1.0$:
   $$w_{u,q} = \frac{P_{u,q}}{\sum_{u'} P_{u',q}}$$
   _(If a quadrant's total overlapping population is zero, weights fall back to area proportion.)_
5. **Crime Allocation & Aggregation:** Distribute each crime category $C_q$ proportionally and sum across all fragments belonging to UV $u$:
   $$C_u = \sum_{q} w_{u,q} \cdot C_q$$
6. **Derived Metrics:** Normalize raw counts by population and area for fair comparison across neighborhoods:
   - **Crime Rate per 10,000 inhabitants:** $\frac{\text{Total Crimes}_u}{P_u} \times 10{,}000$
   - **Population Density:** $\frac{P_u}{\text{Area}(u) / 10^6}$ (inhabitants / $km^2$)

### 3. Exclusions & Limitations

- **Rural areas:** No official crime records were found for several rural sectors; these areas are omitted from the analysis.
- **San Pedro de la Paz & Los Ángeles:** Because their police quadrants were updated after the 2018 geospatial reference layer was published, these comunas are excluded to avoid mismatched boundaries.
- **Unmatched / Sliver-only UVs:** Neighborhood units that do not intersect any crime quadrant—or only intersect below the 1% quadrant-area threshold—are excluded from the final dataset.
- **Temporal gap & density assumption:** Crime records correspond to 2020 while census/equipment data correspond to 2024, and uniform population density within each UV is an approximation (commercial vs. residential sub-blocks are not modeled separately).

---

## Project Structure

```text
├── assets/
│   └── images/                  # Static maps generated for this README
├── data/
│   ├── raw/                     # Raw PDF, GDBs, and Plan Cuadrante files
│   ├── interim/                 # Cleaned GeoParquet layers (EPSG:32719)
│   └── processed/               # Final interpolated UV dataset (.parquet & .csv)
├── docs/
│   └── index.html               # Self-contained GitHub Pages dashboard
└── src/
    ├── clean_and_merge_crimes.py    # Extract & merge 2020 crimes with quadrants
    ├── clean_neighborhoods.py       # Clean & merge 2024 INE equipment + census GDBs
    ├── 04_spatial_interpolation.py  # Population-weighted interpolation & column renaming
    ├── 05_build_dashboard.py        # Generate static Leaflet + Plotly HTML dashboard
    └── generate_readme_maps.py      # Export static PNG figures for documentation
```

---

## How to Run the Pipeline

```bash
# 1. Clean & merge crime data with Police Quadrants
python src/clean_and_merge_crimes.py

# 2. Clean & merge 2024 INE Neighborhood Units (Equipment + Census)
python src/clean_neighborhoods.py

# 3. Run population-weighted spatial interpolation (default 1% sliver filter)
python src/04_spatial_interpolation.py --min-cuad-share 0.01

# 4. Build the static portfolio dashboard (outputs docs/index.html)
python src/05_build_dashboard.py

# 5. (Optional) Generate static maps for the README
python src/generate_readme_maps.py
```

---

## Tech Stack

- **Data Engineering & GIS:** Python, GeoPandas, Pandas, Pyogrio, NumPy, pdfplumber, GeoParquet
- **Interactive Web Dashboard:** Leaflet.js (Esri World Street Map tiles), Plotly.js, HTML5/CSS3 (deployed via GitHub Pages)
- **Static Documentation Maps:** Matplotlib, Mapclassify
