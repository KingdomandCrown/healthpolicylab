"""CMS Care Compare (Hospital Compare) provider data from data.cms.gov/provider-data.

Downloads each hospital dataset listed in DATASETS (whole-country CSV, to data/raw/cms_compare/)
and writes each state's rows to data/clean/<state>/compare_<slug>.csv.

Usage: python scripts/fetch_cms_hospital_compare.py [--only xubh-q36u ...]
"""
import argparse

from _common import (STATES, TODAY, clean_path, download, get_json, raw_dir, read_csv_rows,
                     record_source, run_main, write_csv)

META = "https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/{}"
# id -> short slug
DATASETS = {
    "xubh-q36u": "hospital_general_information",
    "yv7e-xc69": "timely_effective_care",
    "ynj2-r877": "complications_deaths",
    "632h-zaca": "unplanned_hospital_visits",
    "dgck-syfz": "hcahps",
    "77hc-ibv8": "healthcare_associated_infections",
    "rrqw-56er": "mspb_hospital",
    "nrth-mfg3": "spending_by_claim",
    "9n3s-kdb3": "readmissions_reduction_program",
    "yq43-i98g": "hac_reduction_program",
    "ypbt-wvdk": "hvbp_total_performance",
    "wkfw-kthe": "outpatient_imaging_efficiency",
    "nrdb-3fcy": "maternal_health",
}
STATE_COLS = ["State", "state", "STATE"]
ABBR = {s["abbr"]: k for k, s in STATES.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="dataset ids to fetch")
    a = ap.parse_args()
    rd = raw_dir("cms_compare")
    for did, slug in DATASETS.items():
        if a.only and did not in a.only:
            continue
        m = get_json(META.format(did))
        url = next(d["downloadURL"] for d in m["distribution"] if d.get("downloadURL", "").lower().endswith(".csv"))
        p = download(url, rd / f"{did}_{m['modified']}.csv")
        rows = list(read_csv_rows(p))
        col = next((c for c in STATE_COLS if rows and c in rows[0]), None)
        if not col:
            # Some program files (e.g. HRRP) have only a CCN-like Facility ID
            from _common import ccn_state
            idc = next(c for c in rows[0] if c.lower() in ("facility id", "provider id", "facility_id", "ccn"))
            st = lambda r: ccn_state(r[idc])
        else:
            st = lambda r: ABBR.get(r[col].strip())
        outs = []
        for s in STATES:
            outs.append(clean_path(s, f"compare_{slug}.csv"))
            write_csv([r for r in rows if st(r) == s], outs[-1], list(rows[0].keys()) if rows else None)
        landing = f"https://data.cms.gov/provider-data/dataset/{did}"
        record_source(f"cms_compare_{slug}", name=f"Care Compare: {m['title']}",
                      publisher="Centers for Medicare & Medicaid Services", url=landing, download_url=url,
                      vintage=f"released {m.get('released', '')}, modified {m['modified']}",
                      citation=f"Centers for Medicare & Medicaid Services. {m['title']}. Provider Data Catalog "
                               f"(Care Compare), modified {m['modified']}. {landing}. Accessed {TODAY}.",
                      script=__file__, outputs=outs)


if __name__ == "__main__":
    run_main(main)
