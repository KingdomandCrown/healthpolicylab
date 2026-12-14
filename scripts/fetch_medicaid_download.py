"""Medicaid enrollment and spending bulk files from download.medicaid.gov (CMS), for KanCare and TennCare.

The data.medicaid.gov catalog (metastore) lists each dataset's newest CSV on download.medicaid.gov; this script
reads the catalog, downloads the CSVs, and writes one trimmed file per state. Kansas rows and Tennessee rows
are never written to the same file.

Datasets
  pi        State Medicaid and CHIP Applications, Eligibility Determinations, and Enrollment (monthly, 2013-)
  elig      Major Eligibility Group Information for Medicaid and CHIP Beneficiaries by Year (T-MSIS, 2016-)
  cms64q    Medicaid CMS-64 New Adult Group Expenditures (quarterly; used here for total medical assistance
            spending, total and federal share, since neither state expanded Medicaid)

Outputs per state (data/clean/<st>/):
  medicaid_dl_enrollment_monthly.csv   month, total/Medicaid/CHIP/child/adult enrollment, applications, determinations
  medicaid_dl_eligibility_groups.csv   year x eligibility group: ever enrolled, average monthly enrollment
  medicaid_dl_spending_quarterly.csv   quarter end, total computable and federal share of medical assistance
  medicaid_dl_summary.json             federal fiscal year spending, average enrollment, spending per enrollee

Usage: python scripts/fetch_medicaid_download.py
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
from collections import defaultdict

from _common import (SESSION, STATES, TODAY, clean_path, log, raw_dir, record_source, run_main, write_csv)

META = "https://data.medicaid.gov/api/1/metastore/schemas/dataset/items/{id}?show-reference-ids=false"
DATASETS = {
    "pi": "6165f45b-ca93-5bb5-9d06-db29c692a360",
    "elig": "bffd757a-3ae9-42fc-809a-820c2919496b",
    "cms64q": "00505e90-f8ac-5921-b12f-5e23ba7ffcf3",
}


def num(v):
    v = (v or "").replace(",", "").replace("$", "").strip()
    try:
        return float(v)
    except ValueError:
        return None


def fetch(key: str) -> tuple[list[dict], dict]:
    meta = SESSION.get(META.format(id=DATASETS[key]), timeout=60).json()
    dist = meta["distribution"][0]
    url = (dist.get("data") or dist).get("downloadURL")
    rd = raw_dir("medicaid_download")
    dest = rd / url.rsplit("/", 1)[-1]
    if not dest.exists():
        r = SESSION.get(url, timeout=600)
        r.raise_for_status()
        dest.write_bytes(r.content)
    txt = dest.read_text(encoding="utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(txt))), {"title": meta.get("title"), "url": url,
                                                     "modified": meta.get("modified", "")[:10]}


def ffy(d: dt.date) -> int:
    return d.year + 1 if d.month >= 10 else d.year


def main():
    pi, m_pi = fetch("pi")
    el, m_el = fetch("elig")
    sp, m_sp = fetch("cms64q")
    log(f"  pi {len(pi)} rows, elig {len(el)} rows, cms64q {len(sp)} rows")
    outs = []
    for s, st in STATES.items():
        # Monthly enrollment: keep the updated (U) report when both preliminary and updated exist.
        best: dict[str, dict] = {}
        for x in pi:
            if x["State Abbreviation"] != st["abbr"]:
                continue
            m = x["Reporting Period"]
            if m not in best or (x["Preliminary or Updated"] == "U" and best[m]["Preliminary or Updated"] != "U"):
                best[m] = x
        mon = []
        for m in sorted(best):
            x = best[m]
            mon.append({"month": f"{m[:4]}-{m[4:]}", "report": x["Preliminary or Updated"],
                        "total_medicaid_chip": num(x["Total Medicaid and CHIP Enrollment"]),
                        "medicaid": num(x["Total Medicaid Enrollment"]), "chip": num(x["Total CHIP Enrollment"]),
                        "child_medicaid_chip": num(x["Medicaid and CHIP Child Enrollment"]),
                        "adult_medicaid": num(x["Total Adult Medicaid Enrollment"]),
                        "new_applications": num(x["New Applications Submitted to Medicaid and CHIP Agencies"]),
                        "determinations": num(x["Total Medicaid and CHIP Determinations"])})
        p1 = clean_path(s, "medicaid_dl_enrollment_monthly.csv")
        write_csv(mon, p1)

        eg = [{"year": int(x["Year"]), "group": x["majoreligibility group"], "ever_enrolled": num(x["countever enrolled"]),
               "last_month": num(x["countlast month enrollment"]), "avg_monthly": num(x["AverageEnrollmentPerMonth"]),
               "data_quality": x.get("dunusable", "")}
              for x in el if x["State"] == st["name"]]
        p2 = clean_path(s, "medicaid_dl_eligibility_groups.csv")
        write_csv(eg, p2)

        q = []
        for x in sp:
            if x["State"] != st["name"]:
                continue
            mm, dd, yy = x["Quarter End Date"].split("/")
            d = dt.date(int(yy), int(mm), int(dd))
            q.append({"quarter_end": d.isoformat(), "ffy": ffy(d),
                      "total_computable": num(x["Total Computable All Medical Assistance Expenditures"]),
                      "federal_share": num(x["Total Federal Share All Medical Assistance Expenditures"]),
                      "expansion_group": num(x["Total Computable VIII Group Expenditures"])})
        q.sort(key=lambda r: r["quarter_end"])
        p3 = clean_path(s, "medicaid_dl_spending_quarterly.csv")
        write_csv(q, p3)

        # Federal fiscal year summary: full years only (4 quarters), with average monthly enrollment.
        by = defaultdict(lambda: {"n": 0, "tc": 0.0, "fs": 0.0})
        for r in q:
            if r["total_computable"] is not None:
                b = by[r["ffy"]]
                b["n"] += 1
                b["tc"] += r["total_computable"]
                b["fs"] += r["federal_share"] or 0
        en = defaultdict(list)
        for r in mon:
            if r["total_medicaid_chip"]:
                y, m = int(r["month"][:4]), int(r["month"][5:])
                en[y + 1 if m >= 10 else y].append(r["total_medicaid_chip"])
        years = []
        for y in sorted(by):
            if by[y]["n"] != 4:
                continue
            avg = sum(en[y]) / len(en[y]) if len(en.get(y, [])) >= 10 else None
            years.append({"ffy": y, "spending": round(by[y]["tc"]), "federal_share": round(by[y]["fs"]),
                          "federal_pct": round(100 * by[y]["fs"] / by[y]["tc"], 1),
                          "avg_enrollment": round(avg) if avg else None,
                          "per_enrollee": round(by[y]["tc"] / avg) if avg else None})
        peak = max(mon, key=lambda r: r["total_medicaid_chip"] or 0) if mon else None
        last = mon[-1] if mon else None
        summ = {"state": st["abbr"], "generated": TODAY, "years": years,
                "peak": {"month": peak["month"], "enrollment": peak["total_medicaid_chip"]} if peak else None,
                "latest": {"month": last["month"], "enrollment": last["total_medicaid_chip"],
                           "child": last["child_medicaid_chip"], "adult": last["adult_medicaid"]} if last else None,
                "sources": {"pi": m_pi, "elig": m_el, "cms64q": m_sp}}
        p4 = clean_path(s, "medicaid_dl_summary.json")
        p4.write_text(json.dumps(summ, indent=1))
        outs += [p1, p2, p3, p4]
        if years:
            log(f"  {st['abbr']}: FFY{years[-1]['ffy']} ${years[-1]['spending'] / 1e9:.2f}B, "
                f"{years[-1]['per_enrollee']} per enrollee; latest {last['month']} {last['total_medicaid_chip']:,.0f}")

    record_source(
        "medicaid_download", name="Medicaid enrollment and expenditure bulk files (PI enrollment, T-MSIS eligibility groups, CMS-64 quarterly)",
        publisher="Centers for Medicare & Medicaid Services, Medicaid.gov",
        url="https://data.medicaid.gov/", download_url="https://download.medicaid.gov/data/",
        vintage=f"PI {m_pi['modified']}; eligibility groups {m_el['modified']}; CMS-64 quarterly {m_sp['modified']}",
        citation=f"CMS, Medicaid.gov: {m_pi['title']}; {m_el['title']}; {m_sp['title']}. Retrieved {TODAY}.",
        script=__file__, outputs=outs,
        notes="Spending = total computable medical assistance (MAP) from the CMS-64 new adult group dataset, which carries "
              "every state's total; neither Kansas nor Tennessee has an expansion group.")


if __name__ == "__main__":
    run_main(main)
