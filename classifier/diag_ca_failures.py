"""
Post-hoc diagnosis of the Canada scaled-run failures.

Does NOT re-measure: the scaled percentages stand as produced by the shared
instrument. This script revisits the 'retrieval failed' and 'skipped_large'
rows with generous timeouts and records the precise cause per dataset
(exception type, HTTP status, redirect target, size), for the Canada
retrieval-gap breakdown.
"""
import csv
import requests
import pandas as pd
import try_one as t

CA_SHOW = "https://open.canada.ca/data/api/3/action/package_show"
LONG_TIMEOUT = 300

df = pd.read_csv("../outputs/scaled_failures_canada.csv")
targets = df[df["reason"].str.contains("retrieval failed|skipped_large", regex=True)]
print(f"diagnosing {len(targets)} datasets")

rows = []
for _, row in targets.iterrows():
    dsid = row["id"]
    entry = {"id": dsid, "orig_reason": row["reason"], "url": "", "host": "",
             "diag": "", "http_status": "", "size_bytes": ""}
    try:
        r = requests.get(CA_SHOW, params={"id": dsid}, timeout=60, headers=t.HEADERS)
        ds = r.json()["result"]
        scored = []
        for res in ds.get("resources", []):
            ext, source = t.typed(res)
            s = t.score(res, ext)
            if s != 99:
                scored.append((s, res, ext))
        if not scored:
            entry["diag"] = "no scored resource on revisit"
            rows.append(entry); continue
        scored.sort(key=lambda x: x[0])
        url = scored[0][1].get("url", "")
        entry["url"] = url
        entry["host"] = url.split("/")[2] if "://" in url else ""
        try:
            h = requests.head(url, timeout=60, headers=t.HEADERS, allow_redirects=True)
            entry["http_status"] = h.status_code
            entry["size_bytes"] = h.headers.get("Content-Length", "")
            if h.status_code >= 400:
                entry["diag"] = f"HTTP {h.status_code} on HEAD"
            else:
                g = requests.get(url, timeout=LONG_TIMEOUT, headers=t.HEADERS, stream=True)
                entry["http_status"] = g.status_code
                first = next(g.iter_content(65536), b"")
                entry["diag"] = ("ok with long timeout, first bytes retrieved"
                                 if g.status_code < 400 and first else f"HTTP {g.status_code} on GET")
                g.close()
        except requests.exceptions.SSLError:
            entry["diag"] = "SSL/certificate error"
        except requests.exceptions.ConnectTimeout:
            entry["diag"] = "connect timeout (host unreachable)"
        except requests.exceptions.ReadTimeout:
            entry["diag"] = f"read timeout even at {LONG_TIMEOUT}s"
        except requests.exceptions.ConnectionError as e:
            entry["diag"] = f"connection refused/reset ({type(e).__name__})"
        except Exception as e:
            entry["diag"] = f"other: {type(e).__name__}"
    except Exception as e:
        entry["diag"] = f"package_show revisit failed: {type(e).__name__}"
    print(f"  {dsid[:40]}  {entry['diag']}")
    rows.append(entry)

out = "../outputs/ca_failure_diagnosis.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)

print("\nDiagnosis tally:")
print(pd.DataFrame(rows)["diag"].value_counts().to_string())
print("\nTop hosts among failures:")
print(pd.DataFrame(rows)["host"].value_counts().head(8).to_string())
print(f"\nWrote {out}")