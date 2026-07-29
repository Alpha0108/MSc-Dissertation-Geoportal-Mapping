"""
Run the deterministic classifier over the manual-audit datasets and write a
comparison CSV (manual class vs script class). Reuses the validated logic in
try_one.py without modifying it.

Editorial splits (rows 14, 15) are run as two CKAN records each, then collapsed
back to one PRODUCT for the agreement check (Direct if either record is Direct),
so the comparison is product-to-product against the manual audit.

Off-catalogue rows (no CKAN record) are recorded 'off-catalogue (not run)':
itself a finding, the API cannot reach datasets a human audited.
"""
import csv, time
import requests
import try_one as t

DATASETS = [
    ("UK",  "1",  None,                                                         "Direct"),
    ("UK",  "2",  "15e22b84-a640-4487-8ed8-e46adc753e75",                        "Unavailable"),
    ("UK",  "3",  "8034d47a-ba8a-4978-aca0-bd5d6e870536",                        "Direct"),
    ("UK",  "4",  None,                                                          "Direct"),
    ("UK",  "5",  None,                                                          "Direct"),
    ("UK",  "6",  None,                                                          "Not at all"),
    ("UK",  "7",  None,                                                          "Indirect"),
    ("UK",  "8",  "risk-of-flooding-from-rivers-and-sea-climate-change-1",       "Direct"),
    ("UK",  "9",  "event-duration-monitoring-storm-overflows-annual-returns",    "Direct"),
    ("UK",  "10", "statutory-main-river-map",                                    "Direct"),
    ("UK",  "11", "national-coastal-erosion-risk-mapping-ncerm-national-2024",   "Direct"),
    ("UK",  "12", None,                                                          "Indirect"),
    ("UK",  "13", "lidar-composite-digital-terrain-model-dtm-1m",               "Direct"),
    ("UK",  "14a","vertical-aerial-photography",                                 "Direct"),
    ("UK",  "14b","oblique-aerial-photography",                                  "Direct"),
    ("UK",  "15a","permitted-waste-sites-authorised-landfill-site-boundaries1",  "Direct"),
    ("UK",  "15b","historic-landfill-sites1",                                    "Direct"),
    ("UK",  "16", "road-noise-all-metrics-england-round-4",                     "Direct"),
    ("UK",  "17", "rail-noise-all-metrics-england-round-4",                     "Direct"),
    ("UK",  "18", "national-forest-inventory-england-2023",                     "Direct"),
    ("UK",  "19", "national-trees-outside-woodland-map",                        "Direct"),
    ("UK",  "20", "sites-of-special-scientific-interest-england3",             "Direct"),
    ("CA",  "21", "1e034481-bf43-4f8f-9f95-b110c45ab7f1",                        "Direct"),
    ("CA",  "22", "fa10c7d6-2308-4d13-9db6-60686c86646a",                        "Indirect"),
    ("CA",  "23", "78a497c4-cc30-4ca6-8178-6b2b8c73fe2d",                        "Direct"),
    ("CA",  "24", "0a7619fd-2ffe-44b5-9027-3dfcec0866fd",                        "Indirect"),
    ("CA",  "25", "1b36a356-defd-4813-acea-47bc3abd859b",                        "Indirect"),
    ("CA",  "26", "b6b6d5a6-bded-4b6e-9e8a-17f6e1b538dc",                        "Direct"),
    ("CA",  "27", "138bb3a5-4821-4531-ba38-0f972f3e905f",                        "Not at all"),
    ("CA",  "28", "a13a2575-5bda-4bfd-a9b1-5bd2dd583f09",                        "Direct"),
    ("CA",  "29", "df106e11-4cee-425d-bd38-7e51ac674128",                        "Direct"),
    ("CA",  "30", "957782bf-847c-4644-a757-e383c0057995",                        "Direct"),
    ("CA",  "31", "123c09b7-4c5b-48d3-9eed-9bb82fc255fb",                        "Direct"),
    ("CA",  "32", "c7c19fd6-d004-46d1-83cf-cdd687c3588e",                        "Indirect"),
    ("CA",  "33", "97d2f5f1-0c45-445a-987a-7f0f94921de0",                        "Unavailable"),
    ("CA",  "34", "b00fd09f-ebe1-4b52-9717-6ef9c243d52e",                        "Not at all"),
    ("CA",  "35", "942ae48f-ba0c-4e33-bb81-b6da50d9d13d",                        "Direct"),
    ("CA",  "36", "aeab8462-5970-43bb-b3ff-a0e4dc166fac",                        "Not at all"),
    ("CA",  "37", "7e3a8ea0-4106-4b79-8c86-4a907807c145",                        "Direct"),
    ("CA",  "38", "1b52d557-bc53-44bc-97dd-b4d6301d967a",                        "Indirect"),
    ("CA",  "39", "a221e7a0-4f46-4be7-9c5a-e29de9a3447e",                        "Direct"),
    ("CA",  "40", "14be6566-5e91-4553-9049-857bcfc0f7ca",                        "Direct"),
]

