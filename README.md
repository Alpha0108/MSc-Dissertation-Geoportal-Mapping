# Towards putting data.gov.uk and open.canada.ca on a map

## Overview

This repository contains the Python implementation and the outputs of an MSc
dissertation (UCL, Department of Civil, Environmental and Geomatic Engineering, 25 September 2026).

The study measures how much of two national open data portals can be placed on a
map by **opening the actual data assets**, not by reading catalogue metadata.
Every dataset is classified into one of four mappability classes: **Direct**
(coordinates in the data), **Indirect** (a resolvable location reference),
**Not at all**, or **Unavailable** (the data could not be retrieved).

The same opened data is judged three ways: a manual audit that serves as
the reference standard, a deterministic rule-based classifier, and a large language model.
The classifier is then run at scale (400 datasets per portal) and corrected through stratified
manual validation.

## Repository Structure

```
MSc-Dissertation-Geoportal-Mapping/
│
├── classifier/                      # the instrument: classification and experiments
│   ├── try_one.py                   # core classifier: retrieval, opening, four-class rules
│   ├── llm_classify.py              # LLM arm: excerpt, prompt, same rubric, blind
│   ├── run_all.py                   # deterministic classifier vs manual audit
│   ├── run_all_3way.py              # manual vs deterministic vs LLM, 40 datasets
│   ├── run_scaled.py                # UK scaled run, 400 datasets, seed 42
│   ├── run_scaled_cda.py            # Canada scaled run, 400 datasets, seed 43
│   ├── make_validation_sample.py    # UK validation sample, 64 stratified, seed 7
│   ├── make_ca_validation_sample.py # Canada validation sample, 64 stratified, seed 11
│   ├── run_llm_on_validation.py     # blind LLM run, saved before the manual pass
│   ├── analyze_uk_validation.py     # UK confusion matrix and corrected estimates
│   ├── analyze_ca_validation.py     # Canada confusion matrix and corrected estimates
│   ├── bootstrap.py                 # 95% intervals for the corrected estimates
│   ├── diag_ca_failures.py          # causes of the Canadian retrieval failures
│   ├── geocode_indirect.py          # geocoding: postcode and area-code routes
│   ├── geocode_placenames.py        # geocoding: place names, with containment test
│   ├── ons_resolver.py              # ONS API for GB; file chain for Northern Ireland
│   ├── precheck_fetch.py            # zero-quota pre-check of the geocoding pool
│   └── dea2014_lookup.csv           # NI District Electoral Area lookup (OSNI, NISRA)
│
├── src/                             # catalogue analyses supporting chapters 4 and 6
│   ├── license_uk.py                # licence census of the whole UK catalogue
│   ├── API_count2.py                # census of metadata fields across the catalogue
│   ├── sanity3_uk.py                # share of records explicitly restricted (0.14%)
│   ├── uk_string_count.py           # format-field census, UK
│   ├── canada_string.py             # format-field census, Canada
│   ├── check_40.py                  # reachability census of the 40 audited products
│   ├── UK_counting_caveat.py        # record-to-product ratio (0.80)
│   ├── stale.py                     # retirement and supersession markers
│   └── ...                          # dataset selection and per-publisher checks
│
├── outputs/                         # all results reported in the dissertation
│   ├── three_way_comparison.csv     # benchmark, 40 datasets
│   ├── classifier_vs_manual.csv     # deterministic classifier vs manual audit
│   ├── scaled_results.csv           # UK scaled run
│   ├── scaled_results_canada.csv    # Canada scaled run
│   ├── scaled_failures.csv          # UK retrieval and classification failures, by cause
│   ├── scaled_failures_canada.csv   # Canada failures, by cause
│   ├── ca_failure_diagnosis.csv     # post-hoc diagnosis of the Canadian failures
│   ├── validation_sample.csv        # UK hand-check, with manual ground truth
│   ├── validation_sample_canada.csv # Canada hand-check
│   ├── validation_llm_hidden.csv    # blind LLM verdicts
│   ├── experiment2_*.csv            # geocoding results by route
│   └── uk_licences.json             # licence census
│
├── requirements.txt
└── README.md
```

