"""
Experiment 2, route 3: place names (the messy route).

Resolves free-text place names to coordinates via Nominatim (OpenStreetMap's
geocoder), and measures the result against an independent ground truth: the
same rows carry a GSS code, resolved through ons_resolver to an authoritative
ONS/OSNI polygon, so the Nominatim point can be tested for containment in the
code's polygon. The two sources are independent, so there is no circularity.

Two extractors per row, as in the other routes:
  1. DETERMINISTIC: the value of the first name-like column (header rule).
  2. LLM: reads the row, returns the place name identifying WHERE it is.

Nominatim usage policy (operations.osmfoundation.org/policies/nominatim/,
checked 3 August 2026), complied with here: max 1 request/second (we sleep
1.1s), identifying User-Agent, results cached (in memory per run and reused
across rows), attribution: place-name coordinates (c) OpenStreetMap
contributors, ODbL.
"""
import os, re, csv, json, time
import requests

from geocode_indirect import (fetch_csv, row_view, _client, LLM_MODEL, HEADERS)
from ons_resolver import resolve_area_code_cached

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
TEST_MODE = False          # True: first dataset only, 5 rows. False: all, 12 rows.
SAMPLE_ROWS = 5 if TEST_MODE else 12
OUT_CSV = "../outputs/experiment2_placename_results.csv"

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_UA = {"User-Agent": "UCL-MSc-dissertation-geocoding/1.0 (nkund@ucl.ac.uk)"}
NOMINATIM_SLEEP = 1.1     # policy: absolute max 1 request/second

# Dataset, its name-bearing column pattern, and its code column (ground truth).
# Kept explicit rather than guessed, so the method can state them.
PLACENAME_DATASETS_FULL = [
    {"id": "housing-commitments-in-cambridgeshire-31-03-20161",
     "name_col_re": r"district|name", "code_col_re": r"^code$"},
    {"id": "local-planning-authority-to-local-authority-district-april-2021-lookup-in-the-uk",
     "name_col_re": r"LAD21NM", "code_col_re": r"LAD21CD"},
    {"id": "land-values",
     "name_col_re": r"district", "code_col_re": r"LA code"},
    {"id": "empvacdea",   # the ambiguity showcase: NI DEA names like "Airport"
     "name_col_re": r"District Electoral Area", "code_col_re": r"DEA2014"},
]
PLACENAME_DATASETS = PLACENAME_DATASETS_FULL[-1:] if TEST_MODE else PLACENAME_DATASETS_FULL

_NOMINATIM_CACHE = {}

# ---------------------------------------------------------------------------
# EXTRACTORS
# ---------------------------------------------------------------------------
def find_col(df, pattern):
    """First column whose header matches the pattern (case-insensitive)."""
    for c in df.columns:
        if re.search(pattern, str(c), re.IGNORECASE):
            return c
    return None

def extract_deterministic(row_dict, name_col):
    """Rule-based: the value of the designated name-like column."""
    v = (row_dict.get(name_col) or "").strip()
    return v or None

LLM_NAME_PROMPT = (
    "You are given one row of a UK open-data table as JSON (long values are "
    "truncated with '...'). "
    "If the row contains a PLACE NAME (a district, town, county, region or "
    "named area) that indicates WHERE this record is located, return it as "
    "{\"place\": \"...\"}. Return the name exactly as written in the row; do "
    "not expand, correct or invent names. If several are present, return the "
    "one identifying the record's own location at the finest granularity. "
    "If there is none, return {\"place\": null}. Return ONLY the JSON.\n\nROW:\n"
)

def extract_llm_place(row_dict):
    from geocode_indirect import _llm_json
    obj, err = _llm_json(LLM_NAME_PROMPT + row_view(row_dict))
    if obj is None:
        return None, err
    return obj.get("place"), obj.get("note", "")

# ---------------------------------------------------------------------------
# NOMINATIM RESOLUTION (cached, rate-limited, UK-biased)
# ---------------------------------------------------------------------------
def nominatim_resolve(name):
    """Resolve a place name. Returns dict with lat, lon, display, osm_type,
    candidates (ambiguity count), or None if no result. Cached per run."""
    if not name:
        return None
    key = name.strip().lower()
    if key in _NOMINATIM_CACHE:
        return _NOMINATIM_CACHE[key]
    params = {"q": name, "countrycodes": "gb", "format": "jsonv2", "limit": 3}
    try:
        r = requests.get(NOMINATIM_URL, params=params, headers=NOMINATIM_UA, timeout=30)
        time.sleep(NOMINATIM_SLEEP)
        r.raise_for_status()
        hits = r.json()
    except Exception as e:
        return {"error": f"nominatim_error:{type(e).__name__}"}
    if not hits:
        result = None
    else:
        top = hits[0]
        result = {"lat": float(top["lat"]), "lon": float(top["lon"]),
                  "display": top.get("display_name", ""),
                  "osm_type": top.get("type", ""),
                  "candidates": len(hits)}
    _NOMINATIM_CACHE[key] = result
    return result

