"""Medicare payment-rate yardsticks used to turn commercial prices into "percent of Medicare".

Downloads from www.cms.gov:
  * OPPS Addendum B (latest quarterly release: payment rate and APC by HCPCS code)
  * FY 2026 IPPS final rule Table 5 (MS-DRG relative weights)
  * FY 2026 IPPS final rule Tables 2 and 3 (wage index by CCN and by CBSA)
  * FY 2026 IPPS final rule Impact File (resident-to-bed ratio and DSH factor by CCN)

Outputs:
  data/reference/opps_addendum_b.csv        national, one row per HCPCS code (not state data)
  data/reference/ipps_drg_weights.csv       national, one row per MS-DRG
  data/clean/{ks,tn}/medicare_hospital_factors.csv
      one row per hospital CCN in that state: wage index, IME and DSH factors, and the
      simulated Medicare rates the price ratios divide by. Kansas and Tennessee rows never mix.

CAHs and other hospitals missing from Table 2 get the state's rural wage index from Table 3.

Usage: python scripts/fetch_cms_payment_rates.py [--opps-quarter october-2026]
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import zipfile
from pathlib import Path

import openpyxl
import requests

from _common import (DATA, STATES, TODAY, BlockedHost, clean_path, log, raw_dir, record_source,
                     run_main, write_csv)

BASE = "https://www.cms.gov"
OPPS_PAGE = BASE + "/medicare/payment/prospective-payment-systems/hospital-outpatient-pps/quarterly-addenda-updates"
IPPS_FILES = {
    "table5": "/files/zip/fy2026-ipps-fr-table-5.zip",
    "tables234": "/files/zip/fy2026-ipps-fr-tables-2-3-4a-4b.zip",
    "impact": "/files/zip/fy2026-ipps-fr-impact-file.zip",
}
IPPS_PAGE = BASE + "/medicare/payment/prospective-payment-systems/acute-inpatient-pps/fy-2026-ipps-final-rule-home-page"
# FY 2026 IPPS final rule national standardized amounts (hospitals that report quality data and are
# meaningful EHR users), labor share 67.6% when wage index > 1 and 62% otherwise; capital federal rate.
IPPS_OP_STD = 6752.61
IPPS_CAP_STD = 524.15
OPPS_LABOR_SHARE = 0.60
REF = DATA / "reference"
HDR = {"User-Agent": "Mozilla/5.0 (pipeline; +https://github.com/KingdomandCrown/healthpolicylab)"}


def fetch(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    log(f"  get     {url}")
    try:
        r = requests.get(url, headers=HDR, timeout=300, allow_redirects=True)
    except requests.exceptions.ProxyError as e:
        raise BlockedHost("www.cms.gov refused by network policy") from e
    if r.status_code == 403:
        raise BlockedHost(f"{url.split('/')[2]} returned 403")
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def latest_addendum_b(quarter: str | None) -> tuple[str, str]:
    html = requests.get(OPPS_PAGE, headers=HDR, timeout=120).text
    pages = re.findall(r'href="(/medicare/payment/[^"]*quarterly-addenda-updates/([a-z]+-\d{4})-addendum-b)"', html)
    if not pages:
        raise RuntimeError("No Addendum B pages found on the OPPS quarterly addenda page")
    months = ["january", "april", "july", "october"]
    key = lambda p: (int(p[1][-4:]), months.index(p[1].split("-")[0]))
    pages.sort(key=key)
    page = next((p for p in pages if p[1] == quarter), pages[-1]) if quarter else pages[-1]
    sub = requests.get(BASE + page[0], headers=HDR, timeout=120).text
    z = re.search(r"(/files/zip/[^\"']*addendum-b[^\"']*\.zip)", sub, re.I)
    if not z:
        raise RuntimeError(f"No Addendum B zip on {page[0]}")
    return BASE + page[0], BASE + z.group(1)


def money(s) -> float | None:
    s = str(s or "").replace("$", "").replace(",", "").replace('"', "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_addendum_b(zpath: Path) -> list[dict]:
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".txt"))
        text = z.read(name).decode("latin-1")
    rows = []
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) < 6 or not re.fullmatch(r"[0-9A-Z]{5}", f[0].strip()):
            continue
        # CPT descriptors are AMA-copyrighted: keep codes and CMS payment fields only (the repo is public)
        rows.append({"hcpcs": f[0].strip(), "status_indicator": f[2].strip(),
                     "apc": f[3].strip(), "relative_weight": f[4].strip(),
                     "payment_rate": money(f[5]), "min_copay": money(f[7]) if len(f) > 7 else None})
    return rows


def parse_table5(zpath: Path) -> list[dict]:
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".txt"))
        text = z.read(name).decode("latin-1")
    out = []
    for f in csv.reader(io.StringIO(text), delimiter="\t"):
        if f and re.fullmatch(r"\d{3}", f[0].strip()):
            w = money(f[7]) or money(f[6])
            if not w:
                continue  # ungroupable or retired DRG
            out.append({"drg": f[0].strip(), "mdc": f[3].strip(), "type": f[4].strip(), "title": f[5].strip(),
                        "weight": w, "gmlos": f[8].strip(), "amlos": f[9].strip()})
    return out


def read_tsv_from_zip(zpath: Path, contains: str) -> list[list[str]]:
    with zipfile.ZipFile(zpath) as z:
        name = next(n for n in z.namelist() if contains.lower() in n.lower() and n.lower().endswith(".txt"))
        text = z.read(name).decode("latin-1")
    return list(csv.reader(io.StringIO(text), delimiter="\t"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--opps-quarter", default=None, help="e.g. october-2026 (default: newest)")
    a = ap.parse_args()
    rd = raw_dir("cms_payment_rates")
    REF.mkdir(parents=True, exist_ok=True)

    # --- OPPS Addendum B
    page, zurl = latest_addendum_b(a.opps_quarter)
    zp = fetch(zurl, rd / zurl.rsplit("/", 1)[-1].lower())
    addb = parse_addendum_b(zp)
    p_addb = REF / "opps_addendum_b.csv"
    write_csv(addb, p_addb)
    quarter = re.search(r"([a-z]+-\d{4})", zurl.lower()).group(1)
    record_source("cms_opps_addendum_b", name=f"OPPS Addendum B ({quarter.replace('-', ' ').title()})",
                  publisher="Centers for Medicare & Medicaid Services", url=page, download_url=zurl,
                  vintage=f"CY 2026, {quarter} quarterly update",
                  citation=(f"Centers for Medicare & Medicaid Services. Addendum B: OPPS Payment by HCPCS Code for "
                            f"CY 2026 ({quarter.replace('-', ' ').title()} update). www.cms.gov. {page}. Accessed {TODAY}."),
                  script=__file__, outputs=[p_addb],
                  notes="National unadjusted OPPS rates. Wage-adjust with 60% labor share. CPT codes copyright AMA.")

    # --- IPPS tables
    zips = {k: fetch(BASE + v, rd / v.rsplit("/", 1)[-1]) for k, v in IPPS_FILES.items()}
    drg = parse_table5(zips["table5"])
    p_drg = REF / "ipps_drg_weights.csv"
    write_csv(drg, p_drg)
    t2 = read_tsv_from_zip(zips["tables234"], "Tables 2")
    t3 = read_tsv_from_zip(zips["tables234"], "Tables 3")
    imp = read_tsv_from_zip(zips["impact"], "Impact File.txt")
    hdr_i = next(r for r in imp if r and r[0].startswith("Provider Number"))
    ix = {c: i for i, c in enumerate(hdr_i)}
    impact = {r[0].strip().zfill(6): r for r in imp if r and re.fullmatch(r"\d{6}|\d{2}[A-Z0-9]\d{3}", r[0].strip())}
    wi_ccn = {}
    for r in t2:
        if r and re.fullmatch(r"\d{2}[0-9A-Z]\d{3}", r[0].strip()):
            try:
                wi_ccn[r[0].strip()] = float(r[5])
            except (ValueError, IndexError):
                pass
    rural_wi = {}
    for r in t3:
        if r and re.fullmatch(r"\d{2}", r[0].strip()):
            if money(r[6]):
                rural_wi[r[0].strip()] = money(r[6])

    outputs = [p_drg]
    for st, s in STATES.items():
        # Hospital list: this state's CMS hospital enrollments (own-state file only)
        enr = clean_path(st, "cms_hospital_enrollments.csv")
        ccns = {}
        with open(enr, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                c = r["CCN"].strip()
                if re.fullmatch(r"\d{6}", c) and c.startswith(s["ccn"]):
                    ccns[c] = r["DOING BUSINESS AS NAME"] or r["ORGANIZATION NAME"]
        state_rural = rural_wi.get(s["ccn"])
        rows = []
        for c, name in sorted(ccns.items()):
            wi = wi_ccn.get(c)
            src = "IPPS Table 2"
            if wi is None:
                wi, src = state_rural, "IPPS Table 3 state rural"
            rb = dsh = 0.0
            if c in impact:
                try:
                    rb = float(impact[c][ix["Resident to Bed Ratio"]] or 0)
                    dsh = float(impact[c][ix["DSHOPP"]] or 0)
                except (ValueError, KeyError):
                    pass
            ime = 1.35 * ((1 + rb) ** 0.405 - 1)
            lab = 0.676 if wi > 1 else 0.62
            ipps_base = IPPS_OP_STD * (lab * wi + 1 - lab) * (1 + ime + 0.25 * dsh) + IPPS_CAP_STD * wi ** 0.6848
            rows.append({"ccn": c, "hospital": name, "cah": "Y" if c[2:4] == "13" else "N",
                         "wage_index": round(wi, 4), "wage_index_source": src,
                         "resident_bed_ratio": rb, "ime_factor": round(ime, 5), "dsh_factor": dsh,
                         "ipps_payment_per_weight": round(ipps_base, 2),
                         "opps_wage_factor": round(OPPS_LABOR_SHARE * wi + 1 - OPPS_LABOR_SHARE, 5)})
        p = clean_path(st, "medicare_hospital_factors.csv")
        write_csv(rows, p)
        outputs.append(p)
    record_source("cms_ipps_fy2026_final", name="FY 2026 IPPS Final Rule: Table 5, Tables 2-3, Impact File",
                  publisher="Centers for Medicare & Medicaid Services", url=IPPS_PAGE,
                  download_url=BASE + IPPS_FILES["table5"], vintage="FY 2026 final rule (CMS-1833-F)",
                  citation=(f"Centers for Medicare & Medicaid Services. FY 2026 IPPS Final Rule (CMS-1833-F) Tables 2, 3, 5 "
                            f"and Impact File. www.cms.gov. {IPPS_PAGE}. Accessed {TODAY}."),
                  script=__file__, outputs=outputs,
                  notes=("Simulated Medicare per DRG = weight x (operating std x (labor share x WI + non-labor) x (1 + IME + 0.25 x "
                         "operating DSH) + capital std x WI^0.6848). No outliers, UCP, or quality adjustments. CAHs priced "
                         "as if paid under IPPS/OPPS (RAND convention)."))


if __name__ == "__main__":
    run_main(main)
