"""Area-code resolver for Experiment 2 (clean route).

Great Britain geographies resolve live via the ONS Open Geography
Portal ArcGIS REST API (no boundary files to download, the
anti-brittleness argument). Registry URLs and field names read from
the live layer definitions; DCELLS code values confirmed by querying
the layer itself (W16000001-4); CIS field confirmed by query
(CIS20CD, and the layer carries no name field: survey areas are
anonymous codes). Verified 2 August 2026.

Northern Ireland DEAs (N10 codes) cannot use that route: no public
query API for DEA boundaries was found on the documented routes (ONS
portal: absent; OSNI's former ArcGIS item: returns "Item does not
exist"; NISRA: file downloads only), and the published OSNI boundary
file carries area names but no N10 codes. The NI route is therefore
file-based and two-step: code -> name via dea2014_lookup.csv (80
pairs, extracted from the NISRA statistical table empvacdea, which
publishes both columns), then name -> polygon via the OSNI DEA 2012
GeoJSON (the areas in force since 2014), downloaded once and cached
on disk. This asymmetry is a documented finding, not an
implementation detail.

Vintage note: for several geographies the ONS serves boundaries for
an older vintage than the code columns in the audited data (SPR 2022
vs SPR24CD, DCELLS 2016 vs DCELLS22CD, Countries 2023 vs CTRY16CD/
CTRY19CD, Regions 2020, CIS Dec 2020 vs an October 2020 lookup). The
GSS code values are unchanged across these vintages, so the codes
resolve against the older boundary layer. Record this in the method.
"""
import os
import re
from io import BytesIO

import requests
import geopandas as gpd
import pandas as pd

_DIR = os.path.dirname(os.path.abspath(__file__))

# --- Northern Ireland DEA route (file-based, see module docstring) ---
DEA_LOOKUP_CSV = os.path.join(_DIR, "dea2014_lookup.csv")
OSNI_DEA_URL = ("https://admin.opendatani.gov.uk/dataset/"
                "02e0efc8-fa81-4b90-9213-a3da5934db0d/resource/"
                "fa6e390a-9150-4b47-8a8a-a78a9603914d/download/"
                "osni_open_data_largescale_boundaries_district_electoral_areas_2012.geojson")
OSNI_DEA_LOCAL = os.path.join(_DIR, "osni_dea_2012.geojson")

# Maps a code pattern to the ONS service that resolves it.
# One place to update if ONS renames a layer (the anti-brittleness argument).
AREA_CODE_REGISTRY = [
    {
        "name": "Local Authority District (2024)",
        "pattern": r"^(E0[6-9]|W06|S12|N09)\d{6}$",
        "url": ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                "Local_Authority_Districts_December_2024_Boundaries_UK_BGC/FeatureServer/0/query"),
        "code_field": "LAD24CD",
        "name_field": "LAD24NM",
    },
    {
        "name": "Scottish Parliamentary Region (2022 boundaries)",
        "pattern": r"^S17\d{6}$",
        "url": ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                "Scottish_Parliamentary_Regions_December_2022_SC_BGC/FeatureServer/0/query"),
        "code_field": "SPR22CD",
        "name_field": "SPR22NM",
    },
    {
        "name": "DCELLS Wales (2016 boundaries)",
        "pattern": r"^W16\d{6}$",
        "url": ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                "DCELLS_Dec_2016_FEB_in_Wales_2022/FeatureServer/0/query"),
        "code_field": "dcell16cd",
        "name_field": "dcell16nm",
    },
    {
        "name": "Country (2023 boundaries)",
        "pattern": r"^[EWSN]92\d{6}$",
        "url": ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                "Countries_December_2023_Boundaries_UK_BUC/FeatureServer/0/query"),
        "code_field": "CTRY23CD",
        "name_field": "CTRY23NM",
    },
    {
        "name": "Region, England (2020 boundaries)",
        "pattern": r"^E12\d{6}$",
        "url": ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                "Regions_Dec_2020_EN_BUC_2022/FeatureServer/0/query"),
        "code_field": "RGN20CD",
        "name_field": "RGN20NM",
    },
    {
        # The CIS layer carries no name field: survey areas are anonymous
        # codes, so name_field repeats the code.
        "name": "Covid Infection Survey area (Dec 2020 boundaries)",
        "pattern": r"^J06\d{6}$",
        "url": ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                "Covid_Infection_Survey_Dec_2020_UK_BGC/FeatureServer/0/query"),
        "code_field": "CIS20CD",
        "name_field": "CIS20CD",
    },
]

NI_DEA_PATTERN = r"^N10\d{6}$"
NI_LAYER_NAME = "NI District Electoral Area (2012 boundaries, file-based)"

