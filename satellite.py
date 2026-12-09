"""Satellite flood detection for FloodLens.
NDWI = (Green - NIR) / (Green + NIR). Water has high NDWI.
Needs real Sentinel-2 .tif files (green + NIR bands) to run on real data;
without them, load_sample_facts() returns the verified sample facts in
data/flood_facts.json so the demo works on localhost with no download.
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))


def load_sample_facts():
    with open(os.path.join(BASE, "data", "flood_facts.json"), encoding="utf-8") as f:
        return json.load(f)["satellite"]


def compute_ndwi(green_path, nir_path):
    """Return a flood mask as a numpy array (True = water). Requires rasterio + numpy."""
    import numpy as np
    import rasterio
    with rasterio.open(green_path) as g, rasterio.open(nir_path) as n:
        green = g.read(1).astype("float32")
        nir = n.read(1).astype("float32")
    ndwi = (green - nir) / (green + nir + 1e-6)
    return ndwi > 0.2  # standard water threshold; tune per scene


def flooded_area_km2(mask, pixel_size_m=10):
    """Count water pixels and convert to km2. Sentinel-2 pixels are 10 m."""
    import numpy as np
    return float(np.sum(mask)) * (pixel_size_m ** 2) / 1_000_000


if __name__ == "__main__":
    for f in load_sample_facts():
        print(f"{f['district']}: {f['flooded_area_km2']} km2 flooded, +{f['increase_pct']}%")
