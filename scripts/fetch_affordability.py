"""Affordability tracker inputs: medical prices, wages, and incomes for Kansas and Tennessee.

Sources (keys read from the environment, never printed):
  BLS  (BLS_API_KEY)   CPI-U medical care and all items for each state's Census region and division,
                       national CPI detail (hospital services, professional services, health insurance,
                       prescription drugs), and QCEW average annual pay by state.
  FRED (FRED_API_KEY)  Census median household income by state, BLS CES average hourly and weekly
                       earnings by state, and the state unemployment rate.
  BEA  (BEA_API_KEY)   per capita personal income, average wages and salaries per job, and per capita
                       health care spending (PCE by state).

There is no state-level CPI. Kansas uses the Midwest region and the West North Central division;
Tennessee uses the South region and the East South Central division. Division medical indexes begin in
December 2017.

Outputs per state (each file holds one state only):
  data/clean/<st>/affordability_series.csv   long format: source, series_id, label, freq, period, value
  data/clean/<st>/affordability_meta.json    series definitions and citations

Usage: python scripts/fetch_affordability.py [--start 2005]
"""
import argparse
import datetime as dt
import json

from _common import (SESSION, STATES, TODAY, BlockedHost, _get, clean_path, get_key, log, raw_dir,
                     record_source, redact, run_main, write_csv)

# Census region and division CPI area codes for each state
CPI_AREA = {
    "ks": {"region": ("0200", "Midwest region"), "division": ("0240", "West North Central division")},
    "tn": {"region": ("0300", "South region"), "division": ("0360", "East South Central division")},
}
CPI_ITEMS = {"SA0": "All items", "SAM": "Medical care", "SAM2": "Medical care services",
             "SAM1": "Medical care commodities"}
CPI_NATIONAL = {"SAM": "Medical care", "SA0": "All items", "SEMD": "Hospital services",
                "SEMC": "Professional services", "SEME": "Health insurance",
                "SEMF01": "Prescription drugs"}

FRED_SERIES = {
    "MEHOINUS{ab}A646N": "Median household income (Census CPS ASEC), nominal dollars",
    "{ab}PCPI": "Per capita personal income (BEA), dollars",
    "SMU{fips}000000500000003": "Average hourly earnings, all private employees (BLS CES), dollars",
    "SMU{fips}000000500000011": "Average weekly earnings, all private employees (BLS CES), dollars",
    "{ab}UR": "Unemployment rate, seasonally adjusted (BLS LAUS), percent",
}

BEA_SERIES = [
    ("SAINC1", "3", "Per capita personal income, dollars"),
    ("SAINC1", "2", "Population, persons"),
    ("SAINC30", "300", "Average wages and salaries per job, dollars"),
    ("SAPCE2", "16", "Per capita PCE: health care, dollars"),
    ("SAPCE2", "1", "Per capita PCE: total, dollars"),
    ("SAPCE4", "37", "PCE: health (by function), millions of dollars"),
    ("SAPCE4", "112", "PCE: net health insurance, millions of dollars"),
    ("SAPCE4", "51", "PCE: hospitals, millions of dollars"),
    ("SAPCE4", "44", "PCE: physician services, millions of dollars"),
    ("SAPCE4", "40", "PCE: pharmaceutical products, millions of dollars"),
]

BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
BEA_URL = "https://apps.bea.gov/api/data"


def bls_fetch(ids, start, end, key):
    """BLS v2 allows 50 series and 20 years per request."""
    out = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        y0 = start
        while y0 <= end:
            y1 = min(end, y0 + 19)
            try:
                r = SESSION.post(BLS_URL, json={"seriesid": chunk, "startyear": str(y0), "endyear": str(y1),
                                                "registrationkey": key, "annualaverage": True}, timeout=120)
            except Exception as e:  # proxy refusal surfaces as a connection error
                raise BlockedHost(redact(f"api.bls.gov: {e}"))
            j = r.json()
            if j.get("status") != "REQUEST_SUCCEEDED":
                raise RuntimeError(redact(f"BLS API: {j.get('status')} {j.get('message')}"))
            for s in j["Results"]["series"]:
                out.setdefault(s["seriesID"], []).extend(s["data"])
            y0 = y1 + 1
    return out


def bls_rows(series, labels):
    rows = []
    for sid, data in series.items():
        for d in data:
            p, v = d["period"], d["value"]
            if v in ("-", ""):
                continue
            if p == "M13":
                freq, per = "A", d["year"]
            elif p == "A01":
                freq, per = "A", d["year"]
            elif p.startswith("M"):
                freq, per = "M", f"{d['year']}-{p[1:]}"
            elif p.startswith("Q"):
                freq, per = "Q", f"{d['year']}-Q{p[2:]}"
            elif p.startswith("S0") and p != "S03":
                freq, per = "S", f"{d['year']}-H{p[2:]}"
            else:
                continue
            rows.append({"source": "BLS", "series_id": sid, "label": labels[sid], "freq": freq,
                         "period": per, "value": float(v)})
    return rows


