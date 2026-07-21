import requests
SHOW = "https://data.gov.uk/api/3/action/package_show"
r = requests.get(SHOW, params={"id": "regional-climate-values-for-airfrost"}, timeout=30)
d = r.json()["result"]
print("TITLE:", d["title"])
print("ORG:  ", (d.get("organization") or {}).get("title"))
print("NOTES:", (d.get("notes") or "")[:400])
print("RESOURCES:")
for x in d.get("resources", []):
    print("  -", (x.get("name") or "?")[:60], "|", x.get("format",""))