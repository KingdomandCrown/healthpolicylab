"""Census Bureau American Community Survey 5-year estimates: population denominators for
service areas, by ZIP Code Tabulation Area (ZCTA) and county. Reads CENSUS_API_KEY.

Outputs per state:
  census_acs5_zcta.csv     ZCTAs whose ZIP3 is in the state
  census_acs5_county.csv   counties in the state
Columns: total population, age 65+, median household income, persons below poverty, and
percent uninsured (subject table S2701).

Usage: python scripts/fetch_census_acs.py [--year 2024]
"""
import argparse
import json
import sys

from _common import (STATES, TODAY, _get, clean_path, get_json, get_key, raw_dir, record_source, run_main,
                     write_csv)

DETAIL = {
    "B01003_001E": "total_population",
    "B19013_001E": "median_household_income",
    "B17001_002E": "persons_below_poverty",
    "B01001_020E": None, "B01001_021E": None, "B01001_022E": None, "B01001_023E": None,
    "B01001_024E": None, "B01001_025E": None, "B01001_044E": None, "B01001_045E": None,
    "B01001_046E": None, "B01001_047E": None, "B01001_048E": None, "B01001_049E": None,
}
SUBJECT = {"S2701_C05_001E": "pct_uninsured", "S2701_C04_001E": "uninsured_count"}


def table(url, vars_, geo, key):
    r = _get(url, {"get": ",".join(vars_), **geo, "key": key})
    if "<title>Invalid Key" in r.text[:500] or "<title>Missing Key" in r.text[:500]:
        record_source("census_acs5", name="American Community Survey 5-Year Estimates",
                      publisher="U.S. Census Bureau", url="https://www.census.gov/programs-surveys/acs",
                      download_url=url, vintage="not fetched", status="failed: Census API rejected CENSUS_API_KEY",
                      citation="U.S. Census Bureau. American Community Survey 5-Year Estimates. api.census.gov.",
                      script=__file__,
                      notes="Census keys are 40 lowercase hex characters; request one at "
                            "https://api.census.gov/data/key_signup.html and activate it from the email link.")
        sys.exit("Census API rejected CENSUS_API_KEY (Invalid Key). Request a new key at "
                 "https://api.census.gov/data/key_signup.html.")
    data = r.json()
    hdr = data[0]
    return [dict(zip(hdr, r)) for r in data[1:]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2024)
    a = ap.parse_args()
    key = get_key("CENSUS_API_KEY")
    base = f"https://api.census.gov/data/{a.year}/acs/acs5"
    rd = raw_dir("census")
    outs = []
    for geo_name, geo_fn in (
        ("zcta", lambda s: {"for": "zip code tabulation area:*"}),
        ("county", lambda s: {"for": "county:*", "in": f"state:{STATES[s]['fips']}"}),
    ):
        cache = {}
        for s, m in STATES.items():
            geo = geo_fn(s)
            gk = json.dumps(geo)
            if gk not in cache:
                d = table(base, ["NAME"] + list(DETAIL), geo, key)
                sub = {tuple(r[k] for k in r if k not in SUBJECT): r
                       for r in table(base + "/subject", list(SUBJECT), geo, key)}
                cache[gk] = (d, sub)
                (rd / f"acs5_{a.year}_{geo_name}_{s if 'in' in geo else 'us'}.json").write_text(json.dumps(d))
            d, sub = cache[gk]
            rows = []
            for r in d:
                if geo_name == "zcta":
                    z = r["zip code tabulation area"]
                    if z[:3] not in m["zip3"]:
                        continue
                    gid = {"zcta": z}
                else:
                    gid = {"county_fips": r["state"] + r["county"]}
                o = {**gid, "name": r["NAME"]}
                for k, v in DETAIL.items():
                    if v:
                        o[v] = r[k]
                o["population_65_plus"] = sum(int(r[k]) for k, v in DETAIL.items()
                                              if v is None and str(r[k]).lstrip("-").isdigit() and int(r[k]) >= 0)
                srow = sub.get(tuple(r[k] for k in r if k in ("state", "county", "zip code tabulation area")))
                for k, v in SUBJECT.items():
                    o[v] = srow.get(k, "") if srow else ""
                rows.append(o)
            outs.append(clean_path(s, f"census_acs5_{geo_name}.csv"))
            write_csv(rows, outs[-1])
    record_source("census_acs5", name=f"American Community Survey 5-Year Estimates, {a.year - 4}-{a.year}",
                  publisher="U.S. Census Bureau", url="https://www.census.gov/programs-surveys/acs",
                  download_url=base, vintage=f"{a.year - 4}-{a.year} 5-year",
                  citation=f"U.S. Census Bureau. American Community Survey 5-Year Estimates, {a.year - 4}-{a.year}, "
                           f"tables B01003, B01001, B19013, B17001, S2701. api.census.gov. Accessed {TODAY}.",
                  script=__file__, outputs=outs,
                  notes="ZCTAs are assigned to a state by ZIP3 prefix; a few border ZCTAs may straddle states.")


if __name__ == "__main__":
    run_main(main)
