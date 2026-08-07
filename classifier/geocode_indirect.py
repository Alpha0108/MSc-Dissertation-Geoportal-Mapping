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
verified by hand. Split by handle type as identified by the classifier:
2 postcode-handle, 8 area-code-handle.

Design notes (grounded in the reading and Claire's guidance):
  - The LLM does NOT invent coordinates (Mai 2024). It only extracts and
    normalises the handle; NSPL or the ONS API supplies the coordinate
    (Hu 2024: pair the model with an authoritative gazetteer).
  - NSPL is both the lookup and the yardstick: the score measures whether the
    LLM EXTRACTED the right postcode, not the lookup itself (the Faure 2017
    circularity, named and avoided).
  - The sanity check is built in and automatic: valid, live, inside the UK.
  - The LLM's row view caps each VALUE at 80 characters but keeps every
    column name visible (total ~8000 chars); blind whole-row truncation hid
    the postcode fields of a 187-column OCDS export entirely (documented).
  - Resource selection does not trust the declared format field alone (the
    format census, and the land-values mislabelling, justify preferring the
    URL's own extension). The classification principle is unchanged:
    metadata is only a triage hint for what to fetch.
  - LLM calls retry on server errors with backoff (10s/30s/60s), after a
    full run was invalidated by sustained 5xx responses; a pre-flight
    single-call check gates full runs (see AI-use log, dated).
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
# TEST_MODE True: one dataset per route, 10 rows. False: full lists, 35 rows
# (sized to the free-tier daily quota; report per-dataset row counts).
TEST_MODE = False

NSPL_CSV = r"C:\Users\nkund\Downloads\NSPL_MAY_2026\Data\NSPL_MAY_2026_UK.csv"
UK_SHOW  = "https://data.gov.uk/api/3/action/package_show"
HEADERS  = {"User-Agent": "Mozilla/5.0 (dissertation geocoding; contact nkund@ucl.ac.uk)"}
OUT_CSV  = "../outputs/experiment2_geocoding_results.csv"
AREA_OUT_CSV = "../outputs/experiment2_areacode_results.csv"

SAMPLE_ROWS = 10 if TEST_MODE else 30

# LLM row view limits (see design notes).
VIEW_MAX_VALUE = 80
VIEW_MAX_TOTAL = 8000

# Retry schedule for LLM server errors (seconds).
LLM_RETRY_WAITS = [10, 30, 60]

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
LLM_MODEL = "gemini-3.5-flash-lite"   # fixed version (see AI-use log)

POSTCODE_UK_RE = re.compile(r'[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}')
GSS_CODE_RE = re.compile(r'\b[EWSNK]\d{8}\b')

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
# 1. NSPL LOOKUP
# ---------------------------------------------------------------------------
def load_nspl(path=NSPL_CSV):
    """Load NSPL once into a dict: normalised postcode -> record."""
    print(f"Loading NSPL from {path} ...")
    lookup = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        r = csv.DictReader(f)
        for row in r:
            pc = (row.get("pcds") or "").strip().upper().replace(" ", "")
            if not pc:
                continue
            lookup[pc] = {
                "lat": row.get("lat", "").strip(),
                "long": row.get("long", "").strip(),
                "country": row.get("ctry25cd", "").strip(),
                "lad": row.get("lad25cd", "").strip(),
                "region": row.get("rgn25cd", "").strip(),
                "terminated": (row.get("doterm") or "").strip(),
            }
    print(f"  loaded {len(lookup):,} postcodes")
    return lookup

def nspl_lookup(postcode, nspl):
    if not postcode:
        return None
    return nspl.get(postcode.strip().upper().replace(" ", ""))

# ---------------------------------------------------------------------------
# 2. SANITY CHECK
# ---------------------------------------------------------------------------
def sanity_check(rec):
    """Plausibility flag for a resolved coordinate. Not a correctness proof."""
    if rec is None:
        return "fail_not_found"
    try:
        lat = float(rec["lat"]); lon = float(rec["long"])
    except (ValueError, TypeError):
        return "fail_no_coord"
    if lat >= 99 or lat == 0:
        return "fail_no_grid"
    if not (49.0 <= lat <= 61.5 and -8.7 <= lon <= 2.0):
        return "flag_outside_uk"
    if rec.get("terminated"):
        return "pass_terminated_postcode"
    return "pass"

# ---------------------------------------------------------------------------
# 3. LLM PLUMBING  (row view + retrying call, shared by both extractors)
# ---------------------------------------------------------------------------
def row_view(row_dict, max_value=VIEW_MAX_VALUE, max_total=VIEW_MAX_TOTAL):
    """Every column name kept, each value capped, whole view capped."""
    trimmed = {}
    for k, v in row_dict.items():
        s = str(v)
        trimmed[k] = s if len(s) <= max_value else s[:max_value] + "..."
    out = json.dumps(trimmed, ensure_ascii=False)
    return out if len(out) <= max_total else out[:max_total]

def _llm_json(prompt):
    """One LLM call returning parsed JSON, retrying server errors with
    backoff. Returns (obj, note): obj is the parsed dict or None; note is
    '' on success or the error kind."""
    last_err = ""
    for attempt, wait in enumerate([0] + LLM_RETRY_WAITS):
        if wait:
            time.sleep(wait)
        try:
            resp = _client.models.generate_content(model=LLM_MODEL, contents=prompt)
            txt = resp.text.strip().replace("```json", "").replace("```", "").strip()
            return json.loads(txt), ""
        except json.JSONDecodeError:
            return None, "llm_parse_error"
        except Exception as e:
            kind = type(e).__name__
            last_err = f"llm_error:{kind}"
            if "Server" not in kind:
                return None, last_err     # quota/client errors: no point retrying
    return None, last_err                  # retries exhausted

# ---------------------------------------------------------------------------
# 4. TWO EXTRACTORS, POSTCODE ROUTE
# ---------------------------------------------------------------------------
def extract_regex(row_text):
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
    obj, err = _llm_json(LLM_PROMPT + row_view(row_dict))
    if obj is None:
        return None, err
    return obj.get("postcode"), obj.get("note", "")

# ---------------------------------------------------------------------------
# 4b. TWO EXTRACTORS, AREA-CODE ROUTE
# ---------------------------------------------------------------------------
def extract_regex_area(row_text):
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
    obj, err = _llm_json(LLM_AREA_PROMPT + row_view(row_dict))
    if obj is None:
        return None, err
    return obj.get("code"), obj.get("note", "")

def area_sanity_check(result):
    """Plausibility flag for a resolved area, mirroring sanity_check()."""
    if result is None or result["status"] == "no_matching_geography":
        return "fail_no_geography"
    if result["status"] == "not_in_layer":
        return "fail_not_in_layer"
    if result["status"] == "request_failed":
        return "fail_request"
    c = result["geometry"].centroid
    if not (49.0 <= c.y <= 61.5 and -8.7 <= c.x <= 2.0):
        return "flag_outside_uk"
    return "pass"

# ---------------------------------------------------------------------------
# 5. FETCH A DATASET'S FIRST CSV  (shared by both routes)
# ---------------------------------------------------------------------------
def _clean_url(u):
    return (u or "").lower().split("?")[0]

def fetch_csv(dataset_id, sample_rows):
    """Pick the most trustworthy CSV resource and download it.
    Selection: (1) URLs actually ending .csv; (2) declared CSVs whose URL is
    not a spreadsheet. Declared-CSVs pointing at .xlsx/.xls are refused and
    logged (the format field is free text and unreliable)."""
    import pandas as pd
    import io
    r = requests.get(UK_SHOW, params={"id": dataset_id}, timeout=30, headers=HEADERS)
    if r.status_code != 200 or not r.json().get("success"):
        print(f"  {dataset_id}: NOT RESOLVED")
        return None
    resources = r.json()["result"].get("resources", [])

    url_csv = [res for res in resources if _clean_url(res.get("url")).endswith(".csv")]
    declared_csv = [res for res in resources
                    if (res.get("format") or "").lower().strip() in ("csv", ".csv")
                    and res not in url_csv]
    mislabelled = [res for res in declared_csv
                   if _clean_url(res.get("url")).endswith((".xlsx", ".xls"))]
    for res in mislabelled:
        print(f"  {dataset_id}: declared CSV but URL is a spreadsheet, skipped "
              f"({res.get('url')})")
    declared_csv = [res for res in declared_csv if res not in mislabelled]

    candidates = url_csv + declared_csv
    if not candidates:
        print(f"  {dataset_id}: no CSV resource")
        return None
    url = candidates[0]["url"]
    try:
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
    import pandas as pd
    df = fetch_csv(dataset_id, sample_rows)
    if df is None:
        return []

    results = []
    for _, row in df.iterrows():
        row_dict = {str(k): ("" if pd.isna(v) else str(v)) for k, v in row.items()}
        row_text = " ".join(row_dict.values())

        pc_rx = extract_regex(row_text)
        rec_rx = nspl_lookup(pc_rx, nspl)
        flag_rx = sanity_check(rec_rx)

        pc_llm, note_llm = extract_llm(row_dict)
        rec_llm = nspl_lookup(pc_llm, nspl)
        flag_llm = sanity_check(rec_llm)
        time.sleep(sleep)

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
    import pandas as pd
    df = fetch_csv(dataset_id, sample_rows)
    if df is None:
        return []

    def _c(res):
        if res and res["status"] == "ok":
            c = res["geometry"].centroid
            return f"{c.y:.6f}", f"{c.x:.6f}", res["name"], res["layer"]
        return "", "", "", (res["layer"] if res else "")

    results = []
    for _, row in df.iterrows():
        row_dict = {str(k): ("" if pd.isna(v) else str(v)) for k, v in row.items()}
        row_text = " ".join(row_dict.values())

        code_rx = extract_regex_area(row_text)
        res_rx = resolve_area_code_cached(code_rx) if code_rx else None
        flag_rx = area_sanity_check(res_rx)

        code_llm, note_llm = extract_llm_area(row_dict)
        res_llm = resolve_area_code_cached(code_llm) if code_llm else None
        flag_llm = area_sanity_check(res_llm)
        time.sleep(sleep)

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