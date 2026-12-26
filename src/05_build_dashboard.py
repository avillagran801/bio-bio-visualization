"""Build a self-contained static HTML portfolio dashboard for GitHub Pages.

Reads the processed Gran Concepción GeoParquet, simplifies polygons for fast web
rendering, computes normalized rates, and outputs a single index.html with:
  1. Dynamic KPI summary cards (filtered by Comuna) + reset button
  2. Interactive Leaflet Choropleth Map (tight initial zoom, metric switcher,
     quantile scale, and grouped UV inspector)
  3. Urban Equipment vs. Crime Explorer (Plotly scatter plot with trendline,
     Pearson r tooltip, and reset button)
"""

import argparse
import json
from pathlib import Path

import geopandas as gpd
import numpy as np

CRIME_COLS = [
    "TOTAL CRÍMENES",
    "TASA CRÍMENES (POR 10K HAB)",
    "N° ROBOS",
    "N° HURTOS",
    "N° LESIONES",
    "N° VIOLACIONES",
    "N° HOMICIDIOS",
]

# Control which variables appear as X-axis options in the "Infraestructura vs. Crimen" scatter plot
EQUIPMENT_X_OPTIONS = [
    "N° ESTABLECIMIENTOS EDUCACIONALES",
    "N° ESTABLECIMIENTOS DE SALUD",
    "N° PARQUES Y PLAZAS",
    "SUPERFICIE ÁREAS VERDES (M2)",
    "N° CUARTELES DE CARABINEROS",
    "N° CUARTELES DE BOMBEROS",
    "N° UNIDADES PDI",
]


