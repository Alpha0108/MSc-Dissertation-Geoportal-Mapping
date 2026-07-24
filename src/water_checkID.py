import requests
r = requests.get("https://environment.data.gov.uk/api/3/action/package_show",
                 params={"id":"8034d47a-ba8a-4978-aca0-bd5d6e870536"}, timeout=30)
print(r.status_code, r.text[:300])