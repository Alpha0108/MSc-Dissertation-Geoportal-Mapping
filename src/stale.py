import requests
SEARCH = "https://data.gov.uk/api/3/action/package_search"

def scan(org):
    out, start = [], 0
    while True:
        res = requests.get(SEARCH, params={"fq":f"organization:{org}","rows":100,"start":start}, timeout=60).json()["result"]
        out += res["results"]; start += 100
        if start >= res["count"]: break
    markers = ["retired","superseded","no longer","archived","discontinued","replaced by","has been withdrawn"]
    stale = [d for d in out if any(m in (d.get("notes") or "").lower() for m in markers)]
    print(f"\n{org}: {len(out)} datasets, {len(stale)} carry a retirement or supersession marker ({100*len(stale)//len(out)}%)")
    for d in stale[:15]:
        print("   ", d["title"][:70])

for o in ["department-for-environment-food-and-rural-affairs","environment-agency","met-office"]:
    scan(o)