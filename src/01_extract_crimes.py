from itertools import groupby
from pathlib import Path
import pandas as pd
import pdfplumber

BIOBIO_START_PAGE = 94   # 1-indexed (3.10. REGIÓN DEL BIOBÍO)
BIOBIO_END_PAGE = 118    # 1-indexed (last page before La Araucanía on p. 119)

MAIN_CRIME_COLS = [
    "Ciudad",
    "Cuadrante",
    "Robos",
    "Homicidios",
    "Violaciones",
    "Lesiones",
    "Hurtos",
]


def extract_table(page, y_tolerance: int = 3) -> list[list[dict]]:
    """Extract rows by grouping words by their vertical position."""
    words = page.extract_words(use_text_flow=True)
    if not words:
        return []

    words.sort(key=lambda w: round(w["top"], 1))
    rows = []
    for _, group in groupby(words, key=lambda w: round(w["top"], y_tolerance)):
        row_words = sorted(group, key=lambda w: w["x0"])
        rows.append(row_words)
    return rows


def classify_row(indent: int) -> str:
    """Classify a PDF row based on its left-margin x0 indentation."""
    match indent:
        case 66:
            return "city"
        case 76:
            return "area"
        case 82:
            return "general_crime"
        case 87:
            return "robbery_type"
        case 92:
            return "specific_robbery"
        case _:
            return "other"


def convert_data_type(content: list[str], row_type: str) -> list:
    """Merge label tokens and convert numeric tokens to int."""
    modified_row = []
    aux_text = ""
    end_text = False

    for value in content:
        clean_val = value.replace(".", "") # Strips thousand dots for numeric values
        if not clean_val.isdigit():
            aux_text += clean_val + " "
        else:
            if not end_text:
                modified_row.append(aux_text.strip())
                end_text = True
            modified_row.append(int(clean_val))

    if row_type == "area" and len(modified_row) == 12:
        modified_row = [f"{modified_row[0]} {modified_row[1]}"] + modified_row[2:]

    return modified_row


def extract_biobio_crimes(
    pdf_path: str | Path,
    start_page: int = BIOBIO_START_PAGE,
    end_page: int = BIOBIO_END_PAGE,
) -> pd.DataFrame:
    """Extract annual crime counts for all Biobío quadrants from the full PDF."""
    ordered_data = []
    city = ""
    area = ""

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages[start_page - 1 : end_page]:
            aux_area_data = {}

            for row_words in extract_table(page):
                if not row_words:
                    continue

                row_type = classify_row(int(row_words[0]["x0"]))
                if row_type == "other":
                    continue

                content = convert_data_type([w["text"] for w in row_words], row_type)

                if row_type == "city":
                    city = content[0]
                elif row_type == "area":
                    area = content[0]
                else:
                    row_title = content[0]
                    # Index 5 is the Annual Cases column (Q1, Q2, Q3, Q4, Anual)
                    aux_area_data[row_title] = content[5]

                    # 'Hurtos' is the last crime row for every area
                    # It marks the start of another dictionary
                    if row_title == "Hurtos":
                        aux_area_data["Ciudad"] = city
                        aux_area_data["Cuadrante"] = area
                        ordered_data.append(aux_area_data)
                        aux_area_data = {}

    df = pd.DataFrame(ordered_data)
    cols = ["Ciudad", "Cuadrante"] + [c for c in df.columns if c not in ("Ciudad", "Cuadrante")]
    return df[cols]


def run(
    pdf_path: str | Path = "data/raw/glosa_n_19(4to_trim_2020).pdf",
    interim_dir: str | Path = "data/interim",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pipeline step: extract all Biobío crimes (full breakdown + main 5 categories)."""
    interim_dir = Path(interim_dir)
    interim_dir.mkdir(parents=True, exist_ok=True)

    df_full = extract_biobio_crimes(pdf_path)
    df_full.to_csv(interim_dir / "delitos_biobio_2020_full.csv", index=False)

    df_main = df_full[MAIN_CRIME_COLS].copy()
    df_main.to_csv(interim_dir / "crimenes_biobio_2020.csv", index=False)

    return df_full, df_main


if __name__ == "__main__":
    full_df, main_df = run()
    print(f"Biobío full: {full_df.shape} | Main categories: {main_df.shape}")
    print(f"Comunas ({full_df['Ciudad'].nunique()}): {sorted(full_df['Ciudad'].unique())}")