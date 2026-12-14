"""Rural-urban layer data for one lab (USDA ERS RUCA 2020, RUCC 2023, UIC 2024 + CMS Hospital Service Area file).

Usage: python3 -I build_rural.py <data/clean/<st> dir> <ks|tn> <out.json>
One state per run; the output holds that state's data only (out-of-state hospitals are pooled as "Other states").
"""
import csv, json, sys, statistics as stx
from collections import defaultdict

src, st, out = sys.argv[1:4]
ST = {"ks": ("KS", "20"), "tn": ("TN", "47")}[st]
rd = lambda n: list(csv.DictReader(open(f"{src}/{n}", encoding="utf-8-sig")))
CL = ["Metropolitan", "Micropolitan", "Small town", "Rural"]
def cls(code):
    try: c = int(float(code))
    except (TypeError, ValueError): return None
    return 0 if 1 <= c <= 3 else 1 if c <= 6 else 2 if c <= 9 else 3 if c == 10 else None
num = lambda v: None if v in ("", "*", None) else float(v)

# ZIP RUCA
zr = {r["ZIPCode"].zfill(5): int(float(r["PrimaryRUCA"])) for r in rd("ers_ruca_2020_zip.csv") if r["PrimaryRUCA"] not in ("", "99")}
# Tract RUCA -> county population shares
cp = defaultdict(lambda: [0.0] * 4); ctot = defaultdict(float)
for r in rd("ers_ruca_2020_tract.csv"):
    c, p = cls(r["PrimaryRUCA"]), num(r["Population"]) or 0
    f = r["CountyFIPS20"].zfill(5)
    ctot[f] += p
    if c is not None: cp[f][c] += p
# RUCC / UIC (long format)
def longf(name, key):
    d = defaultdict(dict)
    for r in rd(name):
        d[r[key].zfill(5)][r["Attribute"]] = r["Value"]
    return d
rucc, uic = longf("ers_rucc_2023.csv", "FIPS"), longf("ers_uic_2024.csv", "FIPS-UIC")
county = {}
for f in sorted(set(ctot) | set(rucc)):
    if not f.startswith(ST[1]) or f.endswith("000"): continue
    t = ctot.get(f) or 0
    sh = [round(cp[f][i] / t * 100, 1) if t else None for i in range(4)]
    county[f] = sh + [int(rucc[f]["RUCC_2023"]) if f in rucc else None, int(uic[f]["UIC_2024"]) if f in uic else None,
                      round(t), round(sum(cp[f][1:]))]
# Hospital locations (in-state)
hz, hn = {}, {}
for r in rd("compare_hospital_general_information.csv"):
    hz[r["Facility ID"]] = r["ZIP Code"][:5].zfill(5); hn[r["Facility ID"]] = 1
for r in rd("cms_hospital_enrollments.csv"):
    c = r["CCN"].strip()
    if c and c not in hz and r["ZIP CODE"]:
        hz[c] = r["ZIP CODE"][:5].zfill(5)
cah = lambda c: c[2:4] == "13"
def dest(c, instate):
    if instate != "1": return 4  # other states
    if cah(c): return 3
    k = cls(zr.get(hz.get(c, ""), None))
    return 0 if k == 0 else 2 if k is not None else 5
DL = ["In-state hospital in a metro ZIP", "", "In-state non-metro hospital (not a CAH)", "In-state critical access hospital", "Other states", "In-state, location not coded"]
flows = rd("cms_hsa_flows.csv")
years = sorted({r["data_year"] for r in flows})
split = {}
for y in years:
    M = [[0.0] * 6 for _ in range(4)]
    for r in flows:
        if r["data_year"] != y or r["zip_in_state"] != "1": continue
        k, v = cls(zr.get(r["patient_zip"].zfill(5))), num(r["cases"])
        if k is None or v is None: continue
        M[k][dest(r["ccn"], r["hosp_in_state"])] += v
    split[y] = [[round(x) for x in row] for row in M]
# Hospital: share of its visible stays from each patient class (latest year)
ly = years[-1]
hc = defaultdict(lambda: [0.0] * 5)
for r in flows:
    if r["data_year"] != ly or r["hosp_in_state"] != "1": continue
    v = num(r["cases"])
    if v is None: continue
    k = cls(zr.get(r["patient_zip"].zfill(5))) if r["zip_in_state"] == "1" else None
    hc[r["ccn"]][4 if k is None else k] += v
hosp = {}
for c in set(hc) | set(hn):
    z = hz.get(c); code = zr.get(z) if z else None
    hosp[c] = [z, code, [round(x) for x in hc[c]] if c in hc else None]
# ZIP list for flow ZIPs (latest year summary)
zs = {r["patient_zip"].zfill(5): r for r in rd("cms_hsa_zip_summary.csv") if r["data_year"] == ly}
zip_out = {z: zr.get(z) for z in zs}
# By class: ZIP summary medians (flow HHI, out-of-state share)
zc = defaultdict(list)
for z, r in zs.items():
    k = cls(zr.get(z))
    if k is not None and num(r["cases"]) and num(r["cases"]) >= 25: zc[k].append((num(r["flow_hhi"]), num(r["share_out_of_state"]) * 100, num(r["cases"])))
zstat = [[len(zc[i]), round(stx.median([x[0] for x in zc[i]])) if zc[i] else None,
          round(sum(1 for x in zc[i] if x[0] > 2500) / len(zc[i]) * 100, 1) if zc[i] else None,
          round(sum(1 for x in zc[i] if x[1] >= 10) / len(zc[i]) * 100, 1) if zc[i] else None] for i in range(4)]
# hospitals by location class
hl = [[0, 0] for _ in range(5)]
for c, (z, code, v) in hosp.items():
    if not v: continue  # hospitals with visible Medicare stays in the latest year only
    k = cls(code); i = 4 if k is None else k
    hl[i][0] += 1; hl[i][1] += 1 if cah(c) else 0
O = {"st": ST[0], "years": years, "ly": ly, "cls": CL, "dl": DL, "split": split, "county": county, "hosp": hosp,
     "zip": zip_out, "zstat": zstat, "hl": hl,
     "src": {"ruca": "USDA ERS Rural-Urban Commuting Area Codes, 2020 (ZIP codes and census tracts)",
             "rucc": "USDA ERS Rural-Urban Continuum Codes, 2023", "uic": "USDA ERS Urban Influence Codes, 2024",
             "hsa": "CMS Hospital Service Area file " + years[0] + "-" + ly}}
txt = json.dumps(O, separators=(",", ":"))
import re
other = {"ks": r"(?i)tennessee|nashville|memphis|tenncare|knoxville", "tn": r"(?i)kansas|wichita|topeka|kancare"}[st]
assert not re.search(other, txt), "other-state word in output"
open(out, "w").write(txt)
print(st, len(txt), "bytes; counties", len(county), "hospitals", len(hosp), "zips", len(zip_out))
for i, n in enumerate(CL):
    M = split[ly][i]; t = sum(M)
    print(f"  {n:13s} stays {t:7.0f}  metro-hosp {M[0]/t*100:5.1f}%  nonmetro {M[2]/t*100:5.1f}%  CAH {M[3]/t*100:5.1f}%  out {M[4]/t*100:5.1f}%  uncoded {M[5]/t*100:4.1f}%  zips(n,medHHI,%>2500,%out10) {zstat[i]}")
print("  hospitals by location class [n, CAH]:", hl)
