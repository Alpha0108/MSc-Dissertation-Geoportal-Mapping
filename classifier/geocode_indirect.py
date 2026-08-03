"""
Experiment 2: geocoding Indirect datasets (route 4 of the brief).

Implements the brief's route 4 -- "if the data is not mappable by coordinates,
add it to the map by linking with another dataset" -- for two handle types:
postcodes (resolved via NSPL) and GSS area codes (resolved via ons_resolver:
live ONS API for Great Britain, file-based two-step chain for NI DEAs).

Each route runs TWO independent extractors on the same rows so they can be
compared:

  1. DETERMINISTIC (regex): a fixed pattern finds the handle.
  2. LLM: the model reads the row and reports the location handle.

Both feed the SAME lookup and the SAME sanity check, so the only thing that
differs is the extraction. That isolates what Experiment 2 tests: can the
LLM extract/disambiguate a location handle as well as, or better than, a rule?

The dataset lists below are the Indirect pool from the scaled run (Experiment
3, seed 42): 10 datasets classified Indirect by the deterministic pipeline and
verified by hand (4 in the 64-sample validation, 6 while diagnosing the
null-geometry bug). Split by handle type as identified by the classifier:
2 postcode-handle, 8 area-code-handle.

Design notes (grounded in the reading and Claire's guidance):
  - The LLM does NOT invent coordinates (Mai 2024: LLMs lack reliable geo-
    knowledge). It only extracts/normalises the handle; NSPL or the ONS API
    supplies the coordinate (Hu 2024: pair the model with an authoritative
    gazetteer).
  - NSPL is both the lookup and the yardstick. For postcodes this means the
    score measures whether the LLM EXTRACTED the right postcode, not the
    lookup itself (the Faure 2017 circularity, named and avoided).
  - The sanity check is built in and automatic (Paper 2's reliability-flag
    pattern): valid, live, inside the UK.
  - The LLM's row view caps each VALUE at 80 characters but keeps every
    column name visible (total ~8000 chars), rather than truncating the
    whole row JSON blindly. Blind truncation hid the postcode field of a
    187-column OCDS export entirely (a documented finding); per-value
    truncation shows the full schema without pre-filtering columns by
    location keywords, which would do part of the LLM's job for it.
  - Licence rule: only run on open / unrestricted datasets.
"""
import os, re, csv, json, time
import requests
from dotenv import load_dotenv
from google import genai

from ons_resolver import resolve_area_code_cached

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
# TEST_MODE True: one dataset per route, 10 rows, cheap on LLM calls.
# TEST_MODE False: full dataset lists, 50 rows per dataset.
TEST_MODE = False

NSPL_CSV = r"C:\Users\nkund\Downloads\NSPL_MAY_2026\Data\NSPL_MAY_2026_UK.csv"
UK_SHOW  = "https://data.gov.uk/api/3/action/package_show"
HEADERS  = {"User-Agent": "Mozilla/5.0 (dissertation geocoding; contact nkund@ucl.ac.uk)"}
OUT_CSV  = "../outputs/experiment2_geocoding_results.csv"
AREA_OUT_CSV = "../outputs/experiment2_areacode_results.csv"

SAMPLE_ROWS = 10 if TEST_MODE else 50

# LLM row view limits (see design notes in the module docstring).
VIEW_MAX_VALUE = 80      # characters kept per value
VIEW_MAX_TOTAL = 8000    # cap on the serialised view

# LLM (Gemini), same setup as the classifier arm (llm_classify.py).
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
LLM_MODEL = "gemini-3.5-flash-lite"   # fixed version, chosen on quota (see AI-use log)

# UK postcode pattern (same rule the classifier uses).
POSTCODE_UK_RE = re.compile(r'[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}')

# GSS area code pattern: one country letter + 8 digits (E07000008, N10000101).
GSS_CODE_RE = re.compile(r'\b[EWSNK]\d{8}\b')

# The Indirect pool from the scaled run (seed 42), split by handle type.
POSTCODE_DATASETS_FULL = [
    "contracts-finder-notices-03-2016",
    "bristol-city-council-tenders-over-5000",
]

AREA_DATASETS_FULL = [
    "housing-commitments-in-cambridgeshire-31-03-20161",
    "local-planning-authority-to-local-authority-district-april-2021-lookup-in-the-uk",
    "scottish-parliamentary-regions-december-2024-names-and-codes-in-sc",
    "department-for-chlidren-education-lifelong-learning-and-skills-december-2022-names-and-codes-in",
    "countries-december-2016-names-and-codes-in-the-uk",
    "covid-infection-survey-october-2020-to-country-lookup-for-the-uk",
    "land-values",
    "empvacdea",
]