def fred_rows(sid, label, start, key):
    r = _get(FRED_URL, {"series_id": sid, "api_key": key, "file_type": "json",
                        "observation_start": f"{start}-01-01"})
    j = r.json()
    if "observations" not in j:
        raise RuntimeError(redact(f"FRED {sid}: {j.get('error_message', j)}"))
    freq = "A" if sid.startswith("MEHOINUS") or sid.endswith("PCPI") else "M"
    rows = []
    for o in j["observations"]:
        if o["value"] in (".", ""):
            continue
        per = o["date"][:4] if freq == "A" else o["date"][:7]
        rows.append({"source": "FRED", "series_id": sid, "label": label, "freq": freq, "period": per,
                     "value": float(o["value"])})
    return rows


def bea_rows(table, line, label, geofips, key):
    j = _get(BEA_URL, {"UserID": key, "method": "GetData", "DataSetName": "Regional", "TableName": table,
                       "LineCode": line, "GeoFips": geofips, "Year": "ALL", "ResultFormat": "JSON"}).json()
    res = j.get("BEAAPI", {}).get("Results", {})
    if isinstance(res, list):
        res = res[0]
    if "Data" not in res:
        raise RuntimeError(redact(f"BEA {table} line {line}: {j.get('BEAAPI', {}).get('Error', res)}"))
    rows = []
    for d in res["Data"]:
        v = d.get("DataValue", "").replace(",", "")
        if not v or v.startswith("("):
            continue
        rows.append({"source": "BEA", "series_id": f"{table}-{line}", "label": label, "freq": "A",
                     "period": d["TimePeriod"], "value": float(v)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=2005)
    a = ap.parse_args()
    end = dt.date.today().year
    bls_key, fred_key, bea_key = get_key("BLS_API_KEY"), get_key("FRED_API_KEY"), get_key("BEA_API_KEY")

    # National CPI detail is shared context; it is written into each state's file with the state rows.
    nat_ids = {f"CUUR0000{k}": f"CPI-U {v}, U.S. city average (1982-84=100)" for k, v in CPI_NATIONAL.items()}

    for st, info in STATES.items():
        ab, fips = info["abbr"], info["fips"]
        labels = dict(nat_ids)
        for lvl, (code, name) in CPI_AREA[st].items():
            for item, iname in CPI_ITEMS.items():
                if lvl == "division" and item not in ("SA0", "SAM"):
                    continue
                base = "Dec 2017=100" if lvl == "division" else "1982-84=100"
                labels[f"CUUR{code}{item}"] = f"CPI-U {iname}, {name} ({base})"
        labels[f"ENU{fips}00050010"] = f"QCEW average annual pay, all covered workers, {info['name']}, dollars"
        labels[f"ENU{fips}00050510"] = f"QCEW average annual pay, private sector, {info['name']}, dollars"

        log(f"{ab}: BLS {len(labels)} series")
        rows = bls_rows(bls_fetch(list(labels), a.start, end, bls_key), labels)

        for tmpl, label in FRED_SERIES.items():
            sid = tmpl.format(ab=ab, fips=fips)
            log(f"{ab}: FRED {sid}")
            rows += fred_rows(sid, label, a.start, fred_key)

        for table, line, label in BEA_SERIES:
            log(f"{ab}: BEA {table} line {line}")
            rows += bea_rows(table, line, label, f"{fips}000", bea_key)

        rows.sort(key=lambda r: (r["source"], r["series_id"], r["period"]))
        out = clean_path(st, "affordability_series.csv")
        n = write_csv(rows, out, ["source", "series_id", "label", "freq", "period", "value"])
        meta = {
            "state": ab, "retrieved": TODAY,
            "cpi_areas": {k: {"code": c, "name": n_} for k, (c, n_) in CPI_AREA[st].items()},
            "series": sorted({(r["source"], r["series_id"], r["label"]) for r in rows}),
            "note": "No state CPI exists; regional and division CPI-U stand in for state medical prices.",
        }
        mpath = clean_path(st, "affordability_meta.json")
        mpath.write_text(json.dumps(meta, indent=1) + "\n")
        log(f"{ab}: wrote {n} rows")

    outs = [clean_path(s, n) for s in STATES for n in ("affordability_series.csv", "affordability_meta.json")]
    record_source(
        "affordability_bls_fred_bea", name="Affordability tracker inputs: CPI-U, QCEW, CES, income, and PCE",
        publisher="BLS; Federal Reserve Bank of St. Louis (FRED); BEA", url="https://www.bls.gov/cpi/",
        vintage=f"through latest release as of {TODAY}",
        citation=("U.S. Bureau of Labor Statistics, Consumer Price Index and Quarterly Census of Employment and "
                  "Wages, api.bls.gov; Federal Reserve Bank of St. Louis, FRED (Census median household income, "
                  "BLS CES earnings, LAUS unemployment), api.stlouisfed.org; U.S. Bureau of Economic Analysis, "
                  f"Regional Economic Accounts SAINC1, SAINC30, SAPCE2, SAPCE4, apps.bea.gov. Accessed {TODAY}."),
        script=__file__, outputs=outs,
        notes="Kansas uses Midwest region / West North Central division CPI; Tennessee uses South region / "
              "East South Central division CPI.")


if __name__ == "__main__":
    run_main(main)
