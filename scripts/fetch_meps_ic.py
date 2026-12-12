"""AHRQ MEPS Insurance Component state tables: employer premiums for Kansas and Tennessee.

Downloads the private-sector Table II spreadsheet for each state and year from meps.ahrq.gov and keeps
average total single, employee-plus-one, and family premiums per enrolled employee (Tables II.C.1, II.E.1,
II.D.1), checking each printed description before use.

meps.ahrq.gov is not on this environment's allowed hosts as of Dec 12, 2026. When it is blocked the script
records the failure in data/sources.json and exits 3; build_affordability.py then keeps the premium values
carried in data/lab_inputs/.

Output: data/clean/<st>/meps_ic.csv (year, measure, value, std_err)

Usage: python scripts/fetch_meps_ic.py [--years 2014-2025]
"""
import argparse

from _common import STATES, BlockedHost, clean_path, download, log, raw_dir, record_source, run_main, write_csv

BASE = "https://meps.ahrq.gov/mepsweb/data_stats/summ_tables/insr/excel/{y}/{name}{y}.xlsx"
TABLES = {"II.C.1": ("single_total_premium", "Average total single premium"),
          "II.E.1": ("plus_one_total_premium", "Average total employee-plus-one premium"),
          "II.D.1": ("family_total_premium", "Average total family premium")}


def parse(path, place, year):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    R = [list(r) for r in wb["Table II"].iter_rows(values_only=True)]
    assert place in str(R[0][0]) and str(year) in str(R[0][0]), R[0][0]
    H = [str(x) for x in R[1]]
    ti, si = H.index("Total"), H.index("Std. Err. Total")
    out = []
    for r in R[2:]:
        tno = str(r[0] or "").strip()
        if tno in TABLES:
            key, words = TABLES[tno]
            assert words.lower() in str(r[1]).lower(), (tno, r[1])
            num = lambda v: float(str(v).replace(",", "").rstrip("*").strip()) if v not in (None, "", "suppressed") else None
            out.append({"year": year, "measure": key, "value": num(r[ti]), "std_err": num(r[si])})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2014-2025")
    a = ap.parse_args()
    y0, y1 = map(int, a.years.split("-"))
    try:
        for st, info in STATES.items():
            rows = []
            for y in range(y0, y1 + 1):
                name = info["name"]
                p = download(BASE.format(y=y, name=name), raw_dir("meps_ic") / f"{name}{y}.xlsx")
                rows += parse(p, name, y)
                log(f"{info['abbr']} {y}: {len([r for r in rows if r['year'] == y])} measures")
            write_csv(rows, clean_path(st, "meps_ic.csv"), ["year", "measure", "value", "std_err"])
        status = "ok"
    except BlockedHost as e:
        status = f"failed: {e}"
        record_source("meps_ic", name="MEPS Insurance Component state tables", publisher="AHRQ",
                      url="https://meps.ahrq.gov/mepsweb/data_stats/state_tables.jsp", vintage="not fetched",
                      citation="Agency for Healthcare Research and Quality. Medical Expenditure Panel Survey "
                               "Insurance Component, state tables. meps.ahrq.gov.",
                      script=__file__, status=status,
                      notes="Ask for meps.ahrq.gov to be added to the environment's allowed hosts.")
        raise
    record_source("meps_ic", name="MEPS Insurance Component state tables", publisher="AHRQ",
                  url="https://meps.ahrq.gov/mepsweb/data_stats/state_tables.jsp", vintage=f"{y0}-{y1}",
                  citation="Agency for Healthcare Research and Quality. Medical Expenditure Panel Survey "
                           "Insurance Component, Table II (private sector), state spreadsheets. meps.ahrq.gov.",
                  script=__file__, outputs=[clean_path(s, "meps_ic.csv") for s in STATES])


if __name__ == "__main__":
    run_main(main)
