import requests
import time

UK_SHOW   = "https://data.gov.uk/api/3/action/package_show"
UK_SEARCH = "https://data.gov.uk/api/3/action/package_search"
CA_SHOW   = "https://open.canada.ca/data/api/3/action/package_show"

# UK: exact workbook title, and the known identifier.
# slug given  -> look up directly (reliable)
# None        -> no CKAN record exists (finding); we still search to show what's there
UK = [
    ("Air quality - air pollution monitoring data (DEFRA AURN)",                                   "uk-air-quality-measurements-bulk-data-download"),
    ("Air quality Monitoring Stations (Salford City Council)",                                     "15e22b84-a640-4487-8ed8-e46adc753e75"),
    ("Water Quality Archive (Environment Agency)",                                                 "water-quality-archive"),
    ("Annual Growing Degree Days (GDD) Projections (UKCP18, Met Office)",                          None),
    ("Seasonal Average Wind Speed Projections (5km) (UKCP18, Met Office)",                         None),
    ("Annual Count of Airfrost Days 1991-2020 (UKCP, Met Office)",                                 "regional-climate-values-for-airfrost"),
    ("Annual Count of Extreme Summer Days - Projections (Local Authority) v2 (UKCP18, Met Office)", None),
    ("Risk of Flooding from Rivers and Sea, Climate Change 1 (Environment Agency)",                "risk-of-flooding-from-rivers-and-sea-climate-change-1"),
    ("Event Duration Monitoring, Storm Overflows, Annual Returns (Environment Agency)",            "event-duration-monitoring-storm-overflows-annual-returns"),
    ("Statutory Main River Map (Environment Agency)",                                              "statutory-main-river-map"),
    ("National Coastal Erosion Risk Mapping (NCERM) National 2024 (Environment Agency)",           "national-coastal-erosion-risk-mapping-ncerm-national-2024"),
    ("Environmental Public Registers (Environment Agency)",                                        "environmental-permits-public-register"),
    ("LIDAR Composite Digital Terrain Model (DTM) 1m (Environment Agency, 2022)",                  "lidar-composite-digital-terrain-model-dtm-1m"),
    ("Aerial Photography, Oblique & Vertical (Environment Agency)",                                None),
    ("Landfill Sites, Authorised & Historic (Environment Agency)",                                 "permitted-waste-sites-authorised-landfill-site-boundaries1"),
    ("Road Noise, All Metrics, England Round 4 (Defra)",                                           "road-noise-all-metrics-england-round-4"),
    ("Rail Noise, All Metrics, England Round 4 (Defra)",                                           "rail-noise-all-metrics-england-round-4"),
    ("National Forest Inventory Woodland Map, England (Forestry Commission)",                      "national-forest-inventory-woodland-england-20202021"),
    ("Trees Outside Woodland Map, England (Forestry Commission / Defra NCEA)",                     "national-trees-outside-woodland-map"),
    ("Sites of Special Scientific Interest, England (Natural England)",                            "sites-of-special-scientific-interest-england3"),
]

