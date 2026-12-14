"""CMS Public Provider Enrollment (PECOS) extracts for hospitals and clinics.

Outputs per state (latest monthly or quarterly release):
  cms_hospital_enrollments.csv      Medicare-enrolled hospitals: CCN, NPI, type subgroups, ownership type,
                                    REH conversion flag
  cms_hospital_all_owners.csv       owners of each enrolled hospital (organizations and people, % owned,
                                    private equity / holding company flags where CMS reports them)
  cms_hospital_chow.csv             hospital changes of ownership (CHOW) reported to CMS
  cms_rhc_enrollments.csv           rural health clinics
  cms_fqhc_enrollments.csv          federally qualified health centers

Unit rows: CCNs with a letter in the third position are units of a parent hospital, not separate
hospitals (Z = CAH swing-bed unit, M = CAH psychiatric unit, R = CAH rehab unit, S/T = IPPS psych/rehab
units, U/W/Y = swing beds). Count hospitals on all-digit CCNs. The November 2026 release has 83 Kansas
CAH CCNs (17-13xx).

Usage: python scripts/fetch_cms_enrollment.py
"""
from _common import STATES, cms_state_extract, run_main

ABBR = {s["abbr"]: k for k, s in STATES.items()}

DATASETS = [
    ("Hospital Enrollments", "cms_hospital_enrollments", lambda r: r.get("ENROLLMENT STATE") or r.get("STATE")),
    ("Hospital All Owners", "cms_hospital_all_owners", None),
    ("Hospital Change of Ownership", "cms_hospital_chow", lambda r: r.get("ENROLLMENT STATE - BUYER") or r.get("ENROLLMENT STATE - SELLER")),
    ("Rural Health Clinic Enrollments", "cms_rhc_enrollments", lambda r: r.get("ENROLLMENT STATE") or r.get("STATE")),
    ("Federally Qualified Health Center Enrollments", "cms_fqhc_enrollments", lambda r: r.get("ENROLLMENT STATE") or r.get("STATE")),
]


def main():
    enrolled = {}
    for title, slug, st in DATASETS:
        if st is None:
            # Owners file has no state column: match on the enrollment IDs of in-state hospitals
            state_of = lambda r: enrolled.get(r.get("ENROLLMENT ID", "").strip())
        else:
            state_of = lambda r, st=st: ABBR.get((st(r) or "").strip().upper())
        res = cms_state_extract(title, slug=slug, out_name=f"{slug}.csv", script=__file__,
                                state_of=state_of, add_year=False)
        if slug == "cms_hospital_enrollments":
            enrolled = {r["ENROLLMENT ID"].strip(): s for s, rows in res.items() for r in rows}


if __name__ == "__main__":
    run_main(main)