# ---------------------------------------------------------------------------
# CONTAINMENT TEST (ground truth from the row's own code)
# ---------------------------------------------------------------------------
def containment(nom, code):
    """Is the Nominatim point inside the polygon of the row's GSS code?
    Returns 'inside', 'outside', or a reason it could not be tested.
    Caveat for the write-up: ONS boundaries here are generalised (BGC/BUC),
    so points very near an edge can flip; treat near-edge outsides gently."""
    if nom is None or "error" in nom:
        return "untestable_no_point"
    res = resolve_area_code_cached(code) if code else None
    if not res or res["status"] != "ok":
        return "untestable_no_polygon"
    from shapely.geometry import Point
    return "inside" if res["geometry"].contains(Point(nom["lon"], nom["lat"])) else "outside"

# ---------------------------------------------------------------------------
# RUN
# ---------------------------------------------------------------------------
def run_dataset(spec, sample_rows=SAMPLE_ROWS, llm_sleep=4.0):
    import pandas as pd
    df = fetch_csv(spec["id"], sample_rows)
    if df is None:
        return []
    name_col = find_col(df, spec["name_col_re"])
    code_col = find_col(df, spec["code_col_re"])
    if name_col is None:
        print(f"  {spec['id']}: no name column matching {spec['name_col_re']}")
        return []

    results = []
    for _, row in df.iterrows():
        row_dict = {str(k): ("" if pd.isna(v) else str(v)) for k, v in row.items()}
        code = (row_dict.get(code_col) or "").strip() if code_col else ""

        # deterministic
        name_det = extract_deterministic(row_dict, name_col)
        nom_det = nominatim_resolve(name_det)

        # LLM
        name_llm, note_llm = extract_llm_place(row_dict)
        nom_llm = nominatim_resolve(name_llm)
        time.sleep(llm_sleep)

        def unpack(nom):
            if nom is None:
                return "", "", "", "", "no_result"
            if "error" in nom:
                return "", "", "", "", nom["error"]
            return (f"{nom['lat']:.6f}", f"{nom['lon']:.6f}", nom["display"][:90],
                    str(nom["candidates"]), "resolved")

        d_lat, d_lon, d_disp, d_cand, d_flag = unpack(nom_det)
        l_lat, l_lon, l_disp, l_cand, l_flag = unpack(nom_llm)

        results.append({
            "dataset": spec["id"],
            "truth_code": code,
            "det_name": name_det or "",
            "det_lat": d_lat, "det_lon": d_lon, "det_display": d_disp,
            "det_candidates": d_cand, "det_flag": d_flag,
            "det_containment": containment(nom_det, code),
            "llm_name": name_llm or "",
            "llm_lat": l_lat, "llm_lon": l_lon, "llm_display": l_disp,
            "llm_candidates": l_cand, "llm_flag": l_flag,
            "llm_containment": containment(nom_llm, code),
            "llm_note": note_llm or "",
            "agree": "yes" if (name_det or "").strip().lower() ==
                              (name_llm or "").strip().lower() else "no",
        })
    return results

if __name__ == "__main__":
    print(f"TEST_MODE = {TEST_MODE} ({SAMPLE_ROWS} rows per dataset)")
    all_results = []
    for spec in PLACENAME_DATASETS:
        print(f"\n=== PLACENAME: {spec['id']} ===")
        all_results.extend(run_dataset(spec))
    if all_results:
        os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
        with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(all_results[0].keys()))
            w.writeheader()
            w.writerows(all_results)
        print(f"\nWrote {OUT_CSV} ({len(all_results)} rows)")
        for side in ("det", "llm"):
            inside = sum(1 for r in all_results if r[f"{side}_containment"] == "inside")
            outside = sum(1 for r in all_results if r[f"{side}_containment"] == "outside")
            print(f"{side}: inside {inside} | outside {outside} | "
                  f"other {len(all_results) - inside - outside}")