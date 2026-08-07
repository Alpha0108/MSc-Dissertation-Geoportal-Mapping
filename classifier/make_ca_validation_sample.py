"""
Draw the Canada validation sample (64) from the scaled run results.

Design (documented for the method):
  - ALL Direct (23) and ALL Indirect (1): small enough to census.
  - 20 Not-at-all, random (seed 11): estimates how much reflects the
    instrument's UK-specific Indirect rule vs genuinely non-spatial data.
  - 20 Unavailable, of which up to 10 drawn from the FTP-published cases
    identified in the post-hoc diagnosis (InvalidSchema) and the rest
    random: estimates how much of auto-Unavailable is humanly reachable,
    the Canada counterpart of the UK's off-catalogue reinterpretation.

Seed 11: independent of the scaled draw (43) and the UK validation (7).
Output: outputs/validation_sample_canada.csv with empty annotation columns,
shuffled so annotation order does not follow bucket order.
"""
import random
import pandas as pd

SEED = 11

df = pd.read_csv("../outputs/scaled_results_canada.csv")
diag = pd.read_csv("../outputs/ca_failure_diagnosis.csv")
ftp_ids = set(diag[diag["diag"].str.contains("InvalidSchema", na=False)]["id"])

rng = random.Random(SEED)

direct   = df[df["class"] == "Direct"]
indirect = df[df["class"] == "Indirect"]
notatall = df[df["class"] == "Not at all"]
unavail  = df[df["class"] == "Unavailable"]

def sample(frame, n):
    idx = list(frame.index)
    rng.shuffle(idx)
    return frame.loc[idx[:n]]

sel_direct   = direct                      # census: all 23
sel_indirect = indirect                    # census: the 1
sel_nat      = sample(notatall, 20)

unav_ftp   = unavail[unavail["id"].isin(ftp_ids)]
unav_rest  = unavail[~unavail["id"].isin(ftp_ids)]
sel_ftp    = sample(unav_ftp, min(10, len(unav_ftp)))
sel_unrest = sample(unav_rest, 20 - len(sel_ftp))
sel_unav   = pd.concat([sel_ftp, sel_unrest])

samplef = pd.concat([sel_direct, sel_indirect, sel_nat, sel_unav]).copy()
samplef["ftp_case"] = samplef["id"].isin(ftp_ids)
samplef["manual_class"] = ""
samplef["manual_notes"] = ""

# shuffle annotation order
order = list(samplef.index)
rng.shuffle(order)
samplef = samplef.loc[order]

out = "../outputs/validation_sample_canada.csv"
samplef.to_csv(out, index=False)
print(f"wrote {out} ({len(samplef)} rows, seed {SEED})")
print(samplef["class"].value_counts().to_string())
print(f"FTP cases included: {int(samplef['ftp_case'].sum())}")