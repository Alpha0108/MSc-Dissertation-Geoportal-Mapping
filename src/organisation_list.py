import requests
r = requests.get("https://data.gov.uk/api/3/action/organization_list", timeout=60)
names = r.json()["result"]
print(len(names), "organisations")
for n in names:
    if any(k in n.lower() for k in ["defra", "environment", "food", "rural", "met"]):
        print("  ", n)