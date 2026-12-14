"""Put AHRQ MEPS-IC employer family premiums (data/clean/<st>/meps_ic_premiums.csv) into a lab's live afford.js data.
Usage: python3 -I afford_meps_patch.py <afford.js> <meps_ic_premiums.csv> <ks|tn> <out.js>"""
import csv, json, re, sys
js, mp, st, out = sys.argv[1:5]
NAME = {"ks": "Kansas", "tn": "Tennessee"}[st]
s = open(js, encoding="utf-8").read()
m = re.search(r"const D=(\{.*?\});\n", s)
D = json.loads(m.group(1))
assert D["name"] == NAME
fam = {int(r["year"]): float(r["family_premium"]) for r in csv.DictReader(open(mp)) if r["geography"] == NAME and r["family_premium"]}
famee = {int(r["year"]): float(r["family_employee_contribution"]) for r in csv.DictReader(open(mp)) if r["geography"] == NAME and r["family_employee_contribution"]}
chg = []
for row in D["A"]:
    y = row["y"]
    if y in fam:
        if row.get("famPrem") != fam[y]: chg.append((y, row.get("famPrem"), fam[y]))
        row["famPrem"] = fam[y]
    if y in famee: row["famEe"] = famee[y]
D["sources"]["meps_ic"] = ("AHRQ Medical Expenditure Panel Survey, Insurance Component, " + NAME + " state Table II workbooks "
    "(meps.ahrq.gov/mepsweb/data_stats/state_tables.jsp), private-sector average total family premium per enrolled employee; "
    "no 2007 survey. Pulled Dec 14, 2026 by scripts/fetch_meps_ic.py.")
s = s[:m.start(1)] + json.dumps(D, separators=(",", ":"), ensure_ascii=False) + s[m.end(1):]
s = s.replace(" Employer premiums by year will be added when the pipeline can reach the MEPS-IC survey site.",
              " Employer family premiums (AHRQ MEPS-IC, " + str(min(r["y"] for r in D["A"] if r.get("famPrem"))) + "-" + str(max(r["y"] for r in D["A"] if r.get("famPrem"))) + ") now run through the trend charts; the full MEPS-IC tables are at the bottom of this tab.")
other = {"ks": r"(?i)tennessee|nashville|memphis|tenncare", "tn": r"(?i)kansas|wichita|topeka|kancare"}[st]
assert not re.search(other, s)
open(out, "w", encoding="utf-8").write(s)
print(st, "changed", len(chg), chg[:12])
