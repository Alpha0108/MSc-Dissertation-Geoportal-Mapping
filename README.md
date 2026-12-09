# Towards putting data.gov.uk and open.canada.ca on a map

## Overview

This repository contains the Python implementation and the outputs of an MSc dissertation (UCL, Department of Civil, Environmental and Geomatic Engineering, 25 September 2026).

The study measures how much of two national open data portals can be placed on a map by opening the actual data assets, not by reading catalogue metadata. Every dataset is classified into one of four mappability classes: **Direct** (coordinates in the data), **Indirect** (a resolvable location reference), **Not at all**, or **Unavailable** (the data could not be retrieved).

The same opened data is judged three ways: a manual audit that serves as the reference standard, a deterministic rule-based classifier, and a large language model. The classifier is then run at scale (400 datasets per portal) and corrected through stratified manual validation.

## Dissertation

📄 **Full dissertation (PDF, 63 pages):** [Nkunda_MSc_Dissertation_UCL_2026.pdf](docs/Nkunda_MSc_Dissertation_UCL_2026.pdf)

**Key results**

- Validation-corrected mappable share: **~38% of data.gov.uk** (95% CI 22–55%) and **~37% of open.canada.ca** (26–48%), below the often-cited 60%, from raw automated readings of 9% and 6%.
- An **LLM judge** (Gemini 3.5 Flash Lite) matched the manual reference in **25 of 26** content-comparable validation cases.
- Most "unavailable" data is not absent but unreachable: a six-mechanism **retrieval-gap taxonomy** (off-catalogue hosting, service-only publishing, FTP, geoblocking, etc.).

## Repository Structure

```
MSc-Dissertation-Geoportal-Mapping/
│
├── audit/              # manual audit workbook: ground truth for the 40 datasets
├── classifier/         # the instrument: classification, scaled runs, validation, geocoding
├── docs/               # dissertation PDF
├── outputs/            # result files (CSV, JSON)
├── src/                # catalogue analyses supporting chapters 4 and 6
│
├── .gitignore
├── api_test.py         # exploratory: first API connection test
├── README.md
└── requirements.txt
```

**`audit/`** holds the manual audit workbook: one row per audited dataset, recording its portal, formats, accessibility, the location handles found, the class assigned by hand, the mapping route and the assessment date, with a summary sheet giving the class counts per portal. It is the ground truth against which both automated methods are measured.

**`classifier/`** holds the classification logic: `try_one.py` (deterministic rules) and `llm_classify.py` (LLM). The entry points are:

- `run_all_3way.py`: benchmark over the 40 audited datasets
- `run_scaled.py` and `run_scaled_cda.py`: scaled runs (UK and Canada)
- `make_*_validation_sample.py` and `analyze_*_validation.py`: validation and correction
- `bootstrap.py`: 95% confidence intervals
- `geocode_indirect.py` and `geocode_placenames.py`: geocoding experiment

Area codes resolve through `ons_resolver.py`, which uses the live ONS API for Great Britain and a two-agency file chain, with `dea2014_lookup.csv`, for Northern Ireland.

**`src/`** holds the catalogue analyses: the licence census (`license_uk.py`), the metadata-field census (`API_count2.py`), the format-field censuses (`uk_string_count.py`, `canada_string.py`), the reachability census of the 40 audited products (`check_40.py`), the record-to-product ratio (`UK_counting_caveat.py`), and the searches used to select the audited datasets.

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/Alpha0108/MSc-Dissertation-Geoportal-Mapping.git
   cd MSc-Dissertation-Geoportal-Mapping
   ```

2. Create an environment and install dependencies:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Windows
   source .venv/bin/activate       # macOS/Linux
   pip install -r requirements.txt
   ```

   `requirements.txt` is a full environment freeze, so the versions used for the reported runs are recorded exactly.

3. Add an API key for the LLM arm: create a `.env` file at the root containing:

   ```
   GEMINI_API_KEY=your-key
   ```

   The key is required only by `llm_classify.py` and the scripts that call it.

## Usage

All scripts run from their own directory, because paths are relative.

```bash
cd classifier
python bootstrap.py                  # 95% intervals, no network needed
python analyze_uk_validation.py      # UK confusion matrix and corrected estimates
python run_scaled.py                 # UK scaled run (network; ~1 hour)
python run_all_3way.py               # benchmark over the 40 audited datasets (LLM quota)
```

Random draws use fixed seeds (42 for the UK scaled run, 43 for Canada, 7 and 11 for the validation samples), so a re-run reproduces the same sample. Scripts that call the portals need network access; scripts that call the LLM consume free-tier quota.

## Data

No input data is committed to this repository, for two reasons: the portals are read through their APIs rather than from stored copies, and the reference geographies are too large to version. The only data committed here is the manual audit workbook, which records the audit's own results.

- **Portal data** is fetched at run time from data.gov.uk and open.canada.ca through their CKAN APIs.
- **The OSNI boundary file** for Northern Ireland District Electoral Areas is downloaded from OpenDataNI on first use and cached in `classifier/`, alongside the `dea2014_lookup.csv` name lookup built from OSNI and NISRA sources.
- **Other reference geographies** resolve live: Great Britain area codes through the ONS Open Geography Portal API, place names through Nominatim. The ONS National Statistics Postcode Lookup and the Statistics Canada boundary files are too large to commit and are identified in the dissertation with their source and access date.

## Results

Result files are in `outputs/`; the analysis scripts print the remaining tables.

| Result | File | Dissertation |
|---|---|---|
| Manual audit of 40 datasets | `audit/Manual_Audit_Workbook.xlsx` | Chapter 4 |
| Benchmark, three judges over 40 datasets | `three_way_comparison.csv` | 6.2 |
| Scaled runs, 400 datasets per portal | `scaled_results*.csv`, `scaled_failures*.csv` | 6.3, 6.6 |
| Validation hand-checks, 64 per portal | `validation_sample*.csv` | 6.4 |
| Blind LLM verdicts on the UK validation sample | `validation_llm_hidden.csv` | 6.4 |
| Corrected compositions and 95% intervals | printed by `analyze_*_validation.py`, `bootstrap.py` | 6.5 |
| Geocoding by route | `experiment2_*.csv` | 6.7 |
| Licence census | `uk_licences.json` | 6.1 |

## Technical Notes

- The classifier never uses metadata as evidence of mappability: the format field is treated as unreliable, and every verdict comes from opened data.
- A retrieval guard rejects resources over 80 MB and detects HTML pages returned in place of a declared data file.
- Retrieval failures are recorded separately from classification failures, by cause, so unreachable data is never silently scored as unmappable.
- Exploratory scripts, kept for transparency but producing no reported result: `api_test.py`, `src/stale2.py`, `classifier/test_gemini.py`, `classifier/test_raster.py`, `classifier/try_ons_api.py`.

## Attribution

- **Student work:** all analysis, classification logic and results by the author.
- **AI assistance:** use of generative AI during development is documented in the dissertation's AI-use log (Appendix D).
- **Data:** retrieved from data.gov.uk and open.canada.ca under the licences of their original publishers. Reference geographies © ONS, OSNI and Statistics Canada. Nominatim results © OpenStreetMap contributors.

## Author

**Mélodie Nkunda**
MSc Geospatial Science (GIS and Computing), UCL Department of Civil, Environmental and Geomatic Engineering
Supervisor: Dr Claire Ellul
2025–2026
