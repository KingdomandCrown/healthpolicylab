"""TennCare capitation and per-member cost detail from the annual Actuarial Review of the TennCare and
TennCare Partners Programs (Guidehouse, prepared for the Division of TennCare).

These reports price the at-risk MCO programs from the MCO capitation rates actually in effect (rate cell
level, weighted by enrollment) and TennCare Select from encounter data, so they are the public stand-in
for the MCO rate certifications, which TennCare does not post.

Tables pulled from each report (both the restated prior year and the projected year):
  * Expenditures (excluding CHIP) by region and program: total paid, PMPM, member months
  * Add-on and separate-payment-term directed payments by region
  * Acute care per capita costs by region and aid category, excluding and including pharmacy
  * CHOICES (long-term care) rate and budget summary by aid category

Output: data/clean/tn/tenncare_actuarial_pmpm.csv (long format: report_fy, table, fiscal_year, row, column,
        value, unit). Tennessee only.

Usage: python scripts/fetch_tenncare_actuarial.py [--years 21 22 23 24 25 26]
"""
from __future__ import annotations

import argparse
import re
import subprocess

import requests

from _common import TODAY, BlockedHost, clean_path, log, raw_dir, record_source, run_main, write_csv

PAGE = "https://www.tn.gov/tenncare/information-statistics/actuarial-report.html"
# tn.gov refuses the default python-requests agent
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}

TABLES = [
    # (key, title regex, column names)
    ("expenditures", r"Fiscal Year (\d{4}) - (?:Projected )?Expenditures \(Excluding CHIP\)",
     ["MCO Acute Care", "CHOICES", "Acute Care & CHOICES", "Pharmacy", "Total"]),
    ("directed_total", r"Fiscal Year (\d{4}) - Directed Payment Amounts",
     ["MCO Acute Care", "CHOICES", "Acute Care & CHOICES"]),
    ("directed_add_on", r"Fiscal Year (\d{4}) - Add-On Directed Payment Amounts",
     ["MCO Acute Care", "CHOICES", "Acute Care & CHOICES"]),
    ("directed_separate", r"Fiscal Year (\d{4}) - Separate Payment Term",
     ["MCO Acute Care", "CHOICES", "Acute Care & CHOICES"]),
    ("acute_pmpm_excl_rx", r"SFY(\d{2}) Acute Care \(MCO.*Per Capita Costs \(Excluding",
     ["East", "Middle", "West", "MCO Total", "TennCare Select", "NC + TCS", "CoverKids"]),
    ("acute_pmpm_incl_rx", r"SFY(\d{2}) Acute Care \(MCO.*Per Capita Costs \(Including",
     ["East", "Middle", "West", "MCO Total", "TennCare Select", "NC + TCS", "CoverKids"]),
    ("choices", r"SFY(\d{2}) (?:Long[- ]Term Care \(CHOICES\) )?Regional Medical Rate and Budget Summary - Statewide|"
                r"SFY(\d{2}) Long[- ]Term Care \(CHOICES\) Regional Medical Rate and Budget Summary",
     ["Prior SFY member months", "Prior SFY PMPM", "Prior SFY total", "SFY member months", "SFY PMPM", "SFY total"]),
]
TOK = re.compile(r"N/A|(?<![\w.])-(?![\w$])|(?<!\w)\$?\s*-?[\d,]*\d(?:\.\d+)?%?")
ROW_LABELS = re.compile(r"^(East|Middle|West|TennCare Select|Total(?: - Paid| - PMPM)?|Member Months|"
                        r"Medicaid \(TANF & Related\)|TANF & Related|Disabled|Duals/Waiver Duals|All Eligibility Groups|"
                        r"CHOICES [0-9 &]+(?:- ?)?[A-Za-z -]+)$")


def to_num(s: str):
    s = s.replace("$", "").replace(",", "").replace("%", "").strip()
    if s in ("N/A", "-", ""):
        return None
    return float(s)


def unit_for(key: str, label: str, col: str) -> str:
    if "Member Months" in label or "member months" in col:
        return "member_months"
    if "PMPM" in label or "PMPM" in col or key.startswith("acute"):
        return "pmpm"
    return "dollars"


