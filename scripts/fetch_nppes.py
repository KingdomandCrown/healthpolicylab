"""NPPES National Provider Identifier (NPI) registry, full monthly file.

Downloads the newest monthly NPPES Data Dissemination zip (about 1 GB) from download.cms.gov,
streams the main npidata file without unzipping it, and keeps providers whose practice location is
in each state.

Outputs per state:
  nppes_organizations.csv   entity type 2 (hospitals, clinics, groups, agencies)
  nppes_individuals.csv     entity type 1 (clinicians)
Columns: NPI, names, credential, practice address, primary taxonomy (code and the switch-flagged
primary), all taxonomy codes, enumeration/update/deactivation dates, parent organization.

For single lookups the NPI Registry API (npiregistry.cms.hhs.gov) is also reachable.

Usage: python scripts/fetch_nppes.py [--keep-zip]
"""
import argparse
import csv
import io
import re
import zipfile

from _common import (STATES, TODAY, _get, clean_path, download, log, raw_dir, record_source, run_main,
                     write_csv)

PAGE = "https://download.cms.gov/nppes/NPI_Files.html"
BASE = "https://download.cms.gov/nppes/"
ABBR = {s["abbr"]: k for k, s in STATES.items()}

KEEP = {
    "NPI": "npi",
    "Entity Type Code": "entity_type",
    "Provider Organization Name (Legal Business Name)": "org_name",
    "Provider Other Organization Name": "org_other_name",
    "Provider Last Name (Legal Name)": "last_name",
    "Provider First Name": "first_name",
    "Provider Credential Text": "credential",
    "Provider First Line Business Practice Location Address": "address",
    "Provider Business Practice Location Address City Name": "city",
    "Provider Business Practice Location Address State Name": "state",
    "Provider Business Practice Location Address Postal Code": "zip",
    "Provider Business Practice Location Address Telephone Number": "phone",
    "Provider Enumeration Date": "enumeration_date",
    "Last Update Date": "last_update",
    "NPI Deactivation Date": "deactivation_date",
    "Is Sole Proprietor": "sole_proprietor",
    "Is Organization Subpart": "org_subpart",
    "Parent Organization LBN": "parent_org_name",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-zip", action="store_true", help="keep the 1 GB zip in data/raw after parsing")
    a = ap.parse_args()
    html = _get(PAGE).text
    monthly = [m for m in re.findall(r"NPPES_Data_Dissemination_[A-Za-z]+_\d{4}(?:_V2)?\.zip", html)]
    if not monthly:
        raise RuntimeError("Could not find the monthly NPPES file on " + PAGE)
    fname = monthly[0]
    vintage = re.search(r"_([A-Za-z]+_\d{4})", fname).group(1).replace("_", " ")
    p = download(BASE + fname, raw_dir("nppes") / fname)
    z = zipfile.ZipFile(p)
    main_csv = next(n for n in z.namelist() if re.match(r"npidata_pfile_.*\d\.csv$", n, re.I)
                    and "fileheader" not in n.lower())
    out = {s: {"1": [], "2": []} for s in STATES}
    with z.open(main_csv) as f:
        rd = csv.reader(io.TextIOWrapper(f, "utf-8", errors="replace"))
        hdr = next(rd)
        ix = {h: i for i, h in enumerate(hdr)}
        st_i = ix["Provider Business Practice Location Address State Name"]
        tax = [(ix[f"Healthcare Provider Taxonomy Code_{k}"], ix[f"Healthcare Provider Primary Taxonomy Switch_{k}"])
               for k in range(1, 16)]
        n = 0
        for r in rd:
            n += 1
            s = ABBR.get(r[st_i].strip().upper())
            if not s:
                continue
            row = {v: r[ix[k]] for k, v in KEEP.items()}
            codes = [r[c] for c, _ in tax if r[c]]
            prim = next((r[c] for c, sw in tax if r[sw] == "Y"), codes[0] if codes else "")
            row["primary_taxonomy"] = prim
            row["taxonomy_codes"] = " ".join(codes)
            row["zip5"] = row["zip"][:5]
            et = row["entity_type"] or "?"
            if et in out[s]:
                out[s][et].append(row)
        log(f"  scanned {n:,} NPI records")
    cols = list(KEEP.values()) + ["zip5", "primary_taxonomy", "taxonomy_codes"]
    outs = []
    for s in STATES:
        for et, nm in (("2", "nppes_organizations.csv"), ("1", "nppes_individuals.csv")):
            outs.append(clean_path(s, nm))
            write_csv(out[s][et], outs[-1], cols)
    if not a.keep_zip:
        p.unlink()
        log("  removed the NPPES zip (use --keep-zip to keep it)")
    record_source("nppes", name="NPPES NPI Registry Data Dissemination (monthly full file)",
                  publisher="Centers for Medicare & Medicaid Services", url=PAGE, download_url=BASE + fname,
                  vintage=vintage, script=__file__, outputs=outs,
                  citation=f"Centers for Medicare & Medicaid Services. National Plan and Provider Enumeration "
                           f"System (NPPES) Data Dissemination File, {vintage}. {PAGE}. Accessed {TODAY}.",
                  notes="Filtered on practice-location state. Deactivated NPIs keep a deactivation date.")


if __name__ == "__main__":
    run_main(main)
