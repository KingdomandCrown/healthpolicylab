"""MEPS Insurance Component (MEPS-IC): employer-sponsored premiums by state, private sector.

Source: AHRQ, Medical Expenditure Panel Survey Insurance Component, State and Metro Area tables,
Series II (private-sector establishments). Tables pulled for every year AHRQ posts:
  II.C.1  average total single premium per enrolled employee
  II.C.2  average employee contribution, single
  II.D.1  average total family premium per enrolled employee
  II.D.2  average employee contribution, family
  II.E.1  average total employee-plus-one premium per enrolled employee
  II.E.2  average employee contribution, employee-plus-one

Output: data/clean/ks/meps_ic_premiums.csv and data/clean/tn/meps_ic_premiums.csv (that state's row plus
the United States row as the benchmark, with standard errors). No Kansas row goes to the Tennessee file
or the reverse.

Host: meps.ahrq.gov (must be allowed in the environment's network settings).

Usage: python scripts/fetch_meps_ic.py [--years 2015-2025]
"""
from __future__ import annotations

import argparse
import html
import re

import requests

from _common import STATES, TODAY, BlockedHost, clean_path, log, raw_dir, record_source, run_main, write_csv

BASE = "https://meps.ahrq.gov/data_stats/summ_tables/insr/state/series_2/{year}/{table}.htm"
TABLES = {"tiic1": "single_total", "tiic2": "single_employee_contribution",
          "tiid1": "family_total", "tiid2": "family_employee_contribution",
          "tiie1": "plus_one_total", "tiie2": "plus_one_employee_contribution"}
HDR = {"User-Agent": "Mozilla/5.0 (pipeline; +https://github.com/KingdomandCrown/healthpolicylab)"}
CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)


def cells(row: str) -> list[str]:
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in CELL.findall(row)]


def num(s: str):
    s = s.replace("$", "").replace(",", "").replace("*", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse(page: str, want: set[str]) -> dict[str, tuple]:
    """Return {state_name: (estimate, standard_error)} from the 'Total' (all firm sizes) column."""
    out = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        c = cells(row)
        if len(c) >= 3 and c[0] in want:
            est = num(c[1])
            se = None
            # AHRQ pages put standard errors either in the next column or in a separate SE table below
            if len(c) > 2 and num(c[2]) is not None and num(c[2]) < (est or 0) / 5:
                se = num(c[2])
            out.setdefault(c[0], (est, se))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2015-2025")
    a = ap.parse_args()
    y0, y1 = (int(x) for x in a.years.split("-"))
    want = {s["name"] for s in STATES.values()} | {"United States"}
    rd = raw_dir("meps_ic")
    rows = {k: [] for k in STATES}
    for year in range(y0, y1 + 1):
        for t, measure in TABLES.items():
            url = BASE.format(year=year, table=t)
            p = rd / f"{year}_{t}.htm"
            if not p.exists():
                try:
                    r = requests.get(url, headers=HDR, timeout=60)
                except requests.exceptions.ProxyError as e:
                    raise BlockedHost("meps.ahrq.gov refused by network policy") from e
                if r.status_code == 404:
                    continue  # AHRQ skipped the 2007 survey and posts each year about 9 months after year end
                r.raise_for_status()
                p.write_text(r.text)
            got = parse(p.read_text(errors="replace"), want)
            for k, s in STATES.items():
                for geo in (s["name"], "United States"):
                    if geo in got:
                        est, se = got[geo]
                        rows[k].append({"year": year, "geography": geo, "measure": measure, "estimate": est,
                                        "standard_error": se, "table": "II." + t[3].upper() + "." + t[4],
                                        "url": url})
        log(f"  {year}: done")
    outs = []
    for k in STATES:
        p = clean_path(k, "meps_ic_premiums.csv")
        write_csv(rows[k], p)
        outs.append(p)
    record_source("ahrq_meps_ic_state", name="MEPS Insurance Component State Tables, Series II (private sector)",
                  publisher="Agency for Healthcare Research and Quality",
                  url="https://meps.ahrq.gov/mepsweb/data_stats/quick_tables_search.jsp?component=2&subcomponent=2",
                  vintage=a.years,
                  citation=(f"Agency for Healthcare Research and Quality. Medical Expenditure Panel Survey Insurance Component, "
                            f"State Tables Series II, {a.years}. meps.ahrq.gov. Accessed {TODAY}."),
                  script=__file__, outputs=outs,
                  notes="Private-sector establishments, all firm sizes. Dollars are nominal. No 2007 survey.")


if __name__ == "__main__":
    run_main(main)
