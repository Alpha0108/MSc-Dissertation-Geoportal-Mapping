import requests, time
from collections import Counter

URL = "https://data.gov.uk/api/3/action/package_search"
c = Counter()
start, total = 0, None

while True:
    try:
        res = requests.get(URL, params={"rows":100,"start":start}, timeout=60).json()["result"]
    except Exception:
        time.sleep(10); continue
    if total is None:
        total = res["count"]; print(f"{total} datasets")
    for d in res["results"]:
        keys = {e.get("key","") for e in d.get("extras", [])}
        c["total"] += 1
        if d.get("license_id"): c["standard licence field populated"] += 1
        if "licence" in keys: c["licence in extras"] += 1
        if any(k.startswith("bbox-") for k in keys): c["bounding box in extras"] += 1
        if "spatial" in keys: c["spatial geometry in extras"] += 1
        if "spatial-reference-system" in keys: c["CRS in extras"] += 1
        if "UKLP" in keys: c["UKLP harvested record"] += 1
    start += 100
    if start % 5000 == 0: print(f"   {min(start,total)} of {total}")
    time.sleep(0.4)
    if start >= total: break

print()
for k, v in c.most_common():
    print(f"{v:6}  ({100*v/c['total']:5.1f}%)  {k}")