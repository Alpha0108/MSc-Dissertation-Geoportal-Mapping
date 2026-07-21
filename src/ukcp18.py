import requests
SEARCH = "https://data.gov.uk/api/3/action/package_search"
for q in ['"growing degree days" projections', '"seasonal average wind speed"', '"extreme summer days"']:
    r = requests.get(SEARCH, params={"q": q, "rows": 10}, timeout=30)
    res = r.json()["result"]
    print(f"\n=== {q}  ({res['count']} hits)")
    for d in res["results"]:
        t = d["title"]
        if "ukcp18" in t.lower() or "ukcp18" in d["name"].lower():
            print("   UKCP18 FOUND:", t, "|", (d.get("organization") or {}).get("title"))
    print("   (no UKCP18 in top hits)" )