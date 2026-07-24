import requests
d = requests.get("https://data.gov.uk/api/3/action/package_show",
                 params={"id":"water-quality-archive"}, timeout=30).json()["result"]
print("license_id:", d.get("license_id"))
print("license_title:", d.get("license_title"))
print("\nextras:")
for e in d.get("extras", []):
    print(f"  {e.get('key')} = {str(e.get('value'))[:120]}")