CA = [
    ("Horned Grebes migratory connectivity: light-level geolocation and stable isotopes (ECCC)", "1e034481-bf43-4f8f-9f95-b110c45ab7f1"),
    ("Canadian Homogenized Surface Air Temperatures, Version 3.1 (CanHomT V3.1) (Environment and Climate Change Canada)", "fa10c7d6-2308-4d13-9db6-60686c86646a"),
    ("Butternut tree release experiment (Natural Resources Canada, Canadian Forest Service)", "78a497c4-cc30-4ca6-8178-6b2b8c73fe2d"),
    ("EnerGuide Rating System Open Data (Natural Resources Canada)", "0a7619fd-2ffe-44b5-9027-3dfcec0866fd"),
    ("National Air Pollution Surveillance (NAPS) Program (Environment and Climate Change Canada)", "1b36a356-defd-4813-acea-47bc3abd859b"),
    ("Water quality in Canadian rivers, water quality at monitoring sites (CESI, Environment and Climate Change Canada)", "b6b6d5a6-bded-4b6e-9e8a-17f6e1b538dc"),
    ("Assessing the toxicity of perfluorooctanoic acid (PFOA) to Hyalella azteca and Fathead minnow (ECCC)", "138bb3a5-4821-4531-ba38-0f972f3e905f"),
    ("Canada Flood Map Inventory (CFM) (Natural Resources Canada)", "a13a2575-5bda-4bfd-a9b1-5bd2dd583f09"),
    ("Archived, Flood Susceptibility Index (FSI) (Natural Resources Canada)", "df106e11-4cee-425d-bd38-7e51ac674128"),
    ("High Resolution Digital Elevation Model (HRDEM), CanElevation Series (Natural Resources Canada)", "957782bf-847c-4644-a757-e383c0057995"),
    ("High noise sector, Trois-Rivières (Government and Municipalities of Québec)", "123c09b7-4c5b-48d3-9eed-9bb82fc255fb"),
    ("Ontario Landfills (Government of Ontario)", "c7c19fd6-d004-46d1-83cf-cdd687c3588e"),
    ("Mapping of stress areas related to coastal erosion and land movements (Government and Municipalities of Québec, Ministère de la Sécurité intérieure)", "97d2f5f1-0c45-445a-987a-7f0f94921de0"),
    ("Sensitive Ecosystems Inventory (SEI) Detailed Polygons with Short Attribute Table Spatial View (Government of British Columbia)", "b00fd09f-ebe1-4b52-9717-6ef9c243d52e"),
    ("Ecoterritories of the Montreal agglomeration (Government and Municipalities of Québec / Ville de Montréal)", "942ae48f-ba0c-4e33-bb81-b6da50d9d13d"),
    ("Yukon state of the environment reports (Government of Yukon)", "aeab8462-5970-43bb-b3ff-a0e4dc166fac"),
    ("Critical Habitat of Aquatic Species at Risk (Government of Alberta, Environment and Parks)", "7e3a8ea0-4106-4b79-8c86-4a907807c145"),
    ("Coastal Species at Risk, Prince Edward Island (Parks Canada)", "1b52d557-bc53-44bc-97dd-b4d6301d967a"),
    ("Historical wildfire data: 2006 to 2025 (Government of Alberta, Forestry and Parks)", "a221e7a0-4f46-4be7-9c5a-e29de9a3447e"),
    ("Waterfront course / Parcours riverain (Ville de Montréal, via Government and Municipalities of Québec)", "14be6566-5e91-4553-9049-857bcfc0f7ca"),
]

def fmts_of(ds):
    return sorted({x.get("format","").strip() for x in ds.get("resources",[]) if x.get("format","").strip()})

print("#"*78)
print("# UK  (data.gov.uk)")
print("#"*78)
uk_found = uk_nockan = 0
for title, slug in UK:
    print(f"\nAUDITED: {title}")
    if slug is None:
        print("  NO CKAN RECORD (hosted off-catalogue, e.g. Met Office Hub Feature Service)")
        uk_nockan += 1
        continue
    try:
        r = requests.get(UK_SHOW, params={"id": slug}, timeout=30)
        if r.status_code == 200 and r.json().get("success"):
            ds = r.json()["result"]
            uk_found += 1
            f = fmts_of(ds)
            print(f"  FOUND: {ds['title']}")
            print(f"         slug={ds['name']} | org={(ds.get('organization') or {}).get('title','?')}")
            print(f"         {len(ds.get('resources',[]))} resources | formats: {f if f else 'NONE DECLARED'}")
        else:
            print(f"  UNRESOLVED (HTTP {r.status_code}) for slug {slug}")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(0.3)

print("\n"+"#"*78)
print("# CANADA  (open.canada.ca, by Record ID)")
print("#"*78)
ca_found = 0
for title, rid in CA:
    print(f"\nAUDITED: {title}")
    try:
        r = requests.get(CA_SHOW, params={"id": rid}, timeout=30)
        if r.status_code == 200 and r.json().get("success"):
            ds = r.json()["result"]
            ca_found += 1
            f = fmts_of(ds)
            print(f"  FOUND: {ds['title']}")
            print(f"         {len(ds.get('resources',[]))} resources | formats: {f if f else 'NONE DECLARED'}")
        else:
            print(f"  NOT FOUND (HTTP {r.status_code})")
    except Exception as e:
        print(f"  ERROR: {e}")
    time.sleep(0.3)

print("\n"+"="*78)
print(f"UK:     {uk_found} resolved, {uk_nockan} with no CKAN record, out of 20")
print(f"CANADA: {ca_found} resolved out of 20")