"""ONS Open Geography Portal area-code resolver.

Resolves GSS area codes to geometry via the ONS ArcGIS REST API,
instead of downloading boundary files (which would be brittle).
Registry URLs retrieved and verified: 2 August 2026.
"""
import re
from io import BytesIO

import requests
import geopandas as gpd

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
    # To add: SPR24CD (Scottish Parliamentary Regions),
    # DCELLS22CD (Welsh education regions), DEA2014 (NI District Electoral Areas)
]

# In-memory cache: one dataset repeats the same handful of codes across
# hundreds of rows; this collapses that to one API request per code.
_CACHE = {}


def resolve_area_code(code):
    """Resolve a GSS area code to geometry via the ONS API.

    Returns a dict with keys: geometry, name, layer, status.
    status is one of:
      'ok'                    resolved, geometry returned
      'not_in_layer'          valid-looking code absent from the current
                              layer (e.g. historic E07 abolished in a
                              reorganisation). A finding, not a bug.
      'no_matching_geography' code matches no registry entry
      'request_failed'        network or API error (detail key added)
    """
    code = code.strip().upper()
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
    timeout is retried on the next call rather than remembered.
    """
    code = code.strip().upper()
    if code in _CACHE:
        return _CACHE[code]
    result = resolve_area_code(code)
    if result["status"] != "request_failed":
        _CACHE[code] = result
    return result


if __name__ == "__main__":
    # Three-outcome self-test: current code, historic code, garbage.
    for test in ["E07000008", "E07000150", "XX123456"]:
        result = resolve_area_code_cached(test)
        print(test, "->", result["status"], result["name"] or "")