import requests, os, zipfile, tempfile, json, re
import pandas as pd
# ---------------------------------------------------------------------------
# Fixes applied in this version:
#  (a) _match_frac uppercases values, so a lowercase GSS code is not missed.
#  (b) _match_frac guards empty/all-NaN columns.
#  (c) comparison CSV printed before the verdict; it does not change the class.
#  (d) MATCH_THRESHOLD documented as a deliberate choice.
#  (e) __main__ ids verified against the workbook.
#  (f) detect an HTML page returned in place of a declared data file
#      (a 200 response whose body is a web page, not the data). Classified
#      Unavailable, not Not-at-all, because the data was never retrieved.
#  (g) NEW (validation fix-batch): NGR detection restricted to valid OS grid
#      squares, so lab/product codes (TC0865, SB0112) are no longer read as
#      grid references. See _OS_GRID_SQUARES and _ngr_frac.
#  (h) NEW (validation fix-batch): classify_gis falls through to attribute
#      code-detection when geometry is empty, so null-geometry "names and
#      codes" lookups (SPR24CD, DCELLS22CD) are classified Indirect not
#      Not-at-all.
# ---------------------------------------------------------------------------
CA_SHOW = "https://open.canada.ca/data/api/3/action/package_show"
UK_SHOW = "https://data.gov.uk/api/3/action/package_show"
GIS_EXT   = (".geojson", ".json", ".gpkg", ".shp", ".kml", ".gml")
RASTER_EXT = (".tif", ".tiff", ".geotiff", ".ecw", ".img", ".vrt")
TABLE_EXT = (".csv", ".xlsx", ".xls", ".tsv", ".txt")
GIS_WORDS = ("geojson", "shp", "shapefile", "gpkg", "geopackage", "gdb", "geodatabase", "kml", "gml")
HEADERS = {"User-Agent": "Mozilla/5.0 (dissertation audit; contact nkund@ucl.ac.uk)"}
FORMAT_HINT = {
    "geojson": ".geojson", "json": ".json", "gpkg": ".gpkg", "geopackage": ".gpkg",
    "shp": ".shp", "shapefile": ".shp", "kml": ".kml", "gml": ".gml",
    "csv": ".csv", "xlsx": ".xlsx", "xls": ".xls", "tsv": ".tsv",
    "zip": ".zip",
    "tif": ".tif", "tiff": ".tif", "geotiff": ".tif", "geotif": ".tif",
    "ecw": ".ecw", "img": ".img",
}
# ============================================================================
# CLASSIFICATION PATTERNS  --  the strict knobs. Review these.
# ----------------------------------------------------------------------------
# DIRECT: coordinate columns detected by exact (normalised) column name, then
# verified numeric. Range only labels geographic vs projected; both are Direct.
LAT_EXACT = {"lat", "latitude", "y", "y_coord", "ycoord", "northing",
             "utm_nord", "lat_dd", "latitude_dd"}
LON_EXACT = {"lon", "long", "longitude", "x", "x_coord", "xcoord", "easting",
             "utm_est", "lon_dd", "long_dd", "longitude_dd"}
# DIRECT: OS National Grid Reference, e.g. SP6419046470.
# The old rule ^[A-Z]{2}\d{4,10}$ accepted ANY two letters + digits, so it
# matched lab/product codes (TC0865, SB0112). Restrict the two-letter prefix to
# the finite set of real OS grid squares, and require an even number of digits
# (a valid NGR has equal easting/northing figures).
_OS_GRID_SQUARES = {
    "HP","HT","HU","HW","HX","HY","HZ","NA","NB","NC","ND","NF","NG","NH","NJ",
    "NK","NL","NM","NN","NO","NR","NS","NT","NU","NW","NX","NY","NZ","OV","SC",
    "SD","SE","SH","SJ","SK","SM","SN","SO","SP","SR","SS","ST","SU","SV","SW",
    "SX","SY","SZ","TA","TF","TG","TL","TM","TQ","TR","TV",
}
NGR_RE = re.compile(r'^([A-Z]{2})(\d{4,10})$')   # prefix + digits, validated in _ngr_frac
# INDIRECT (strict, machine-resolvable codes only), matched on VALUES:
GSS_RE         = re.compile(r'^[ENSWK]\d{8}$')                    # GSS/ONS area code
POSTCODE_UK_RE = re.compile(r'^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$')
FSA_RE         = re.compile(r'^[A-Z]\d[A-Z]$')                    # Canadian FSA
POSTCODE_CA_RE = re.compile(r'^[A-Z]\d[A-Z]\s*\d[A-Z]\d$')       # full CA postal
# Fraction of sampled non-null values in a column that must match a pattern
# before that column is accepted as a location handle. Set at 0.6 as a
# deliberate tolerance for blanks/dirty rows without accepting stray matches.
# Tunable; its sensitivity is worth reporting.
MATCH_THRESHOLD = 0.6
# ============================================================================
def ext_of(url):
    path = url.split("?")[0].split("#")[0].lower().rstrip("/")
    for e in GIS_EXT + RASTER_EXT + TABLE_EXT + (".zip",):
        if path.endswith(e):
            return e
    return ""