POSTCODE_DATASETS = POSTCODE_DATASETS_FULL[:1] if TEST_MODE else POSTCODE_DATASETS_FULL
AREA_DATASETS     = AREA_DATASETS_FULL[:1]     if TEST_MODE else AREA_DATASETS_FULL

# ---------------------------------------------------------------------------
# 1. NSPL LOOKUP  (the authoritative reference: postcode -> coordinate + area)
# ---------------------------------------------------------------------------
def load_nspl(path=NSPL_CSV):
    """Load NSPL once into a dict: normalised postcode -> record. Keeps only the
    columns we need, so the ~1.8M-row file stays manageable in memory."""
    print(f"Loading NSPL from {path} ...")
    lookup = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        r = csv.DictReader(f)
        for row in r:
            pc = (row.get("pcds") or "").strip().upper().replace(" ", "")
            if not pc:
                continue
            lat = row.get("lat", "").strip()
            lon = row.get("long", "").strip()
            lookup[pc] = {
                "lat": lat,
                "long": lon,
                "country": row.get("ctry25cd", "").strip(),
                "lad": row.get("lad25cd", "").strip(),
                "region": row.get("rgn25cd", "").strip(),
                "terminated": (row.get("doterm") or "").strip(),  # blank = live
            }
    print(f"  loaded {len(lookup):,} postcodes")
    return lookup

def nspl_lookup(postcode, nspl):
    """Resolve a postcode to its NSPL record. Returns None if not found."""
    if not postcode:
        return None
    key = postcode.strip().upper().replace(" ", "")
    return nspl.get(key)

# ---------------------------------------------------------------------------
# 2. SANITY CHECK  (automatic, per Paper 2's reliability-flag pattern)
# ---------------------------------------------------------------------------
def sanity_check(rec):
    """Plausibility flag for a resolved coordinate. Not a correctness proof."""
    if rec is None:
        return "fail_not_found"
    try:
        lat = float(rec["lat"]); lon = float(rec["long"])
    except (ValueError, TypeError):
        return "fail_no_coord"
    # NSPL uses lat/long 99.999999 for postcodes with no grid reference.
    if lat >= 99 or lat == 0:
        return "fail_no_grid"
    # Plausible UK bounding box (rough): lat 49-61, lon -8.7 to 1.8.
    if not (49.0 <= lat <= 61.5 and -8.7 <= lon <= 2.0):
        return "flag_outside_uk"
    if rec.get("terminated"):
        return "pass_terminated_postcode"   # resolves, but the postcode is dead
    return "pass"

# ---------------------------------------------------------------------------
# 3. THE LLM ROW VIEW  (shared by both LLM extractors)
# ---------------------------------------------------------------------------
def row_view(row_dict, max_value=VIEW_MAX_VALUE, max_total=VIEW_MAX_TOTAL):
    """Serialise a row for the LLM: every column name kept, each value capped
    at max_value characters, whole view capped at max_total. Replaces blind
    whole-JSON truncation, which hid late columns of wide exports entirely."""
    trimmed = {}
    for k, v in row_dict.items():
        s = str(v)
        trimmed[k] = s if len(s) <= max_value else s[:max_value] + "..."
    out = json.dumps(trimmed, ensure_ascii=False)
    return out if len(out) <= max_total else out[:max_total]

# ---------------------------------------------------------------------------
# 4. TWO EXTRACTORS, POSTCODE ROUTE  (only the extraction differs)
# ---------------------------------------------------------------------------
def extract_regex(row_text):
    """Deterministic: first postcode-shaped substring in the row, or None."""
    m = POSTCODE_UK_RE.search(row_text.upper())
    return m.group(0).strip() if m else None

LLM_PROMPT = (
    "You are given one row of a UK open-data table as JSON (long values are "
    "truncated with '...'). "
    "If the row contains a UK postcode that indicates WHERE this record is located, "
    "return it as a JSON object {\"postcode\": \"...\"} using the standard format "
    "(e.g. 'PO2 8SP'). If there is a postcode but it is the address of a supplier or "
    "third party rather than the location of the record's subject, still return it but "
    "set {\"postcode\": \"...\", \"note\": \"supplier/third-party address\"}. "
    "If there is no postcode, return {\"postcode\": null}. "
    "Do NOT guess or invent a postcode; only report one literally present. "
    "Return ONLY the JSON.\n\nROW:\n"
)

