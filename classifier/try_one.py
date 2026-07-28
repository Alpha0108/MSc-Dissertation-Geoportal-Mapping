import requests, os, zipfile, tempfile, json
import pandas as pd

CA_SHOW = "https://open.canada.ca/data/api/3/action/package_show"
UK_SHOW = "https://data.gov.uk/api/3/action/package_show"

GIS_EXT   = (".geojson", ".json", ".gpkg", ".shp", ".kml", ".gml")
TABLE_EXT = (".csv", ".xlsx", ".xls", ".tsv", ".txt")
GIS_WORDS = ("geojson", "shp", "shapefile", "gpkg", "geopackage", "gdb", "geodatabase", "kml", "gml")

HEADERS = {"User-Agent": "Mozilla/5.0 (dissertation audit; contact nkund@ucl.ac.uk)"}

# Map a declared-format string to a provisional extension, used ONLY when the URL
# carries no extension. This is a triage hint for deciding what to fetch, never a
# classification. The bytes decide the class after download.
FORMAT_HINT = {
    "geojson": ".geojson", "json": ".json", "gpkg": ".gpkg", "geopackage": ".gpkg",
    "shp": ".shp", "shapefile": ".shp", "kml": ".kml", "gml": ".gml",
    "csv": ".csv", "xlsx": ".xlsx", "xls": ".xls", "tsv": ".tsv",
    "zip": ".zip",
}


def ext_of(url):
    """Real extension from the URL. Empty if the URL carries none."""
    path = url.split("?")[0].lower()
    for e in GIS_EXT + TABLE_EXT + (".zip",):
        if path.endswith(e):
            return e
    return ""


def typed(res):
    """
    Decide a provisional file type for a resource and say where it came from.
    Returns (ext, source) where source is 'confirmed' (from the URL) or
    'hint' (from the declared format field, unverified until we open the bytes).
    """
    url_ext = ext_of(res.get("url", ""))
    if url_ext:
        return url_ext, "confirmed"
    decl = (res.get("format") or "").strip().lower()
    if decl in FORMAT_HINT:
        return FORMAT_HINT[decl], "hint"
    return "", "none"


def score(res, ext):
    """Lower is better. Uses the provisional type plus the resource name."""
    decl = (res.get("format") or "").strip().lower()
    name = (res.get("name") or "").lower()
    if ext in GIS_EXT:
        return 0
    if ext == ".zip" and (any(w in decl for w in GIS_WORDS) or any(w in name for w in GIS_WORDS)):
        return 1
    if ext in TABLE_EXT:
        return 2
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


def show_gdb(gdb_dir):
    """Open an ESRI File Geodatabase directory. A gdb can hold several layers,
    so list them and open the one(s) with geometry rather than guessing."""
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
            gdf = gpd.read_file(gdb_dir, layer=lyr, rows=1)
            if gdf.geometry.notna().any():
                geom_layers.append(lyr)
        except Exception as e:
            print(f"    layer {lyr}: could not read ({type(e).__name__})")

    print(f"    layers with geometry: {geom_layers}")
    if not geom_layers:
        print("    no geometry layer found in the gdb")
        return
    if len(geom_layers) > 1:
        print(f"    NOTE: {len(geom_layers)} geometry layers, opening the first")
    print(f"    opening layer: {geom_layers[0]}")
    gdf = gpd.read_file(gdb_dir, layer=geom_layers[0])
    print(f"    features: {len(gdf)}")
    print(f"    geometry: {sorted(set(gdf.geometry.geom_type.dropna()))}")
    print(f"    CRS read (geopandas): {gdf.crs}")
    print(f"    bounds  : {[round(float(v), 4) for v in gdf.total_bounds]}")
    print(f"    columns : {list(gdf.columns)}")


def show_table(path, ext):
    if ext in (".csv", ".txt", ".tsv"):
        df = pd.read_csv(path, nrows=200, encoding_errors="replace", on_bad_lines="skip")
    else:
        df = pd.read_excel(path, nrows=200)
    print(f"    rows    : {len(df)} (sample)")
    print(f"    columns : {list(df.columns)}")
    print(f"\n{df.head(3).to_string()[:700]}")


def open_file(path, ext):
    """Open whatever we have and report what is inside. Content decides the type."""
    try:
        if ext in (".json", ".geojson"):
            # Parse the raw JSON ourselves so we can read the declared crs member.
            # RFC 7946 deprecates that member and geopandas/GDAL ignore it, so a wrong
            # declaration (e.g. Montreal EPSG:4030) is invisible unless we read it here.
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
                show_gis(path)
            else:
                top = list(obj.keys())[:15] if isinstance(obj, dict) else f"array of {len(obj)}"
                print(f"    plain JSON, not GeoJSON. top level: {top}")
        elif ext in GIS_EXT:
            print(f"    CONFIRMED by content: opening as {ext}")
            show_gis(path)
        elif ext in TABLE_EXT:
            print(f"    CONFIRMED by content: opening as {ext}")
            show_table(path, ext)
        else:
            print(f"    no handler for {ext}")
    except Exception as e:
        print(f"    COULD NOT OPEN: {e}")


