import requests

UK = "https://data.gov.uk/api/3/action/package_show"
CA = "https://open.canada.ca/data/api/3/action/package_show"

uk_ids = [
    "collections/environment/air-quality",
    "15e22b84-a640-4487-8ed8-e46adc753e75",
    "water-quality",
    "Annual_Growing_Degree_Days__GDD__Projections_3103248859857828427",
    "Seasonal_Average_Wind_Speed_Projections_5km_6338184342195159635",
    "Annual_Count_of_Airfrost_Days_1991_2020_-8490919033435856417_NOT_MAPPABLE",
    "annual_count_of_extreme_summer_days_projections_local_authority_v2_7688612826041750170",
    "risk-of-flooding-from-rivers-and-sea-climate-change-1",
    "21e15f12-0df8-4bfc-b763-45226c16a8ac",
    "25dde009-ba7d-40de-8380-c5c3bb32ccdc",
    "9fede91f-5acd-4fd2-9bd8-98153fa3c2ff",
    "environmental-public-registers",
    "13787b9a-26a4-4775-8523-806d13af58fc",
    "aerial-photography",
    "landfill-sites",
    "562c9d56-7c2d-4d42-83bb-578d6e97a517",
    "3fb3c2d7-292c-4e0a-bd5b-d8e4e1fe2947",
    "forest-and-woodlands",
    "non-woodland-trees",
    "sites-of-special-scientific-interest",
]

ca_ids = [
    "1e034481-bf43-4f8f-9f95-b110c45ab7f1",
    "fa10c7d6-2308-4d13-9db6-60686c86646a",
    "78a497c4-cc30-4ca6-8178-6b2b8c73fe2d",
    "0a7619fd-2ffe-44b5-9027-3dfcec0866fd",
    "1b36a356-defd-4813-acea-47bc3abd859b",
    "b6b6d5a6-bded-4b6e-9e8a-17f6e1b538dc",
    "138bb3a5-4821-4531-ba38-0f972f3e905f",
    "a13a2575-5bda-4bfd-a9b1-5bd2dd583f09",
    "df106e11-4cee-425d-bd38-7e51ac674128",
    "957782bf-847c-4644-a757-e383c0057995",
    "123c09b7-4c5b-48d3-9eed-9bb82fc255fb",
    "c7c19fd6-d004-46d1-83cf-cdd687c3588e",
    "97d2f5f1-0c45-445a-987a-7f0f94921de0",
    "b00fd09f-ebe1-4b52-9717-6ef9c243d52e",
    "942ae48f-ba0c-4e33-bb81-b6da50d9d13d",
    "aeab8462-5970-43bb-b3ff-a0e4dc166fac",
    "7e3a8ea0-4106-4b79-8c86-4a907807c145",
    "1b52d557-bc53-44bc-97dd-b4d6301d967a",
    "a221e7a0-4f46-4be7-9c5a-e29de9a3447e",
    "14be6566-5e91-4553-9049-857bcfc0f7ca",
]

def check(endpoint, ids, label):
    print(f"\n=== {label} ===")
    found = 0
    for did in ids:
        try:
            r = requests.get(endpoint, params={"id": did}, timeout=30)
            ok = r.status_code == 200 and r.json().get("success")
            if ok:
                ds = r.json()["result"]
                fmts = sorted({x.get("format","") for x in ds.get("resources",[]) if x.get("format")})
                print(f"FOUND    {did[:45]:45} | {len(ds.get('resources',[])):2} res | {fmts}")
                found += 1
            else:
                print(f"MISSING  {did[:45]:45} | HTTP {r.status_code}")
        except Exception as e:
            print(f"ERROR    {did[:45]:45} | {e}")
    print(f"\n{found} of {len(ids)} found")

check(UK, uk_ids, "UK")
check(CA, ca_ids, "Canada")