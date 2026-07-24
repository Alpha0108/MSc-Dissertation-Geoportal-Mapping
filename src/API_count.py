import requests
r = requests.get("https://data.gov.uk/api/3/action/package_search", params={"rows": 0}, timeout=30)
print(r.json()["result"]["count"], "datasets on data.gov.uk")

r = requests.get("https://open.canada.ca/data/api/3/action/package_search", params={"rows": 0}, timeout=30)
print(r.json()["result"]["count"], "datasets on open.canada.ca")