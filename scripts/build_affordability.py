"""Combine the affordability inputs into one compact JSON per state for the lab's Affordability tracker tab.

Inputs (per state, never mixed):
  data/clean/<st>/affordability_series.csv   from fetch_affordability.py (BLS, FRED, BEA)
  data/lab_inputs/<st>_premiums.json         the lab's premium series: CMS rate review filings (individual and
                                             small group, 2014 onward), CMS MLR filings (individual, small and
                                             large group, 2011-2024), and MEPS-IC employer premiums where present
  data/clean/<st>/meps_ic.csv                optional, from fetch_meps_ic.py; replaces lab_inputs MEPS-IC values

Output: data/clean/<st>/affordability_lab.json

Usage: python scripts/build_affordability.py
"""
import csv
import datetime as dt
import json
from collections import defaultdict

from _common import ROOT, STATES, TODAY, clean_path, log

FIRST_YEAR = 2010
MONTH_FROM = "2015-01"


def load_series(st):
    s = defaultdict(dict)
    with open(clean_path(st, "affordability_series.csv"), newline="") as f:
        for r in csv.DictReader(f):
            s[(r["series_id"], r["freq"])][r["period"]] = float(r["value"])
    return s


def build(st):
    info = STATES[st]
    ab, fips = info["abbr"], info["fips"]
    s = load_series(st)
    region = {"ks": "0200", "tn": "0300"}[st]
    division = {"ks": "0240", "tn": "0360"}[st]
    prem = json.loads((ROOT / "data" / "lab_inputs" / f"{st}_premiums.json").read_text())

    annual = {
        "cpiAll": f"CUUR{region}SA0", "cpiMed": f"CUUR{region}SAM", "cpiMedSvc": f"CUUR{region}SAM2",
        "cpiMedCom": f"CUUR{region}SAM1", "divAll": f"CUUR{division}SA0", "divMed": f"CUUR{division}SAM",
        "usMed": "CUUR0000SAM", "usHosp": "CUUR0000SEMD", "usIns": "CUUR0000SEME", "usRx": "CUUR0000SEMF01",
        "usProf": "CUUR0000SEMC", "qcewPay": f"ENU{fips}00050010",
        "hhInc": f"MEHOINUS{ab}A646N", "pcpi": "SAINC1-3", "pop": "SAINC1-2", "wageJob": "SAINC30-300",
        "pceHealthPc": "SAPCE2-16", "pceTotPc": "SAPCE2-1", "pceHealth": "SAPCE4-37", "pceIns": "SAPCE4-112",
        "pceHosp": "SAPCE4-51", "pcePhys": "SAPCE4-44", "pceRx": "SAPCE4-40",
    }
    # Annual averages of monthly CES earnings (complete years only)
    ahe_m = s[(f"SMU{fips}000000500000003", "M")]
    ahe_a = {}
    for y in {p[:4] for p in ahe_m}:
        vals = [ahe_m[f"{y}-{m:02d}"] for m in range(1, 13) if f"{y}-{m:02d}" in ahe_m]
        if len(vals) == 12:
            ahe_a[y] = round(sum(vals) / 12, 2)

    years = sorted({int(p) for (sid, fq), d in s.items() if fq == "A" for p in d if int(p) >= FIRST_YEAR}
                   | {r["y"] for r in prem["urr"]["sg"]})
    rows = []
    for y in years:
        row = {"y": y}
        for k, sid in annual.items():
            v = s[(sid, "A")].get(str(y))
            if v is not None:
                row[k] = v
        if str(y) in ahe_a:
            row["ahe"] = ahe_a[str(y)]
        for m in ("ind", "sg"):
            r = next((r for r in prem["urr"][m] if r["y"] == y), None)
            if r:
                row["urr_" + m] = r["prem"]
        for m in ("ind", "sg", "lg"):
            r = next((r for r in prem["mlr"][m] if r["y"] == y), None)
            if r:
                row["mlr_" + m] = r["prem_pmpm"]
        fam = next((r for r in prem.get("meps_ic", {}).get("family", []) if r["y"] == y), None)
        if fam:
            row["famPrem"] = fam["st"]
        rows.append(row)

    # Optional pipeline MEPS-IC output overrides the carried values
    mp = clean_path(st, "meps_ic.csv")
    meps_src = prem["sources"].get("meps_ic")
    if mp.exists():
        with open(mp, newline="") as f:
            for r in csv.DictReader(f):
                if r["measure"] == "family_total_premium" and r["value"]:
                    for row in rows:
                        if row["y"] == int(r["year"]):
                            row["famPrem"] = float(r["value"])
        meps_src = "AHRQ MEPS Insurance Component state tables (meps.ahrq.gov), via fetch_meps_ic.py"

    def monthly(sid):
        return {p: v for p, v in s[(sid, "M")].items() if p >= "2013-12"}

    mser = {"cpiMed": f"CUUR{region}SAM", "cpiAll": f"CUUR{region}SA0", "divMed": f"CUUR{division}SAM",
            "divAll": f"CUUR{division}SA0", "usHosp": "CUUR0000SEMD", "usIns": "CUUR0000SEME",
            "ahe": f"SMU{fips}000000500000003"}
    M = {k: monthly(v) for k, v in mser.items()}
    months = sorted(p for p in M["cpiMed"] if p >= MONTH_FROM)
    mrows = []
    for p in months:
        y, m = p.split("-")
        prev = f"{int(y) - 1}-{m}"
        r = {"m": p}
        for k, d in M.items():
            if p in d and prev in d:
                r[k] = round((d[p] / d[prev] - 1) * 100, 2)
        mrows.append(r)

    areas = {"ks": ("Midwest region", "West North Central division"),
             "tn": ("South region", "East South Central division")}[st]
    out = {
        "st": ab, "name": info["name"], "built": TODAY, "region": areas[0], "division": areas[1],
        "A": rows, "M": mrows,
        "latestMonth": months[-1] if months else None,
        "sources": {
            "bls": "U.S. Bureau of Labor Statistics: CPI-U (api.bls.gov) for the "
                   f"{areas[0]} and {areas[1]}, U.S. city average detail; QCEW average annual pay.",
            "fred": "Federal Reserve Bank of St. Louis, FRED (api.stlouisfed.org): Census median household income "
                    f"(MEHOINUS{ab}A646N), BLS CES average hourly earnings, all private employees.",
            "bea": "U.S. Bureau of Economic Analysis Regional Accounts (apps.bea.gov): SAINC1 per capita personal "
                   "income, SAINC30 average wages and salaries per job, SAPCE2/SAPCE4 health care consumption.",
            "urr": prem["sources"]["urr"], "mlr": prem["sources"]["mlr"],
            **({"meps_ic": meps_src} if meps_src else {}),
        },
    }
    path = clean_path(st, "affordability_lab.json")
    path.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    log(f"{ab}: {len(rows)} years, {len(mrows)} months -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    for st in STATES:
        build(st)
