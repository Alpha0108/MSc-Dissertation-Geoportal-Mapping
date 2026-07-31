"""
Run the LLM over the retrievable datasets in the validation sample, and save its
answers to a SEPARATE hidden file. Do NOT open that file until you have made your
own manual calls in validation_sample.csv, so your ground truth stays independent.

The LLM can only classify datasets whose data was retrieved. Unavailable rows have
no data to send, so they are skipped (recorded as 'no data').
"""
import csv, time, os
import requests
import try_one as t
import llm_classify as L

SAMPLE = "../outputs/validation_sample.csv"
OUT    = "../outputs/validation_llm_hidden.csv"   # do not open until manual pass is done
UK_SHOW = "https://data.gov.uk/api/3/action/package_show"


def fetch_open(dataset_id):
    """Resolve, pick best resource, fetch, open. Returns (kind, obj) or ('none', None)."""
    try:
        r = requests.get(UK_SHOW, params={"id": dataset_id}, timeout=30, headers=t.HEADERS)
    except Exception:
        return "none", None
    if r.status_code != 200 or not r.json().get("success"):
        return "none", None
    ds = r.json()["result"]
    scored = []
    for res in ds.get("resources", []):
        ext, source = t.typed(res)
        s = t.score(res, ext)
        if s != 99:
            scored.append((s, res, ext, source))
    if not scored:
        return "none", None
    scored.sort(key=lambda x: x[0])
    s, res, ext, source = scored[0]
    result = t.fetch_and_open(res, ext, source, "validation")
    return result["kind"], result["obj"]


def main():
    with open(SAMPLE, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    out_rows = []
    for r in rows:
        dsid = r["id"]
        bucket = r["bucket_auto"]
        # Skip Unavailable: no data to send the LLM.
        if bucket == "Unavailable":
            out_rows.append({"id": dsid, "bucket_auto": bucket,
                             "llm_class": "no data (Unavailable)", "llm_reason": "", "llm_handle": ""})
            continue

        print(f"[{bucket:11}] {dsid[:50]} ...", flush=True)
        kind, obj = fetch_open(dsid)
        if kind in ("table", "gis") and obj is not None:
            llm_class, llm_reason, llm_handle, _ = L.llm_classify(kind, obj)
            time.sleep(4)  # stay under the rate limit
        else:
            llm_class, llm_reason, llm_handle = "no data retrieved", "nothing to send", ""
        out_rows.append({"id": dsid, "bucket_auto": bucket,
                         "llm_class": llm_class, "llm_reason": llm_reason,
                         "llm_handle": llm_handle or ""})
        time.sleep(1)

    os.makedirs("../outputs", exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "bucket_auto", "llm_class", "llm_reason", "llm_handle"])
        w.writeheader()
        w.writerows(out_rows)

    ran = sum(1 for r in out_rows if r["llm_class"] not in
              ("no data (Unavailable)", "no data retrieved"))
    print(f"\nLLM ran on {ran} datasets. Wrote {OUT}")
    print("DO NOT open that file until your manual calls in validation_sample.csv are done.")


if __name__ == "__main__":
    main()