def extract_llm(row_dict):
    """LLM: read the row, return the UK postcode as a location handle if present.
    The model extracts/normalises only; it must not invent a postcode.
    Uses the same google-genai client as the classifier arm."""
    prompt = LLM_PROMPT + row_view(row_dict)
    try:
        resp = _client.models.generate_content(model=LLM_MODEL, contents=prompt)
        txt = resp.text.strip().replace("```json", "").replace("```", "").strip()
        obj = json.loads(txt)
        return (obj.get("postcode"), obj.get("note", ""))
    except json.JSONDecodeError:
        return None, "llm_parse_error"
    except Exception as e:
        return None, f"llm_error:{type(e).__name__}"

# ---------------------------------------------------------------------------
# 4b. TWO EXTRACTORS, AREA-CODE ROUTE  (resolved via ons_resolver)
# ---------------------------------------------------------------------------
def extract_regex_area(row_text):
    """Deterministic: first GSS-shaped code in the row, or None."""
    m = GSS_CODE_RE.search(row_text.upper())
    return m.group(0).strip() if m else None

LLM_AREA_PROMPT = (
    "You are given one row of a UK open-data table as JSON (long values are "
    "truncated with '...'). "
    "If the row contains a GSS statistical area code that indicates WHERE this "
    "record is located (a letter E, W, S, N or K followed by 8 digits, "
    "e.g. 'E07000008'), return it as {\"code\": \"...\"}. "
    "If several are present, return the one identifying the record's own area, "
    "not a parent or neighbouring area. "
    "If there is no such code, return {\"code\": null}. "
    "Do NOT guess or invent a code; only report one literally present. "
    "Return ONLY the JSON.\n\nROW:\n"
)

def extract_llm_area(row_dict):
    """LLM: read the row, return the GSS area code if present."""
    prompt = LLM_AREA_PROMPT + row_view(row_dict)
    try:
        resp = _client.models.generate_content(model=LLM_MODEL, contents=prompt)
        txt = resp.text.strip().replace("```json", "").replace("```", "").strip()
        obj = json.loads(txt)
        return (obj.get("code"), obj.get("note", ""))
    except json.JSONDecodeError:
        return None, "llm_parse_error"
    except Exception as e:
        return None, f"llm_error:{type(e).__name__}"

def area_sanity_check(result):
    """Plausibility flag for a resolved area, mirroring sanity_check()."""
    if result is None or result["status"] == "no_matching_geography":
        return "fail_no_geography"
    if result["status"] == "not_in_layer":
        return "fail_not_in_layer"      # historic code: a finding, not an error
    if result["status"] == "request_failed":
        return "fail_request"
    c = result["geometry"].centroid
    if not (49.0 <= c.y <= 61.5 and -8.7 <= c.x <= 2.0):
        return "flag_outside_uk"
    return "pass"

# ---------------------------------------------------------------------------
# 5. FETCH A DATASET'S FIRST CSV  (shared by both routes)
# ---------------------------------------------------------------------------
def fetch_csv(dataset_id, sample_rows):
    """Resolve the dataset, download its first CSV resource, return a DataFrame
    or None. Shared by both routes so retrieval behaviour is identical."""
    import pandas as pd
    import io
    r = requests.get(UK_SHOW, params={"id": dataset_id}, timeout=30, headers=HEADERS)
    if r.status_code != 200 or not r.json().get("success"):
        print(f"  {dataset_id}: NOT RESOLVED")
        return None
    ds = r.json()["result"]
    csv_res = [res for res in ds.get("resources", [])
               if (res.get("format") or "").lower().strip() in ("csv", ".csv")
               or (res.get("url", "").lower().endswith(".csv"))]
    if not csv_res:
        print(f"  {dataset_id}: no CSV resource")
        return None
    url = csv_res[0]["url"]
    try:
        # Download via requests (browser UA) rather than letting pandas fetch the
        # URL: handles the TLS/cert quirks some council hosts have (cf. the York
        # and Bristol certificate cases in the audit).
        d = requests.get(url, timeout=180, headers=HEADERS)
        d.raise_for_status()
        return pd.read_csv(io.BytesIO(d.content), nrows=sample_rows,
                           encoding_errors="replace", on_bad_lines="skip", engine="python")
    except Exception as e:
        print(f"  {dataset_id}: CSV read failed ({e})")
        return None

