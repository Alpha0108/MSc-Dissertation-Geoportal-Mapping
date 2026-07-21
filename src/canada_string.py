import requests
from collections import Counter
SEARCH = "https://open.canada.ca/data/api/3/action/package_search"
c = Counter(); start = 0
while start < 3000:
    res = requests.get(SEARCH, params={"rows":100,"start":start}, timeout=60).json()["result"]
    for d in res["results"]:
        for x in d.get("resources", []):
            c[(x.get("format","").strip() or "(empty)")] += 1
    start += 100
    if start >= res["count"]: break
print(f"{len(c)} distinct format strings across {sum(c.values())} resources\n")
for f,n in c.most_common(40):
    print(f"{n:6}  {f!r}")