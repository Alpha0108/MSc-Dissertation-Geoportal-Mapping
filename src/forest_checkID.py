import requests
r = requests.get("https://data.gov.uk/api/3/action/package_search", params={"q":"National Forest Inventory England 2023","rows":8}, timeout=30)
for d in r.json()["result"]["results"]:
    print(d["title"], "|", d["name"], "|", (d.get("organization") or {}).get("title"))