# ---------------------------------------------------------------------------
# 6. RUN ONE DATASET, POSTCODE ROUTE
# ---------------------------------------------------------------------------
def geocode_dataset(dataset_id, nspl, sample_rows=SAMPLE_ROWS, sleep=4.0):
    """For a sample of rows run both extractors, resolve via NSPL, sanity-check,
    and yield comparison records."""
    import pandas as pd
    df = fetch_csv(dataset_id, sample_rows)
    if df is None:
        return []

    results = []
    for _, row in df.iterrows():
        row_dict = {str(k): ("" if pd.isna(v) else str(v)) for k, v in row.items()}
        row_text = " ".join(row_dict.values())

        # deterministic
        pc_rx = extract_regex(row_text)
        rec_rx = nspl_lookup(pc_rx, nspl)
        flag_rx = sanity_check(rec_rx)

        # LLM
        pc_llm, note_llm = extract_llm(row_dict)
        rec_llm = nspl_lookup(pc_llm, nspl)
        flag_llm = sanity_check(rec_llm)
        time.sleep(sleep)  # respect free-tier rate limit

        results.append({
            "dataset": dataset_id,
            "regex_postcode": pc_rx or "",
            "regex_lat": rec_rx["lat"] if rec_rx else "",
            "regex_long": rec_rx["long"] if rec_rx else "",
            "regex_flag": flag_rx,
            "llm_postcode": pc_llm or "",
            "llm_lat": rec_llm["lat"] if rec_llm else "",
            "llm_long": rec_llm["long"] if rec_llm else "",
            "llm_flag": flag_llm,
            "llm_note": note_llm or "",
            "agree": "yes" if (pc_rx or "").replace(" ", "").upper() ==
                              (pc_llm or "").replace(" ", "").upper() else "no",
        })
    return results

# ---------------------------------------------------------------------------
# 6b. RUN ONE DATASET, AREA-CODE ROUTE
# ---------------------------------------------------------------------------
def geocode_dataset_areacode(dataset_id, sample_rows=SAMPLE_ROWS, sleep=4.0):
    """Area-code twin of geocode_dataset: both extractors per row, resolved
    through ons_resolver instead of NSPL."""
    import pandas as pd
    df = fetch_csv(dataset_id, sample_rows)
    if df is None:
        return []

    def _c(res):
        """Centroid + names as strings, or blanks if unresolved."""
        if res and res["status"] == "ok":
            c = res["geometry"].centroid
            return f"{c.y:.6f}", f"{c.x:.6f}", res["name"], res["layer"]
        return "", "", "", (res["layer"] if res else "")

    results = []
    for _, row in df.iterrows():
        row_dict = {str(k): ("" if pd.isna(v) else str(v)) for k, v in row.items()}
        row_text = " ".join(row_dict.values())

        # deterministic
        code_rx = extract_regex_area(row_text)
        res_rx = resolve_area_code_cached(code_rx) if code_rx else None
        flag_rx = area_sanity_check(res_rx)

        # LLM
        code_llm, note_llm = extract_llm_area(row_dict)
        res_llm = resolve_area_code_cached(code_llm) if code_llm else None
        flag_llm = area_sanity_check(res_llm)
        time.sleep(sleep)  # respect free-tier rate limit

        rx_lat, rx_lon, rx_name, rx_layer = _c(res_rx)
        llm_lat, llm_lon, llm_name, llm_layer = _c(res_llm)

        results.append({
            "dataset": dataset_id,
            "regex_code": code_rx or "",
            "regex_lat": rx_lat, "regex_long": rx_lon,
            "regex_area_name": rx_name, "regex_layer": rx_layer,
            "regex_flag": flag_rx,
            "llm_code": code_llm or "",
            "llm_lat": llm_lat, "llm_long": llm_lon,
            "llm_area_name": llm_name, "llm_layer": llm_layer,
            "llm_flag": flag_llm,
            "llm_note": note_llm or "",
            "agree": "yes" if (code_rx or "").upper() == (code_llm or "").upper() else "no",
        })
    return results

# ---------------------------------------------------------------------------
# 7. MAIN
# ---------------------------------------------------------------------------
def write_results(rows, path):
    """Write a route's results to CSV and print its summary line."""
    if not rows:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {path} ({len(rows)} rows)")
    agree = sum(1 for r in rows if r["agree"] == "yes")
    rx_ok = sum(1 for r in rows if r["regex_flag"] == "pass")
    llm_ok = sum(1 for r in rows if r["llm_flag"] == "pass")
    print(f"rows: {len(rows)} | regex passed: {rx_ok} | llm passed: {llm_ok} | agree: {agree}")

if __name__ == "__main__":
    print(f"TEST_MODE = {TEST_MODE} ({SAMPLE_ROWS} rows per dataset)")
    nspl = load_nspl()

    all_results = []
    for dsid in POSTCODE_DATASETS:
        print(f"\n=== POSTCODE: {dsid} ===")
        all_results.extend(geocode_dataset(dsid, nspl))
    write_results(all_results, OUT_CSV)

    area_results = []
    for dsid in AREA_DATASETS:
        print(f"\n=== AREA: {dsid} ===")
        area_results.extend(geocode_dataset_areacode(dsid))
    write_results(area_results, AREA_OUT_CSV)