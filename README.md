# Health Policy Lab data pipeline

Public data feeds for the **Kansas Health Policy Lab** and the **Tennessee Health Policy Lab**.
Each `scripts/fetch_*.py` pulls one source, saves the untouched download to `data/raw/`
(gitignored), writes state-specific trimmed files to `data/clean/ks/` and `data/clean/tn/`,
and records URL, vintage, and citation text in `data/sources.json`.

## Rules

- **Kansas and Tennessee never mix.** Every clean file is written once per state, and a Kansas file
  holds only Kansas rows (and the reverse). New data sets go to both labs, each with its own state's data.
- **Keys stay in the environment.** Scripts read `BEA_API_KEY`, `BLS_API_KEY`, `CENSUS_API_KEY`,
  `FRED_API_KEY`, and `CONGRESS_API_KEY` from environment variables only. They never print, log, or
  write key values; `_common.redact()` scrubs keys from any URL or error message. This repository is
  public, so never add a `.env` file or paste a key into code.
- **Raw files are not committed.** `data/raw/` is in `.gitignore`; rerun a script to rebuild it.

## Run

```bash
pip install -r requirements.txt
python scripts/check_hosts.py        # which hosts this environment can reach
python scripts/fetch_all.py          # everything, hospital volume and service areas first
python scripts/fetch_all.py --only service_area inpatient
```

## Scripts and outputs

| Script | Source | Clean files (per state) |
|---|---|---|
| `fetch_cms_inpatient.py` | CMS Medicare Inpatient Hospitals, by Provider (5 yrs) and by Provider and Service (DRG) | `cms_inpatient_by_provider.csv`, `cms_inpatient_by_provider_service.csv` |
| `fetch_cms_outpatient.py` | CMS Medicare Outpatient Hospitals, by Provider and Service (APC, 3 yrs) | `cms_outpatient_by_provider_service.csv` |
| `fetch_cms_service_area.py` | CMS Hospital Service Area file (hospital x patient ZIP, 3 yrs) | `cms_hsa_flows.csv`, `cms_hsa_hospital_summary.csv` (PSA ZIPs), `cms_hsa_zip_summary.csv` (flow HHI, out-of-state share) |
| `fetch_cms_enrollment.py` | CMS provider enrollment: hospitals, owners, changes of ownership, RHCs, FQHCs | `cms_hospital_enrollments.csv`, `cms_hospital_all_owners.csv`, `cms_hospital_chow.csv`, `cms_rhc_enrollments.csv`, `cms_fqhc_enrollments.csv` |
| `fetch_cms_hospital_compare.py` | Care Compare (Hospital Compare): general info, quality, HCAHPS, MSPB, HRRP, HAC, HVBP, maternal | `compare_*.csv` |
| `fetch_cms_cost_report.py` | HCRIS hospital cost reports: curated CMS extract (5 yrs); `--hcris-raw` for full RPT/NMRC/ALPHA tables | `cms_hospital_cost_report.csv`, `cms_hcris_*_<year>.csv` |
| `fetch_cms_physician.py` | Medicare Physician & Other Practitioners, by Provider | `cms_physician_by_provider.csv` |
| `fetch_nppes.py` | NPPES NPI monthly full file | `nppes_organizations.csv`, `nppes_individuals.csv` |
| `fetch_hrsa.py` | HRSA shortage areas (primary care, dental, mental health), MUA/P, health center sites | `hrsa_*.csv` |
| `fetch_usda_ers.py` | USDA ERS RUCC 2023, UIC 2024, RUCA 2020 (ZIP and tract) | `ers_*.csv` |
| `fetch_cdc_places.py` | CDC PLACES 2025 release (county, ZCTA, tract) | `cdc_places_*.csv` |
| `fetch_census_acs.py` | Census ACS 5-year: ZCTA and county population, 65+, income, poverty, uninsured | `census_acs5_*.csv` |
| `fetch_ks_legislature.py` | Kansas Legislature bill status API: health bills of the current biennium, stage, outcome, sponsors (Kansas only) | `ks_legislature_bills.csv/.json` |
| `fetch_federal_rules.py` | Federal Register API: CMS/HHS/HRSA/IRS/EBSA/OPM final and proposed rules on rural hospitals, price transparency, No Surprises Act, ACA marketplace, 340B, site-neutral payment, Medicaid financing; GovInfo PDF links | `federal_rules.csv/.json` |
| `fetch_medicaid_download.py` | download.medicaid.gov bulk files: monthly Medicaid/CHIP enrollment, T-MSIS eligibility groups, CMS-64 quarterly spending | `medicaid_dl_*.csv`, `medicaid_dl_summary.json` |
| `fetch_cdc_places_trend.py` | CDC PLACES county data, every release 2020-2025 (chronicdata.cdc.gov), 10 measures | `cdc_places_county_trend.csv`, `cdc_places_state_trend.json` |
| `build_bill_tracker.py` | Lab bill tracker data: federal bills, state bills, federal rules | `web/out/<st>/bills_data.js` (with `web/billtrack.js`) |
| `build_govdata.py` | Lab Medicaid panel and PLACES health trend | `web/out/<st>/govdata.js` (from `web/govdata.tpl.js`) |
| `fetch_congress_bills.py` | Congress.gov API: House and Senate bills matched to lab levers (ACA credits, Medicaid/H.R. 1, 340B, site-neutral, DSH, CHOICE/ICHRA, PBM, transparency, price caps, drug prices, AHEAD, kids to 26, extenders, rural), with stage, last action, sponsors, and the home delegation | `congress_bills.csv`, `congress_bills.json` |
| `fetch_affordability.py` | BLS CPI-U (state's Census region and division, U.S. medical detail), QCEW pay; FRED median household income, CES earnings, unemployment; BEA per capita income, wages per job, health care PCE | `affordability_series.csv`, `affordability_meta.json` |
| `fetch_meps_ic.py` | AHRQ MEPS-IC state Table II: single, employee-plus-one, family premiums (blocked until `meps.ahrq.gov` is allowed) | `meps_ic.csv` |
| `build_affordability.py` | Joins the series above with the labs' premium series in `data/lab_inputs/` (CMS rate filings, MLR, MEPS-IC) | `affordability_lab.json` |
| `build_afford_js.py` | Writes each lab's Affordability tracker tab from `lab/afford_template.js`; refuses output that names the other state | `lab/build/afford_<st>.js` |

`scripts/_common.py` holds the shared helpers: the data.cms.gov catalog lookup (always picks the newest
release by title), downloads with retry, state assignment (CCN prefix KS `17` / TN `44`; ZIP3 KS `660-679`,
TN `370-385`), and `record_source()` for `data/sources.json`.

## Federal bill tracker

`fetch_congress_bills.py` lists every bill in the current Congress, keeps titles that match a lever's
keywords in `LEVERS` (plus the `PINNED` watch list), drops matches outside health and related policy
areas, and pulls each bill's record, actions, cosponsors, and latest CRS summary (about 4 API calls a
bill, run 6 at a time; details are cached in `data/raw/congress/` and refetched only when a bill updates).
Stage is the furthest step in the action history. Each state's file carries its own lever-to-tab map and
counts only its own delegation; bills written for the other lab state are left out.

