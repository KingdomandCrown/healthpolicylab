"""USDA Economic Research Service rural classification codes.

Outputs per state:
  ers_rucc_2023.csv        Rural-Urban Continuum Codes by county (2023)
  ers_uic_2024.csv         Urban Influence Codes by county (2024)
  ers_ruca_2020_zip.csv    Rural-Urban Commuting Area codes by ZIP code (2020)
  ers_ruca_2020_tract.csv  RUCA codes by census tract (2020)

The files are long format (one row per county/attribute) in recent releases; they are kept as
published. The ERS firewall refuses the python-requests client (403) but serves curl, so the
script falls back to curl when requests is refused (Dec 14, 2026: both www.ers.usda.gov and
ers.usda.gov are open to curl from this environment).

Usage: python scripts/fetch_usda_ers.py
"""
import shutil
import subprocess

from _common import (STATES, TODAY, BlockedHost, log, clean_path, download, raw_dir, read_csv_rows, record_source, run_main,
                     write_csv)

B = "https://www.ers.usda.gov"
FILES = {
    "ers_rucc_2023": ("/media/5768/2023-rural-urban-continuum-codes.csv", "Rural-Urban Continuum Codes, 2023",
                      "/data-products/rural-urban-continuum-codes"),
    "ers_uic_2024": ("/media/6182/2024-urban-influence-codes.csv", "Urban Influence Codes, 2024",
                     "/data-products/urban-influence-codes"),
    "ers_ruca_2020_zip": ("/media/5444/2020-rural-urban-commuting-area-codes-zip-codes.csv",
                          "Rural-Urban Commuting Area Codes, 2020 (ZIP codes)",
                          "/data-products/rural-urban-commuting-area-codes"),
    "ers_ruca_2020_tract": ("/media/5443/2020-rural-urban-commuting-area-codes-census-tracts.csv",
                            "Rural-Urban Commuting Area Codes, 2020 (census tracts)",
                            "/data-products/rural-urban-commuting-area-codes"),
}


def state_of(r):
    for k in ("State", "STATE", "State_Abbr", "StateAbbr", "state", "ST", "StateName20"):
        v = (r.get(k) or "").strip().upper()
        if v:
            for s, m in STATES.items():
                if v in (m["abbr"], m["name"].upper()):
                    return s
    for k in ("FIPS", "FIPS-UIC", "FIPS_Code", "FIPS code", "CountyFIPS", "TractFIPS", "StateFIPS", "State_FIPS", "StateFIPS20", "TractFIPS20"):
        v = (r.get(k) or "").strip()
        if v:
            v = v.zfill(11 if "Tract" in k else 5 if len(v) > 2 else 2)
            for s, m in STATES.items():
                if v.startswith(m["fips"]):
                    return s
    return None


def curl_download(url, dest):
    """Fallback for the ERS firewall, which answers 403 to python-requests but 200 to curl."""
    if not shutil.which("curl"):
        raise BlockedHost("curl not installed")
    tmp = dest.with_suffix(dest.suffix + ".part")
    r = subprocess.run(["curl", "-sS", "-L", "--fail", "--max-time", "600", "-o", str(tmp), url],
                       capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        raise BlockedHost(f"curl also refused: {r.stderr.strip()[:200]}")
    tmp.replace(dest)
    log(f"  saved   (curl) {dest.name} ({dest.stat().st_size/1e6:.1f} MB)")
    return dest


def main():
    rd = raw_dir("usda_ers")
    for slug, (path, name, page) in FILES.items():
        try:
            dest = rd / path.rsplit("/", 1)[-1]
            try:
                p = download(B + path, dest)
            except BlockedHost:
                p = curl_download(B + path, dest)
        except BlockedHost as e:
            log(f"BLOCKED: {e}")
            record_source(slug, name=name, publisher="USDA Economic Research Service", url=B + page,
                          download_url=B + path, vintage=name.split(", ")[1].split(" ")[0],
                          status="blocked: www.ers.usda.gov returns 403 to scripted downloads",
                          citation=f"U.S. Department of Agriculture, Economic Research Service. {name}. "
                                   f"{B + page}. Accessed {TODAY}.", script=__file__,
                          notes="Workaround: download the CSV in a browser and save it to data/raw/usda_ers/ "
                                "under the same file name; this script then trims it.")
            continue
        rows = list(read_csv_rows(p, encoding="latin-1"))
        outs = []
        for s in STATES:
            outs.append(clean_path(s, f"{slug}.csv"))
            write_csv([r for r in rows if state_of(r) == s], outs[-1], list(rows[0].keys()))
        record_source(slug, name=name, publisher="USDA Economic Research Service", url=B + page,
                      download_url=B + path, vintage=name.split(", ")[1].split(" ")[0],
                      citation=f"U.S. Department of Agriculture, Economic Research Service. {name}. "
                               f"{B + page}. Accessed {TODAY}.", script=__file__, outputs=outs)


if __name__ == "__main__":
    run_main(main)