SHOW = {"UK": t.UK_SHOW, "CA": t.CA_SHOW}


def classify_dataset(show_url, dataset_id):
    try:
        r = requests.get(show_url, params={"id": dataset_id}, timeout=30, headers=t.HEADERS)
    except Exception as e:
        return "Unavailable", f"package_show request failed: {type(e).__name__}"
    if r.status_code != 200 or not r.json().get("success"):
        return "Unavailable", f"not resolved (HTTP {r.status_code})"

    ds = r.json()["result"]
    scored = []
    for res in ds.get("resources", []):
        ext, source = t.typed(res)
        s = t.score(res, ext)
        if s != 99:
            scored.append((s, res, ext, source))
    if not scored:
        return "Unavailable", "resolves but no fetchable file resource (services/HTML only, or 0 resources)"

    scored.sort(key=lambda x: x[0])
    s, res, ext, source = scored[0]
    result = t.fetch_and_open(res, ext, source, "runner")
    return t.classify(result)


def base_bucket(cls):
    c = (cls or "").strip().lower()
    if c.startswith("direct"):      return "Direct"
    if c.startswith("indirect"):    return "Indirect"
    if c.startswith("not at all"):  return "Not at all"
    if c.startswith("unavailable"): return "Unavailable"
    return cls


def main():
    import os
    out = "../outputs/classifier_vs_manual.csv"

    raw = []
    for portal, rownum, dsid, manual in DATASETS:
        if dsid is None:
            script_cls, reason = "off-catalogue (not run)", "no CKAN record for the audited product"
        else:
            print(f"[{rownum}] {portal} {dsid[:50]} ...", flush=True)
            script_cls, reason = classify_dataset(SHOW[portal], dsid)
            time.sleep(1)
        raw.append({"portal": portal, "row": rownum, "id": dsid or "",
                    "manual": manual, "script": script_cls, "reason": reason})

    # Collapse editorial splits (14a+14b -> 14, 15a+15b -> 15) to PRODUCT level.
    RANK = {"Direct": 3, "Indirect": 2, "Not at all": 1, "Unavailable": 0}
    def product_key(r): return r["row"].rstrip("ab") if r["row"][-1] in "ab" else r["row"]

    grouped = {}
    for r in raw:
        grouped.setdefault(product_key(r), []).append(r)

    rows = []
    for key, members in grouped.items():
        if len(members) == 1:
            rows.append({**members[0], "row": key})
        else:
            best = max(members, key=lambda m: RANK.get(base_bucket(m["script"]), -1))
            combined = " | ".join(f"{m['row']}:{base_bucket(m['script'])}" for m in members)
            rows.append({"portal": members[0]["portal"], "row": key,
                         "id": " + ".join(m["id"] for m in members),
                         "manual": members[0]["manual"], "script": best["script"],
                         "reason": f"split product, best-of ({combined})"})

    rows.sort(key=lambda r: int(r["row"]))

    out_rows = []
    for r in rows:
        agree = "n/a" if not r["id"] else ("yes" if base_bucket(r["manual"]) == base_bucket(r["script"]) else "NO")
        out_rows.append({"row": r["row"], "portal": r["portal"], "id": r["id"],
                         "manual_class": r["manual"], "script_class": r["script"],
                         "agree": agree, "reason": r["reason"]})

    os.makedirs("../outputs", exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["row","portal","id","manual_class","script_class","agree","reason"])
        w.writeheader()
        w.writerows(out_rows)

    ran = [r for r in out_rows if r["id"]]
    agree = sum(1 for r in ran if r["agree"] == "yes")
    disagree = [r for r in ran if r["agree"] == "NO"]
    print("\n" + "="*60)
    print(f"Products run: {len(ran)}. Agree {agree}, disagree {len(disagree)}.")
    print(f"Off-catalogue (not run): {sum(1 for r in out_rows if not r['id'])}")
    print("\nDISAGREEMENTS:")
    for r in disagree:
        print(f"  row {r['row']}: manual={r['manual_class']} script={r['script_class']}  ({r['reason'][:60]})")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()