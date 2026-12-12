"""Blue Cross Transparency in Coverage (TiC) in-network rate files -> hospital price ratios.

Kansas:    Blue Cross and Blue Shield of Kansas (BCBSKS), home-plan code 150 networks
           (20D0 Traditional, 20B0 Blue Choice, 20K0 Solutions Cap, 20L0 Solutions Choice).
           Files on bcbsks.mrf.bcbs.com; table of contents on mrf.secure.bcbsks.com.
Tennessee: BlueCross BlueShield of Tennessee (BCBST). Landing page www.bcbst.com/tcr; the file host
           must be allowed before this runs (see data/host_check.json).

The in-network links are signed and expire monthly, so they are not stored in the repo. Pass them with
--urls (a JSON object {file_name: url}) or --toc (the insurer's table-of-contents URL; the script picks
the in-network files whose names match --plans).

Only facility (institutional) rates for the state's own hospitals are kept. A hospital belongs to a
state when its NPI is in that state's CMS hospital enrollment file (data/clean/<state>/), so a Kansas run
can never pick up a Tennessee hospital or the reverse.

Outputs (data/clean/<state>/):
  bcbs_tic_drg_rates.csv        hospital x network x MS-DRG (top DRGs by the state's Medicare discharges):
                                negotiated case rate, simulated Medicare, ratio
  bcbs_tic_opps_rates.csv       hospital x network x APC (top APCs by the state's Medicare OPPS payments):
                                median negotiated rate across the APC's HCPCS codes, Medicare rate, ratio
  bcbs_tic_hospital_ratios.csv  hospital x network: inpatient ratio (Medicare-discharge weighted), outpatient
                                ratio (median over every separately paid OPPS code priced in dollars), ED visit
                                ratio, and a comprehensive-APC surgery ratio (understated: Medicare's C-APC rate
                                bundles the whole visit, the insurer's code rate covers only the primary procedure)
  bcbs_tic_service_rates.csv    hospital x network x code for a fixed list of common services
Raw: data/raw/tic/<state>/ (downloaded files and a full institutional extract, never committed).

Usage:
  python scripts/fetch_bcbs_tic.py --state ks --urls data/raw/tic/ks/urls.json
  python scripts/fetch_bcbs_tic.py --state tn --toc <BCBST table-of-contents URL> --plans <plan ids>
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import statistics as stx
from collections import defaultdict
from pathlib import Path

import requests

from _common import (DATA, STATES, TODAY, BlockedHost, clean_path, log, raw_dir, record_source,
                     run_main, write_csv)

INSURER = {
    "ks": {"name": "Blue Cross and Blue Shield of Kansas", "short": "BCBSKS", "plans": ["150_20D0", "150_20B0", "150_20K0", "150_20L0"],
           "landing": "https://www.bcbsks.com/machine-readable-files"},
    "tn": {"name": "BlueCross BlueShield of Tennessee", "short": "BCBST", "plans": [],
           "landing": "https://www.bcbst.com/tcr"},
}
NETWORK_NAMES = {"20D0": "Traditional", "20B0": "Blue Choice", "20K0": "Solutions Cap", "20L0": "Solutions Choice"}
TOP_DRGS = 60
TOP_APCS = 40
SERVICES = ["99281", "99282", "99283", "99284", "99285", "70450", "70553", "71046", "71250", "72148",
            "73721", "74176", "74177", "76700", "76856", "77067", "78452", "93000", "93306", "93005",
            "43239", "45378", "45380", "45385", "66984", "29881", "29827", "27447", "47562", "49505",
            "64483", "62323", "19083", "55700", "52000", "G0121", "G0105", "96413", "96365", "97110"]
REF = DATA / "reference"
SEPARATE_SI = {"S", "T", "V", "Q1", "Q3", "J2"}
ED_CODES = {"99281", "99282", "99283", "99284", "99285"}


# --- inputs ---------------------------------------------------------------------------
def state_hospital_npis(st: str) -> dict[str, dict]:
    """NPI -> {ccn, name} from the state's own CMS hospital enrollment file (main CCN only)."""
    out = {}
    with open(clean_path(st, "cms_hospital_enrollments.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            c, npi = r["CCN"].strip(), r["NPI"].strip()
            if not npi:
                continue
            if not re.fullmatch(r"\d{6}", c):  # unit CCN (swing bed, psych/rehab unit): use parent
                c = (r.get("CAH OR HOSPITAL CCN") or "").strip()
            if re.fullmatch(r"\d{6}", c) and c.startswith(STATES[st]["ccn"]):
                out[npi] = {"ccn": c, "name": r["DOING BUSINESS AS NAME"] or r["ORGANIZATION NAME"]}
    return out


def load_reference():
    addb = {}
    with open(REF / "opps_addendum_b.csv") as f:
        for r in csv.DictReader(f):
            if r["apc"] and r["payment_rate"] and r["status_indicator"] in {"J1", "J2", "T", "S", "V", "Q1", "Q3", "P"}:
                addb[r["hcpcs"]] = (r["apc"], float(r["payment_rate"]), "", r["status_indicator"])
    drgw = {}
    with open(REF / "ipps_drg_weights.csv") as f:
        for r in csv.DictReader(f):
            drgw[r["drg"]] = (float(r["weight"]), r["title"])
    return addb, drgw


def state_weights(st: str):
    """Top DRGs (Medicare discharges) and top APCs (Medicare OPPS payment) in the state's own files."""
    drg = defaultdict(float)
    with open(clean_path(st, "cms_inpatient_by_provider_service.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    yr = max(r["data_year"] for r in rows)
    for r in rows:
        if r["data_year"] == yr:
            drg[r["DRG_Cd"].zfill(3)] += float(r["Tot_Dschrgs"] or 0)
    apc = defaultdict(float)
    with open(clean_path(st, "cms_outpatient_by_provider_service.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    yr2 = max(r["data_year"] for r in rows)
    for r in rows:
        if r["data_year"] == yr2:
            apc[r["APC_Cd"].zfill(4)] += float(r["CAPC_Srvcs"] or 0) * float(r["Avg_Mdcr_Pymt_Amt"] or 0)
    top_drg = dict(sorted(drg.items(), key=lambda x: -x[1])[:TOP_DRGS])
    top_apc = dict(sorted(apc.items(), key=lambda x: -x[1])[:TOP_APCS])
    return top_drg, top_apc, yr, yr2


def factors(st: str) -> dict[str, dict]:
    with open(clean_path(st, "medicare_hospital_factors.csv")) as f:
        return {r["ccn"]: r for r in csv.DictReader(f)}


# --- download -----------------------------------------------------------------------------
def file_list(st: str, urls: str | None, toc: str | None, plans: list[str]) -> dict[str, str]:
    if urls:
        d = json.loads(Path(urls).read_text())
    elif toc:
        try:
            t = requests.get(toc, timeout=300).json()
        except requests.exceptions.ProxyError as e:
            raise BlockedHost(f"{toc.split('/')[2]} refused by network policy") from e
        d = {}
        for s in t.get("reporting_structure", []):
            for f in s.get("in_network_files", []):
                u = f["location"]
                d[u.split("?")[0].rsplit("/", 1)[-1]] = u
    else:
        raise SystemExit("Pass --urls or --toc")
    keep = {k: v for k, v in d.items() if any(p in k for p in plans) and "in-network" in k}
    if not keep:
        raise SystemExit(f"No in-network files matched plans {plans}")
    return keep


def download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        log(f"  cached  {dest.name}")
        return dest
    log(f"  get     {url.split('?')[0]}")
    try:
        with requests.get(url, stream=True, timeout=1800) as r:
            if r.status_code == 403:
                raise BlockedHost(f"{url.split('/')[2]} returned 403 (link expired or host blocked)")
            r.raise_for_status()
            tmp = dest.with_suffix(".part")
            with open(tmp, "wb") as f:
                for ch in r.iter_content(1 << 22):
                    f.write(ch)
            tmp.replace(dest)
    except requests.exceptions.ProxyError as e:
        raise BlockedHost(f"{url.split('/')[2]} refused by network policy") from e
    return dest


# --- parse ---------------------------------------------------------------------------------
def extract(path: Path, hosp: dict, keep_codes: set[str], raw_out) -> dict:
    """Stream one in-network file (one JSON object per line, as BCBS plans publish it).

    Returns {(ccn, code_type, code, negotiated_type): [rates]} for institutional prices at the
    state's hospitals. Every institutional row for those hospitals also goes to raw_out.
    """
    dec = json.JSONDecoder()
    groups: dict[int, list[str]] = {}
    acc = defaultdict(list)
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt") as f:
        for line in f:
            line = line.strip().rstrip(",")
            if line.startswith('{"provider_group_id"'):
                g = dec.raw_decode(line)[0]
                ccns = sorted({hosp[str(n)]["ccn"] for pg in g["provider_groups"] for n in pg["npi"] if str(n) in hosp})
                if ccns:
                    groups[g["provider_group_id"]] = ccns
                continue
            if not line.startswith('{"negotiation_arrangement"') or '"institutional"' not in line:
                continue
            it = dec.raw_decode(line)[0]
            code, ctype = it["billing_code"], it["billing_code_type"]
            for nr in it["negotiated_rates"]:
                ccns = sorted({c for ref in nr.get("provider_references", []) for c in groups.get(ref, [])})
                if not ccns:
                    continue
                for p in nr["negotiated_prices"]:
                    if p.get("billing_class") != "institutional":
                        continue
                    for c in ccns:
                        raw_out.writerow([c, ctype, code, p["negotiated_type"], p.get("setting", ""), p["negotiated_rate"],
                                          "|".join(p.get("billing_code_modifier") or [])])
                        if code in keep_codes or (ctype == "MS-DRG"):
                            acc[(c, ctype, code, p["negotiated_type"])].append(float(p["negotiated_rate"]))
    return acc


# --- main ------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", choices=list(STATES), required=True)
    ap.add_argument("--urls")
    ap.add_argument("--toc")
    ap.add_argument("--plans", nargs="*")
    a = ap.parse_args()
    st = a.state
    ins = INSURER[st]
    plans = a.plans or ins["plans"]
    if not plans:
        raise SystemExit("Pass --plans with the insurer's plan/network ids")
    hosp = state_hospital_npis(st)
    addb, drgw = load_reference()
    top_drg, top_apc, drg_year, apc_year = state_weights(st)
    fac = factors(st)
    names = {}
    for v in hosp.values():
        names.setdefault(v["ccn"], v["name"])
    apc_codes = {h for h, v in addb.items() if v[0].zfill(4) in top_apc}
    keep = set(addb) | set(SERVICES)
    rd = raw_dir(f"tic/{st}")
    files = file_list(st, a.urls, a.toc, plans)

    drg_rows, apc_rows, svc_rows, hosp_rows = [], [], [], []
    for fname, url in sorted(files.items()):
        net_id = next(p for p in plans if p in fname)
        net = NETWORK_NAMES.get(net_id.split("_")[-1], net_id)
        p = download(url, rd / fname.split("?")[0])
        with gzip.open(rd / f"{net_id}_institutional.csv.gz", "wt", newline="") as rf:
            w = csv.writer(rf)
            w.writerow(["ccn", "code_type", "code", "negotiated_type", "setting", "rate", "modifier"])
            acc = extract(p, hosp, keep, w)
        log(f"  parsed  {fname}: {len(acc):,} hospital-code prices")
        med = {k: stx.median(v) for k, v in acc.items()}
        ccns = sorted({k[0] for k in med})
        for c in ccns:
            f = fac.get(c)
            if not f:
                continue
            ipb, opf = float(f["ipps_payment_per_weight"]), float(f["opps_wage_factor"])
            # inpatient
            num = den = 0.0
            for d, n in top_drg.items():
                r = med.get((c, "MS-DRG", d, "negotiated"))
                if d not in drgw:
                    continue
                mcr = drgw[d][0] * ipb
                ratio = r / mcr if r else None
                pd_ = med.get((c, "MS-DRG", d, "per diem"))
                drg_rows.append({"ccn": c, "hospital": names[c], "network": net, "drg": d, "drg_title": drgw[d][1],
                                 "state_medicare_discharges": int(n), "negotiated_case_rate": r, "per_diem_rate": pd_,
                                 "medicare_simulated": round(mcr, 2), "ratio": round(ratio, 3) if ratio else None})
                if ratio and 0.4 <= ratio <= 5:
                    num += n * r
                    den += n * mcr
            ip_ratio = num / den if den else None
            # outpatient: median negotiated $ across each APC's HCPCS codes
            onum = oden = 0.0
            n_apc = 0
            by_apc = defaultdict(list)
            for h in apc_codes:
                r = med.get((c, "CPT", h, "negotiated")) or med.get((c, "HCPCS", h, "negotiated"))
                if r:
                    by_apc[addb[h][0].zfill(4)].append((r, addb[h][1]))
            for apc, wgt in top_apc.items():
                v = by_apc.get(apc)
                if not v:
                    continue
                neg = stx.median(x[0] for x in v)
                mcr = stx.median(x[1] for x in v) * opf
                ratio = neg / mcr
                apc_rows.append({"ccn": c, "hospital": names[c], "network": net, "apc": apc,
                                 "state_medicare_opps_payment": round(wgt), "n_codes": len(v),
                                 "median_negotiated": round(neg, 2), "medicare_simulated": round(mcr, 2),
                                 "ratio": round(ratio, 3)})
                if 0.2 <= ratio <= 10:
                    onum += wgt * ratio
                    oden += wgt
                    n_apc += 1
            op_ratio = onum / oden if oden else None
            # separately paid (non-comprehensive) OPPS codes: median ratio across every priced code
            sep, ed = [], []
            for h, (apc_, rate_, _d, si) in addb.items():
                if si not in SEPARATE_SI:
                    continue
                r = med.get((c, "CPT", h, "negotiated")) or med.get((c, "HCPCS", h, "negotiated"))
                if r:
                    sep.append(r / (rate_ * opf))
                    if h in ED_CODES:
                        ed.append(r / (rate_ * opf))
            sep_ratio = stx.median(sep) if sep else None
            pct = [v for k, v in med.items() if k[0] == c and k[3] == "percentage"]
            hosp_rows.append({"ccn": c, "hospital": names[c], "cah": f["cah"], "network": net,
                              "ip_ratio": round(ip_ratio, 3) if ip_ratio else None,
                              "ip_drgs": sum(1 for d in top_drg if (c, "MS-DRG", d, "negotiated") in med),
                              "op_ratio": round(sep_ratio, 3) if sep_ratio else None, "op_codes": len(sep),
                              "ed_ratio": round(stx.median(ed), 3) if ed else None,
                              "op_ratio_capc": round(op_ratio, 3) if op_ratio else None, "op_capc_apcs": n_apc,
                              "pct_of_charge_codes": len(pct),
                              "median_pct_of_charges": stx.median(pct) if pct else None,
                              "wage_index": f["wage_index"]})
            for s in SERVICES:
                for ct in ("CPT", "HCPCS"):
                    r = med.get((c, ct, s, "negotiated"))
                    if r:
                        m = addb.get(s)
                        mcr = m[1] * opf if m else None
                        svc_rows.append({"ccn": c, "hospital": names[c], "network": net, "code": s,
                                         "apc": m[0] if m else "", "negotiated": r,
                                         "medicare_simulated": round(mcr, 2) if mcr else None,
                                         "ratio": round(r / mcr, 3) if mcr else None})
    outs = []
    for name, rows in [("bcbs_tic_drg_rates.csv", drg_rows), ("bcbs_tic_opps_rates.csv", apc_rows),
                       ("bcbs_tic_hospital_ratios.csv", hosp_rows), ("bcbs_tic_service_rates.csv", svc_rows)]:
        p = clean_path(st, name)
        write_csv(rows, p)
        outs.append(p)
    month = re.search(r"(\d{4}-\d{2})", next(iter(files))).group(1) if re.search(r"\d{4}-\d{2}", next(iter(files))) else TODAY[:7]
    record_source(f"{ins['short'].lower()}_tic_in_network", name=f"{ins['name']} Transparency in Coverage in-network rate files",
                  publisher=ins["name"], url=ins["landing"], vintage=f"{month} release; networks {', '.join(plans)}",
                  citation=(f"{ins['name']}. Transparency in Coverage machine-readable in-network rate files ({month}; "
                            f"{', '.join(plans)}). {ins['landing']}. Accessed {TODAY}."),
                  script=__file__, outputs=outs,
                  notes=(f"Institutional rates only, for hospitals in this state's CMS enrollment file. Inpatient ratio: top {TOP_DRGS} "
                         f"MS-DRGs weighted by {drg_year} state Medicare discharges, vs FY2026 IPPS simulated payment. Outpatient "
                         f"ratio: median over all separately paid OPPS codes (SI S,T,V,Q1,Q3,J2) with a dollar rate; C-APC ratio: top {TOP_APCS} APCs weighted by {apc_year} state Medicare OPPS payment; APC price = median "
                         "negotiated $ across its HCPCS codes, vs CY2026 OPPS rate wage-adjusted. Percent-of-charge contracts "
                         "are counted but not priced. Signed file links expire monthly and are not stored."))


if __name__ == "__main__":
    run_main(main)
