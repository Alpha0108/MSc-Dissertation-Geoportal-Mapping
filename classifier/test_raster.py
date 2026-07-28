import numpy as np
import rasterio
from rasterio.transform import from_bounds
from try_one import show_raster

# Write a tiny georeferenced GeoTIFF: 10x10, EPSG:4326, over a known extent
path = "test.tif"
data = np.arange(100, dtype="uint8").reshape(10, 10)
transform = from_bounds(-74.0, 45.4, -73.5, 45.7, 10, 10)  # Montreal-ish box
with rasterio.open(path, "w", driver="GTiff", height=10, width=10,
                   count=1, dtype="uint8", crs="EPSG:4326", transform=transform) as dst:
    dst.write(data, 1)

print("Opening the test raster through show_raster():")
show_raster(path)