# Preference when a resource declares several formats: GIS < raster < table < zip.
_EXT_RANK = {e: 0 for e in GIS_EXT}
_EXT_RANK.update({e: 1 for e in RASTER_EXT})
_EXT_RANK.update({e: 2 for e in TABLE_EXT})
_EXT_RANK[".zip"] = 3
def _tokens(text):
    """Split a messy format string into candidate tokens.
    'shp / zip' -> ['shp','zip']; '.csv,weblink' -> ['csv','weblink']."""
    return [tok.strip().lstrip(".") for tok in re.split(r"[,/;|\s]+", text.lower()) if tok.strip()]
def typed(res):
    # 1. Most trusted: a real file extension on the URL.
    url_ext = ext_of(res.get("url", ""))
    if url_ext:
        return url_ext, "confirmed"
    # 2. The declared format string, which may be messy or multi-valued.
    decl = (res.get("format") or "").strip().lower()
    if not decl:
        return "", "none"
    if decl in FORMAT_HINT:                      # clean whole-string hit
        return FORMAT_HINT[decl], "hint"
    recognised = [FORMAT_HINT[t] for t in _tokens(decl) if t in FORMAT_HINT]
    if recognised:                               # messy multi-format string
        best = min(recognised, key=lambda e: _EXT_RANK.get(e, 9))
        return best, "hint"
    return "", "none"
def score(res, ext):
    decl = (res.get("format") or "").strip().lower()
    name = (res.get("name") or "").lower()
    # Documentation resources (dictionaries, readmes, guides) are not the data.
    # Demote them so a real data resource is preferred when both exist.
    is_doc = any(w in name for w in ("dictionary", "readme", "read me", "guide",
                                     "metadata", "specification", "user manual"))
    if ext in GIS_EXT:
        return 0
    if ext in RASTER_EXT:
        return 0
    if ext == ".zip" and (any(w in decl for w in GIS_WORDS) or any(w in name for w in GIS_WORDS)):
        return 1
    if ext in TABLE_EXT:
        return 8 if is_doc else 2
    if ext == ".zip":
        return 3
    return 99
def show_gis(path):
    import geopandas as gpd
    gdf = gpd.read_file(path)
    print(f"    features: {len(gdf)}")
    print(f"    geometry: {sorted(set(gdf.geometry.geom_type.dropna()))}")
    print(f"    CRS read (geopandas): {gdf.crs}")
    print(f"    bounds  : {[round(float(v), 4) for v in gdf.total_bounds]}")
    print(f"    columns : {list(gdf.columns)}")
    return gdf
def show_gdb(gdb_dir):
    import geopandas as gpd
    try:
        from pyogrio import list_layers
        layers = [row[0] for row in list_layers(gdb_dir)]
    except Exception:
        import fiona
        layers = list(fiona.listlayers(gdb_dir))
    print(f"    gdb layers: {layers}")
    geom_layers = []
    for lyr in layers:
        try:
            g = gpd.read_file(gdb_dir, layer=lyr, rows=1)
            if g.geometry.notna().any():
                geom_layers.append(lyr)
        except Exception as e:
            print(f"    layer {lyr}: could not read ({type(e).__name__})")
    print(f"    layers with geometry: {geom_layers}")
    if not geom_layers:
        print("    no geometry layer found in the gdb")
        return None
    if len(geom_layers) > 1:
        print(f"    NOTE: {len(geom_layers)} geometry layers, opening the first")
    print(f"    opening layer: {geom_layers[0]}")
    gdf = gpd.read_file(gdb_dir, layer=geom_layers[0])
    print(f"    features: {len(gdf)}")
    print(f"    geometry: {sorted(set(gdf.geometry.geom_type.dropna()))}")
    print(f"    CRS read (geopandas): {gdf.crs}")
    print(f"    bounds  : {[round(float(v), 4) for v in gdf.total_bounds]}")
    print(f"    columns : {list(gdf.columns)}")
    return gdf