def fetch_and_open(res, ext, source, label):
    """Download one resource, unzip if needed, then open it."""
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
    except requests.exceptions.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        print(f"    DOWNLOAD FAILED: HTTP {code} ({e})")
        if code == 403:
            print("    NOTE: 403 with a browser-style User-Agent set. "
                  "Server is refusing this request specifically, not a dead link.")
        return
    except Exception as e:
        print(f"    DOWNLOAD FAILED: {type(e).__name__}: {e}")
        return

    # A resource may be a zip regardless of what the URL/format said, so check the
    # real bytes: if it opens as a zip, look inside.
    # An .xlsx/.docx is technically a zip but must be opened as a document, not
    # unpacked. Only treat as an archive if it is not a known Office format.
    is_office = ext in (".xlsx", ".xls", ".docx")
    is_zip = not is_office and (ext == ".zip" or zipfile.is_zipfile(path))
    
    if is_zip:
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                print(f"    zip has {len(names)} files: {names[:8]}")

                # A File Geodatabase is a set of cryptic files (a00000001.gdbtable etc),
                # sometimes inside a Name.gdb/ folder, sometimes flattened at the zip
                # root. Detect it by its signature files, not by a folder name.
                gdb_signature = [n for n in names if n.lower().endswith((".gdbtable", ".gdbtablx"))]
                if gdb_signature:
                    print(f"    CONFIRMED by content: File Geodatabase "
                          f"(signature: {len(gdb_signature)} .gdbtable files)")
                    # GDAL's OpenFileGDB driver opens a directory only if its name ends
                    # in .gdb. Some zips wrap the files in a Name.gdb/ folder; others
                    # (e.g. this SSSI download) flatten them at the root. Normalise both
                    # to a real *.gdb directory before handing to geopandas.
                    sample = gdb_signature[0]
                    gdb_path = os.path.join(tmp, "data.gdb")
                    os.makedirs(gdb_path, exist_ok=True)
                    if "/" in sample:
                        # Files are under a subfolder: extract, then use that folder,
                        # renaming it to end in .gdb if it does not already.
                        folder = sample.split("/")[0]
                        z.extractall(tmp)
                        src = os.path.join(tmp, folder)
                        if folder.lower().endswith(".gdb"):
                            gdb_path = src
                        else:
                            for f in os.listdir(src):
                                os.replace(os.path.join(src, f), os.path.join(gdb_path, f))
                    else:
                        # Files are flat at the zip root: extract each into data.gdb/.
                        for n in names:
                            if n.endswith("/"):
                                continue
                            target = os.path.join(gdb_path, os.path.basename(n))
                            with z.open(n) as srcf, open(target, "wb") as dstf:
                                dstf.write(srcf.read())
                    show_gdb(gdb_path)
                    return

                inner = [n for n in names if n.lower().endswith(GIS_EXT + TABLE_EXT)]
                if not inner:
                    print("    no openable file inside the zip")
                    return
                z.extractall(tmp)
                inner.sort(key=lambda n: 0 if n.lower().endswith(GIS_EXT) else 1)
                path = os.path.join(tmp, inner[0])
                ext  = ext_of(inner[0])
                print(f"    opening : {inner[0]}")
        except Exception as e:
            print(f"    ZIP FAILED: {e}")
            return

    open_file(path, ext)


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
        print("\nNo openable resource. Would classify as Unavailable or Not at all.")
        return

    scored.sort(key=lambda x: x[0])
    best = scored[0]
    fetch_and_open(best[1], best[2], best[3], f"BEST CANDIDATE (priority {best[0]}, {best[3]})")

    # If a GIS resource and a tabular resource both exist, open the tabular one too.
    # This is what catches the NFI and SSSI case, where the CSV is geometry-stripped
    # while only the GIS format carries the polygons.
    if compare and best[0] <= 1:
        tabular = [(r, e, sr) for s, r, e, sr in scored if s == 2]
        if tabular:
            r, e, sr = tabular[0]
            fetch_and_open(r, e, sr, "COMPARISON: tabular resource from the same dataset")


if __name__ == "__main__":
    # Test cases, run one at a time:
    # inspect(CA_SHOW, "942ae48f-ba0c-4e33-bb81-b6da50d9d13d")   # Montreal Ecoterritories (CRS lie)
    # inspect(UK_SHOW, "sites-of-special-scientific-interest-england3")  # SSSI (gdb-in-zip)
    inspect(CA_SHOW, "b00fd09f-ebe1-4b52-9717-6ef9c243d52e")  # BC SEI (image-only KML)