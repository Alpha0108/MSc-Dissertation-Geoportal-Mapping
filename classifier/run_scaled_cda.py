"""
Scaled deterministic run on open.canada.ca (Canada arm of Experiment 3).

Identical instrument to run_scaled.py (same try_one logic, same sample size,
same size guard), pointed at the open.canada.ca CKAN catalogue, so the two
portals are measured by the same method and the results are comparable.

Differences from the UK run, all deliberate and documented:
  - endpoints: open.canada.ca/data/api
  - seed 43 (an independent draw; the UK sample used seed 42)
  - separate output files (never overwriting the UK results)

Known, expected behaviour to report rather than "fix": the Indirect rule keys
on UK handles (GSS codes, UK postcodes), so Canadian location handles (FSAs,
DGUIDs, place names) will land in Not-at-all. That is a documented finding
about geography-specific rules, and it biases Canada's Indirect DOWN, which
must be stated with the results.

Deterministic only: no LLM calls, no quota use. Licence gate not required
because no data leaves the machine (the gate exists for LLM submission).

Outputs:
  outputs/scaled_results_canada.csv
  outputs/scaled_failures_canada.csv
"""
import csv, time, random, os
import requests
import try_one as t

CA_LIST = "https://open.canada.ca/data/api/3/action/package_list"
CA_SHOW = "https://open.canada.ca/data/api/3/action/package_show"

SAMPLE_N = 400          # Cochran: ~+/-5% at 95% for a proportion
SEED     = 43           # fresh seed: independent draw from the UK's 42
SLEEP    = 1
MAX_BYTES = 80_000_000  # same size guard as the UK run


def get_id_sample(n, seed):
    """Fetch the full package list once, then take a reproducible random sample."""
    r = requests.get(CA_LIST, timeout=120, headers=t.HEADERS)
    r.raise_for_status()
    all_ids = r.json()["result"]
    print(f"open.canada.ca catalogue holds {len(all_ids):,} datasets; "
          f"sampling {n} (seed {seed})")
    rng = random.Random(seed)
    return rng.sample(all_ids, min(n, len(all_ids))), len(all_ids)


def classify_one(dsid):
    """Return (bucket, reason, declared_formats_seen). Same logic as the UK run."""
    try:
        r = requests.get(CA_SHOW, params={"id": dsid}, timeout=30, headers=t.HEADERS)
    except Exception as e:
        return "Unavailable", f"package_show failed: {type(e).__name__}", ""
    if r.status_code != 200 or not r.json().get("success"):
        return "Unavailable", f"not resolved (HTTP {r.status_code})", ""

    ds = r.json()["result"]
    resources = ds.get("resources", [])
    formats_seen = ",".join(sorted({(res.get("format") or "").strip() or "(none)"
                                    for res in resources}))

    scored = []
    for res in resources:
        ext, source = t.typed(res)
        s = t.score(res, ext)
        if s != 99:
            scored.append((s, res, ext, source))
    if not scored:
        return "Unavailable", "no fetchable file resource (services/HTML only, or no resources)", formats_seen

    scored.sort(key=lambda x: x[0])
    s, res, ext, source = scored[0]

    url = res.get("url", "")
    try:
        h = requests.head(url, timeout=20, headers=t.HEADERS, allow_redirects=True)
        size = int(h.headers.get("Content-Length", 0))
        if size and size > MAX_BYTES:
            return "Unavailable", f"skipped_large ({size:,} bytes)", formats_seen
    except Exception:
        pass

    result = t.fetch_and_open(res, ext, source, "scaled_ca")
    cls, reason = t.classify(result)
    return cls, reason, formats_seen


def main():
    ids, total = get_id_sample(SAMPLE_N, SEED)

    rows, failures = [], []
    counts = {"Direct": 0, "Indirect": 0, "Not at all": 0, "Unavailable": 0, "other": 0}

    for i, dsid in enumerate(ids, 1):
        print(f"[{i}/{len(ids)}] {dsid[:55]}", flush=True)
        try:
            cls, reason, fmts = classify_one(dsid)
        except Exception as e:
            cls, reason, fmts = "Unavailable", f"UNCAUGHT: {type(e).__name__}: {e}", ""

        bucket = cls if cls in counts else "other"
        counts[bucket] += 1
        rows.append({"id": dsid, "class": cls, "reason": reason, "formats": fmts})
        if cls not in ("Direct", "Indirect", "Not at all"):
            failures.append({"id": dsid, "class": cls, "reason": reason, "formats": fmts})
        time.sleep(SLEEP)

    os.makedirs("../outputs", exist_ok=True)
    with open("../outputs/scaled_results_canada.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "class", "reason", "formats"])
        w.writeheader(); w.writerows(rows)
    with open("../outputs/scaled_failures_canada.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "class", "reason", "formats"])
        w.writeheader(); w.writerows(failures)

    n = len(ids)
    print("\n" + "=" * 64)
    print(f"SCALED RUN (CANADA): {n} datasets sampled from {total:,} (seed {SEED})")
    for k in ["Direct", "Indirect", "Not at all", "Unavailable", "other"]:
        pct = counts[k] / n * 100
        print(f"  {k:12}: {counts[k]:4}  ({pct:5.1f}%)")
    print(f"\n(margin ~+/-{(1.96*(0.5*0.5/n)**0.5*100):.1f}% at 95% for a 50% proportion; "
          f"tighter for proportions far from 50%)")
    from collections import Counter
    causes = Counter()
    for fr in failures:
        key = fr["reason"].split("(")[0].strip()[:45]
        causes[key] += 1
    print("\nFailure causes (for handler decisions):")
    for cause, c in causes.most_common():
        print(f"  {c:4}  {cause}")
    print("\nWrote outputs/scaled_results_canada.csv and outputs/scaled_failures_canada.csv")


if __name__ == "__main__":
    main()