def prepare_web_geojson(parquet_path: Path, simplify_tolerance_m: float = 15.0) -> dict:
    """Load processed GeoParquet, add derived metrics, simplify, and convert to GeoJSON dict."""
    gdf = gpd.read_parquet(parquet_path).copy()

    # Ensure metric CRS for simplification and area calculation
    if gdf.crs is None or gdf.crs.to_epsg() != 32719:
        gdf = gdf.to_crs("EPSG:32719")

    if "area_m2" not in gdf.columns:
        gdf["area_m2"] = gdf.geometry.area

    # Derived analytical metrics
    area_km2 = (gdf["area_m2"] / 1e6).replace(0, np.nan)
    pop = gdf["N° PERSONAS"].replace(0, np.nan)

    gdf["TASA CRÍMENES (POR 10K HAB)"] = ((gdf["TOTAL CRÍMENES"] / pop) * 10_000).fillna(0.0)
    gdf["DENSIDAD POBLACIONAL (HAB/KM2)"] = (gdf["N° PERSONAS"] / area_km2).fillna(0.0)

    # Simplify geometries in meters before reprojecting to WGS84 for lightweight HTML
    if simplify_tolerance_m > 0:
        gdf["geometry"] = gdf.geometry.simplify(
            tolerance=simplify_tolerance_m, preserve_topology=True
        )

    gdf = gdf.to_crs("EPSG:4326")

    # Round numeric columns to keep JSON compact and tooltips clean
    num_cols = gdf.select_dtypes(include="number").columns
    for col in num_cols:
        if col in {"ID UNIDAD VECINAL", "N° PERSONAS", "N° HOGARES"}:
            gdf[col] = gdf[col].round(0).astype(int)
        else:
            gdf[col] = gdf[col].round(2)

    return json.loads(gdf.to_json(drop_id=True))


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Gran Concepción - Crimen e Infraestructura</title>

  <!-- Leaflet CSS & JS -->
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>

  <!-- Plotly JS -->
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>

  <!-- Google Fonts -->
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet" />

  <style>
    :root {
      --bg: #f8fafc;
      --card: #ffffff;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #64748b;
      --accent: #2563eb;
      --accent-soft: #eff6ff;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Inter', system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    header {
      background: #0f172a;
      color: #ffffff;
      padding: 1.5rem 2rem;
      border-bottom: 1px solid #1e293b;
    }
    .header-inner {
      max-width: 1400px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
    }
    header h1 { font-size: 1.4rem; font-weight: 700; letter-spacing: -0.02em; }
    header p { font-size: 0.9rem; color: #94a3b8; margin-top: 0.25rem; }

    .controls-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      align-items: flex-end;
    }
    .control-group {
      display: flex;
      flex-direction: column;
      gap: 0.2rem;
    }
    .control-group label {
      font-size: 0.72rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #94a3b8;
      font-weight: 600;
    }
    select {
      background: #1e293b;
      color: #f8fafc;
      border: 1px solid #334155;
      border-radius: 8px;
      padding: 0.45rem 0.75rem;
      font-size: 0.88rem;
      font-family: inherit;
      cursor: pointer;
    }
    select.light {
      background: var(--card);
      color: var(--text);
      border: 1px solid var(--border);
    }

    /* Reset Buttons */
    .btn-reset {
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      background: #1e293b;
      color: #e2e8f0;
      border: 1px solid #475569;
      border-radius: 8px;
      padding: 0.45rem 0.8rem;
      font-size: 0.84rem;
      font-weight: 500;
      font-family: inherit;
      cursor: pointer;
      transition: background 0.15s ease, border-color 0.15s ease;
    }
    .btn-reset:hover {
      background: #334155;
      border-color: #64748b;
    }
    .btn-reset.light {
      background: var(--bg);
      color: var(--text);
      border: 1px solid var(--border);
    }
    .btn-reset.light:hover {
      background: #e2e8f0;
      border-color: #cbd5e1;
    }

    main {
      max-width: 1400px;
      margin: 1.5rem auto;
      padding: 0 1.5rem 3rem;
      display: flex;
      flex-direction: column;
      gap: 1.5rem;
    }

    /* KPI Strip */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 1rem;
    }
    .kpi-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.1rem 1.25rem;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .kpi-label {
      font-size: 0.78rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
    }
    .kpi-value {
      font-size: 1.65rem;
      font-weight: 700;
      margin-top: 0.25rem;
      color: var(--text);
    }
    .kpi-sub {
      font-size: 0.8rem;
      color: var(--muted);
      margin-top: 0.15rem;
    }

    /* Map + Inspector Grid */
    .map-section {
      display: grid;
      grid-template-columns: 1fr 350px;
      gap: 1.25rem;
    }
    @media (max-width: 1024px) {
      .map-section { grid-template-columns: 1fr; }
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.25rem;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .card-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 1rem;
    }
    .card-title { font-size: 1.05rem; font-weight: 700; }
    .card-subtitle { font-size: 0.84rem; color: var(--muted); }

    #map {
      width: 100%;
      height: 540px;
      border-radius: 8px;
      border: 1px solid var(--border);
      z-index: 1;
    }

    /* Legend inside Leaflet */
    .legend {
      background: rgba(255, 255, 255, 0.94);
      padding: 0.65rem 0.85rem;
      border-radius: 8px;
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
      font-size: 0.78rem;
      line-height: 1.6;
      color: var(--text);
    }
    .legend-title { font-weight: 700; margin-bottom: 0.3rem; }
    .legend i {
      width: 14px;
      height: 14px;
      float: left;
      margin-right: 7px;
      margin-top: 3px;
      border-radius: 3px;
      opacity: 0.85;
    }

    /* Side UV Inspector (Grouped) */
    .inspector-empty {
      color: var(--muted);
      font-size: 0.88rem;
      padding: 1.5rem 0.5rem;
      text-align: center;
    }
    .inspector-badge {
      display: inline-block;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 0.75rem;
      font-weight: 600;
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
      margin-bottom: 0.4rem;
    }
    .inspector-scroll {
      margin-top: 0.75rem;
      max-height: 455px;
      overflow-y: auto;
      padding-right: 0.25rem;
    }
    .stat-group {
      margin-bottom: 0.9rem;
    }
    .stat-group-title {
      font-size: 0.72rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--accent);
      background: var(--accent-soft);
      padding: 0.3rem 0.55rem;
      border-radius: 6px;
      margin-bottom: 0.3rem;
    }
    .stat-list {
      list-style: none;
    }
    .stat-list li {
      display: flex;
      justify-content: space-between;
      padding: 0.36rem 0.2rem;
      border-bottom: 1px solid #f1f5f9;
      font-size: 0.82rem;
    }
    .stat-list li:last-child { border-bottom: none; }
    .stat-list li span:first-child { color: var(--muted); }
    .stat-list li span:last-child { font-weight: 600; }

    /* Explorer & Pearson Tooltip */
    #scatter-plot { width: 100%; height: 480px; }
    .corr-wrapper {
      position: relative;
      display: inline-flex;
      align-items: center;
    }
    .corr-pill {
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      background: var(--accent-soft);
      color: var(--accent);
      padding: 0.42rem 0.75rem;
      border-radius: 8px;
      font-size: 0.83rem;
      font-weight: 600;
      cursor: help;
    }
    .info-icon {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 16px;
      height: 16px;
      border-radius: 50%;
      background: var(--accent);
      color: #ffffff;
      font-size: 0.7rem;
      font-weight: 700;
      flex-shrink: 0;
    }
    .corr-tooltip {
      visibility: hidden;
      opacity: 0;
      position: absolute;
      bottom: calc(100% + 10px);
      right: 0;
      width: 300px;
      background: #0f172a;
      color: #f8fafc;
      font-size: 0.78rem;
      font-weight: 400;
      line-height: 1.45;
      padding: 0.7rem 0.85rem;
      border-radius: 8px;
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.25);
      z-index: 20;
      pointer-events: none;
      transition: opacity 0.15s ease, visibility 0.15s ease;
    }
    .corr-tooltip::after {
      content: "";
      position: absolute;
      top: 100%;
      right: 18px;
      border-width: 6px;
      border-style: solid;
      border-color: #0f172a transparent transparent transparent;
    }
    .corr-wrapper:hover .corr-tooltip,
    .corr-wrapper:focus-within .corr-tooltip {
      visibility: visible;
      opacity: 1;
    }

    /* Methodology */
    details.methodology {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1rem 1.25rem;
      font-size: 0.88rem;
      color: var(--muted);
    }
    details.methodology summary {
      cursor: pointer;
      font-weight: 600;
      color: var(--text);
    }
    details.methodology p { margin-top: 0.65rem; }

    .methodology-content {
      padding: 1rem 1.4rem;
    }

    .methodology-content-block {
      padding: 0rem 0rem 1rem 0rem;
    }
  </style>
