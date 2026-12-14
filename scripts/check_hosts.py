"""Test network access to every host the pipeline uses and write data/host_check.json.

Result per host: ok, blocked (proxy/network policy refused the connection), or site_refused
(the site itself answered 403 to a scripted client). Run this first in a new environment.

Usage: python scripts/check_hosts.py
"""
import json

import requests

from _common import DATA, SESSION, TODAY, log

HOSTS = {
    "data.cms.gov": "https://data.cms.gov/data.json",
    "download.cms.gov": "https://download.cms.gov/nppes/NPI_Files.html",
    "downloads.cms.gov": "https://downloads.cms.gov/FILES/HCRIS/",
    "www.cms.gov": "https://www.cms.gov/",
    "npiregistry.cms.hhs.gov": "https://npiregistry.cms.hhs.gov/api/?version=2.1&number=1285265777",
    "data.hrsa.gov": "https://data.hrsa.gov/data/download",
    "www.ers.usda.gov": "https://www.ers.usda.gov/media/5768/2023-rural-urban-continuum-codes.csv",
    "data.cdc.gov": "https://data.cdc.gov/api/catalog/v1?limit=1",
    "api.census.gov": "https://api.census.gov/data.json",
    "www2.census.gov": "https://www2.census.gov/",
    "api.bls.gov": "https://api.bls.gov/publicAPI/v2/timeseries/data/CUUR0000SAM",
    "api.stlouisfed.org": "https://api.stlouisfed.org/fred/series?series_id=GDP",
    "apps.bea.gov": "https://apps.bea.gov/api/data",
    "api.congress.gov": "https://api.congress.gov/",
    # Added Dec 2026 for rate and premium data
    "bcbsks.mrf.bcbs.com": "https://bcbsks.mrf.bcbs.com/",
    "mrf.secure.bcbsks.com": "https://mrf.secure.bcbsks.com/",
    "www.bcbst.com": "https://www.bcbst.com/tcr",
    "www.tn.gov": "https://www.tn.gov/tenncare/information-statistics/actuarial-report.html",
    "www.kancare.ks.gov": "https://www.kancare.ks.gov/",
    "www.kdhe.ks.gov": "https://www.kdhe.ks.gov/",
    "data.medicaid.gov": "https://data.medicaid.gov/api/1/metastore/schemas/dataset/items?show-reference-ids=false",
    "www.medicaid.gov": "https://www.medicaid.gov/medicaid/managed-care/index.html",
    "meps.ahrq.gov": "https://meps.ahrq.gov/data_stats/summ_tables/insr/state/series_2/2024/tiic1.htm",
    "datatools.ahrq.gov": "https://datatools.ahrq.gov/meps-ic",
    "d7k0rj9u1dp84.cloudfront.net": "https://d7k0rj9u1dp84.cloudfront.net/non_aso_directory.json",  # BCBST TiC directory
    "download.medicaid.gov": "https://download.medicaid.gov/data/",
    # Added Dec 14, 2026: legislature, federal rules, Medicaid, AHRQ quality, CBO, CDC chronic data
    "kslegislature.gov": "https://kslegislature.gov/",
    "www.kslegislature.gov": "https://www.kslegislature.gov/li/api/v13/rev-1/bill_status/",
    "wapp.capitol.tn.gov": "https://wapp.capitol.tn.gov/apps/BillInfo/default.aspx",
    "www.capitol.tn.gov": "https://www.capitol.tn.gov/",
    "www.federalregister.gov": "https://www.federalregister.gov/api/v1/documents.json?per_page=1",
    "www.govinfo.gov": "https://www.govinfo.gov/rss/fr.xml",
    "api.govinfo.gov": "https://api.govinfo.gov/collections?api_key=DEMO_KEY",
    "dataviz.ahrq.gov": "https://dataviz.ahrq.gov/",
    "www.cbo.gov": "https://www.cbo.gov/",
    "chronicdata.cdc.gov": "https://chronicdata.cdc.gov/api/views/metadata/v1?limit=1",
}
# Hosts whose root answers 403 to scripts but whose real files download (signed TiC links, tn.gov with a browser agent)
ROOT_403_OK = {"bcbsks.mrf.bcbs.com", "mrf.secure.bcbsks.com"}


def check(url):
    try:
        r = SESSION.get(url, timeout=30, stream=True, allow_redirects=False,
                        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120"} if "tn.gov" in url else None)
        r.close()
        if r.status_code == 403:
            return "site_refused", r.status_code
        return "ok", r.status_code
    except requests.exceptions.ProxyError:
        return "blocked", None
    except requests.RequestException as e:
        return "error: " + type(e).__name__, None


def main():
    res = {}
    for host, url in HOSTS.items():
        st, code = check(url)
        if st == "site_refused" and host in ROOT_403_OK:
            st = "ok (root 403; signed file links work)"
        res[host] = {"status": st, "http": code, "tested": TODAY}
        log(f"  {st:13s} {host}")
    (DATA / "host_check.json").write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