def show_table(path, ext):
    if ext in (".csv", ".txt", ".tsv"):
        df = None
        # Try delimiters in order; Quebec/French files use ';'. Fall back through
        # the python engine which tolerates ragged/quoted rows better.
        for sep in [",", ";", "\t"]:
            try:
                trial = pd.read_csv(path, nrows=200, encoding_errors="replace",
                                    on_bad_lines="skip", sep=sep, engine="python")
                # A correct parse yields more than one column; a wrong delimiter
                # collapses everything into a single column.
                if trial.shape[1] > 1:
                    df = trial
                    print(f"    (delimiter detected: {sep!r}, {trial.shape[1]} columns)")
                    break
            except Exception:
                continue
        if df is None:
            # Last resort: whatever the python engine can salvage with comma.
            df = pd.read_csv(path, nrows=200, encoding_errors="replace",
                             on_bad_lines="skip", engine="python")
    else:
        df = pd.read_excel(path, nrows=200)
    print(f"    rows    : {len(df)} (sample)")
    print(f"    columns : {list(df.columns)}")
    print(f"\n{df.head(3).to_string()[:700]}")
    return df
def show_raster(path):
    """Open a georeferenced raster and report its spatial properties."""
    import rasterio
    with rasterio.open(path) as src:
        print(f"    raster  : {src.width} x {src.height}, {src.count} band(s), dtype {src.dtypes[0]}")
        print(f"    CRS read (rasterio): {src.crs}")
        b = src.bounds
        print(f"    bounds  : {[round(float(v), 4) for v in (b.left, b.bottom, b.right, b.top)]}")
        georeferenced = src.crs is not None
        print(f"    georeferenced: {georeferenced}")
        return georeferenced
def open_file(path, ext):
    """Open and report. Returns (kind, obj): ('gis', gdf) / ('table', df) / ('none', None)."""
    try:
        if ext in (".json", ".geojson"):
            with open(path, encoding="utf-8", errors="replace") as f:
                obj = json.load(f)
            if isinstance(obj, dict) and "features" in obj:
                feats = obj.get("features") or []
                print("    CONFIRMED by content: this file is GeoJSON")
                print(f"    features in raw JSON: {len(feats)}")
                if len(feats) == 0:
                    print("    WARNING: empty FeatureCollection, nothing to map")
                declared = obj.get("crs")
                print(f"    crs member declared in file: "
                      f"{declared if declared is not None else 'none (absent)'}")
                gdf = show_gis(path)
                return "gis", gdf
            else:
                top = list(obj.keys())[:15] if isinstance(obj, dict) else f"array of {len(obj)}"
                print(f"    plain JSON, not GeoJSON. top level: {top}")
                return "none", None
        elif ext in GIS_EXT:
            print(f"    CONFIRMED by content: opening as {ext}")
            gdf = show_gis(path)
            return "gis", gdf
        elif ext in RASTER_EXT:
            print(f"    CONFIRMED by content: opening as raster {ext}")
            ok = show_raster(path)
            return ("raster", ok) if ok else ("none", None)
        elif ext in TABLE_EXT:
            print(f"    CONFIRMED by content: opening as {ext}")
            df = show_table(path, ext)
            return "table", df
        else:
            print(f"    no handler for {ext}")
            return "none", None
    except Exception as e:
        print(f"    COULD NOT OPEN: {e}")
        return "none", None