</head>
<body>

<header>
  <div class="header-inner">
    <div>
      <h1>Gran Concepción: Crimen e Infraestructura</h1>
      <p>Interpolación espacial ponderada por población (Cuadrantes Carabineros 2020 → Unidades Vecinales INE 2024)</p>
    </div>
    <div class="controls-bar">
      <div class="control-group">
        <label for="comuna-filter">Comuna</label>
        <select id="comuna-filter">
          <option value="ALL">Todas (Gran Concepción)</option>
        </select>
      </div>
      <div class="control-group">
        <label for="map-metric">Métrica del Mapa</label>
        <select id="map-metric"></select>
      </div>
      <button type="button" class="btn-reset" id="reset-header-btn" title="Restablecer filtros del mapa y comuna">
        ↺
      </button>
    </div>
  </div>
</header>

<main>
  <!-- KPI Strip -->
  <section class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">Unidades Vecinales (UV)</div>
      <div class="kpi-value" id="kpi-uvs">-</div>
      <div class="kpi-sub">Con datos de crimen asociados</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Población Cubierta</div>
      <div class="kpi-value" id="kpi-pop">-</div>
      <div class="kpi-sub">Censo 2024 (INE)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Total Crímenes</div>
      <div class="kpi-value" id="kpi-crimes">-</div>
      <div class="kpi-sub">Registros interpolados (2020)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Tasa Promedio</div>
      <div class="kpi-value" id="kpi-rate">-</div>
      <div class="kpi-sub">Crímenes por 10.000 habitantes</div>
    </div>
  </section>

  <!-- Choropleth Map + UV Inspector -->
  <section class="map-section">
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Mapa Coroplético por Unidad Vecinal (UV)</div>
          <div class="card-subtitle">Escala por cuantiles (YlOrRd) - Haz clic en cualquier Unidad Vecinal para ver su detalle</div>
        </div>
      </div>
      <div id="map"></div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Detalle de Unidad Vecinal</div>
          <div class="card-subtitle">Población, delitos e infraestructura</div>
        </div>
      </div>
      <div id="uv-inspector">
        <div class="inspector-empty">
          Selecciona una Unidad Vecinal en el mapa para inspeccionar su perfil demográfico, delitos interpolados e infraestructura.
        </div>
      </div>
    </div>
  </section>

  <!-- Urban Equipment vs. Crime Explorer -->
  <section class="card">
    <div class="card-header">
      <div>
        <div class="card-title">Explorador: Infraestructura vs. Crimen</div>
        <div class="card-subtitle">Compara cualquier variable de infraestructura urbana contra el nivel de criminalidad por Unidad Vecinal (tamaño = población)</div>
      </div>
      <div style="display:flex; flex-wrap:wrap; gap:0.75rem; align-items:flex-end;">
        <div class="control-group">
          <label for="scatter-x" style="color:var(--muted);">Eje X (Equipamiento)</label>
          <select id="scatter-x" class="light"></select>
        </div>
        <div class="control-group">
          <label for="scatter-y" style="color:var(--muted);">Eje Y (Crimen)</label>
          <select id="scatter-y" class="light"></select>
        </div>
        <button type="button" class="btn-reset light" id="reset-explorer-btn" title="Restablecer ejes del gráfico">
          ↺
        </button>
        <div class="corr-wrapper" tabindex="0">
          <div class="corr-pill">
            <span id="corr-readout">Pearson r: -</span>
            <span class="info-icon" aria-label="Información sobre el coeficiente de Pearson">?</span>
          </div>
          <div class="corr-tooltip" role="tooltip">
            <strong>Coeficiente de correlación de Pearson (r)</strong><br>
            Mide la fuerza y dirección de la relación lineal entre ambas variables en un rango de <b>-1</b> a <b>+1</b>.<br><br>
            • <b>Cercano a +1:</b> relación positiva fuerte (ambas suben juntas).<br>
            • <b>Cercano a 0:</b> sin relación lineal aparente.<br>
            • <b>Cercano a -1:</b> relación negativa fuerte.<br><br>
            <em>Nota: correlación no implica causalidad.</em>
          </div>
        </div>
      </div>
    </div>
    <div id="scatter-plot"></div>
  </section>

  <!-- Methodology -->
  <details class="methodology">
    <summary>Metodología y Fuentes de Datos</summary>

    <div class="methodology-content">
      <div class="methodology-content-block">
        <h3>Fuentes de Datos</h3>
        <ul>
          <li>
            <strong>Geometría del Plan Cuadrante (2018):</strong>
            <a href="https://geoportal.cl/geoportal/catalog/35002/plan-cuadrante" target="_blank" rel="noopener noreferrer">Geoportal de Chile - Plan Cuadrante</a>.
          </li>
          <li>
            <strong>Delitos por Cuadrante (4° Trimestre 2020):</strong>
            Carabineros de Chile - Glosa N° 19
            (<code>https://www.carabineros.cl/secciones/glosa19/assets/glosa_n_19(4to_trim_2020).pdf</code>;
            enlace actualmente no disponible en línea, respaldado localmente en <code>data/raw</code>).
          </li>
          <li>
            <strong>Población e Infraestructura por Unidad Vecinal (Censo 2024):</strong>
            <a href="https://datovecino.ine.gob.cl/" target="_blank" rel="noopener noreferrer">Dato Vecino - Instituto Nacional de Estadísticas (INE)</a>.
          </li>
        </ul>
      </div>

      <div class="methodology-content-block">
        <h3>Interpolación Espacial</h3>
        <p>
          Para relacionar los registros delictuales (agregados por Cuadrante) con el entorno urbano, se aplicó una
          interpolación espacial ponderada por población bajo el supuesto de densidad poblacional uniforme dentro de cada
          Unidad Vecinal (UV). Las intersecciones se restringieron a pares dentro de la misma comuna y los pesos se normalizaron
          por cuadrante tras el filtrado de fragmentos residuales, conservando el 100% de los delitos de cada cuadrante incluido.
        </p>
      </div>

      <div class="methodology-content-block">
        <h3>Criterios de Exclusión y Limitaciones</h3>
        <ul>
          <li>
            <strong>Zonas rurales:</strong> No se encontraron registros delictuales asociados a distintas zonas rurales, por lo que fueron omitidas del análisis.
          </li>
          <li>
            <strong>San Pedro de la Paz y Los Ángeles:</strong> Debido a la actualización de sus cuadrantes policiales con posterioridad a la publicación de la capa geoespacial de referencia (2018), estas comunas no fueron consideradas.
          </li>
          <li>
            <strong>Unidades Vecinales sin delitos o con solapamiento mínimo:</strong> Se eliminaron todas las Unidades Vecinales que no intersecan con ningún cuadrante o cuya intersección representa un porcentaje muy bajo (&lt; 1% del área del cuadrante).
          </li>
        </ul>
      </div>

    </div>
  </details>