# In-memory cache: one dataset repeats the same handful of codes across
# hundreds of rows; this collapses that to one request/lookup per code.
_CACHE = {}

# Lazily loaded NI reference data (lookup table and boundary frame).
_NI = {"lookup": None, "gdf": None}


def _load_ni_reference():
    """Load the DEA code->name lookup and the OSNI boundary file.

    The OSNI GeoJSON is downloaded once and cached on disk, then read
    locally on subsequent runs. Raises on failure; callers convert to
    a request_failed status.
    """
    if _NI["lookup"] is None:
        lk = pd.read_csv(DEA_LOOKUP_CSV)
        _NI["lookup"] = {row["DEA2014"]: str(row["District Electoral Area"]).strip().lower()
                         for _, row in lk.iterrows()}
    if _NI["gdf"] is None:
        if not os.path.exists(OSNI_DEA_LOCAL):
            r = requests.get(OSNI_DEA_URL, timeout=300)
            r.raise_for_status()
            with open(OSNI_DEA_LOCAL, "wb") as f:
                f.write(r.content)
        gdf = gpd.read_file(OSNI_DEA_LOCAL)
        if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
            gdf = gdf.to_crs(4326)
        gdf["_name"] = gdf["FinalR_DEA"].astype(str).str.strip().str.lower()
        _NI["gdf"] = gdf


def _resolve_ni_dea(code):
    """NI route: code -> name (lookup csv) -> polygon (OSNI file)."""
    try:
        _load_ni_reference()
    except Exception as e:
        return {"geometry": None, "name": None, "layer": NI_LAYER_NAME,
                "status": "request_failed", "detail": str(e)}
    name = _NI["lookup"].get(code)
    if name is None:
        # N10-shaped code absent from the 80-pair lookup.
        return {"geometry": None, "name": None, "layer": NI_LAYER_NAME,
                "status": "not_in_layer"}
    match = _NI["gdf"][_NI["gdf"]["_name"] == name]
    if len(match) == 0:
        # Name known to NISRA but not matched in the OSNI file: the
        # two-agency identifier gap surfacing as a real failure.
        return {"geometry": None, "name": name, "layer": NI_LAYER_NAME,
                "status": "not_in_layer"}
    return {"geometry": match.iloc[0].geometry, "name": name,
            "layer": NI_LAYER_NAME, "status": "ok"}


def resolve_area_code(code):
    """Resolve a GSS area code to geometry.

    Returns a dict with keys: geometry, name, layer, status.
    status is one of:
      'ok'                    resolved, geometry returned
      'not_in_layer'          valid-looking code absent from the current
                              layer (e.g. historic E07 abolished in a
                              reorganisation). A finding, not a bug.
      'no_matching_geography' code matches no registry entry
      'request_failed'        network or file error (detail key added)
    """
    code = code.strip().upper()
    if re.match(NI_DEA_PATTERN, code):
        return _resolve_ni_dea(code)
    for entry in AREA_CODE_REGISTRY:
        if re.match(entry["pattern"], code):
            params = {
                "where": f"{entry['code_field']} = '{code}'",
                "outFields": f"{entry['code_field']},{entry['name_field']}",
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "geojson",
            }
            try:
                r = requests.get(entry["url"], params=params, timeout=30)
                r.raise_for_status()
                gdf = gpd.read_file(BytesIO(r.content))
            except Exception as e:
                return {"geometry": None, "name": None, "layer": entry["name"],
                        "status": "request_failed", "detail": str(e)}
            if len(gdf) == 0:
                return {"geometry": None, "name": None, "layer": entry["name"],
                        "status": "not_in_layer"}
            row = gdf.iloc[0]
            return {"geometry": row.geometry, "name": row[entry["name_field"]],
                    "layer": entry["name"], "status": "ok"}
    return {"geometry": None, "name": None, "layer": None,
            "status": "no_matching_geography"}


def resolve_area_code_cached(code):
    """Cached wrapper around resolve_area_code.

    request_failed results are deliberately not cached, so a transient
    failure is retried on the next call rather than remembered.
    """
    code = code.strip().upper()
    if code in _CACHE:
        return _CACHE[code]
    result = resolve_area_code(code)
    if result["status"] != "request_failed":
        _CACHE[code] = result
    return result


if __name__ == "__main__":
    # Self-test: all seven geographies plus the failure outcomes.
    for test in ["E07000008", "S17000011", "W16000001", "E92000001",
                 "E12000007", "N10000101", "J06000101", "E07000150",
                 "XX123456"]:
        result = resolve_area_code_cached(test)
        print(test, "->", result["status"], result["name"] or "")