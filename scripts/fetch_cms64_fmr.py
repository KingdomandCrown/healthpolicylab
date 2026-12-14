"""CMS-64 Medicaid Financial Management Reports (FMR): net Medicaid spending by service category.

Source: CMS, Expenditure Reports From MBES/CBES (www.medicaid.gov). One workbook per federal fiscal year
with a sheet per state for the Medical Assistance Program (MAP) and Administration (ADM). Lines include
MCO capitation ("Medicaid - MCO"), inpatient and mental-health DSH, supplemental payments, GME, drug
rebate offsets, and each service category.

Output: data/clean/ks/cms64_fmr.csv (Kansas sheets only) and data/clean/tn/cms64_fmr.csv (Tennessee only).
Long format: fiscal_year, program (MAP/ADM), service_category, total_computable, federal_share, state_share.

Usage: python scripts/fetch_cms64_fmr.py [--years 2014-2025]
"""
from __future__ import annotations

import argparse
import io
import re
import zipfile

import pandas as pd
import requests

from _common import STATES, TODAY, BlockedHost, clean_path, log, raw_dir, record_source, run_main, write_csv

PAGE = ("https://www.medicaid.gov/medicaid/financial-management/state-budget-expenditure-reporting-for-medicaid-and-chip/"
        "expenditure-reports-mbes/cbes")


def links() -> dict[int, str]:
    try:
        html = requests.get(PAGE, timeout=120).text
    except requests.exceptions.ProxyError as e:
        raise BlockedHost("www.medicaid.gov refused by network policy") from e
    return {int(y): "https://www.medicaid.gov" + u
            for u, y in re.findall(r'href="(/[^"]*financial-management-report-fy(\d{4})\.zip)"', html)}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_sheet(df: pd.DataFrame, fy: int, program: str) -> list[dict]:
    hdr = next((i for i in range(min(15, len(df))) if str(df.iat[i, 0]).strip().lower() == "service category"), None)
    if hdr is None:
        return []
    cols = [re.sub(r"\s+", " ", str(c)).strip().lower() for c in df.iloc[hdr]]
    ix = {k: next((j for j, c in enumerate(cols) if c == k), None)
          for k in ("total computable", "federal share", "state share")}
    out = []
    for i in range(hdr + 1, len(df)):
        cat = str(df.iat[i, 0]).strip()
        if not cat or cat == "nan":
            continue
        out.append({"fiscal_year": fy, "program": program, "service_category": cat,
                    "total_computable": num(df.iat[i, ix["total computable"]]) if ix["total computable"] is not None else None,
                    "federal_share": num(df.iat[i, ix["federal share"]]) if ix["federal share"] is not None else None,
                    "state_share": num(df.iat[i, ix["state share"]]) if ix["state share"] is not None else None})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2014-2025")
    a = ap.parse_args()
    y0, y1 = (int(x) for x in a.years.split("-"))
    rd = raw_dir("cms64_fmr")
    rows = {k: [] for k in STATES}
    L = links()
    for fy in range(y0, y1 + 1):
        if fy not in L:
            log(f"  FY{fy}: no link")
            continue
        p = rd / f"fmr_fy{fy}.zip"
        if not p.exists():
            p.write_bytes(requests.get(L[fy], timeout=300).content)
        with zipfile.ZipFile(p) as z:
            name = next((n for n in z.namelist() if "net expenditures" in n.lower() and "chip" not in n.lower()
                         and n.lower().endswith((".xlsx", ".xls"))), None)
            if not name:
                log(f"  FY{fy}: no Medicaid net expenditures workbook in zip ({z.namelist()[:4]})")
                continue
            book = pd.read_excel(io.BytesIO(z.read(name)), sheet_name=None, header=None)
        for k, s in STATES.items():
            for sheet, df in book.items():
                m = re.match(r"(MAP|ADM)\s*-\s*(.+)$", sheet.strip())
                if m and m.group(2).strip().lower() == s["name"].lower():
                    rows[k] += parse_sheet(df, fy, m.group(1))
        log(f"  FY{fy}: KS {sum(r['fiscal_year'] == fy for r in rows['ks'])} rows, TN {sum(r['fiscal_year'] == fy for r in rows['tn'])} rows")
    outs = []
    for k in STATES:
        p = clean_path(k, "cms64_fmr.csv")
        write_csv(rows[k], p)
        outs.append(p)
    record_source("cms64_fmr", name="Medicaid Financial Management Report (CMS-64 net expenditures)",
                  publisher="Centers for Medicare & Medicaid Services", url=PAGE, vintage=f"FY{y0}-FY{y1}",
                  citation=(f"Centers for Medicare & Medicaid Services. Medicaid Financial Management Reports, FY {y0}-{y1} "
                            f"(Expenditure Reports From MBES/CBES). www.medicaid.gov. {PAGE}. Accessed {TODAY}."),
                  script=__file__, outputs=outs,
                  notes="Net of collections. Federal fiscal years. MCO capitation is the 'Medicaid - MCO' line.")


if __name__ == "__main__":
    run_main(main)
