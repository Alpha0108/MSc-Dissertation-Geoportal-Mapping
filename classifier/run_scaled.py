"""
Experiment 3: scaled deterministic run on data.gov.uk.

Draws a random sample of datasets from the data.gov.uk CKAN catalogue (fixed
seed for reproducibility), classifies each into the four buckets, and reports
the population percentages with a note on the confidence margin.

A failure log records, for every dataset that could not be classified from
retrieved data, the cause and the declared formats seen. After the run, the
failure tally shows which formats/causes dominate, so any decision to add a
handler is evidence-driven rather than guessed.

Sampling: simple random sample, fixed seed. Justify n with Cochran's formula
(n=400 -> ~+/-5% at 95% confidence for a proportion).

Outputs:
  outputs/scaled_results.csv        one row per sampled dataset
  outputs/scaled_failures.csv       failures with cause + formats
  printed summary with bucket percentages
"""
import csv, time, random, sys, os
import requests
import try_one as t

UK_LIST = "https://data.gov.uk/api/3/action/package_list"
UK_SHOW = "https://data.gov.uk/api/3/action/package_show"

SAMPLE_N = 400          # Cochran: ~+/-5% at 95% for a proportion
SEED     = 42           # fixed for reproducibility
SLEEP    = 1            # politeness between datasets
MAX_BYTES = 80_000_000  # skip files larger than this; recorded as skipped_large


def get_id_sample(n, seed):
    """Fetch the full package list once, then take a reproducible random sample."""
    r = requests.get(UK_LIST, timeout=60, headers=t.HEADERS)
    r.raise_for_status()
    all_ids = r.json()["result"]
    print(f"catalogue holds {len(all_ids):,} datasets; sampling {n} (seed {seed})")
    rng = random.Random(seed)
    return rng.sample(all_ids, min(n, len(all_ids))), len(all_ids)


def classify_one(dsid):
    """Return (bucket, reason, declared_formats_seen)."""
    try:
        r = requests.get(UK_SHOW, params={"id": dsid}, timeout=30, headers=t.HEADERS)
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

    # size guard: HEAD the URL, skip very large files to keep the run tractable
    url = res.get("url", "")
    try:
        h = requests.head(url, timeout=20, headers=t.HEADERS, allow_redirects=True)
        size = int(h.headers.get("Content-Length", 0))
        if size and size > MAX_BYTES:
            return "Unavailable", f"skipped_large ({size:,} bytes)", formats_seen
    except Exception:
        pass  # no HEAD/size available; proceed and let the download guard handle it

    result = t.fetch_and_open(res, ext, source, "scaled")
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
        if cls in ("Unavailable",) or cls not in ("Direct", "Indirect", "Not at all"):
            failures.append({"id": dsid, "class": cls, "reason": reason, "formats": fmts})
        time.sleep(SLEEP)

    os.makedirs("../outputs", exist_ok=True)
    with open("../outputs/scaled_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "class", "reason", "formats"])
        w.writeheader(); w.writerows(rows)
    with open("../outputs/scaled_failures.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "class", "reason", "formats"])
        w.writeheader(); w.writerows(failures)

    n = len(ids)
    print("\n" + "=" * 64)
    print(f"SCALED RUN: {n} datasets sampled from {total:,} (seed {SEED})")
    for k in ["Direct", "Indirect", "Not at all", "Unavailable", "other"]:
        pct = counts[k] / n * 100
        print(f"  {k:12}: {counts[k]:4}  ({pct:5.1f}%)")
    print(f"\n(margin ~+/-{ (1.96*(0.5*0.5/n)**0.5*100):.1f}% at 95% for a 50% proportion; "
          f"tighter for proportions far from 50%)")
    # failure-cause tally
    from collections import Counter
    causes = Counter()
    for fr in failures:
        key = fr["reason"].split("(")[0].strip()[:45]
        causes[key] += 1
    print("\nFailure causes (for handler decisions):")
    for cause, c in causes.most_common():
        print(f"  {c:4}  {cause}")
    print("\nWrote outputs/scaled_results.csv and outputs/scaled_failures.csv")


if __name__ == "__main__":
    main()