"""Outpatient price ratios by payer from hospitals' own posted price files (hospital price transparency).

Input: a state's cleaned posted-rate table (one row per hospital x code x payer, with median_negotiated),
built from each hospital's standard-charges file. Kansas: ks_commercial_rates_clean.csv in the project
files. Tennessee: pass the Tennessee equivalent when it exists; Kansas and Tennessee inputs and outputs
are never combined.

Each CPT/HCPCS posted rate is divided by the CY 2026 OPPS rate (Addendum B) wage-adjusted for that
hospital (data/clean/<state>/medicare_hospital_factors.csv). Comprehensive APC codes (SI J1) are left out
because Medicare's rate bundles the whole visit.

Output: data/clean/<state>/posted_op_ratios_by_payer.csv (hospital x payer group: codes, median ratio)
        data/clean/<state>/posted_op_ratios_statewide.csv (payer group: hospitals, codes, median ratio)

Usage: python scripts/build_posted_op_ratios.py --state ks --input <path to ks_commercial_rates_clean.csv>
"""
import argparse
import csv
import statistics as stx
from collections import defaultdict

from _common import DATA, STATES, TODAY, clean_path, record_source, run_main, write_csv

SEPARATE_SI = {"S", "T", "V", "Q1", "Q3", "J2"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", choices=list(STATES), required=True)
    ap.add_argument("--input", required=True)
    a = ap.parse_args()
    st = a.state
    addb = {}
    with open(DATA / "reference" / "opps_addendum_b.csv") as f:
        for r in csv.DictReader(f):
            if r["payment_rate"] and r["status_indicator"] in SEPARATE_SI:
                addb[r["hcpcs"]] = float(r["payment_rate"])
    with open(clean_path(st, "medicare_hospital_factors.csv")) as f:
        fac = {r["ccn"]: (float(r["opps_wage_factor"]), r["hospital"], r["cah"]) for r in csv.DictReader(f)}
    by = defaultdict(list)
    with open(a.input, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            c = (r.get("ccn") or "").strip()
            if c not in fac or not c.startswith(STATES[st]["ccn"]) or r["code"] not in addb:
                continue
            try:
                v = float(r["median_negotiated"])
            except ValueError:
                continue
            ratio = v / (addb[r["code"]] * fac[c][0])
            if 0.2 <= ratio <= 15:
                by[(c, r["payer_group"])].append(ratio)
    rows = [{"ccn": c, "hospital": fac[c][1], "cah": fac[c][2], "payer_group": p, "codes": len(v),
             "median_ratio": round(stx.median(v), 3)} for (c, p), v in sorted(by.items())]
    p1 = clean_path(st, "posted_op_ratios_by_payer.csv")
    write_csv(rows, p1)
    sw = defaultdict(list)
    for r in rows:
        if r["codes"] >= 5:
            sw[r["payer_group"]].append(r["median_ratio"])
    p2 = clean_path(st, "posted_op_ratios_statewide.csv")
    write_csv([{"payer_group": k, "hospitals": len(v), "median_of_hospital_medians": round(stx.median(v), 3)}
               for k, v in sorted(sw.items())], p2)
    record_source(f"posted_op_ratios_{st}", name=f"{STATES[st]['name']} hospital posted outpatient rates vs Medicare OPPS",
                  publisher="Hospitals' price transparency files (45 CFR 180), compiled by the lab",
                  url="https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency",
                  vintage="Hospital standard-charge files as compiled in the lab, 2026",
                  citation=(f"{STATES[st]['name']} hospitals' standard-charge files (hospital price transparency), compiled by the "
                            f"Health Policy Lab; Medicare yardstick CY 2026 OPPS Addendum B. Accessed {TODAY}."),
                  script=__file__, outputs=[p1, p2],
                  notes="Separately paid OPPS codes only (SI S,T,V,Q1,Q3,J2). Hospitals with at least 5 priced codes in the statewide table.")


if __name__ == "__main__":
    run_main(main)
