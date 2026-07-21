import requests

for org in ["department-for-environment-food-rural-affairs", "met-office"]:
    r = requests.get("https://data.gov.uk/api/3/action/organization_show",
                     params={"id": org, "include_datasets": True, "rows": 1000},
                     timeout=60)
    if not r.json().get("success"):
        print(f"\n{org}: NOT FOUND (check the org slug)")
        continue
    res = r.json()["result"]
    pkgs = res.get("packages", [])
    print(f"\n=== {res['title']} | {res['package_count']} datasets, {len(pkgs)} returned")
    for ds in pkgs:
        t = ds["title"].lower()
        if any(k in t for k in ["air", "aurn", "pollut", "ukcp"]):
            print("   ", ds["title"][:70], "|", ds["name"])