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
}


def check(url):
    try:
        r = SESSION.get(url, timeout=30, stream=True, allow_redirects=False)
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
        res[host] = {"status": st, "http": code, "tested": TODAY}
        log(f"  {st:13s} {host}")
    (DATA / "host_check.json").write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
