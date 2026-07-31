"""
Draw a reproducible stratified validation sample from the scaled run.

For each of the four buckets, take up to N datasets at random (fixed seed).
Indirect has few members, so all are taken. Writes a worksheet CSV with empty
columns for the manual check, so the automated call can be verified by hand.

The manual columns you fill in:
  true_class      what the dataset actually is, checked by hand
                  (Direct / Indirect / Not at all / Unavailable)
  auto_correct    yes / no  -- did the automated call match the truth?
  reachable_manually  for Unavailable rows: could you get the data by a
                  secondary manual action (another portal, form, service)?
                  yes / no
  notes           anything relevant (where the data actually lives, why it
                  failed automatically, format, etc.)
"""
import csv, random, os

RESULTS = "../outputs/scaled_results.csv"
OUT     = "../outputs/validation_sample.csv"
PER_BUCKET = 20
SEED = 7   # separate seed from the run; fixed for reproducibility

BUCKETS = ["Direct", "Indirect", "Not at all", "Unavailable"]


def main():
    with open(RESULTS, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    by_bucket = {b: [] for b in BUCKETS}
    for r in rows:
        c = (r.get("class") or "").strip()
        if c in by_bucket:
            by_bucket[c].append(r)

    rng = random.Random(SEED)
    sample = []
    for b in BUCKETS:
        pool = by_bucket[b]
        take = min(PER_BUCKET, len(pool))
        picked = rng.sample(pool, take)
        for r in picked:
            sample.append({
                "bucket_auto": b,
                "id": r["id"],
                "auto_reason": r.get("reason", ""),
                "auto_formats": r.get("formats", ""),
                # empty columns for the manual check:
                "true_class": "",
                "auto_correct": "",
                "reachable_manually": "",
                "notes": "",
            })
        print(f"{b:12}: pool {len(pool):3}, sampled {take}")

    os.makedirs("../outputs", exist_ok=True)
    fields = ["bucket_auto", "id", "auto_reason", "auto_formats",
              "true_class", "auto_correct", "reachable_manually", "notes"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(sample)

    print(f"\nWrote {OUT} with {len(sample)} rows to check by hand.")
    print("Fill in: true_class, auto_correct (yes/no), reachable_manually (for Unavailable), notes.")


if __name__ == "__main__":
    main()