"""CDC PLACES county health measures across releases (chronicdata.cdc.gov), for a county trend view.

fetch_cdc_places.py pulls the newest PLACES release (county, ZCTA, tract) from data.cdc.gov. This script uses
chronicdata.cdc.gov, CDC's chronic disease Socrata domain, to pull every county-level release (2020 through the
newest) for a short list of measures, so each lab can show how its counties moved over time.

Caution: each release models a different BRFSS year (the "year" column), and CDC revises methods and some
measure definitions between releases. Treat release-to-release change as indicative, and compare within a
measure only.

Outputs per state (data/clean/<st>/):
  cdc_places_county_trend.csv     county x measure x release, age-adjusted and crude prevalence
  cdc_places_state_trend.json     population-weighted state value per measure and data year, plus the newest
                                  county values for the lab's county table

Usage: python scripts/fetch_cdc_places_trend.py
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from _common import SESSION, STATES, TODAY, clean_path, log, record_source, run_main, write_csv

DOMAIN = "https://chronicdata.cdc.gov"
CAT = DOMAIN + "/api/catalog/v1"
MEASURES = {
    "ACCESS2": "Uninsured adults 18-64",
    "CHECKUP": "Routine checkup in past year",
    "DENTAL": "Dental visit in past year",
    "OBESITY": "Obesity",
    "DIABETES": "Diabetes",
    "BPHIGH": "High blood pressure",
    "CSMOKING": "Current smoking",
    "DEPRESSION": "Depression",
    "MHLTH": "Frequent mental distress",
    "GHLTH": "Fair or poor general health",
}


def releases() -> list[tuple[int, str, str]]:
    res = SESSION.get(CAT, params={"q": "PLACES Local Data for Better Health County Data", "limit": 50,
                                   "domains": "chronicdata.cdc.gov"}, timeout=60).json()["results"]
    out = []
    for r in res:
        n = r["resource"]["name"]
        m = re.search(r"County Data,? (\d{4}) release", n)
        if n.startswith("PLACES: Local Data for Better Health") and m:
            out.append((int(m.group(1)), r["resource"]["id"], n))
    return sorted(set(out))


def main():
    rel = releases()
    log("  releases: " + ", ".join(f"{y} ({i})" for y, i, _ in rel))
    for s, st in STATES.items():
        rows = []
        for y, rid, name in rel:
            q = {"$limit": 50000, "stateabbr": st["abbr"],
                 "$where": "measureid in(" + ",".join(f"'{m}'" for m in MEASURES) + ")"}
            r = SESSION.get(f"{DOMAIN}/resource/{rid}.json", params=q, timeout=180)
            r.raise_for_status()
            for x in r.json():
                if x.get("stateabbr") != st["abbr"]:
                    continue
                rows.append({"release": y, "data_year": x.get("year"), "county_fips": x.get("locationid"),
                             "county": x.get("locationname"), "measureid": x.get("measureid"),
                             "measure": MEASURES.get(x.get("measureid"), x.get("measureid")),
                             "type": "age_adjusted" if x.get("datavaluetypeid") == "AgeAdjPrv" else "crude",
                             "value": float(x["data_value"]) if x.get("data_value") not in (None, "") else None,
                             "pop": int(float(x.get("totalpopulation") or 0))})
        rows = [r for r in rows if r["county_fips"] and len(r["county_fips"]) == 5 and r["county_fips"].startswith(st["fips"])]
        p1 = clean_path(s, "cdc_places_county_trend.csv")
        write_csv(rows, p1)

        # Population-weighted state value (crude prevalence), per measure and data year.
        acc = defaultdict(lambda: [0.0, 0])
        for r in rows:
            if r["type"] == "crude" and r["value"] is not None and r["pop"]:
                k = (r["measureid"], r["release"], r["data_year"])
                acc[k][0] += r["value"] * r["pop"]
                acc[k][1] += r["pop"]
        trend = defaultdict(list)
        for (m, rl, dy), (v, p) in sorted(acc.items(), key=lambda kv: kv[0][1]):
            trend[m].append({"release": rl, "data_year": dy, "value": round(v / p, 1)})
        newest = rel[-1][0] if rel else None
        county = defaultdict(dict)
        for r in rows:
            if r["release"] == newest and r["type"] == "crude" and r["value"] is not None:
                c = county[r["county_fips"]]
                c["name"], c["pop"] = r["county"], r["pop"]
                c[r["measureid"]] = r["value"]
        out = {"state": st["abbr"], "generated": TODAY, "measures": MEASURES, "newest_release": newest,
               "trend": trend, "counties": county,
               "note": "Crude prevalence, population-weighted across counties. Each release models a different BRFSS year; "
                       "CDC revises methods between releases."}
        p2 = clean_path(s, "cdc_places_state_trend.json")
        p2.write_text(json.dumps(out, indent=1))
        u = trend.get("ACCESS2", [])
        log(f"  {st['abbr']}: {len(rows)} rows, {len(county)} counties; uninsured 18-64 "
            + " -> ".join(f"{t['data_year']}: {t['value']}" for t in u))
        record_source(
            f"cdc_places_trend_{s}", name="PLACES: Local Data for Better Health, County Data, all releases",
            publisher="Centers for Disease Control and Prevention", url=DOMAIN + "/",
            download_url=DOMAIN + "/resource/<release id>.json",
            vintage=", ".join(str(y) for y, _, _ in rel) + " releases",
            citation=f"Centers for Disease Control and Prevention. PLACES: Local Data for Better Health, County Data, "
                     f"{rel[0][0]}-{rel[-1][0]} releases. chronicdata.cdc.gov. Accessed {TODAY}.",
            script=__file__, outputs=[p1, p2],
            notes="Model-based small-area estimates (BRFSS). Release-to-release changes mix real change and method revisions.")


if __name__ == "__main__":
    run_main(main)
