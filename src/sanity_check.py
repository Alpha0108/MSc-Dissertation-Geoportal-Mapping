import requests
for slug in ["risk-of-flooding-from-rivers-and-sea-climate-change-1",
             "water-quality-archive",
             "15e22b84-a640-4487-8ed8-e46adc753e75"]:
    d = requests.get("https://data.gov.uk/api/3/action/package_show",
                     params={"id":slug}, timeout=30).json()["result"]
    print(f"{d['title'][:45]:45} | id={d.get('license_id','')!r} | title={d.get('license_title','')!r}")