"""CDC PLACES: Local Data for Better Health (model-based estimates of chronic disease, risk
behaviors, prevention, disability, and health-related social needs).

Finds the newest release of each geography in the data.cdc.gov catalog, pulls each state's rows
through the Socrata API, and writes data/clean/<state>/cdc_places_<geo>.csv (long format: one row per
location x measure).

Usage: python scripts/fetch_cdc_places.py [--geos county zcta tract place]
"""
import argparse
import json
import re

from _common import (STATES, TODAY, clean_path, get_json, raw_dir, record_source, run_main, write_csv)

CAT = "https://data.cdc.gov/api/catalog/v1"
GEOS = {"county": "County Data", "zcta": "ZCTA Data", "tract": "Census Tract Data", "place": "Place Data"}


def newest(geo_label):
    res = get_json(CAT, {"q": f"PLACES Local Data for Better Health {geo_label}", "limit": 50})["results"]
    best = None
    for r in res:
        n = r["resource"]["name"]
        m = re.search(r"(\d{4}) release", n)
        if n.startswith("PLACES: Local Data for Better Health") and geo_label in n and m and "(" not in n:
            y = int(m.group(1))
            if not best or y > best[0]:
                best = (y, r["resource"]["id"], n)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--geos", nargs="*", default=["county", "zcta", "tract"])
    a = ap.parse_args()
    rd = raw_dir("cdc_places")
    for g in a.geos:
        year, did, name = newest(GEOS[g])
        url = f"https://data.cdc.gov/resource/{did}.json"
        outs = []
        for s, m in STATES.items():
            if g == "zcta":  # ZCTA files have no state column: filter on the state's ZIP3 ranges
                z = sorted(m["zip3"])
                where = " OR ".join(f"starts_with(locationname, '{p}')" for p in z)
            else:
                where = f"stateabbr = '{m['abbr']}'"
            rows, off = [], 0
            while True:
                batch = get_json(url, {"$where": where, "$limit": 50000, "$offset": off, "$order": ":id"})
                rows.extend(batch)
                if len(batch) < 50000:
                    break
                off += 50000
            for r in rows:
                r.pop("geolocation", None)
            (rd / f"{did}_{s}.json").write_text(json.dumps(rows))
            outs.append(clean_path(s, f"cdc_places_{g}.csv"))
            cols = sorted({k for r in rows for k in r if not k.startswith(":@")})
            write_csv(rows, outs[-1], cols)
        landing = f"https://data.cdc.gov/d/{did}"
        record_source(f"cdc_places_{g}", name=name, publisher="Centers for Disease Control and Prevention",
                      url=landing, download_url=url, vintage=f"{year} release",
                      citation=f"Centers for Disease Control and Prevention. {name}. data.cdc.gov. {landing}. "
                               f"Accessed {TODAY}.", script=__file__, outputs=outs,
                      notes="Model-based small-area estimates (BRFSS); see the PLACES methodology.")


if __name__ == "__main__":
    run_main(main)
