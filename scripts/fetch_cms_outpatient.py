"""Medicare Outpatient Hospitals - by Provider and Service (APC level).

Output per state: cms_outpatient_by_provider_service.csv, stacked by year.
Coverage: Original Medicare outpatient services paid under OPPS; CAHs are not included.

Usage: python scripts/fetch_cms_outpatient.py [--years 3]
"""
import argparse

from _common import STATES, cms_state_extract, run_main

ABBR = {s["abbr"]: k for k, s in STATES.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=3)
    a = ap.parse_args()
    cms_state_extract("Medicare Outpatient Hospitals - by Provider and Service",
                      slug="cms_outpatient_by_provider_service",
                      out_name="cms_outpatient_by_provider_service.csv", script=__file__,
                      state_of=lambda r: ABBR.get(r.get("Rndrng_Prvdr_State_Abrvtn", "").strip()),
                      n_versions=a.years,
                      notes="OPPS services by APC; CMS suppresses APCs with fewer than 11 beneficiaries.")


if __name__ == "__main__":
    run_main(main)