def fetch_and_open(res, ext, source, label):
    """Download, unzip/gdb if needed, open. Returns {'status', 'kind', 'obj'}."""
    url = res.get("url", "")
    print(f"\n--- {label}")
    print(f"    name    : {(res.get('name') or '(unnamed)')[:70]}")
    print(f"    declared: {(res.get('format') or '(none)')}")
    print(f"    type    : {ext or '(unknown)'}  ({source})")
    print(f"    url     : {url[:100]}")
    tmp  = tempfile.mkdtemp()
    path = os.path.join(tmp, "data" + (ext or ".bin"))
    try:
        d = requests.get(url, timeout=180, headers=HEADERS)
        d.raise_for_status()
        with open(path, "wb") as f:
            f.write(d.content)
        print(f"    size    : {len(d.content):,} bytes")
        # A 200 response can still be the wrong thing: some servers return an
        # HTML page (error, login wall, "moved") in place of the declared data
        # file. Detect it here rather than parsing a web page as data.
        head = d.content[:512].lstrip().lower()
        if head.startswith(b"<!doctype html") or head.startswith(b"<html") or b"<head>" in head[:200]:
            print("    RETRIEVAL PROBLEM: the response body is HTML, not the declared data file.")
            print("    A .csv/.json URL returned a web page (error page, login wall, or moved).")
            return {"status": "html_not_data", "kind": "none", "obj": None}
    except requests.exceptions.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        print(f"    DOWNLOAD FAILED: HTTP {code} ({e})")
        if code == 403:
            body = (e.response.text[:500] if e.response is not None else "")
            if "amazonaws.com" in url or "AccessDenied" in body:
                print("    NOTE: 403 AccessDenied from object storage (S3). The file is not "
                      "publicly readable; a browser gets the same result. Permission block, not location.")
            else:
                print("    NOTE: 403 despite a browser-style User-Agent. Server is refusing "
                      "this request; could be location or client based (cf. Montreal).")
        return {"status": "download_failed", "kind": "none", "obj": None}
    except Exception as e:
        print(f"    DOWNLOAD FAILED: {type(e).__name__}: {e}")
        return {"status": "download_failed", "kind": "none", "obj": None}

    is_office = ext in (".xlsx", ".xls", ".docx")
    is_zip = not is_office and (ext == ".zip" or zipfile.is_zipfile(path))
    if is_zip:
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                print(f"    zip has {len(names)} files: {names[:8]}")
                gdb_signature = [n for n in names if n.lower().endswith((".gdbtable", ".gdbtablx"))]
                if gdb_signature:
                    print(f"    CONFIRMED by content: File Geodatabase "
                          f"(signature: {len(gdb_signature)} .gdbtable files)")
                    sample = gdb_signature[0]
                    gdb_path = os.path.join(tmp, "data.gdb")
                    os.makedirs(gdb_path, exist_ok=True)
                    if "/" in sample:
                        folder = sample.split("/")[0]
                        z.extractall(tmp)
                        src = os.path.join(tmp, folder)
                        if folder.lower().endswith(".gdb"):
                            gdb_path = src
                        else:
                            for f in os.listdir(src):
                                os.replace(os.path.join(src, f), os.path.join(gdb_path, f))
                    else:
                        for n in names:
                            if n.endswith("/"):
                                continue
                            target = os.path.join(gdb_path, os.path.basename(n))
                            with z.open(n) as srcf, open(target, "wb") as dstf:
                                dstf.write(srcf.read())
                    gdf = show_gdb(gdb_path)
                    return {"status": "ok", "kind": "gis" if gdf is not None else "none", "obj": gdf}
                inner = [n for n in names if n.lower().endswith(GIS_EXT + TABLE_EXT)]
                if not inner:
                    print("    no openable file inside the zip")
                    return {"status": "unparseable", "kind": "none", "obj": None}
                z.extractall(tmp)
                inner.sort(key=lambda n: 0 if n.lower().endswith(GIS_EXT) else 1)
                path = os.path.join(tmp, inner[0])
                ext  = ext_of(inner[0])
                print(f"    opening : {inner[0]}")
        except Exception as e:
            print(f"    ZIP FAILED: {e}")
            return {"status": "unparseable", "kind": "none", "obj": None}
    kind, obj = open_file(path, ext)
    status = "ok" if kind != "none" else "unparseable"
    return {"status": status, "kind": kind, "obj": obj}
# ---------------------------------------------------------------------------
# PART 5: the four-bucket decision. Class comes from the opened data only.
# ---------------------------------------------------------------------------
def _numeric_frac(series):
    s = pd.to_numeric(series, errors="coerce")
    frac = s.notna().mean() if len(s) else 0.0
    return frac, s
def _match_frac(series, pattern):
    """Fraction of non-null values matching pattern. Values are uppercased and
    stripped first, so a lowercase code still matches a case-specific pattern."""
    vals = series.dropna().astype(str).str.strip().str.upper()
    if len(vals) == 0:
        return 0.0
    return vals.apply(lambda v: bool(pattern.match(v))).mean()
def _ngr_frac(series):
    """Fraction of values that are VALID OS National Grid references: a real
    grid-square prefix followed by an even number (4-10) of digits. This rejects
    lab/product codes such as TC0865 or SB0112 whose prefix is not a grid square."""
    vals = series.dropna().astype(str).str.strip().str.upper()
    if len(vals) == 0:
        return 0.0
    def ok(v):
        m = NGR_RE.match(v)
        if not m:
            return False
        prefix, digits = m.group(1), m.group(2)
        return prefix in _OS_GRID_SQUARES and len(digits) % 2 == 0
    return vals.apply(ok).mean()
