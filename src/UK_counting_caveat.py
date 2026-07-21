import requests

UK_SHOW = "https://data.gov.uk/api/3/action/package_show"

# audited product : list of CKAN records it maps to (empty = no record)
uk_map = {
    "AURN": ["uk-air-quality-measurements-bulk-data-download"],
    "Salford": ["15e22b84-a640-4487-8ed8-e46adc753e75"],
    "Water Quality Archive": ["water-quality-archive"],
    "Growing Degree Days (UKCP18)": [],
    "Wind Speed (UKCP18)": [],
    "Airfrost (HadUK-Grid)": [],
    "Extreme Summer Days (UKCP18)": [],
    "Flood risk": ["risk-of-flooding-from-rivers-and-sea-climate-change-1"],
    "Storm Overflows": ["event-duration-monitoring-storm-overflows-annual-returns"],
    "Main River Map": ["statutory-main-river-map"],
    "NCERM": ["national-coastal-erosion-risk-mapping-ncerm-national-2024"],
    "Public Registers": [],  # DSP search service, no record
    "LIDAR DTM 1m": ["lidar-composite-digital-terrain-model-dtm-1m"],
    "Aerial Photography": ["vertical-aerial-photography", "oblique-aerial-photography"],
    "Landfill": ["permitted-waste-sites-authorised-landfill-site-boundaries1", "historic-landfill-sites1"],
    "Road Noise": ["road-noise-all-metrics-england-round-4"],
    "Rail Noise": ["rail-noise-all-metrics-england-round-4"],
    "Forest Inventory": ["national-forest-inventory-woodland-england-20202021"],
    "Trees Outside Woodland": ["national-trees-outside-woodland-map"],
    "SSSI": ["sites-of-special-scientific-interest-england3"],
}

audited = len(uk_map)
records = sum(len(v) for v in uk_map.values())
no_record = sum(1 for v in uk_map.values() if not v)
splits = sum(1 for v in uk_map.values() if len(v) > 1)

print("UK:")
print(f"  audited products (as a user sees them): {audited}")
print(f"  distinct CKAN records they map to:      {records}")
print(f"  audited products with NO CKAN record:   {no_record}")
print(f"  audited products split across >1 record:{splits}")
print(f"  ratio records-per-audited-product:      {records/audited:.2f}")

# verify each listed record actually resolves
print("\n  verifying each listed UK record resolves...")
for name, slugs in uk_map.items():
    for s in slugs:
        r = requests.get(UK_SHOW, params={"id": s}, timeout=30)
        ok = r.status_code == 200 and r.json().get("success")
        print(f"    {'OK ' if ok else 'FAIL'} {name}: {s}")