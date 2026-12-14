"""Run the whole pipeline in priority order: host check, hospital volume and service area first,
then everything else. A blocked source is reported and the run continues.

Usage: python scripts/fetch_all.py [--skip nppes census]
"""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDER = [
    ("hosts", ["check_hosts.py"]),
    ("inpatient", ["fetch_cms_inpatient.py"]),
    ("outpatient", ["fetch_cms_outpatient.py"]),
    ("service_area", ["fetch_cms_service_area.py", "--years", "3"]),
    ("enrollment", ["fetch_cms_enrollment.py"]),
    ("compare", ["fetch_cms_hospital_compare.py"]),
    ("cost_report", ["fetch_cms_cost_report.py", "--hcris-raw"]),
    ("physician", ["fetch_cms_physician.py"]),
    ("hrsa", ["fetch_hrsa.py"]),
    ("ers", ["fetch_usda_ers.py"]),
    ("places", ["fetch_cdc_places.py"]),
    ("census", ["fetch_census_acs.py"]),
    ("nppes", ["fetch_nppes.py"]),
    ("payment_rates", ["fetch_cms_payment_rates.py"]),
    ("tenncare", ["fetch_tenncare_actuarial.py"]),
    ("meps_ic", ["fetch_meps_ic.py"]),
    ("medicaid_gov", ["fetch_medicaid_gov.py"]),
    ("cms64_fmr", ["fetch_cms64_fmr.py"]),
    # TiC files need signed links: run fetch_bcbs_tic.py by hand with --urls or --toc
    ("medicaid_dl", ["fetch_medicaid_download.py"]),
    ("places_trend", ["fetch_cdc_places_trend.py"]),
    ("govdata_web", ["build_govdata.py"]),
    ("bills", ["fetch_congress_bills.py"]),
    ("state_bills", ["fetch_ks_legislature.py"]),
    ("rules", ["fetch_federal_rules.py"]),
    ("bills_web", ["build_bill_tracker.py"]),
    ("affordability", ["fetch_affordability.py"]),
    ("afford_build", ["build_affordability.py"]),
    ("afford_js", ["build_afford_js.py"]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip", nargs="*", default=[])
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args()
    failed = []
    for name, cmd in ORDER:
        if name in a.skip or (a.only and name not in a.only):
            continue
        print(f"\n== {name}", flush=True)
        rc = subprocess.call([sys.executable, str(HERE / cmd[0]), *cmd[1:]], cwd=HERE)
        if rc:
            failed.append(f"{name} (exit {rc})")
    print("\nDone." + (f" Failed or blocked: {', '.join(failed)}" if failed else " All steps succeeded."))


if __name__ == "__main__":
    main()