def classify_gis(gdf):
    if gdf is None:
        return "Not at all", "GIS resource retrieved but no geometry layer found"
    n = len(gdf)
    if n > 0 and gdf.geometry.notna().any():
        gt = sorted(set(gdf.geometry.geom_type.dropna()))
        return "Direct", f"native geometry: {n} features {gt}, CRS {gdf.crs}"
    # Empty geometry: this may be a "names and codes" lookup published in a GIS
    # format. Fall through to attribute-based code detection before giving up.
    if n > 0:
        attrs = gdf.drop(columns="geometry", errors="ignore")
        if len(attrs.columns) > 0:
            cls, reason = classify_table(attrs)
            if cls != "Not at all":
                return cls, f"empty geometry; {reason}"
    return "Not at all", f"GIS layer opened but empty ({n} features)"
def classify_table(df):
    cols = [str(c) for c in df.columns]
    norm = {c: c.strip().lower() for c in cols}
    lat_cols = [c for c in cols if norm[c] in LAT_EXACT]
    lon_cols = [c for c in cols if norm[c] in LON_EXACT]
    if lat_cols and lon_cols:
        latf, lats = _numeric_frac(df[lat_cols[0]])
        lonf, lons = _numeric_frac(df[lon_cols[0]])
        if latf > 0.5 and lonf > 0.5:
            geographic = (lats.dropna().between(-90, 90).mean() > 0.8 and
                          lons.dropna().between(-180, 180).mean() > 0.8)
            kind = "geographic lat/long" if geographic else \
                   "projected values (outside lat/long range, CRS needed)"
            extra = f"; {len(lat_cols)} lat-like columns (choose one)" if len(lat_cols) > 1 else ""
            return "Direct", f"coordinate columns {lat_cols[0]}/{lon_cols[0]}, {kind}{extra}"
    for c in cols:
        if _ngr_frac(df[c]) > MATCH_THRESHOLD:
            return "Direct", f"OS National Grid Reference in '{c}' (valid grid square, needs conversion)"
    for c in cols:
        if _match_frac(df[c], GSS_RE) > MATCH_THRESHOLD:
            return "Indirect", f"GSS/ONS area code in '{c}' (join to boundary file)"
    for c in cols:
        if _match_frac(df[c], POSTCODE_UK_RE) > MATCH_THRESHOLD:
            return "Indirect", f"UK postcode in '{c}' (geocode via NSPL)"
    for c in cols:
        if _match_frac(df[c], POSTCODE_CA_RE) > MATCH_THRESHOLD or _match_frac(df[c], FSA_RE) > MATCH_THRESHOLD:
            return "Indirect", f"Canadian postal/FSA code in '{c}' (join to StatCan FSA)"
    return "Not at all", f"no coordinate columns and no recognised location code (strict); columns={cols}"
def classify(result):
    """Turn a fetch result into (class, reason)."""
    if result["status"] == "download_failed":
        return "Unavailable", "retrieval failed (dead link, timeout, or refused)"
    if result["status"] == "html_not_data":
        return "Unavailable", "declared data URL returned an HTML page, not data (soft failure, review)"
    if result["kind"] == "gis":
        return classify_gis(result["obj"])
    if result["kind"] == "raster":
        return "Direct", "georeferenced raster (CRS and extent intrinsic)"
    if result["kind"] == "table":
        return classify_table(result["obj"])
    return "Not at all", "retrieved but no parseable mappable content (EXCEPTION CASE, review)"
