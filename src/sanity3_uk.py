import requests, time
URL = "https://data.gov.uk/api/3/action/package_search"
n_total = n_either = n_neither = n_restricted = 0
RESTRICTED = {"other-nc", "other-closed", "cc-nc"}
start, total = 0, None
while True:
    try:
        res = requests.get(URL, params={"rows":100,"start":start}, timeout=60).json()["result"]
    except Exception:
        time.sleep(10); continue
    if total is None: total = res["count"]
    for d in res["results"]:
        n_total += 1
        lid = (d.get("license_id") or "").strip()
        extras = {e.get("key",""): e.get("value","") for e in d.get("extras", [])}
        ext_lic = extras.get("licence") or extras.get("license")
        if lid in RESTRICTED:
            n_restricted += 1
        elif lid or ext_lic:
            n_either += 1
        else:
            n_neither += 1
    start += 100
    if start % 10000 == 0: print(f"   {start} of {total}")
    time.sleep(0.4)
    if start >= total: break
print(f"\ntotal:                       {n_total}")
print(f"licence in standard OR extras: {n_either}  ({100*n_either/n_total:.1f}%)")
print(f"explicitly restricted:         {n_restricted}  ({100*n_restricted/n_total:.1f}%)")
print(f"no licence anywhere:           {n_neither}  ({100*n_neither/n_total:.1f}%)")