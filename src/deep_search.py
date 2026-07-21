import requests

SEARCH = "https://data.gov.uk/api/3/action/package_search"

queries = [
    "automatic urban rural network",
    "AURN",
    "DEFRA air quality monitoring network",
    "UKCP18",
    "UK climate projections 2018",
    "growing degree days projections",
    "seasonal average wind speed projections",
    "extreme summer days local authority",
]

for q in queries:
    r = requests.get(SEARCH, params={"q": q, "rows": 5}, timeout=30)
    res = r.json()["result"]
    print(f"\n=== {q}   ({res['count']} hits)")
    if res["count"] == 0:
        print("    nothing")
        continue
    for ds in res["results"]:
        fmts = sorted({x.get("format","").strip() for x in ds.get("resources",[]) if x.get("format","").strip()})
        org = (ds.get("organization") or {}).get("title", "?")
        print(f"    {ds['title'][:60]}")
        print(f"       {ds['name']}")
        print(f"       org: {org[:40]} | {fmts}")