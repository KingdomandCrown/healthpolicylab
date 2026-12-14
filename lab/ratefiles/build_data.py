"""Build per-state data blobs for ratefiles.js (one state per output; no cross-state fields).
Usage: python3 build_data.py <repo>/data/clean <ks|tn> <out.json>"""
import sys, json, pandas as pd, numpy as np
clean, st, out = sys.argv[1], sys.argv[2], sys.argv[3]
d = f"{clean}/{st}"
D = {}
r = lambda v, k=3: None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), k)
# --- insurer TiC ---
h = pd.read_csv(f"{d}/bcbs_tic_hospital_ratios.csv", dtype={"ccn": str})
nets = ["Traditional", "Blue Choice", "Solutions Cap", "Solutions Choice"] if st == "ks" else \
       ["Network P (BP01)", "Network S (BS01)", "Network E (BE01)", "58Q0"]
D["nets"] = []
for n in nets:
    x = h[h.network == n]
    D["nets"].append([n, int(x.ccn.nunique()), r(x.ip_ratio.median()), int(x.ip_ratio.notna().sum()),
                      r(x.op_ratio.median()), int(x.op_ratio.notna().sum()), r(x.ed_ratio.median()), int(x.ed_ratio.notna().sum()),
                      r(x.op_ratio_all_codes.median())])
main, alt = nets[0], nets[1]
H = []
for c, g in h.groupby("ccn"):
    row = {n: g[g.network == n] for n in nets}
    m = row[main]
    if m.empty: m = g.iloc[[0]]
    H.append([str(g.hospital.iloc[0]).title(), c, "CAH" if str(g.cah.iloc[0]) in ("Y", "True", "1") else "PPS",
              r(m.ip_ratio.iloc[0]) if main in g.network.values else None,
              r(m.op_ratio.iloc[0]) if main in g.network.values else None,
              r(m.ed_ratio.iloc[0]) if main in g.network.values else None,
              [r(row[n].ip_ratio.iloc[0]) if not row[n].empty else None for n in nets],
              [r(row[n].op_ratio.iloc[0]) if not row[n].empty else None for n in nets],
              r(m.median_pct_of_charges.iloc[0], 1) if main in g.network.values else None])
D["hosp"] = H
x = h[h.network == main]
D["mainHosp"] = int(x.ccn.nunique())
if st == "ks":
    # identical fee tier: hospitals whose DRG rate vector equals the modal vector
    dr = pd.read_csv(f"{d}/bcbs_tic_drg_rates.csv", dtype={"ccn": str, "drg": str})
    dr = dr[dr.network == main].dropna(subset=["negotiated_case_rate"])
    sig = dr.sort_values("drg").groupby("ccn").apply(lambda q: tuple(zip(q.drg, q.negotiated_case_rate.round(0))))
    D["tier"] = [int(sig.value_counts().iloc[0]), int(len(sig))]
    s = pd.read_csv(f"{d}/posted_op_ratios_statewide.csv")
    D["posted"] = [[a, int(b), r(c)] for a, b, c in s.sort_values("median_of_hospital_medians", ascending=False).values]
# --- CMS-64 ---
c = pd.read_csv(f"{d}/cms64_fmr.csv"); c = c[c.program == "MAP"]
def ser(mask): return c[mask].groupby("fiscal_year").total_computable.sum()
cat = c.service_category
tot = ser(cat == "Total Net Expenditures")
mco = ser(cat.isin(["Medicaid - MCO", "Medicaid MCO - Services Subject to Electronic Visit Verification Requirements",
                    "Medicaid MCO - Certified Community Behavior Health Clinic Payments"]))
dsh = ser(cat.isin(["Inpatient Hospital - DSH", "Mental Health Facility - DSH"]))
dshh = ser(cat == "Inpatient Hospital - DSH"); dshm = ser(cat == "Mental Health Facility - DSH")
reb = -ser(cat.isin(["MCO - National Agreement", "MCO - State Sidebar Agreement"]))
yrs = sorted(tot.index)
D["cms64"] = [[int(y), r(tot.get(y, 0) / 1e6, 1), r(mco.get(y, 0) / 1e6, 1), r(dshh.get(y, 0) / 1e6, 1),
               r(dshm.get(y, 0) / 1e6, 1), r(reb.get(y, 0) / 1e6, 1)] for y in yrs]