`build_bill_tracker.py` turns those files into `web/out/<state>/bills_data.js`. Publish that file and
`web/billtrack.js` into the lab artifact to refresh the **Federal bill tracker\*** tab.

```bash
python scripts/fetch_congress_bills.py && python scripts/build_bill_tracker.py
```

## Coverage notes

- The Medicare inpatient and outpatient utilization files cover Original Medicare at IPPS/OPPS hospitals.
  **Critical access hospitals are not in them.** The Hospital Service Area file and cost reports do include CAHs.
- Hospital enrollment rows include hospital units (CCN letter in the third position: Z = CAH swing bed,
  M/R = CAH psych/rehab). Count hospitals on all-digit CCNs. The November 2026 release lists 83 Kansas CAH CCNs.
- Hospital Service Area cells with 1-10 cases are suppressed (`*`), so out-of-state shares and ZIP flow HHIs
  are computed on the visible cases only and lean toward concentration.

## Network status (tested 2026-12-12; new hosts tested 2026-12-14)

See `data/host_check.json`. Dec 14 additions that work: `kslegislature.gov` / `www.kslegislature.gov` (bill status API),
`www.federalregister.gov` (API), `www.govinfo.gov` (PDF links and RSS), `download.medicaid.gov`, `chronicdata.cdc.gov`,
`dataviz.ahrq.gov` (Tableau server; public views export CSV, but state-level NHQDR views have no published link, so
nothing is pulled yet). Still failing on Dec 14:

| Host | What it blocks | Status |
|---|---|---|
| `www.cbo.gov` | CBO reports (ACA premium and mandate figures) | Allowed, but the site answers 403 to scripts and to the browser pane. |
| `wapp.capitol.tn.gov`, `www.capitol.tn.gov` | Tennessee General Assembly bills | Not allowed by the network policy. |
| `api.govinfo.gov` | GovInfo API (needs an api.data.gov key) | Not allowed; `www.govinfo.gov` links work. |

Earlier blocked or refused hosts:

| Host to allow | What it blocks | Status |
|---|---|---|
| `downloads.cms.gov` | Raw HCRIS zips (`HOSP10FY<year>.zip`) | Network policy blocks it. Note the **s**: `download.cms.gov` (NPPES) is already allowed. The curated cost report extract on data.cms.gov works meanwhile. |
| `www.ers.usda.gov` | RUCC, UIC, RUCA code files | Host is allowed, but the site answers 403 to scripted downloads. Save the four CSVs from a browser into `data/raw/usda_ers/` and rerun `fetch_usda_ers.py`. `ers.usda.gov` (no www) is also blocked by policy. |
| `meps.ahrq.gov` | MEPS-IC employer premium history for both states | Network policy blocks it. The Kansas tab carries MEPS-IC family premiums 2016-2025 as published by KFF; Tennessee has none until this host is allowed. |
