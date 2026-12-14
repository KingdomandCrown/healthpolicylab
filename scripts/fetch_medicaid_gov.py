"""Medicaid managed care and spending data for Kansas (KanCare) and Tennessee (TennCare) from data.medicaid.gov.

Uses the data.medicaid.gov datastore query API (the bulk CSVs sit on download.medicaid.gov, which the
environment does not allow). Each dataset is filtered server-side to one state at a time, so Kansas and
Tennessee rows are written to separate files and never mixed.

Datasets:
  mc_enrollment_by_plan     Managed Care Enrollment by Program and Plan (MCO-level enrollment, by year)
  mc_enrollment_summary     Managed Care Enrollment Summary (total, comprehensive MCO, any MC)
  mc_programs               Managed Care Programs by State (program features, plans, populations)
  mc_share                  Share of Medicaid Enrollees in Managed Care
  applications_enrollment   State Medicaid and CHIP Applications, Eligibility Determinations, and Enrollment
CMS-64 spending by service category is in fetch_cms64_fmr.py (the data.medicaid.gov copy stops at FY2016).

Output: data/clean/{ks,tn}/medicaid_gov_<key>.csv

Usage: python scripts/fetch_medicaid_gov.py [--only cms64_financial ...]
"""
from __future__ import annotations

import argparse
import time

import requests

from _common import STATES, TODAY, BlockedHost, clean_path, log, record_source, run_main, write_csv

API = "https://data.medicaid.gov/api/1"
DATASETS = {
    "mc_enrollment_by_plan": ("0bef7b8a-c663-5b14-9a46-0b5c2b86b0fe", "Managed Care Enrollment by Program and Plan"),
    "mc_enrollment_summary": ("52ed908b-0cb8-5dd2-846d-99d4af12b369", "Managed Care Enrollment Summary"),
    "mc_programs": ("0e112ea8-8e8e-5dee-a7e2-7ed551c3baa4", "Managed Care Programs by State"),
    "mc_share": ("79692ea5-21e1-56bf-8149-97d437120c4b", "Share of Medicaid Enrollees in Managed Care"),
    "applications_enrollment": ("6165f45b-ca93-5bb5-9d06-db29c692a360",
                                "State Medicaid and CHIP Applications, Eligibility Determinations, and Enrollment Data"),
}
STATE_COLS = ["state", "state_name", "state_abbreviation", "state_code", "geography", "location"]


def q(url: str, params: dict) -> dict:
    for i in range(4):
        try:
            r = requests.get(url, params=params, timeout=180)
        except requests.exceptions.ProxyError as e:
            raise BlockedHost("data.medicaid.gov refused by network policy") from e
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** i)
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def state_column(ds: str) -> str:
    j = q(f"{API}/datastore/query/{ds}/0", {"limit": 1})
    fields = next(iter(j["schema"].values()))["fields"]
    col = next((c for c in STATE_COLS if c in fields), None)
    if not col:
        raise RuntimeError(f"No state column in {ds}: {list(fields)[:12]}")
    return col


def rows_for(ds: str, col: str, value: str) -> list[dict]:
    out, off = [], 0
    while True:
        j = q(f"{API}/datastore/query/{ds}/0", {
            "limit": 500, "offset": off, "conditions[0][property]": col,
            "conditions[0][value]": value, "conditions[0][operator]": "="})
        res = j.get("results", [])
        out += res
        off += len(res)
        if not res or off >= j.get("count", 0):
            return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    for key, (ds, title) in DATASETS.items():
        if a.only and key not in a.only:
            continue
        col = state_column(ds)
        outs = []
        for st, s in STATES.items():
            rows = []
            for v in (s["name"], s["abbr"]):
                rows = rows_for(ds, col, v)
                if rows:
                    break
            for r in rows:
                r.pop("location", None)
            p = clean_path(st, f"medicaid_gov_{key}.csv")
            write_csv(rows, p)
            outs.append(p)
        record_source(f"medicaid_gov_{key}", name=title, publisher="Centers for Medicare & Medicaid Services (data.medicaid.gov)",
                      url=f"https://data.medicaid.gov/dataset/{ds}", download_url=f"{API}/datastore/query/{ds}/0",
                      vintage="latest release on data.medicaid.gov",
                      citation=(f"Centers for Medicare & Medicaid Services. {title}. data.medicaid.gov. "
                                f"https://data.medicaid.gov/dataset/{ds}. Accessed {TODAY}."),
                      script=__file__, outputs=outs)


if __name__ == "__main__":
    run_main(main)
