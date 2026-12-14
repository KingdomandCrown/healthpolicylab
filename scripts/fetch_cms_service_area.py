"""CMS Hospital Service Area file: Medicare inpatient stays by hospital and patient ZIP code.

The file covers Original Medicare inpatient claims (MedPAR) at short-stay and critical access
hospitals, so it is the best public source for where each hospital's patients live.

Outputs per state (data/clean/ks/, data/clean/tn/):
  cms_hsa_flows.csv            every hospital-by-ZIP row where the hospital is in the state OR the
                               patient ZIP is in the state (captures residents who leave the state,
                               e.g. Kansans treated at Kansas City, Missouri hospitals). Columns
                               hosp_in_state and zip_in_state flag each side.
  cms_hsa_hospital_summary.csv one row per in-state hospital: cases, days, charges, ZIPs served,
                               share of cases from in-state residents, primary service area (PSA)
                               ZIPs = smallest set of ZIPs that supplies 75% of cases.
  cms_hsa_zip_summary.csv      one row per in-state patient ZIP: cases, top hospital and its share,
                               share treated out of state, and patient-flow HHI across hospitals.

State is assigned from the CCN prefix (KS 17, TN 44) and the ZIP3 prefix (KS 660-679, TN 370-385).
CMS suppresses cells with 1-10 cases; those rows are kept with blank counts and excluded from sums.

Usage: python scripts/fetch_cms_service_area.py [--years 1]
"""
import argparse
from collections import defaultdict

from _common import (STATES, ccn_state, clean_path, cms_citation, cms_versions, download,
                     raw_dir, read_csv_rows, record_source, run_main, write_csv, zip_state)

PSA_SHARE = 0.75


def clean(x):
    """Strip padding; CMS marks suppressed cells (1-10 cases) with '*', kept as '*'."""
    return str(x or "").strip()


def num(x):
    x = str(x or "").replace(",", "").strip()
    try:
        return float(x)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=1, help="years of the flow file to stack")
    a = ap.parse_args()
    versions = cms_versions("Hospital Service Area")[-a.years:]
    rd = raw_dir("cms/cms_hospital_service_area")
    flows = {k: [] for k in STATES}
    for v in versions:
        p = download(v["csv"], rd / f"{v['vintage']}_{v['csv'].rsplit('/', 1)[-1]}")
        yr = v["vintage"][:4]
        for r in read_csv_rows(p):
            ccn = str(r.get("MEDICARE_PROV_NUM", "")).strip().zfill(6)
            z = str(r.get("ZIP_CD_OF_RESIDENCE", "")).strip().zfill(5)
            hs, zs = ccn_state(ccn), zip_state(z)
            row = {"data_year": yr, "ccn": ccn, "patient_zip": z,
                   "cases": clean(r.get("TOTAL_CASES")), "days": clean(r.get("TOTAL_DAYS_OF_CARE")),
                   "charges": clean(r.get("TOTAL_CHARGES"))}
            for s in {hs, zs} - {None}:
                flows[s].append({**row, "hosp_in_state": int(hs == s), "zip_in_state": int(zs == s)})

    latest = versions[-1]
    ly = latest["vintage"][:4]
    outputs = []
    for s, rows in flows.items():
        outputs.append(clean_path(s, "cms_hsa_flows.csv"))
        write_csv(rows, outputs[-1])
        cur = [r for r in rows if r["data_year"] == ly]

        # Hospital summary
        h = defaultdict(lambda: {"cases": 0.0, "days": 0.0, "charges": 0.0, "instate": 0.0,
                                 "zips": {}, "suppressed_rows": 0})
        for r in cur:
            if not r["hosp_in_state"]:
                continue
            d = h[r["ccn"]]
            c = num(r["cases"])
            if c is None:
                d["suppressed_rows"] += 1
                continue
            d["cases"] += c
            d["days"] += num(r["days"]) or 0
            d["charges"] += num(r["charges"]) or 0
            d["instate"] += c if r["zip_in_state"] else 0
            d["zips"][r["patient_zip"]] = d["zips"].get(r["patient_zip"], 0) + c
        hs_rows = []
        for ccn, d in sorted(h.items()):
            ranked = sorted(d["zips"].items(), key=lambda kv: -kv[1])
            psa, acc = [], 0.0
            for z, c in ranked:
                if d["cases"] and acc / d["cases"] >= PSA_SHARE:
                    break
                psa.append(z)
                acc += c
            hs_rows.append({
                "data_year": ly, "ccn": ccn, "cases": int(d["cases"]), "days": int(d["days"]),
                "charges": round(d["charges"]), "zips_served": len(ranked),
                "suppressed_rows": d["suppressed_rows"],
                "share_cases_in_state_residents": round(d["instate"] / d["cases"], 4) if d["cases"] else "",
                "top_zip": ranked[0][0] if ranked else "",
                "top_zip_share": round(ranked[0][1] / d["cases"], 4) if ranked and d["cases"] else "",
                "psa_zip_count": len(psa), "psa_zips": " ".join(psa),
            })
        outputs.append(clean_path(s, "cms_hsa_hospital_summary.csv"))
        write_csv(hs_rows, outputs[-1])

        # ZIP summary
        zz = defaultdict(dict)
        for r in cur:
            if not r["zip_in_state"]:
                continue
            c = num(r["cases"])
            if c:
                zz[r["patient_zip"]][r["ccn"]] = zz[r["patient_zip"]].get(r["ccn"], 0) + c
        z_rows = []
        for z, hc in sorted(zz.items()):
            tot = sum(hc.values())
            top = max(hc.items(), key=lambda kv: kv[1])
            out_state = sum(c for k, c in hc.items() if ccn_state(k) != s)
            z_rows.append({
                "data_year": ly, "patient_zip": z, "cases": int(tot), "hospitals_used": len(hc),
                "top_ccn": top[0], "top_ccn_share": round(top[1] / tot, 4),
                "share_out_of_state": round(out_state / tot, 4),
                "flow_hhi": round(sum((c / tot * 100) ** 2 for c in hc.values())),
            })
        outputs.append(clean_path(s, "cms_hsa_zip_summary.csv"))
        write_csv(z_rows, outputs[-1])

    vint = latest["vintage"] if len(versions) == 1 else f"{versions[0]['vintage'][:4]}-{ly}"
    record_source("cms_hospital_service_area", name="Hospital Service Area File",
                  publisher="Centers for Medicare & Medicaid Services", url=latest["landing"],
                  download_url=latest["csv"], vintage=vint,
                  citation=cms_citation("Hospital Service Area", latest["vintage"], latest["landing"]),
                  script=__file__, outputs=outputs,
                  notes="Original Medicare inpatient stays by hospital CCN and beneficiary ZIP; cells of 1-10 "
                        "cases suppressed. PSA = smallest ZIP set supplying 75% of a hospital's cases. "
                        "Flow HHI uses Medicare patient shares by hospital (facility level, not system).")


if __name__ == "__main__":
    run_main(main)