## Installation

1. **Clone the repository**

   ```bash
   git clone https://github.com/Alpha0108/MSc-Dissertation-Geoportal-Mapping.git
   cd MSc-Dissertation-Geoportal-Mapping
   ```

2. **Create an environment and install dependencies**

   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Windows;  source .venv/bin/activate on macOS/Linux
   pip install -r requirements.txt
   ```

3. **Add an API key** for the LLM arm: create a `.env` file at the root
   containing `GEMINI_API_KEY=your-key`. The key is required only by
   `llm_classify.py` and the scripts that call it.

## Usage

All scripts run from their own directory, because paths are relative.

```bash
cd classifier
python bootstrap.py                  # 95% intervals, no network needed
python analyze_uk_validation.py      # UK confusion matrix and corrected estimates
python run_scaled.py                 # UK scaled run (network; ~1 hour)
python run_all_3way.py               # benchmark over the 40 audited datasets (LLM quota)
```

Random draws use fixed seeds (42 for the UK scaled run, 43 for Canada, 7 and 11
for the validation samples), so a re-run reproduces the same sample. Scripts
that call the portals need network access; scripts that call the LLM consume
free-tier quota.

## Data

No input data is committed to this repository, for two reasons: the portals are
read through their APIs rather than from stored copies, and the reference
geographies are too large to version.

* **Portal data** is fetched at run time from
  data.gov.uk and open.canada.ca through their CKAN APIs.
* **The OSNI boundary file** for Northern Ireland District Electoral Areas is
  downloaded from OpenDataNI on first use and cached in `classifier/`, alongside
  the `dea2014_lookup.csv` name lookup built from OSNI and NISRA sources.
* **Other reference geographies** resolve live: Great Britain area codes through
  the ONS Open Geography Portal API, place names through Nominatim. The ONS
  National Statistics Postcode Lookup and the Statistics Canada boundary files
  are too large to commit and are identified in the dissertation with their
  source and access date.

## Results

Every result reported in the dissertation is in `outputs/`:

| Result | File | Dissertation |
|---|---|---|
| Benchmark, three judges over 40 datasets | `three_way_comparison.csv` | 6.2 |
| Scaled runs, 400 datasets per portal | `scaled_results*.csv`, `scaled_failures*.csv` | 6.3, 6.6 |
| Validation hand-checks, 64 per portal | `validation_sample*.csv` | 6.4 |
| Blind LLM verdicts on the UK validation sample | `validation_llm_hidden.csv` | 6.4 |
| Corrected compositions and 95% intervals | printed by `analyze_*_validation.py`, `bootstrap.py` | 6.5 |
| Geocoding by route | `experiment2_*.csv` | 6.7 |
| Licence census | `uk_licences.json` | 6.1 |

## Technical Notes

* The classifier never uses metadata as evidence of mappability: the format
  field is treated as unreliable, and every verdict comes from opened data.
* A retrieval guard rejects resources over 80 MB and detects HTML pages returned
  in place of a declared data file.
* Retrieval failures are recorded separately from classification failures, by
  cause, so unreachable data is never silently scored as unmappable.
* Exploratory scripts, kept for transparency but producing no reported result:
  `api_test.py`, `src/stale2.py`, `classifier/test_gemini.py`,
  `classifier/test_raster.py`, `classifier/try_ons_api.py`.

## Attribution

* **Student work**: all analysis, classification logic and results by the author.
* **AI assistance**: use of generative AI during development is documented in
  the dissertation's AI-use log (Appendix D).
* **Data**: retrieved from data.gov.uk and open.canada.ca under the licences of
  their original publishers. Reference geographies © ONS, OSNI and Statistics
  Canada. Nominatim results © OpenStreetMap contributors.

## Author

* **Mélodie Nkunda**
* MSc Geospatial Science (GIS and Computing), UCL Department of Civil, Environmental and Geomatic Engineering
* Supervisor: Dr Claire Ellul
* 2025–2026
