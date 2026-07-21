import requests
SEARCH = "https://data.gov.uk/api/3/action/package_search"

for q in ["Environmental Public Registers", "public register environmental permits", "landfill site boundaries"]:
    r = requests.get(SEARCH, params={"q": q, "rows": 8}, timeout=30)
    res = r.json()["result"]
    print(f"\n=== {q}  ({res['count']} hits)")
    for d in res["results"]:
        org = (d.get("organization") or {}).get("title","?")
        if "Environment Agency" in org:
            print(f"   {d['title']}")
            print(f"      {d['name']} | {org}")