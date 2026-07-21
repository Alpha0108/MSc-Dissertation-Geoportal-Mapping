import requests
SHOW = "https://data.gov.uk/api/3/action/package_show"
for slug in ["vertical-aerial-photography", "oblique-aerial-photography"]:
    r = requests.get(SHOW, params={"id": slug}, timeout=30)
    if not r.json().get("success"):
        print(slug, "-> not found"); continue
    ds = r.json()["result"]
    print(f"\n=== {ds['title']}  (slug={ds['name']})")
    print(f"    org: {(ds.get('organization') or {}).get('title','?')}")
    print(f"    notes: {(ds.get('notes') or '')[:180]}")
    for x in ds.get("resources", []):
        print(f"    - {(x.get('name') or '(unnamed)')[:55]} [{x.get('format','') or '?'}]")