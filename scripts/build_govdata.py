"""Build each lab's govdata.js (Medicaid bulk files + CDC PLACES trend) from data/clean/<state>/.

Reads medicaid_dl_summary.json, medicaid_dl_enrollment_monthly.csv, medicaid_dl_eligibility_groups.csv, and
cdc_places_state_trend.json, fills web/govdata.tpl.js, and writes web/out/<state>/govdata.js. Load it in the lab
after modelguide.js. Each state's file holds only that state's data; the build stops if the other state is named.

Usage: python scripts/build_govdata.py
"""
import csv
import json
import re

from _common import CLEAN, ROOT, STATES, log

CFG = {
    "ks": {"program": "KanCare", "mount": {"medicaid_section": "safetynet-view", "medicaid_after": "rf-ks-kc"}},
    "tn": {"program": "TennCare", "mount": {"medicaid_hook": "pIns", "rerender": ["ins", "today"]}},
}
OTHER = {"ks": re.compile(r"Tennessee|TennCare|Nashville|Memphis", re.I),
         "tn": re.compile(r"Kansas|KanCare|Wichita|Topeka", re.I)}


def f(v):
    return None if v in ("", None) else float(v)


def main():
    tpl = (ROOT / "web" / "govdata.tpl.js").read_text()
    for s, st in STATES.items():
        c = CLEAN / s
        summ = json.loads((c / "medicaid_dl_summary.json").read_text())
        monthly = [[r["month"], f(r["total_medicaid_chip"]), f(r["child_medicaid_chip"]), f(r["adult_medicaid"])]
                   for r in csv.DictReader(open(c / "medicaid_dl_enrollment_monthly.csv"))]
        monthly = [[m[0]] + [v or None for v in m[1:]] for m in monthly if m[1] and m[0] >= "2014-01"]
        groups = [[int(r["year"]), r["group"], f(r["avg_monthly"])]
                  for r in csv.DictReader(open(c / "medicaid_dl_eligibility_groups.csv"))
                  if f(r["avg_monthly"]) and r["group"] != "Unknown"]
        pl = json.loads((c / "cdc_places_state_trend.json").read_text())
        # One value per survey year: keep the newest release's estimate for each data year.
        trend = {}
        for m, pts in pl["trend"].items():
            by = {}
            for p in sorted(pts, key=lambda p: p["release"]):
                by[p["data_year"]] = p["value"]
            trend[m] = sorted(by.items())
        counties = {k: {kk: vv for kk, vv in v.items() if kk != "pop"} for k, v in pl["counties"].items()}
        rel = sorted({p["release"] for pts in pl["trend"].values() for p in pts})
        src = summ["sources"]
        data = {
            "state": st["abbr"], "state_name": st["name"], "program": CFG[s]["program"], "mount": CFG[s]["mount"],
            "medicaid": {"years": summ["years"], "peak": summ["peak"], "latest": summ["latest"], "monthly": monthly,
                         "groups": groups,
                         "src": {k: f"{v['title'].split(' for Medicaid')[0]}, updated {v['modified']}" if k != "pi" else f"updated {v['modified']}"
                                 for k, v in src.items()}},
            "places": {"measures": pl["measures"], "trend": trend, "counties": counties,
                       "releases": f"{rel[0]}-{rel[-1]}"},
        }
        body = tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        hit = OTHER[s].search(body.replace("Arkansas", ""))
        if hit:
            raise SystemExit(f"{s}: other-state word in govdata.js: {hit.group(0)}")
        out = ROOT / "web" / "out" / s / "govdata.js"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body)
        log(f"  wrote   {out.relative_to(ROOT)} ({out.stat().st_size / 1e3:.0f} KB)")


if __name__ == "__main__":
    main()
