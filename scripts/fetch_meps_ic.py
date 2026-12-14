"""MEPS Insurance Component (MEPS-IC): employer-sponsored insurance by state, private sector, every year.

Source: AHRQ MEPS-IC state tables page (meps.ahrq.gov/mepsweb/data_stats/state_tables.jsp). For each state
AHRQ posts one workbook per year (1996-2025, no 2007 survey) plus pooled 3-year workbooks from 2018-2020 on.
Sheet "Table II" holds every Series II estimate by firm size: premiums (II.C single, II.D family, II.E
employee-plus-one), employee contributions, deductibles, offer and take-up rates, enrollment.

Outputs (Kansas and Tennessee never mixed; the United States rows are the benchmark in both):
  data/clean/ks/meps_ic_state_tables.csv   Kansas + United States, all Table II rows, all years
  data/clean/tn/meps_ic_state_tables.csv   Tennessee + United States
  data/clean/{ks,tn}/meps_ic_premiums.csv  premium, contribution and deductible rows, one row per year

Usage: python scripts/fetch_meps_ic.py
"""
from __future__ import annotations

import re

import pandas as pd
import requests

from _common import STATES, TODAY, BlockedHost, clean_path, log, raw_dir, record_source, run_main, write_csv

PAGE = "https://meps.ahrq.gov/mepsweb/data_stats/state_tables.jsp"
REGION = {"Kansas": 14, "Tennessee": 33, "United States": 35}


def get(url: str, **kw) -> requests.Response:
    try:
        r = requests.get(url, timeout=120, **kw)
    except requests.exceptions.ProxyError as e:
        raise BlockedHost("meps.ahrq.gov refused by network policy") from e
    r.raise_for_status()
    return r


def links_for(geo: str) -> list[str]:
    html = get(PAGE, params={"regionid": REGION[geo], "year": -1}).text
    return sorted(set(re.findall(r'href="\./(summ_tables/insr/excel/[^"]+\.xlsx?)"', html)))


def num(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None, ""
    s = str(v).strip()
    flag = "*" if "*" in s else ""
    s = s.replace("*", "").replace(",", "").replace("$", "").strip()
    pct = s.endswith("%")
    s = s.rstrip("%")
    try:
        x = float(s)
    except ValueError:
        return None, s  # "suppressed" and similar
    return (x / 100 if pct else x), flag


def parse(path, geo: str, period: str) -> list[dict]:
    x = pd.read_excel(path, sheet_name="Table II", header=None)
    hdr_row = next(i for i in range(min(8, len(x))) if str(x.iat[i, 0]).strip().startswith("Table No"))
    hdr = [re.sub(r"\s+", " ", str(h)).strip() for h in x.iloc[hdr_row]]
    want = {"Total": "total", "Less than 50 employees": "lt50", "50 or more employees": "ge50"}
    idx = {k: hdr.index(k) for k in want if k in hdr}
    se = {k: hdr.index("Std. Err. " + k) for k in want if "Std. Err. " + k in hdr}
    out = []
    for i in range(hdr_row + 1, len(x)):
        tno = str(x.iat[i, 0]).strip()
        if not re.match(r"II\.[A-Z]", tno):
            continue
        r = {"geography": geo, "period": period, "year": int(period[-4:]), "pooled_3yr": "-" in period,
             "table_no": tno, "description": re.sub(r"\s+", " ", str(x.iat[i, 1])).strip()}
        for k, short in want.items():
            v, f = num(x.iat[i, idx[k]]) if k in idx else (None, "")
            s, _ = num(x.iat[i, se[k]]) if k in se else (None, "")
            r[short], r[short + "_se"], r[short + "_flag"] = v, s, f
        out.append(r)
    return out


MEASURES = {  # Table II numbers are stable across 1996-2025
    "II.C.1": "single_premium", "II.C.2": "single_employee_contribution", "II.C.3": "single_employee_share",
    "II.D.1": "family_premium", "II.D.2": "family_employee_contribution", "II.D.3": "family_employee_share",
    "II.E.1": "plus_one_premium", "II.E.2": "plus_one_employee_contribution", "II.E.3": "plus_one_employee_share",
    "II.F.1": "pct_enrollees_with_deductible", "II.F.2": "single_deductible", "II.F.3": "family_deductible",
    "II.F.12": "pct_single_in_hdhp", "II.F.15": "pct_family_in_hdhp",
}


def main():
    rd = raw_dir("meps_ic")
    rows = {g: [] for g in REGION}
    for geo in REGION:
        for link in links_for(geo):
            p = rd / link.rsplit("/", 1)[-1]
            if not p.exists():
                p.write_bytes(get("https://meps.ahrq.gov/mepsweb/data_stats/" + link).content)
            period = re.search(r"(\d{4}(?:-\d{4})?)\.xlsx?$", link).group(1)
            try:
                rows[geo] += parse(p, geo, period)
            except Exception as e:  # one odd workbook should not stop the series
                log(f"  {p.name}: {type(e).__name__} {e}")
        log(f"  {geo}: {len(rows[geo]):,} rows")
    outs = []
    for k, s in STATES.items():
        both = rows[s["name"]] + rows["United States"]
        p = clean_path(k, "meps_ic_state_tables.csv")
        write_csv(both, p)
        prem = []
        for geo in (s["name"], "United States"):
            by = {}
            for r in rows[geo]:
                m = MEASURES.get(r["table_no"])
                if m and not r["pooled_3yr"]:
                    d = by.setdefault(r["year"], {"geography": geo, "year": r["year"]})
                    d.setdefault(m, r["total"])
                    d.setdefault(m + "_se", r["total_se"])
            prem += [by[y] for y in sorted(by)]
        cols = ["geography", "year"] + [c for m in MEASURES.values() for c in (m, m + "_se")]
        p2 = clean_path(k, "meps_ic_premiums.csv")
        write_csv(prem, p2, cols)
        outs += [p, p2]
    record_source("ahrq_meps_ic_state", name="MEPS Insurance Component State Tables, Table II (private sector by firm size)",
                  publisher="Agency for Healthcare Research and Quality", url=PAGE,
                  download_url="https://meps.ahrq.gov/mepsweb/data_stats/summ_tables/insr/excel/", vintage="1996-2025 (no 2007 survey)",
                  citation=(f"Agency for Healthcare Research and Quality. Medical Expenditure Panel Survey Insurance Component, "
                            f"State Tables (Table II), 1996-2025. meps.ahrq.gov. {PAGE}. Accessed {TODAY}."),
                  script=__file__, outputs=outs,
                  notes=("Private-sector establishments. Nominal dollars. Percent values stored as fractions. '*' flag = AHRQ "
                         "relative standard error warning. Pooled 3-year files are in the state_tables file only."))


if __name__ == "__main__":
    run_main(main)
