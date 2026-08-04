"""Zero-quota pre-check: fetch every pooled dataset's CSV, no LLM calls."""
from geocode_indirect import fetch_csv, POSTCODE_DATASETS_FULL, AREA_DATASETS_FULL

for dsid in POSTCODE_DATASETS_FULL + AREA_DATASETS_FULL:
    df = fetch_csv(dsid, 3)
    print(dsid, "->", "OK" if df is not None else "FAILED",
          f"({len(df.columns)} cols)" if df is not None else "")