</main>

<script>
  const GEOJSON_DATA = __GEOJSON_PLACEHOLDER__;
  const CRIME_COLS = __CRIME_COLS_PLACEHOLDER__;
  const EQUIPMENT_COLS = __EQUIPMENT_COLS_PLACEHOLDER__;

  const DEFAULT_COMUNA = 'ALL';
  const DEFAULT_MAP_METRIC = 'TASA CRÍMENES (POR 10K HAB)';
  const DEFAULT_SCATTER_X = EQUIPMENT_COLS[0];
  const DEFAULT_SCATTER_Y = 'TASA CRÍMENES (POR 10K HAB)';

  const COLORS = ['#ffffb2', '#fed976', '#feb24c', '#fd8d3c', '#f03b20', '#bd0026'];
  const COMUNA_PALETTE = [
    '#2563eb', '#dc2626', '#16a34a', '#d97706',
    '#7c3aed', '#0891b2', '#db2777', '#475569'
  ];

  // Populate dropdowns
  const allFeatures = GEOJSON_DATA.features;
  const comunas = [...new Set(allFeatures.map(f => f.properties['COMUNA']))].sort();
  const comunaColorMap = {};
  comunas.forEach((c, idx) => { comunaColorMap[c] = COMUNA_PALETTE[idx % COMUNA_PALETTE.length]; });

  const comunaSelect = document.getElementById('comuna-filter');
  comunas.forEach(c => {
    const opt = document.createElement('option');
    opt.value = c;
    opt.textContent = c;
    comunaSelect.appendChild(opt);
  });

  const mapMetricSelect = document.getElementById('map-metric');
  CRIME_COLS.forEach(col => {
    const opt = document.createElement('option');
    opt.value = col;
    opt.textContent = col;
    mapMetricSelect.appendChild(opt);
  });
  mapMetricSelect.value = DEFAULT_MAP_METRIC;

  const scatterXSelect = document.getElementById('scatter-x');
  EQUIPMENT_COLS.forEach(col => {
    const opt = document.createElement('option');
    opt.value = col;
    opt.textContent = col;
    scatterXSelect.appendChild(opt);
  });
  scatterXSelect.value = DEFAULT_SCATTER_X;

  const scatterYSelect = document.getElementById('scatter-y');
  CRIME_COLS.forEach(col => {
    const opt = document.createElement('option');
    opt.value = col;
    opt.textContent = col;
    scatterYSelect.appendChild(opt);
  });
  scatterYSelect.value = DEFAULT_SCATTER_Y;

  // Helpers
  function fmtNum(v, decimals = 0) {
    if (v === null || v === undefined || isNaN(v)) return '-';
    return Number(v).toLocaleString('es-CL', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals
    });
  }

  function getUVLabel(props) {
    return props['NOMBRE UNIDAD VECINAL'] || `#${props['ID UNIDAD VECINAL']}`;
  }

  function getFilteredFeatures() {
    const selected = comunaSelect.value;
    if (selected === 'ALL') return allFeatures;
    return allFeatures.filter(f => f.properties['COMUNA'] === selected);
  }

  function computeQuantiles(values, nBins = COLORS.length) {
    const sorted = values.filter(v => !isNaN(v)).sort((a, b) => a - b);
    if (sorted.length === 0) return [0, 1, 2, 3, 4, 5];
    const breaks = [];
    for (let i = 1; i < nBins; i++) {
      const idx = Math.floor((i / nBins) * sorted.length);
      breaks.push(sorted[Math.min(idx, sorted.length - 1)]);
    }
    return breaks;
  }

  function getColor(val, breaks) {
    for (let i = 0; i < breaks.length; i++) {
      if (val <= breaks[i]) return COLORS[i];
    }
    return COLORS[COLORS.length - 1];
  }

  function pearsonR(xs, ys) {
    const n = xs.length;
    if (n < 2) return NaN;
    const meanX = xs.reduce((a, b) => a + b, 0) / n;
    const meanY = ys.reduce((a, b) => a + b, 0) / n;
    let num = 0, denX = 0, denY = 0;
    for (let i = 0; i < n; i++) {
      const dx = xs[i] - meanX;
      const dy = ys[i] - meanY;
      num += dx * dy;
      denX += dx * dx;
      denY += dy * dy;
    }
    const den = Math.sqrt(denX * denY);
    return den === 0 ? 0 : num / den;
  }

  function linearRegression(xs, ys) {
    const n = xs.length;
    if (n < 2) return null;
    const meanX = xs.reduce((a, b) => a + b, 0) / n;
    const meanY = ys.reduce((a, b) => a + b, 0) / n;
    let num = 0, den = 0;
    for (let i = 0; i < n; i++) {
      num += (xs[i] - meanX) * (ys[i] - meanY);
      den += (xs[i] - meanX) ** 2;
    }
    if (den === 0) return null;
    const slope = num / den;
    const intercept = meanY - slope * meanX;
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    return {
      x: [minX, maxX],
      y: [slope * minX + intercept, slope * maxX + intercept]
    };
  }

  // Initialize Leaflet Map with fractional zoomSnap so fitBounds frames the area tightly
  const map = L.map('map', { zoomSnap: 0.25, zoomDelta: 0.5 });
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
    attribution: 'Tiles &copy; Esri',
    maxZoom: 18
  }).addTo(map);

  let geojsonLayer = null;
  let legendControl = L.control({ position: 'bottomright' });
  legendControl.onAdd = function () {
    const div = L.DomUtil.create('div', 'legend');
    div.id = 'map-legend';
    return div;
  };
  legendControl.addTo(map);

  function clearInspector() {
    document.getElementById('uv-inspector').innerHTML = `
      <div class="inspector-empty">
        Selecciona una Unidad Vecinal en el mapa para inspeccionar su perfil demográfico, delitos interpolados y equipamiento urbano.
      </div>
    `;
  }

  function renderInspector(props) {
    const el = document.getElementById('uv-inspector');
    const groups = [
      {
        title: 'Datos de Población (2024)',
        items: [
          ['N° Personas', fmtNum(props['N° PERSONAS'])],
          ['N° Hogares', fmtNum(props['N° HOGARES'])],
          ['Densidad (hab/km²)', fmtNum(props['DENSIDAD POBLACIONAL (HAB/KM2)'], 1)],
        ]
      },
      {
        title: 'Datos de Crimen (2020)',
        items: [
          ['Total Crímenes', fmtNum(props['TOTAL CRÍMENES'], 1)],
          ['Tasa / 10k hab', fmtNum(props['TASA CRÍMENES (POR 10K HAB)'], 1)],
          ['Robos', fmtNum(props['N° ROBOS'], 1)],
          ['Hurtos', fmtNum(props['N° HURTOS'], 1)],
          ['Lesiones', fmtNum(props['N° LESIONES'], 1)],
          ['Violaciones', fmtNum(props['N° VIOLACIONES'], 2)],
          ['Homicidios', fmtNum(props['N° HOMICIDIOS'], 2)],
        ]
      },
      {
        title: 'Datos de Infraestructura (2024)',
        items: [
          ['Áreas Verdes (m²)', fmtNum(props['SUPERFICIE ÁREAS VERDES (M2)'], 0)],
          ['Estab. Educacionales', fmtNum(props['N° ESTABLECIMIENTOS EDUCACIONALES'])],
          ['Estab. de Salud', fmtNum(props['N° ESTABLECIMIENTOS DE SALUD'])],
          ['Parques y Plazas', fmtNum(props['N° PARQUES Y PLAZAS'])],
          ['Cuarteles Carabineros', fmtNum(props['N° CUARTELES DE CARABINEROS'])],
          ['Cuarteles Bomberos', fmtNum(props['N° CUARTELES DE BOMBEROS'])],
          ['Unidades PDI', fmtNum(props['N° UNIDADES PDI'])],
          ['Supermercados', fmtNum(props['N° SUPERMERCADOS'])],
          ['Ferias Libres', fmtNum(props['N° FERIAS LIBRES'])],
          ['Farmacias', fmtNum(props['N° FARMACIAS'])],
          ['Estaciones EFE', fmtNum(props['N° ESTACIONES EFE'])],
          ['Paraderos', fmtNum(props['N° PARADEROS'])],
        ]
      }
    ];

    const groupsHtml = groups.map(g => `
      <div class="stat-group">
        <div class="stat-group-title">${g.title}</div>
        <ul class="stat-list">
          ${g.items.map(([k, v]) => `<li><span>${k}</span><span>${v}</span></li>`).join('')}
        </ul>
      </div>
    `).join('');

    el.innerHTML = `
      <div style="font-weight:700; font-size:1rem;">${props['COMUNA']} - ${getUVLabel(props)}</div>
      <div class="inspector-scroll">${groupsHtml}</div>
    `;
  }

  function updateKPIs(features) {
    const totalUVs = features.length;
    const totalPop = features.reduce((acc, f) => acc + (f.properties['N° PERSONAS'] || 0), 0);
    const totalCrimes = features.reduce((acc, f) => acc + (f.properties['TOTAL CRÍMENES'] || 0), 0);
    const avgRate = totalPop > 0 ? (totalCrimes / totalPop) * 10000 : 0;

    document.getElementById('kpi-uvs').textContent = fmtNum(totalUVs);
    document.getElementById('kpi-pop').textContent = fmtNum(totalPop);
    document.getElementById('kpi-crimes').textContent = fmtNum(totalCrimes, 0);
    document.getElementById('kpi-rate').textContent = fmtNum(avgRate, 1);
  }

  function updateMap(features, refitBounds = true) {
    const metric = mapMetricSelect.value;
    const values = features.map(f => Number(f.properties[metric]) || 0);
    const breaks = computeQuantiles(values);

    if (geojsonLayer) map.removeLayer(geojsonLayer);

    geojsonLayer = L.geoJSON({ type: 'FeatureCollection', features }, {
      style: f => ({
        fillColor: getColor(Number(f.properties[metric]) || 0, breaks),
        weight: 0.7,
        opacity: 1,
        color: '#334155',
        fillOpacity: 0.72
      }),
      onEachFeature: (feature, layer) => {
        const p = feature.properties;
        layer.bindTooltip(
          `<strong>${p['COMUNA']} - ${getUVLabel(p)}</strong><br>` +
          `${metric}: <b>${fmtNum(p[metric], 1)}</b><br>` +
          `Población: ${fmtNum(p['N° PERSONAS'])}`,
          { sticky: true }
        );
        layer.on('mouseover', e => {
          e.target.setStyle({ weight: 2, color: '#0f172a', fillOpacity: 0.88 });
          e.target.bringToFront();
        });
        layer.on('mouseout', e => geojsonLayer.resetStyle(e.target));
        layer.on('click', () => renderInspector(p));
      }
    }).addTo(map);

    if (refitBounds && features.length > 0) {
      map.invalidateSize();
      map.fitBounds(geojsonLayer.getBounds(), { padding: [10, 10], animate: false });
    }

    // Update Legend
    const legendDiv = document.getElementById('map-legend');
    let html = `<div class="legend-title">${metric}</div>`;
    const minVal = Math.min(...values);
    const maxVal = Math.max(...values);
    const edges = [minVal, ...breaks, maxVal];
    for (let i = 0; i < COLORS.length; i++) {
      html += `<div><i style="background:${COLORS[i]}"></i>${fmtNum(edges[i], 1)} – ${fmtNum(edges[i + 1], 1)}</div>`;
    }
    legendDiv.innerHTML = html;
  }

  function updateScatter(features) {
    const xCol = scatterXSelect.value;
    const yCol = scatterYSelect.value;

    const byComuna = {};
    const allX = [], allY = [];

    features.forEach(f => {
      const p = f.properties;
      const x = Number(p[xCol]) || 0;
      const y = Number(p[yCol]) || 0;
      allX.push(x);
      allY.push(y);
      const c = p['COMUNA'];
      if (!byComuna[c]) byComuna[c] = { x: [], y: [], text: [], size: [] };
      byComuna[c].x.push(x);
      byComuna[c].y.push(y);
      byComuna[c].size.push(Math.max(7, Math.min(28, Math.sqrt(p['N° PERSONAS'] || 100) * 0.25)));
      byComuna[c].text.push(
        `<b>${c} - ${getUVLabel(p)}</b><br>` +
        `${xCol}: ${fmtNum(x, 1)}<br>` +
        `${yCol}: ${fmtNum(y, 1)}<br>` +
        `Población: ${fmtNum(p['N° PERSONAS'])}`
      );
    });

    const traces = Object.keys(byComuna).sort().map(c => ({
      name: c,
      type: 'scatter',
      mode: 'markers',
      x: byComuna[c].x,
      y: byComuna[c].y,
      text: byComuna[c].text,
      hoverinfo: 'text',
      marker: {
        color: comunaColorMap[c],
        size: byComuna[c].size,
        opacity: 0.78,
        line: { color: '#ffffff', width: 0.8 }
      }
    }));

    const reg = linearRegression(allX, allY);
    if (reg) {
      traces.push({
        name: 'Tendencia lineal',
        type: 'scatter',
        mode: 'lines',
        x: reg.x,
        y: reg.y,
        line: { color: '#0f172a', width: 2, dash: 'dash' },
        hoverinfo: 'skip'
      });
    }

    const r = pearsonR(allX, allY);
    document.getElementById('corr-readout').textContent =
      `Pearson r: ${isNaN(r) ? '-' : r.toFixed(3)}`;

    Plotly.newPlot('scatter-plot', traces, {
      margin: { t: 20, r: 20, b: 55, l: 65 },
      xaxis: { title: xCol, gridcolor: '#f1f5f9', zeroline: false },
      yaxis: { title: yCol, gridcolor: '#f1f5f9', zeroline: false },
      legend: { orientation: 'h', y: -0.18 },
      hovermode: 'closest',
      paper_bgcolor: '#ffffff',
      plot_bgcolor: '#ffffff',
      font: { family: 'Inter, sans-serif', size: 12, color: '#0f172a' }
    }, { responsive: true, displaylogo: false });
  }

  function refreshAll() {
    const features = getFilteredFeatures();
    updateKPIs(features);
    updateMap(features, true);
    updateScatter(features);
  }

  // Event listeners
  comunaSelect.addEventListener('change', () => {
    clearInspector();
    refreshAll();
  });

  // Changing only the map metric preserves the user's current zoom/pan
  mapMetricSelect.addEventListener('change', () => updateMap(getFilteredFeatures(), false));
  scatterXSelect.addEventListener('change', () => updateScatter(getFilteredFeatures()));
  scatterYSelect.addEventListener('change', () => updateScatter(getFilteredFeatures()));

  // Reset button: Header (Comuna + Map Metric + Map Zoom + Inspector)
  document.getElementById('reset-header-btn').addEventListener('click', () => {
    comunaSelect.value = DEFAULT_COMUNA;
    mapMetricSelect.value = DEFAULT_MAP_METRIC;
    clearInspector();
    refreshAll();
  });

  // Reset button: Explorer (Scatter X + Scatter Y)
  document.getElementById('reset-explorer-btn').addEventListener('click', () => {
    scatterXSelect.value = DEFAULT_SCATTER_X;
    scatterYSelect.value = DEFAULT_SCATTER_Y;
    updateScatter(getFilteredFeatures());
  });

  // Initial render + ensure tight zoom after full layout paint
  refreshAll();
  window.addEventListener('load', () => {
    if (geojsonLayer) {
      map.invalidateSize();
      map.fitBounds(geojsonLayer.getBounds(), { padding: [10, 10], animate: false });
    }
  });