def parse_report(text: str, report_fy: int) -> list[dict]:
    text = text.replace("\u2010", "-").replace("\u2011", "-").replace("\u2013", "-")
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        for key, pat, cols in TABLES:
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            m = re.search(pat, line) or (re.search(pat, line.rstrip() + " " + nxt) if "Per Capita Costs" in line else None)
            if not m:
                continue
            fy = next(g for g in m.groups() if g)
            fy = int(fy) if len(fy) == 4 else 2000 + int(fy)
            block = lines[i + 1:i + 16]
            ncol = len(cols)
            if key.startswith("acute") and not any("CoverKids" in b for b in block[:4]):
                ncol = 6  # FY21 report: no CoverKids column
            for ln in block:
                s = re.sub(r"Total\s*-\s*(PMPM|Paid)", r"Total_\1", ln.strip())
                s = s.replace("CHOICES 1 & 2", "CHOICES_12").replace("CHOICES 3", "CHOICES_3")
                if s.startswith("Table ") or re.search(r"Fiscal Year \d{4} -|SFY\d{2} (?:Acute|Pharmacy|Long|Regional|CHIP|Dental)", s):
                    break
                toks = TOK.findall(s)
                lab = TOK.sub("", s).replace("*", "").strip()
                lab = re.sub(r"\s+", " ", lab).replace("Total_", "Total - ").replace("CHOICES_12", "CHOICES 1 & 2").replace("CHOICES_3", "CHOICES 3")
                if not toks or not ROW_LABELS.match(lab):
                    continue
                vals = [to_num(t) for t in toks][-ncol:]
                for c, v in zip(cols[:ncol], vals):
                    if v is None:
                        continue
                    out.append({"report_fy": report_fy, "table": key, "fiscal_year": fy, "row": lab,
                                "column": c, "value": v, "unit": unit_for(key, lab, c)})
    seen, uniq = set(), []
    for r in out:
        k = (r["table"], r["fiscal_year"], r["row"], r["column"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="*", type=int, default=[21, 22, 23, 24, 25, 26])
    a = ap.parse_args()
    try:
        html = requests.get(PAGE, headers=HDR, timeout=120).text
    except requests.exceptions.ProxyError as e:
        raise BlockedHost("www.tn.gov refused by network policy") from e
    links = dict((int(y), u) for u, y in re.findall(r'href="(/content/dam/tn/tenncare/[^"]*actuarial(\d{2})\.pdf)"', html))
    rd = raw_dir("tenncare")
    rows, used = [], []
    for y in a.years:
        if y not in links:
            log(f"  FY{y}: no link on the actuarial report page")
            continue
        url = "https://www.tn.gov" + links[y]
        pdf = rd / f"actuarial{y}.pdf"
        if not pdf.exists():
            r = requests.get(url, headers=HDR, timeout=300)
            r.raise_for_status()
            pdf.write_bytes(r.content)
        txt = subprocess.run(["pdftotext", "-layout", "-l", "40", str(pdf), "-"], capture_output=True, text=True).stdout
        got = parse_report(txt, 2000 + y)
        log(f"  FY{y}: {len(got)} values")
        rows += got
        used.append(url)
    p = clean_path("tn", "tenncare_actuarial_pmpm.csv")
    write_csv(rows, p)
    record_source("tenncare_actuarial_review", name="Actuarial Review of the TennCare and TennCare Partners Programs",
                  publisher="Guidehouse for the Tennessee Division of TennCare", url=PAGE, download_url=used[-1] if used else None,
                  vintage=f"FY{min(a.years)}-FY{max(a.years)} reports",
                  citation=(f"Guidehouse. Actuarial Review of the TennCare and TennCare Partners Programs, FY 20{min(a.years)}-"
                            f"FY 20{max(a.years)}. Tennessee Division of TennCare. {PAGE}. Accessed {TODAY}."),
                  script=__file__, outputs=[p],
                  notes=("At-risk MCO costs = capitation rates in effect by rate cell x enrollment. Excludes CHIP in the expenditure "
                         "tables, and excludes add-on and separate-payment-term directed payments unless the table says so."))


if __name__ == "__main__":
    run_main(main)
