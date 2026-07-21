import requests

SEARCH = "https://data.gov.uk/api/3/action/package_search"

titles = [
    "air quality monitoring",
    "water quality archive",
    "growing degree days",
    "seasonal average wind speed",
    "airfrost",
    "extreme summer days",
    "storm overflow annual returns",
    "statutory main river map",
    "national coastal erosion risk mapping",
    "environmental public registers",
    "LIDAR composite digital terrain model",
    "aerial photography",
    "road noise England round 4",
    "rail noise England round 4",
    "national forest inventory woodland",
    "trees outside woodland",
]

for t in titles:
    r = requests.get(SEARCH, params={"q": t, "rows": 3}, timeout=30)
    res = r.json()["result"]
    print(f"\n--- {t}  ({res['count']} hits)")
    for ds in res["results"]:
        fmts = sorted({x.get("format","") for x in ds.get("resources",[]) if x.get("format")})
        print(f"    {ds['title'][:65]}")
        print(f"       {ds['name']}  | {fmts}")