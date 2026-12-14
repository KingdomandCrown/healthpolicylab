"""Hospital cost reports (HCRIS, form CMS-2552-10).

Two paths:
  1. Default: CMS "Hospital Provider Cost Report" on data.cms.gov, a curated one-row-per-report
     extract of HCRIS (beds, days by payer, discharges, FTEs, charges, revenue, costs, income,
     balance sheet, charity care, bad debt). Writes data/clean/<state>/cms_hospital_cost_report.csv
     stacked by fiscal year.
  2. --hcris-raw: the full HCRIS public-use files (HOSP10FY<year>.zip: RPT, NMRC, ALPHA tables) from
     downloads.cms.gov, trimmed to each state's reports. Needed for worksheet lines the curated
     extract lacks (e.g. S-10 detail, G-2 by line). Writes cms_hcris_rpt_<year>.csv plus gzipped
     cms_hcris_nmrc_<year>.csv.gz and cms_hcris_alpha_<year>.csv.gz (read with pandas.read_csv).

Usage: python scripts/fetch_cms_cost_report.py [--years 5] [--hcris-raw 2024 2023]
"""
import argparse
import csv
import io
import zipfile

from _common import (STATES, TODAY, BlockedHost, ccn_state, clean_path, cms_state_extract, download,
                     log, raw_dir, record_source, run_main, write_csv)

ABBR = {s["abbr"]: k for k, s in STATES.items()}
HCRIS_URL = "https://downloads.cms.gov/FILES/HCRIS/HOSP10FY{year}.zip"
HCRIS_PAGE = "https://www.cms.gov/data-research/statistics-trends-and-reports/cost-reports/hospital-2010-form"


def hcris_raw(years):
    rd = raw_dir("cms/hcris")
    for y in years:
        url = HCRIS_URL.format(year=y)
        try:
            p = download(url, rd / f"HOSP10FY{y}.zip")
        except BlockedHost as e:
            log(f"BLOCKED: {e}")
            record_source("cms_hcris_raw", name="HCRIS Hospital Cost Report public use files (2552-10)",
                          publisher="Centers for Medicare & Medicaid Services", url=HCRIS_PAGE,
                          download_url=url, vintage=f"FY{y}", status="blocked: downloads.cms.gov",
                          citation=f"Centers for Medicare & Medicaid Services. Hospital Cost Report (CMS-2552-10) "
                                   f"public use file, FY{y}. {HCRIS_PAGE}. Accessed {TODAY}.",
                          script=__file__,
                          notes="Allow downloads.cms.gov (with the s) to fetch the raw HCRIS zips.")
            return
        z = zipfile.ZipFile(p)
        names = {n.split("_")[-1].split(".")[0].upper(): n for n in z.namelist()}
        rpt = names.get("RPT")
        keep = {k: set() for k in STATES}
        outs = []
        with z.open(rpt) as f:
            rows = list(csv.reader(io.TextIOWrapper(f, "latin-1")))
        hdr = ["rpt_rec_num", "prvdr_ctrl_type_cd", "prvdr_num", "npi", "rpt_stus_cd", "fy_bgn_dt", "fy_end_dt",
               "proc_dt", "initl_rpt_sw", "last_rpt_sw", "trnsmtl_num", "fi_num", "adr_vndr_cd", "fi_creat_dt",
               "util_cd", "npr_dt", "spec_ind", "fi_rcpt_dt"]
        by = {k: [] for k in STATES}
        for r in rows:
            s = ccn_state(r[2])
            if s:
                keep[s].add(r[0])
                by[s].append(dict(zip(hdr, r)))
        for s in STATES:
            outs.append(clean_path(s, f"cms_hcris_rpt_{y}.csv"))
            write_csv(by[s], outs[-1], hdr)
        for tab, cols in (("NMRC", ["rpt_rec_num", "wksht_cd", "line_num", "clmn_num", "itm_val_num"]),
                          ("ALPHA", ["rpt_rec_num", "wksht_cd", "line_num", "clmn_num", "itm_alphnmrc_itm_txt"])):
            if tab not in names:
                continue
            by = {k: [] for k in STATES}
            with z.open(names[tab]) as f:
                for r in csv.reader(io.TextIOWrapper(f, "latin-1")):
                    for s in STATES:
                        if r[0] in keep[s]:
                            by[s].append(dict(zip(cols, r)))
            for s in STATES:
                outs.append(clean_path(s, f"cms_hcris_{tab.lower()}_{y}.csv.gz"))
                write_csv(by[s], outs[-1], cols)
        record_source(f"cms_hcris_raw_{y}", name=f"HCRIS Hospital Cost Report public use file FY{y} (2552-10)",
                      publisher="Centers for Medicare & Medicaid Services", url=HCRIS_PAGE, download_url=url,
                      vintage=f"FY{y}", script=__file__, outputs=outs,
                      citation=f"Centers for Medicare & Medicaid Services. Hospital Cost Report (CMS-2552-10) "
                               f"public use file, FY{y}. {HCRIS_PAGE}. Accessed {TODAY}.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--hcris-raw", nargs="*", type=int, default=None, help="fiscal years of raw HCRIS to fetch")
    a = ap.parse_args()
    cms_state_extract("Hospital Provider Cost Report", slug="cms_hospital_cost_report",
                      out_name="cms_hospital_cost_report.csv", script=__file__,
                      state_of=lambda r: ABBR.get((r.get("State Code") or "").strip()), n_versions=a.years,
                      notes="Curated HCRIS extract; one row per submitted report. data_year is the CMS release "
                            "year; use Fiscal Year Begin/End Date for the reporting period.")
    if a.hcris_raw is not None:
        hcris_raw(a.hcris_raw or [2024])


if __name__ == "__main__":
    run_main(main)
