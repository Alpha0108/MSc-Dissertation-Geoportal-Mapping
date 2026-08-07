"""
Analysis of the UK validation hand-check (64 datasets), the twin of
analyze_ca_validation.py, so both portals' corrected estimates come from
the same arithmetic.

Reads outputs/validation_sample_uk_clean.csv (normalised true_class:
Direct / Indirect / Not at all / Unavailable; auditor detail preserved in
notes) and computes the confusion table, per-bucket accuracy, and
validation-corrected composition of the seed-42 scaled run
(Direct 26, Indirect 10, Not at all 47, Unavailable 317, n=400).

Normalisation decisions (auditor's, recorded): the four 'Direct in nature
but not downloadable' cases and the one view-only tiles case are counted
Unavailable, with the nuance kept in notes.

Caveat printed with the output: correction rates come from cells of ~20,
so corrected shares carry wide uncertainty; report with the confusion
table, never as clean measurements.
"""
import pandas as pd

SCALED_COUNTS = {"Direct": 26, "Indirect": 10, "Not at all": 47, "Unavailable": 317}
N_SCALED = sum(SCALED_COUNTS.values())

df = pd.read_csv("../outputs/validation_sample.csv")
df["bucket_auto"] = df["bucket_auto"].str.strip()
df["true_class"] = df["true_class"].str.strip()

print(f"Validation sample: {len(df)} datasets\n")

ct = pd.crosstab(df["bucket_auto"], df["true_class"])
print("Confusion table (rows = auto, columns = manual truth):")
print(ct.to_string(), "\n")

print("Per-bucket accuracy:")
for bucket in SCALED_COUNTS:
    sub = df[df["bucket_auto"] == bucket]
    if len(sub) == 0:
        continue
    correct = (sub["true_class"] == bucket).sum()
    print(f"  {bucket:12}: {correct}/{len(sub)}  ({correct/len(sub)*100:.0f}%)")
overall = (df["bucket_auto"] == df["true_class"]).sum()
print(f"  {'Overall':12}: {overall}/{len(df)}  ({overall/len(df)*100:.0f}%)\n")

true_classes = ["Direct", "Indirect", "Not at all", "Unavailable"]
corrected = {t: 0.0 for t in true_classes}
for bucket, n_scaled in SCALED_COUNTS.items():
    sub = df[df["bucket_auto"] == bucket]
    if len(sub) == 0:
        continue
    for t in true_classes:
        corrected[t] += n_scaled * (sub["true_class"] == t).sum() / len(sub)

print(f"Validation-corrected estimates (scaled to n={N_SCALED}):")
print(f"  {'true class':14}{'raw run':>10}{'corrected':>12}{'share':>9}")
for t in true_classes:
    print(f"  {t:14}{SCALED_COUNTS[t]:>10}{corrected[t]:>12.1f}{corrected[t]/N_SCALED*100:>8.1f}%")

print("\nCaveat: correction rates from cells of ~20 (Indirect cell n=4); "
      "corrected shares are estimates with wide uncertainty, report with "
      "the confusion table.")