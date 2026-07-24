import requests
from datetime import datetime
SEARCH = "https://data.gov.uk/api/3/action/package_search"

def age(org):
    out, start = [], 0
    while True:
        res = requests.get(SEARCH, params={"fq":f"organization:{org}","rows":100,"start":start}, timeout=60).json()["result"]
        out += res["results"]; start += 100
        if start >= res["count"]: break
    years = []
    for d in out:
        m = d.get("metadata_modified")
        if m:
            years.append(int(m[:4]))
    from collections import Counter
    c = Counter(years)
    print(f"\n{org}: {len(out)} datasets")
    for y in sorted(c):
        print(f"   {y}: {c[y]}")

for o in ["department-for-environment-food-and-rural-affairs","environment-agency","met-office"]:
    age(o)