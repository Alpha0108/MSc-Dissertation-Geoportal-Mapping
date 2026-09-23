"""95% bootstrap intervals for the validation-corrected compositions (section 5.8 / Table 6.7).
Inputs are the raw scaled counts (Table 6.2) and the validation confusion matrices
(Tables 6.5, 6.6): rows = automated verdict, columns = manual truth.
Each run resamples the 400-sample counts and every validation cell from their observed
proportions, recomputes the corrected composition, and reports the 2.5th-97.5th percentiles."""
import numpy as np

N_BOOT, SEED = 20000, 1
PORTALS = {
    "UK": {"raw": [26, 10, 47, 317],                      # Direct, Indirect, Not at all, Unavailable
           "M": [[11, 1, 2, 6], [0, 4, 0, 0], [2, 5, 9, 4], [5, 2, 1, 12]],
           "classes": ["Direct", "Indirect", "Not at all", "Unavailable"]},
    "Canada": {"raw": [23, 1, 174, 202],
               "M": [[23, 0, 0, 0, 0], [0, 1, 0, 0, 0], [1, 12, 7, 0, 0], [0, 1, 7, 11, 1]],
               "classes": ["Direct", "Indirect", "Not at all", "Unavailable", "Mappability unknown"]},
}

def corrected(raw, M):
    """Redistribute each verdict's count in the proportions its validation cell found."""
    return sum(r * m / m.sum() for r, m in zip(raw, M)) / sum(raw)

rng = np.random.default_rng(SEED)
for name, p in PORTALS.items():
    raw, M = np.array(p["raw"]), [np.array(r, float) for r in p["M"]]
    point = corrected(raw, M)
    boots = np.array([corrected(rng.multinomial(raw.sum(), raw / raw.sum()),
                                [rng.multinomial(int(m.sum()), m / m.sum()) for m in M])
                      for _ in range(N_BOOT)])
    print(f"\n{name}")
    for i, c in enumerate(p["classes"]):
        lo, hi = np.percentile(boots[:, i], [2.5, 97.5]) * 100
        print(f"  {c:<20} {point[i]*100:5.1f}%   95% CI {lo:4.1f}-{hi:4.1f}%")
    mp = boots[:, 0] + boots[:, 1]
    lo, hi = np.percentile(mp, [2.5, 97.5]) * 100
    print(f"  {'Mappable (D+I)':<20} {(point[0]+point[1])*100:5.1f}%   95% CI {lo:4.1f}-{hi:4.1f}%")