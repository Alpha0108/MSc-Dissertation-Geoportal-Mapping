import requests
SEARCH = "https://data.gov.uk/api/3/action/package_search"
def count(org):
    out, start = [], 0
    while True:
        res = requests.get(SEARCH, params={"fq": f"organization:{org}", "rows":100, "start":start}, timeout=60).json()["result"]
        out += res["results"]; start += 100
        if start >= res["count"]: break
    n_fmt = sum(1 for d in out if any(x.get("format","").strip() for x in d.get("resources",[])))
    print(f"{org}: {n_fmt} of {len(out)} declare a format ({100*n_fmt//len(out)}%)")
for o in ["department-for-environment-food-and-rural-affairs","environment-agency","met-office"]:
    count(o)