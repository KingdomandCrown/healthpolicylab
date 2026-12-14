"""Medicare Inpatient Hospitals (Medicare Provider Utilization and Payment Data).

Outputs per state (data/clean/ks/, data/clean/tn/):
  cms_inpatient_by_provider.csv          discharges, days, payments by hospital, stacked by year
  cms_inpatient_by_provider_service.csv  discharges and average payments by hospital and MS-DRG (latest year)

Coverage note: these files cover Original Medicare (Part A fee-for-service) inpatient stays at
IPPS hospitals. Critical access hospitals are not included, so the Kansas file holds far fewer
hospitals than the lab's 141. Use cost reports (fetch_cms_cost_report.py) for all-payer totals.

Usage: python scripts/fetch_cms_inpatient.py [--years 5] [--service-years 1]
"""
import argparse

from _common import STATES, cms_state_extract, run_main

STATE_COL = "Rndrng_Prvdr_State_Abrvtn"
ABBR = {s["abbr"]: k for k, s in STATES.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=5, help="years of the by-provider file to stack")
    ap.add_argument("--service-years", type=int, default=1, help="years of the DRG-level file")
    a = ap.parse_args()
    st = lambda r: ABBR.get(r.get(STATE_COL, "").strip())
    cms_state_extract("Medicare Inpatient Hospitals - by Provider", slug="cms_inpatient_by_provider",
                      out_name="cms_inpatient_by_provider.csv", script=__file__, state_of=st,
                      n_versions=a.years,
                      notes="Original Medicare fee-for-service inpatient stays at IPPS hospitals; CAHs excluded.")
    cms_state_extract("Medicare Inpatient Hospitals - by Provider and Service",
                      slug="cms_inpatient_by_provider_service",
                      out_name="cms_inpatient_by_provider_service.csv", script=__file__, state_of=st,
                      n_versions=a.service_years,
                      notes="MS-DRG level; CMS suppresses DRGs with fewer than 11 discharges at a hospital.")


if __name__ == "__main__":
    run_main(main)