# --- managed care enrollment by plan ---
e = pd.read_csv(f"{d}/medicaid_gov_mc_enrollment_by_plan.csv")
e["total_enrollment"] = pd.to_numeric(e.total_enrollment.astype(str).str.replace(",", ""), errors="coerce")
ly = int(e.year.max()); el = e[e.year == ly].sort_values("total_enrollment", ascending=False)
D["enroll"] = {"year": ly, "rows": [[p, pl, int(t)] for p, pl, t in el[["program_name", "plan_name", "total_enrollment"]].values]}
# --- MEPS-IC ---
m = pd.read_csv(f"{d}/meps_ic_premiums.csv")
cols = ["single_premium", "family_premium", "single_employee_contribution", "family_employee_contribution",
        "single_deductible", "family_deductible", "pct_single_in_hdhp", "family_premium_se"]
D["meps"] = {g: [[int(y)] + [r(v, 4) for v in vals] for y, *vals in q[["year"] + cols].values]
             for g, q in m.groupby("geography")}
D["mepsCols"] = cols
# --- TennCare actuarial ---
if st == "tn":
    t = pd.read_csv(f"{d}/tenncare_actuarial_pmpm.csv")
    def latest(tb, row, col):
        q = t[(t.table == tb) & (t.row == row) & (t.column == col)].sort_values("report_fy")
        return {int(fy): float(v) for fy, v in q.groupby("fiscal_year").value.last().items()}
    tp = latest("expenditures", "Total - PMPM", "Total")
    ac = latest("expenditures", "Total - PMPM", "Acute Care & CHOICES")
    rx = latest("expenditures", "Total - PMPM", "Pharmacy")
    mm = latest("expenditures", "Member Months", "Total")
    tt = latest("expenditures", "Total", "Total")
    ds = latest("directed_separate", "Total - PMPM", "Acute Care & CHOICES")
    da = latest("directed_add_on", "Total - PMPM", "Acute Care & CHOICES")
    dt = latest("directed_total", "Total - PMPM", "Acute Care & CHOICES")
    ys = sorted(tp)
    D["tc"] = [[y, r(tp.get(y)), r(ac.get(y)), r(rx.get(y)), r(mm.get(y), 0), r(tt.get(y), 0), r(ds.get(y)), r(da.get(y)), r(dt.get(y))] for y in ys]
    q = t[(t.table == "acute_pmpm_excl_rx")]; fy = int(q.report_fy.max()); q = q[q.report_fy == fy]; yy = int(q.fiscal_year.max()); q = q[q.fiscal_year == yy]
    D["tcGroups"] = {"report": fy, "fy": yy, "cols": list(dict.fromkeys(q.column)),
                     "rows": [[rw] + [r(q[(q.row == rw) & (q.column == cl)].value.iloc[0]) if len(q[(q.row == rw) & (q.column == cl)]) else None
                                      for cl in dict.fromkeys(q.column)] for rw in dict.fromkeys(q.row) if rw != "Member Months"]}
    seen, keep = set(), []
    for row in D["tcGroups"]["rows"]:
        if tuple(row[1:]) not in seen: seen.add(tuple(row[1:])); keep.append(row)
    D["tcGroups"]["rows"] = keep
s = json.dumps(D, separators=(",", ":"))
bad = ["Tennessee", "TennCare", "BCBST", "Memphis", "Nashville"] if st == "ks" else ["Kansas", "KanCare", "BCBSKS", "Wichita", "Topeka"]
hit = [b for b in bad if b.lower() in s.lower()]
if hit: raise SystemExit(f"cross-state words in {st} data: {hit}")
open(out, "w").write(s)
print(st, len(s), "bytes")
