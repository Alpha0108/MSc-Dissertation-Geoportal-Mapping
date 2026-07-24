import requests
SEARCH = "https://data.gov.uk/api/3/action/package_search"
out, start = [], 0
while True:
    res = requests.get(SEARCH, params={"fq":"organization:department-for-environment-food-and-rural-affairs","rows":100,"start":start}, timeout=60).json()["result"]
    out += res["results"]; start += 100
    if start >= res["count"]: break
print(len(out), "DEFRA datasets")
for d in out:
    t = d["title"].lower()
    if any(k in t for k in ["air quality","air pollut","aurn","urban and rural"]):
        print("  ", d["title"], "|", d["name"])