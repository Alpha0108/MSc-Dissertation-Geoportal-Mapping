"""Step 1: prove one ONS Open Geography Portal API query works."""
import requests
import geopandas as gpd
from io import BytesIO

URL = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
       "Local_Authority_Districts_December_2024_Boundaries_UK_BGC/FeatureServer/0/query")

params = {
    "where": "LAD24CD = 'E07000008'",   # Cambridge
    "outFields": "LAD24CD,LAD24NM",
    "returnGeometry": "true",
    "outSR": "4326",
    "f": "geojson",
}

r = requests.get(URL, params=params, timeout=30)
r.raise_for_status()

gdf = gpd.read_file(BytesIO(r.content))
print(gdf[["LAD24CD", "LAD24NM"]])
print("Features:", len(gdf))
print("Centroid (lon, lat):", gdf.geometry.iloc[0].centroid.coords[0])