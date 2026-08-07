"""
Analysis of the Canada validation hand-check (64 datasets).

Reads outputs/validation_sample_canada.csv (blind manual annotation of a
stratified sample from the seed-43 scaled run) and computes:
  1. the confusion table (auto class vs true class) and per-bucket accuracy;
  2. validation-corrected estimates of the portal's true composition,
     obtained by applying each auto bucket's observed correction rates to
     the scaled run's bucket counts (Direct 23, Indirect 1, Not at all 174,
     Unavailable 202, of n=400);
  3. the Indirect split into useful vs degenerate national-DGUID cases;
  4. the Unavailable decomposition (genuine / publications / other).

Caveat printed with the output: correction rates come from cells of ~20,
so corrected shares carry wide uncertainty; report them as estimates with
the confusion table alongside, never as clean measurements.
"""
import pandas as pd

SCALED_COUNTS = {"Direct": 23, "Indirect": 1, "Not at all": 174, "Unavailable": 202}
N_SCALED = sum(SCALED_COUNTS.values())

df = pd.read_csv("../outputs/validation_sample_canada.csv")
df["class"] = df["class"].str.strip()
df["true_class"] = df["true_class"].str.strip()

print(f"Validation sample: {len(df)} datasets\n")

# 1. Confusion table and per-bucket accuracy
ct = pd.crosstab(df["class"], df["true_class"])
print("Confusion table (rows = auto, columns = manual truth):")
print(ct.to_string(), "\n")

print("Per-bucket accuracy:")
for bucket in SCALED_COUNTS:
    sub = df[df["class"] == bucket]
    if len(sub) == 0:
        continue
    correct = (sub["true_class"] == bucket).sum()
    print(f"  {bucket:12}: {correct}/{len(sub)}  ({correct/len(sub)*100:.0f}%)")
overall = (df["class"] == df["true_class"]).sum()
print(f"  {'Overall':12}: {overall}/{len(df)}  ({overall/len(df)*100:.0f}%)\n")

# 2. Validation-corrected composition of the scaled run
true_classes = ["Direct", "Indirect", "Not at all", "Unavailable", "mappability unknown"]
corrected = {t: 0.0 for t in true_classes}
for bucket, n_scaled in SCALED_COUNTS.items():
    sub = df[df["class"] == bucket]
    if len(sub) == 0:
        continue
    for t in true_classes:
        rate = (sub["true_class"] == t).sum() / len(sub)
        corrected[t] += n_scaled * rate

print(f"Validation-corrected estimates (scaled to n={N_SCALED}):")
print(f"  {'true class':22}{'raw run':>10}{'corrected':>12}{'share':>9}")
raw = {**SCALED_COUNTS, "mappability unknown": 0}
for t in true_classes:
    print(f"  {t:22}{raw.get(t,0):>10}{corrected[t]:>12.1f}{corrected[t]/N_SCALED*100:>8.1f}%")
print()

# 3. Indirect split: useful vs degenerate national-DGUID
if "dguid_degenerate" in df.columns:
    ind = df[df["true_class"] == "Indirect"]
    degen = ind["dguid_degenerate"].fillna(False).astype(bool).sum()
    print(f"True-Indirect split in the sample: {len(ind)} total, "
          f"{len(ind)-degen} useful, {degen} degenerate national-DGUID")
    # corrected Indirect excluding degenerate cases
    corrected_ind_useful = 0.0
    for bucket, n_scaled in SCALED_COUNTS.items():
        sub = df[df["class"] == bucket]
        if len(sub) == 0:
            continue
        useful = ((sub["true_class"] == "Indirect")
                  & ~sub["dguid_degenerate"].fillna(False).astype(bool)).sum()
        corrected_ind_useful += n_scaled * useful / len(sub)
    print(f"Corrected Indirect excluding degenerate: {corrected_ind_useful:.1f} "
          f"({corrected_ind_useful/N_SCALED*100:.1f}%)\n")

# 4. Unavailable decomposition
unav = df[df["class"] == "Unavailable"]
print("Auto-Unavailable decomposition (manual truth of the 20 checked):")
print(unav["true_class"].value_counts().to_string())
if "ftp_case" in df.columns:
    ftp = unav[unav["ftp_case"].fillna(False).astype(bool)]
    print(f"\nFTP-published cases in the Unavailable sample: {len(ftp)}; "
          f"their manual truth: {dict(ftp['true_class'].value_counts())}")

print("\nCaveat: correction rates from cells of ~20; corrected shares are "
      "estimates with wide uncertainty, report with the confusion table.")