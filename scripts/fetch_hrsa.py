"""HRSA Data Warehouse downloads: shortage areas and health center sites.

Outputs per state:
  hrsa_hpsa_primary_care.csv, hrsa_hpsa_dental.csv, hrsa_hpsa_mental_health.csv
      Health Professional Shortage Areas (designations with scores, type, status, county)
  hrsa_mua.csv           Medically Underserved Areas / Populations
  hrsa_health_center_sites.csv   HRSA-funded health center and look-alike service delivery sites

Rural health clinics are not in the HRSA warehouse; they come from CMS enrollment
(fetch_cms_enrollment.py -> cms_rhc_enrollments.csv).

Usage: python scripts/fetch_hrsa.py
"""
from _common import (STATES, TODAY, clean_path, download, raw_dir, read_csv_rows, record_source, run_main,
                     write_csv)

BASE = "https://data.hrsa.gov/DataDownload/DD_Files/"
PAGE = "https://data.hrsa.gov/data/download"
FILES = {
    "hrsa_hpsa_primary_care": ("BCD_HPSA_FCT_DET_PC.csv", "Health Professional Shortage Areas: Primary Care"),
    "hrsa_hpsa_dental": ("BCD_HPSA_FCT_DET_DH.csv", "Health Professional Shortage Areas: Dental Health"),
    "hrsa_hpsa_mental_health": ("BCD_HPSA_FCT_DET_MH.csv", "Health Professional Shortage Areas: Mental Health"),
    "hrsa_mua": ("MUA_DET.csv", "Medically Underserved Areas/Populations"),
    "hrsa_health_center_sites": ("Health_Center_Service_Delivery_and_LookAlike_Sites.csv",
                                 "Health Center Service Delivery and Look-Alike Sites"),
}
STATE_COLS = ["Primary State Abbreviation", "State Abbreviation", "Common State Abbreviation",
              "Site State Abbreviation", "HPSA State Abbreviation"]
ABBR = {s["abbr"]: k for k, s in STATES.items()}


def main():
    rd = raw_dir("hrsa")
    for slug, (fname, name) in FILES.items():
        p = download(BASE + fname, rd / fname, force=True)
        rows = list(read_csv_rows(p, encoding="latin-1"))
        col = next((c for c in STATE_COLS if rows and c in rows[0]), None) or \
            next(c for c in rows[0] if "state abbreviation" in c.lower())
        outs = []
        for s in STATES:
            outs.append(clean_path(s, f"{slug}.csv"))
            write_csv([r for r in rows if ABBR.get(r[col].strip()) == s], outs[-1], list(rows[0].keys()))
        record_source(slug, name=name, publisher="Health Resources and Services Administration", url=PAGE,
                      download_url=BASE + fname, vintage=f"current as of {TODAY} (updated daily)",
                      citation=f"Health Resources and Services Administration. {name}. HRSA Data Warehouse. "
                               f"{BASE + fname}. Accessed {TODAY}.",
                      script=__file__, outputs=outs, notes=f"State column used: {col}.")


if __name__ == "__main__":
    run_main(main)