</script>
</body>
</html>
"""


def build_dashboard(
    parquet_path: str | Path = "data/processed/gran_concepcion_uv_crimenes.parquet",
    output_html: str | Path = "docs/index.html",
    simplify_tolerance_m: float = 15.0,
    equipment_x_options: list[str] = EQUIPMENT_X_OPTIONS,
) -> Path:
    """Generate a standalone HTML dashboard for GitHub Pages."""
    geojson_dict = prepare_web_geojson(
        Path(parquet_path), simplify_tolerance_m=simplify_tolerance_m
    )

    available_props = set(geojson_dict["features"][0]["properties"].keys()) if geojson_dict["features"] else set()
    missing_x = [c for c in equipment_x_options if c not in available_props]
    if missing_x:
        print(f"Warning: EQUIPMENT_X_OPTIONS columns not found in dataset (skipped): {missing_x}")

    valid_x_options = [c for c in equipment_x_options if c in available_props]
    if not valid_x_options:
        raise ValueError("EQUIPMENT_X_OPTIONS must contain at least one valid column from the dataset.")

    html = (
        HTML_TEMPLATE
        .replace("__GEOJSON_PLACEHOLDER__", json.dumps(geojson_dict, ensure_ascii=False))
        .replace("__CRIME_COLS_PLACEHOLDER__", json.dumps(CRIME_COLS, ensure_ascii=False))
        .replace("__EQUIPMENT_COLS_PLACEHOLDER__", json.dumps(valid_x_options, ensure_ascii=False))
    )

    out_path = Path(output_html)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    size_kb = out_path.stat().st_size / 1024
    print(f"Built {out_path} ({size_kb:.1f} KB) | Features: {len(geojson_dict['features'])}")
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build static portfolio HTML dashboard (Leaflet + Plotly) for GitHub Pages."
    )
    parser.add_argument(
        "--parquet",
        type=Path,
        default=Path("data/processed/gran_concepcion_uv_crimenes.parquet"),
        help="Path to processed GeoParquet file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/index.html"),
        help="Output HTML file path (docs/index.html works directly with GitHub Pages).",
    )
    parser.add_argument(
        "--simplify",
        type=float,
        default=15.0,
        help="Polygon simplification tolerance in meters before WGS84 reprojection (default: 15).",
    )
    args = parser.parse_args()

    build_dashboard(
        parquet_path=args.parquet,
        output_html=args.output,
        simplify_tolerance_m=args.simplify,
    )
