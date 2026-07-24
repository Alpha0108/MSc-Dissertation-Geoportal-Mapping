import requests, time, json
from collections import Counter

URL = "https://data.gov.uk/api/3/action/package_search"
c = Counter()
start = 0
total = None

while True:
    ok = False
    for attempt in range(5):
        try:
            res = requests.get(URL, params={"rows":100,"start":start}, timeout=60).json()["result"]
            ok = True
            break
        except Exception as e:
            wait = 5 * (attempt + 1)
            print(f"   retry {attempt+1}/5 at start={start}, waiting {wait}s")
            time.sleep(wait)
    if not ok:
        print(f"\nGAVE UP at start={start}. Partial result below.")
        break

    if total is None:
        total = res["count"]
        print(f"{total} datasets to scan")

    for d in res["results"]:
        lid  = (d.get("license_id") or "").strip() or "(empty)"
        lt   = (d.get("license_title") or "").strip() or "(empty)"
        lurl = (d.get("license_url") or "").strip() or "(none)"
        c[(lid, lt, lurl)] += 1

    start += 100
    if start % 2000 == 0:
        print(f"   scanned {min(start,total)} of {total}  ({len(c)} licence types)")
        with open("outputs/uk_licences_partial.json","w") as f:
            json.dump({f"{k[0]}||{k[1]}||{k[2]}": v for k,v in c.items()}, f, indent=2)

    time.sleep(0.4)
    if start >= total:
        break

scanned = sum(c.values())
print("\n" + "="*78)
print(f"UK: {scanned} datasets scanned of {total}, {len(c)} distinct licence values")
print("="*78)
for (lid, lt, lurl), n in c.most_common():
    print(f"\n{n:6}  ({100*n/scanned:5.1f}%)")
    print(f"        license_id    : {lid}")
    print(f"        license_title : {lt}")
    print(f"        license_url   : {lurl}")

with open("outputs/uk_licences.json","w") as f:
    json.dump({f"{k[0]}||{k[1]}||{k[2]}": v for k,v in c.items()}, f, indent=2)
print("\nSaved to outputs/uk_licences.json")