def inspect(show_url, dataset_id, compare=True):
    r = requests.get(show_url, params={"id": dataset_id}, timeout=30, headers=HEADERS)
    if r.status_code != 200 or not r.json().get("success"):
        print(f"DATASET {dataset_id}: NOT RESOLVED (HTTP {r.status_code})")
        return
    ds = r.json()["result"]
    print("=" * 78)
    print(f"DATASET : {ds['title']}")
    print(f"          {len(ds.get('resources', []))} resources")
    print("=" * 78)
    print("\nRESOURCES OFFERED")

    scored = []
    for res in ds.get("resources", []):
        ext, source = typed(res)
        s = score(res, ext)
        decl = (res.get("format") or "").strip() or "(none)"
        name = (res.get("name") or "(unnamed)")[:38]
        flag = "" if s == 99 else f"  <- candidate (priority {s}, {source})"
        print(f"   {name:38} | declared: {decl:12} | type: {ext or '(unknown)':9} {source:9}{flag}")
        if s != 99:
            scored.append((s, res, ext, source))
    if not scored:
        print("\nNo openable resource via API (only services/HTML).")
        print("\n" + "=" * 78)
        print("CLASSIFICATION: Unavailable")
        print("REASON        : only service endpoints or HTML; no downloadable data resource")
        print("=" * 78)
        return
    scored.sort(key=lambda x: x[0])
    best = scored[0]
    result = fetch_and_open(best[1], best[2], best[3], f"BEST CANDIDATE (priority {best[0]}, {best[3]})")
    # Corroboration only: if a GIS resource was chosen, also open a tabular one so
    # the geometry-stripped-CSV case is VISIBLE. This does NOT change the class,
    # which rests on the best (GIS) resource. Printed before the verdict for order.
    if compare and best[0] <= 1:
        tabular = [(r, e, sr) for s, r, e, sr in scored if s == 2]
        if tabular:
            r, e, sr = tabular[0]
            fetch_and_open(r, e, sr, "COMPARISON (corroboration only, not used for the class)")
    cls, reason = classify(result)
    print("\n" + "=" * 78)
    print(f"CLASSIFICATION: {cls}")
    print(f"REASON        : {reason}")
    print("=" * 78)

if __name__ == "__main__":
    # Run one at a time. IDs verified against the manual workbook.
    # inspect(CA_SHOW, "a221e7a0-4f46-4be7-9c5a-e29de9a3447e")   # row 39 Alberta wildfire -> Direct (lat/long)
    # inspect(CA_SHOW, "138bb3a5-4821-4531-ba38-0f972f3e905f")  # row 27 PFOA            -> Unavailable (HTML returned)
    # inspect(CA_SHOW, "942ae48f-ba0c-4e33-bb81-b6da50d9d13d")  # row 35 Montreal        -> Direct (geometry)
    # inspect(UK_SHOW, "sites-of-special-scientific-interest-england3")  # row 20 SSSI   -> Direct (gdb)
    # inspect(CA_SHOW, "b00fd09f-ebe1-4b52-9717-6ef9c243d52e")  # row 34 BC SEI          -> Not at all (empty kml)
    # inspect(CA_SHOW, "df106e11-4cee-425d-bd38-7e51ac674128")  # row 29 FSI (raster; TIFFs may AccessDeny)
    # inspect(UK_SHOW, "lidar-composite-digital-terrain-model-dtm-1m")  # row 13 LIDAR raster (geo-fenced from Canada) -> Unavailable (not CKAN fetchable)
    # inspect(UK_SHOW, "road-noise-all-metrics-england-round-4")       # row 16 road noise (grid via service) -> Unavailable (not CKAN fetchable)
    # inspect(UK_SHOW, "rail-noise-all-metrics-england-round-4")       # row 17 rail noise (grid via service) -> Unavailable (not CKAN fetchable)
    # inspect(CA_SHOW, "78a497c4-cc30-4ca6-8178-6b2b8c73fe2d")  # row 23 Butternut tree release experiment
    # inspect(CA_SHOW, "0a7619fd-2ffe-44b5-9027-3dfcec0866fd")  # row 24 EnerGuide Rating System Open Data (Natural Resources Canada)
    # inspect(UK_SHOW, "liverpool-electoral-ward-boundaries")
    # inspect(UK_SHOW, "0bc90b03-6816-4c35-a22b-ecbe389ef374")
    # inspect(UK_SHOW, "scottish-parliamentary-regions-december-2024-names-and-codes-in-sc")
    # inspect(UK_SHOW, "unmanned-aerial-vehicle-images-of-drought-stressed-european-beech-forests-in-the-rhn-biosp-2020")
    # Quick tests for the fix-batch (expect the flips noted):
    # inspect(UK_SHOW, "scottish-parliamentary-regions-december-2024-names-and-codes-in-sc")  # -> Indirect (was Not at all)
    # inspect(UK_SHOW, "m-microti-spoligotype-patterns-recovered-in-gb")                      # -> Not at all (was Direct)
    # inspect(UK_SHOW, "laboratory-test-figures-statutory-exotic-viruses-small-ruminants-2013")  # -> Not at all (was Direct)
    inspect(UK_SHOW, "bristol-city-council-tenders-over-5000")   # check: real NGR (DN...) should stay Direct or move; verify
    pass