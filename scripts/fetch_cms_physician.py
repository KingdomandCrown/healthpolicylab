"""Medicare Physician & Other Practitioners - by Provider (one row per NPI), filtered to each state
through the data.cms.gov API (the national file is large).

Output per state: cms_physician_by_provider.csv (latest year): services, beneficiaries, allowed and
paid amounts, specialty, RUCA code of practice ZIP.

Usage: python scripts/fetch_cms_physician.py
"""
import json

from _common import (STATES, clean_path, cms_api_rows, cms_citation, cms_latest, raw_dir, record_source,
                     run_main, write_csv)

TITLE = "Medicare Physician & Other Practitioners - by Provider"


def main():
    v = cms_latest(TITLE)
    rd = raw_dir("cms/cms_physician_by_provider")
    outs = []
    for s, meta in STATES.items():
        rows = list(cms_api_rows(v["api"], {"Rndrng_Prvdr_State_Abrvtn": meta["abbr"]}))
        (rd / f"{v['vintage']}_{s}.json").write_text(json.dumps(rows))
        outs.append(clean_path(s, "cms_physician_by_provider.csv"))
        write_csv(rows, outs[-1])
    record_source("cms_physician_by_provider", name=TITLE, publisher="Centers for Medicare & Medicaid Services",
                  url=v["landing"], download_url=v["api"], vintage=v["vintage"],
                  citation=cms_citation(TITLE, v["vintage"], v["landing"]), script=__file__, outputs=outs,
                  notes="Original Medicare Part B; filtered by rendering provider state via the data-api.")


if __name__ == "__main__":
    run_main(main)
