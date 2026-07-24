import requests, time

UK_SHOW = "https://data.gov.uk/api/3/action/package_show"
CA_SHOW = "https://open.canada.ca/data/api/3/action/package_show"

UK = [
    ("Air quality - air pollution monitoring data (DEFRA AURN)", None),
    ("Air quality Monitoring Stations (Salford City Council)", "15e22b84-a640-4487-8ed8-e46adc753e75"),
    ("Water Quality Archive (Environment Agency)", "water-quality-archive"),
    ("Annual Growing Degree Days (GDD) Projections (UKCP18, Met Office)", None),
    ("Seasonal Average Wind Speed Projections (5km) (UKCP18, Met Office)", None),
    ("Annual Count of Airfrost Days 1991-2020 (HadUK-Grid, Met Office)", None),
    ("Annual Count of Extreme Summer Days - Projections (Local Authority) v2 (UKCP18, Met Office)", None),
    ("Risk of Flooding from Rivers and Sea, Climate Change 1", "risk-of-flooding-from-rivers-and-sea-climate-change-1"),
    ("Event Duration Monitoring, Storm Overflows, Annual Returns", "event-duration-monitoring-storm-overflows-annual-returns"),
    ("Statutory Main River Map", "statutory-main-river-map"),
    ("National Coastal Erosion Risk Mapping (NCERM) National 2024", "national-coastal-erosion-risk-mapping-ncerm-national-2024"),
    ("Environmental Public Registers (DSP search service)", None),
    ("LIDAR Composite Digital Terrain Model (DTM) 1m", "lidar-composite-digital-terrain-model-dtm-1m"),
    ("Aerial Photography, Vertical", "vertical-aerial-photography"),
    ("Aerial Photography, Oblique", "oblique-aerial-photography"),
    ("Landfill Sites, Authorised", "permitted-waste-sites-authorised-landfill-site-boundaries1"),
    ("Landfill Sites, Historic", "historic-landfill-sites1"),
    ("Road Noise, All Metrics, England Round 4", "road-noise-all-metrics-england-round-4"),
    ("Rail Noise, All Metrics, England Round 4", "rail-noise-all-metrics-england-round-4"),
    ("National Forest Inventory England 2023", "national-forest-inventory-england-2023"),
    ("Trees Outside Woodland Map, England", "national-trees-outside-woodland-map"),
    ("Sites of Special Scientific Interest, England", "sites-of-special-scientific-interest-england3"),
]

CA = [
    ("Horned Grebes migratory connectivity", "1e034481-bf43-4f8f-9f95-b110c45ab7f1"),
    ("Canadian Homogenized Surface Air Temperatures V3.1", "fa10c7d6-2308-4d13-9db6-60686c86646a"),
    ("Butternut tree release experiment", "78a497c4-cc30-4ca6-8178-6b2b8c73fe2d"),
    ("EnerGuide Rating System Open Data", "0a7619fd-2ffe-44b5-9027-3dfcec0866fd"),
    ("National Air Pollution Surveillance (NAPS)", "1b36a356-defd-4813-acea-47bc3abd859b"),
    ("Water quality in Canadian rivers (CESI)", "b6b6d5a6-bded-4b6e-9e8a-17f6e1b538dc"),
    ("PFOA toxicity to Hyalella azteca and Fathead minnow", "138bb3a5-4821-4531-ba38-0f972f3e905f"),
    ("Canada Flood Map Inventory (CFM)", "a13a2575-5bda-4bfd-a9b1-5bd2dd583f09"),
    ("Archived, Flood Susceptibility Index (FSI)", "df106e11-4cee-425d-bd38-7e51ac674128"),
    ("High Resolution Digital Elevation Model (HRDEM)", "957782bf-847c-4644-a757-e383c0057995"),
    ("High noise sector, Trois-Rivieres", "123c09b7-4c5b-48d3-9eed-9bb82fc255fb"),
    ("Ontario Landfills", "c7c19fd6-d004-46d1-83cf-cdd687c3588e"),
    ("Mapping of stress areas, coastal erosion and land movements", "97d2f5f1-0c45-445a-987a-7f0f94921de0"),
    ("Sensitive Ecosystems Inventory (SEI) Detailed Polygons", "b00fd09f-ebe1-4b52-9717-6ef9c243d52e"),
    ("Ecoterritories of the Montreal agglomeration", "942ae48f-ba0c-4e33-bb81-b6da50d9d13d"),
    ("Yukon state of the environment reports", "aeab8462-5970-43bb-b3ff-a0e4dc166fac"),
    ("Critical Habitat of Aquatic Species at Risk", "7e3a8ea0-4106-4b79-8c86-4a907807c145"),
    ("Coastal Species at Risk, Prince Edward Island", "1b52d557-bc53-44bc-97dd-b4d6301d967a"),
    ("Historical wildfire data 2006 to 2025", "a221e7a0-4f46-4be7-9c5a-e29de9a3447e"),
    ("Waterfront course / Parcours riverain", "14be6566-5e91-4553-9049-857bcfc0f7ca"),
]

SPATIAL_KEYS = ("bbox-", "spatial", "spatial-reference-system")

def inspect(label, show_url, ident):
    if ident is None:
        print(f"\n{label}")
        print("   NO CKAN RECORD (off-catalogue)")
        return
    try:
        r = requests.get(show_url, params={"id": ident}, timeout=30)
        if r.status_code != 200 or not r.json().get("success"):
            print(f"\n{label}\n   UNRESOLVED (HTTP {r.status_code})")
            return
        d = r.json()["result"]
        extras = {e.get("key",""): e.get("value","") for e in d.get("extras", [])}
        lic_std = d.get("license_id") or "(empty)"
        lic_ttl = d.get("license_title") or "(empty)"
        lic_ext = extras.get("licence") or extras.get("license") or "(none)"
        spatial = sorted(k for k in extras if k.startswith(SPATIAL_KEYS))
        print(f"\n{label}")
        print(f"   license_id       : {lic_std}")
        print(f"   license_title    : {lic_ttl}")
        print(f"   licence in extras: {str(lic_ext)[:70]}")
        print(f"   spatial extras   : {spatial if spatial else 'none'}")
        if "spatial-reference-system" in extras:
            print(f"   CRS              : {extras['spatial-reference-system']}")
        print(f"   total extras keys: {len(extras)}")
    except Exception as e:
        print(f"\n{label}\n   ERROR: {e}")
    time.sleep(0.3)

print("#"*78); print("# UK"); print("#"*78)
for label, ident in UK:
    inspect(label, UK_SHOW, ident)

print("\n" + "#"*78); print("# CANADA"); print("#"*78)
for label, ident in CA:
    inspect(label, CA_SHOW, ident)