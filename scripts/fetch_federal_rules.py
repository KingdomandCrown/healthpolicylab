"""Federal rules feed: CMS, HHS, Treasury, and Labor rules on the levers the labs model.

Source: Federal Register API (www.federalregister.gov/api/v1, Office of the Federal Register, no key).
Each rule links to its official PDF on www.govinfo.gov (GPO). api.govinfo.gov is not reachable from this
environment, so GovInfo is used only for the document links, which are checked with a HEAD request.

Topics (each a full-text search, final and proposed rules, plus significant notices, since START):
  rural        Rural Health Transformation Program, rural emergency hospitals, critical access hospitals
  transparency Hospital and plan price transparency
  nsa          No Surprises Act (independent dispute resolution, good-faith estimates, advanced EOB)
  aca          ACA marketplace: Notice of Benefit and Payment Parameters, marketplace integrity
  340b         340B drug pricing program (HRSA rebate model, ceiling price rules; notices included)
  siteneutral  Site-neutral and outpatient payment (OPPS rules, off-campus departments, drug administration)
  medicaid     Medicaid financing rules (provider taxes, state directed payments, work requirements under H.R. 1)

The rules are federal, so both labs get the same list. Each state's file carries only its own lab-tab map.

Output: data/clean/{ks,tn}/federal_rules.csv and .json

Usage: python scripts/fetch_federal_rules.py [--since 2024-01-01]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time

from _common import SESSION, STATES, TODAY, clean_path, log, raw_dir, record_source, run_main, write_csv

API = "https://www.federalregister.gov/api/v1/documents.json"
START = "2024-01-01"
AGENCIES = ["centers-for-medicare-medicaid-services", "health-and-human-services-department",
            "health-resources-and-services-administration", "internal-revenue-service",
            "employee-benefits-security-administration", "personnel-management-office"]

# topic -> (label, search term, title/abstract regex that must match)
TOPICS = {
    "rural": ("Rural hospitals and critical access",
              '"rural health transformation" | "rural emergency hospital" | "critical access hospital"',
              r"rural|critical access"),
    "transparency": ("Price transparency", '"price transparency" | "transparency in coverage"',
                     r"transparen"),
    "nsa": ("No Surprises Act and surprise bills", '"No Surprises Act" | "independent dispute resolution" | "surprise billing"',
            r"surprise|dispute resolution|good faith estimate|advanced explanation"),
    "aca": ("ACA marketplace rules", '"Benefit and Payment Parameters" | "Marketplace Integrity" | "premium tax credit"',
            r"benefit and payment parameters|marketplace|exchange|premium tax credit|affordable care act"),
    "340b": ("340B drug pricing program", '"340B Drug Pricing Program" | "340B Rebate"', r"340B"),
    "siteneutral": ("Site-neutral and outpatient payment",
                    '"Hospital Outpatient Prospective Payment" | "site-neutral" | "off-campus provider-based"',
                    r"outpatient prospective payment|site[- ]neutral|off-campus"),
    "medicaid": ("Medicaid financing and eligibility",
                 '"health care-related taxes" | "state directed payments" | "community engagement" | "Medicaid eligibility"',
                 r"medicaid|health care-related taxes|directed payment|community engagement"),
}

LAB_TABS = {
    "ks": {"rural": ("parhm", "Pennsylvania rural model*"), "transparency": ("cl_priceTransp", "Shopping and reference pricing"),
           "nsa": ("cl_priceTransp", "Shopping and reference pricing"), "aca": ("dempri", "Democrat Priorities*: ACA subsidies"),
           "340b": ("fedcuts", "Federal cuts by hospital*"), "siteneutral": ("fedcuts", "Federal cuts by hospital*"),
           "medicaid": ("fedcuts", "Federal cuts by hospital*")},
    "tn": {"rural": ("parhm", "Pennsylvania rural model*"), "transparency": ("m_cl_priceTransp", "Shopping and reference pricing"),
           "nsa": ("m_cl_priceTransp", "Shopping and reference pricing"), "aca": ("dcp", "Democrat Congress Priorities"),
           "340b": ("fedcuts", "Federal cuts by hospital*"), "siteneutral": ("fedcuts", "Federal cuts by hospital*"),
           "medicaid": ("fedcuts", "Federal cuts by hospital*")},
}
FIELDS = ["document_number", "title", "type", "abstract", "publication_date", "effective_on", "comments_close_on",
          "html_url", "pdf_url", "agencies", "docket_ids", "significant", "action", "citation", "regulation_id_numbers"]
TYPE_LABEL = {"Rule": "Final rule", "Proposed Rule": "Proposed rule", "Notice": "Notice"}


def search(term: str, since: str, types=("RULE", "PRORULE")) -> list[dict]:
    out, page = [], 1
    while True:
        params = [("per_page", "100"), ("page", str(page)), ("order", "newest"),
                  ("conditions[term]", term), ("conditions[publication_date][gte]", since)]
        params += [("conditions[agencies][]", a) for a in AGENCIES]
        params += [("conditions[type][]", t) for t in types]
        params += [("fields[]", f) for f in FIELDS]
        r = SESSION.get(API, params=params, timeout=90)
        r.raise_for_status()
        d = r.json()
        out += d.get("results", [])
        if page >= d.get("total_pages", 1) or page >= 10:
            return out
        page += 1
        time.sleep(0.3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=START)
    a = ap.parse_args()
    rd = raw_dir("federal_register")
    docs: dict[str, dict] = {}
    for k, (label, term, must) in TOPICS.items():
        res = search(term, a.since, ("RULE", "PRORULE", "NOTICE") if k == "340b" else ("RULE", "PRORULE"))
        (rd / f"{k}.json").write_text(json.dumps(res))
        rx = re.compile(must, re.I)
        kept = 0
        for x in res:
            text = (x.get("title") or "") + " " + (x.get("abstract") or "")
            if not rx.search(text) or (x.get("title") or "").startswith("Agency Information Collection"):
                continue
            d = docs.setdefault(x["document_number"], {**x, "topics": []})
            if k not in d["topics"]:
                d["topics"].append(k)
            kept += 1
        log(f"  {k:12s} {len(res):3d} found, {kept:3d} kept")

    rows = []
    for x in docs.values():
        ag = [g.get("name") or g.get("raw_name", "") for g in x.get("agencies") or []]
        ag = [g for g in ag if g and g != "Health and Human Services Department"] or ag
        rows.append({
            "document_number": x["document_number"], "title": x.get("title", ""),
            "type": TYPE_LABEL.get(x.get("type"), x.get("type", "")), "action": x.get("action") or "",
            "topics": x["topics"], "publication_date": x.get("publication_date") or "",
            "effective_on": x.get("effective_on") or "", "comments_close_on": x.get("comments_close_on") or "",
            "significant": bool(x.get("significant")), "agencies": "; ".join(dict.fromkeys(ag)),
            "citation": x.get("citation") or "", "docket": "; ".join(x.get("docket_ids") or []),
            "rin": "; ".join(r.get("rin", "") for r in (x.get("regulation_id_numbers") or []) if isinstance(r, dict)) if x.get("regulation_id_numbers") and isinstance(x["regulation_id_numbers"][0], dict) else "; ".join(x.get("regulation_id_numbers") or []),
            "abstract": re.sub(r"\s+", " ", x.get("abstract") or "")[:700],
            "url": x.get("html_url") or "", "govinfo_pdf": x.get("pdf_url") or "",
        })
    rows.sort(key=lambda r: r["publication_date"], reverse=True)

    # Confirm the GovInfo PDF links resolve (www.govinfo.gov), on the newest few only.
    ok = 0
    for r in rows[:5]:
        if r["govinfo_pdf"]:
            try:
                h = SESSION.head(r["govinfo_pdf"], timeout=60, allow_redirects=True)
                ok += h.status_code == 200
            except Exception:  # noqa: BLE001
                pass
    log(f"  GovInfo PDF links checked: {ok} of {min(5, len(rows))} resolve")

    gen = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    outs = []
    for s in STATES:
        topics = {k: {"label": v[0], "tab": LAB_TABS[s][k][0], "tab_label": LAB_TABS[s][k][1]} for k, v in TOPICS.items()}
        pj, pc = clean_path(s, "federal_rules.json"), clean_path(s, "federal_rules.csv")
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text(json.dumps({"generated": gen, "since": a.since,
                                  "source": "Federal Register API (federalregister.gov); official PDFs on govinfo.gov",
                                  "topics": topics, "rules": rows}, indent=1, ensure_ascii=False))
        write_csv(({**r, "topics": "|".join(r["topics"])} for r in rows), pc)
        outs += [pc, pj]
    log(f"  {len(rows)} rules and proposed rules since {a.since}")

    record_source(
        "federal_rules", name="Federal Register: CMS, HHS, Treasury, and Labor rules on lab levers",
        publisher="Office of the Federal Register (NARA) and U.S. Government Publishing Office",
        url="https://www.federalregister.gov/", download_url=API,
        vintage=f"Published {a.since} to {TODAY}",
        citation=f"Federal Register API, final and proposed rules from {a.since}; official PDFs from GovInfo. Retrieved {TODAY}.",
        script=__file__, outputs=outs,
        notes="Full-text topic searches, filtered by title/abstract keywords. Same federal list in both states' files.")


if __name__ == "__main__":
    run_main(main)
