"""
Three-way comparison over the 40 audited datasets:
  manual (ground truth) vs deterministic (rule-based) vs LLM (Gemini).

For each retrievable dataset the pipeline fetches and opens the data ONCE, then:
  - the deterministic classifier judges it (try_one logic),
  - the SAME opened data is sent to the LLM (llm_classify), which is blind to
    both the manual and deterministic calls.

Datasets with no retrievable data (Unavailable / off-catalogue) get no LLM call,
because the LLM must receive actual data; this is recorded honestly.

Writes outputs/three_way_comparison.csv.
"""
import csv, time
import requests
import try_one as t
import llm_classify as L

# reuse the exact dataset list from run_all (portal, row, id, manual_class)
from run_all import DATASETS, SHOW, base_bucket


def fetch_open(show_url, dataset_id):
    """Resolve, pick best resource, fetch, open. Returns (det_class, det_reason, kind, obj)."""
    try:
        r = requests.get(show_url, params={"id": dataset_id}, timeout=30, headers=t.HEADERS)
    except Exception as e:
        return "Unavailable", f"package_show failed: {type(e).__name__}", "none", None
    if r.status_code != 200 or not r.json().get("success"):
        return "Unavailable", f"not resolved (HTTP {r.status_code})", "none", None

    ds = r.json()["result"]
    scored = []
    for res in ds.get("resources", []):
        ext, source = t.typed(res)
        s = t.score(res, ext)
        if s != 99:
            scored.append((s, res, ext, source))
    if not scored:
        return "Unavailable", "no fetchable file resource (services/HTML only)", "none", None

    scored.sort(key=lambda x: x[0])
    s, res, ext, source = scored[0]
    result = t.fetch_and_open(res, ext, source, "3way")
    det_class, det_reason = t.classify(result)
    return det_class, det_reason, result["kind"], result["obj"]


def main():
    import os
    rows = []
    for portal, rownum, dsid, manual in DATASETS:
        if dsid is None:
            rows.append({"row": rownum, "portal": portal, "id": "",
                         "manual": manual, "det": "off-catalogue (not run)",
                         "llm": "no data (off-catalogue)", "llm_reason": "",
                         "llm_handle": ""})
            continue

        print(f"[{rownum}] {portal} {dsid[:45]} ...", flush=True)
        det_class, det_reason, kind, obj = fetch_open(SHOW[portal], dsid)

        if kind in ("table", "gis") and obj is not None:
            llm_class, llm_reason, llm_handle, _ = L.llm_classify(kind, obj)
            time.sleep(4)  # 15 RPM on flash-lite -> stay well under
        else:
            llm_class, llm_reason, llm_handle = "no data retrieved", "nothing to send the LLM", ""

        rows.append({"row": rownum, "portal": portal, "id": dsid,
                     "manual": manual, "det": det_class,
                     "llm": llm_class, "llm_reason": llm_reason, "llm_handle": llm_handle or ""})
        time.sleep(1)

    # agreement columns (bucket-normalised), only where the LLM actually ran
    for r in rows:
        mb = base_bucket(r["manual"])
        db = base_bucket(r["det"])
        lb = base_bucket(r["llm"])
        r["det_vs_manual"] = "" if not r["id"] else ("yes" if mb == db else "NO")
        ran_llm = r["llm"] not in ("no data retrieved", "no data (off-catalogue)")
        r["llm_vs_manual"] = ("yes" if mb == lb else "NO") if ran_llm else "n/a"
        r["llm_vs_det"]    = ("yes" if db == lb else "NO") if ran_llm else "n/a"

    out = "../outputs/three_way_comparison.csv"
    os.makedirs("../outputs", exist_ok=True)
    fields = ["row","portal","id","manual","det","llm",
              "det_vs_manual","llm_vs_manual","llm_vs_det","llm_handle","llm_reason"]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # summary
    llm_ran = [r for r in rows if r["llm_vs_manual"] in ("yes", "NO")]
    lm_agree = sum(1 for r in llm_ran if r["llm_vs_manual"] == "yes")
    ld_agree = sum(1 for r in llm_ran if r["llm_vs_det"] == "yes")
    print("\n" + "="*64)
    print(f"LLM ran on {len(llm_ran)} datasets (those with retrievable data).")
    print(f"  LLM agrees with manual: {lm_agree}/{len(llm_ran)}")
    print(f"  LLM agrees with deterministic: {ld_agree}/{len(llm_ran)}")
    print("\nWhere LLM and deterministic DISAGREE (the interesting cases):")
    for r in llm_ran:
        if r["llm_vs_det"] == "NO":
            print(f"  row {r['row']}: manual={base_bucket(r['manual'])} "
                  f"det={base_bucket(r['det'])} llm={base_bucket(r['llm'])}")
            print(f"      LLM: {r['llm_reason'][:80]}")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()