import requests
CA_SHOW = "https://open.canada.ca/data/api/3/action/package_show"

ca_ids = [
    "1e034481-bf43-4f8f-9f95-b110c45ab7f1","fa10c7d6-2308-4d13-9db6-60686c86646a",
    "78a497c4-cc30-4ca6-8178-6b2b8c73fe2d","0a7619fd-2ffe-44b5-9027-3dfcec0866fd",
    "1b36a356-defd-4813-acea-47bc3abd859b","b6b6d5a6-bded-4b6e-9e8a-17f6e1b538dc",
    "138bb3a5-4821-4531-ba38-0f972f3e905f","a13a2575-5bda-4bfd-a9b1-5bd2dd583f09",
    "df106e11-4cee-425d-bd38-7e51ac674128","957782bf-847c-4644-a757-e383c0057995",
    "123c09b7-4c5b-48d3-9eed-9bb82fc255fb","c7c19fd6-d004-46d1-83cf-cdd687c3588e",
    "97d2f5f1-0c45-445a-987a-7f0f94921de0","b00fd09f-ebe1-4b52-9717-6ef9c243d52e",
    "942ae48f-ba0c-4e33-bb81-b6da50d9d13d","aeab8462-5970-43bb-b3ff-a0e4dc166fac",
    "7e3a8ea0-4106-4b79-8c86-4a907807c145","1b52d557-bc53-44bc-97dd-b4d6301d967a",
    "a221e7a0-4f46-4be7-9c5a-e29de9a3447e","14be6566-5e91-4553-9049-857bcfc0f7ca",
]

found = 0
for rid in ca_ids:
    r = requests.get(CA_SHOW, params={"id": rid}, timeout=30)
    if r.status_code == 200 and r.json().get("success"):
        found += 1

print("CANADA:")
print(f"  audited products (as a user sees them): {len(ca_ids)}")
print(f"  distinct CKAN records they map to:      {found}")
print(f"  audited products with NO CKAN record:   {len(ca_ids)-found}")
print(f"  ratio records-per-audited-product:      {found/len(ca_ids):.2f}")