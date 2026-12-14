"""Shared helpers for the Kansas and Tennessee Health Policy Lab data pipeline.

Every fetch_*.py script uses these helpers to:
  * download raw files into data/raw/<source>/ (gitignored),
  * write state-specific trimmed files into data/clean/ks/ and data/clean/tn/,
  * record URL, vintage, and citation text in data/sources.json.

State rule: Kansas and Tennessee data are always written to separate files.
A Kansas clean file never holds Tennessee rows, and the reverse.

API keys are read only from environment variables (see KEY_VARS) and are never
printed, logged, or written to disk. URLs that carry a key are redacted before
they reach sources.json or the console.
"""
from __future__ import annotations

import csv
import gzip
import datetime as dt
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import urlencode

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
CLEAN = DATA / "clean"
SOURCES = DATA / "sources.json"

# --- State definitions -------------------------------------------------------
# ccn: first two digits of a Medicare CMS Certification Number (provider number)
# zip3: USPS three-digit ZIP prefixes assigned to the state
STATES = {
    "ks": {
        "abbr": "KS", "name": "Kansas", "fips": "20", "ccn": "17",
        "zip3": {f"{n:03d}" for n in list(range(660, 663)) + list(range(664, 680))},
    },
    "tn": {
        "abbr": "TN", "name": "Tennessee", "fips": "47", "ccn": "44",
        "zip3": {f"{n:03d}" for n in range(370, 386)},
    },
}

KEY_VARS = ["BEA_API_KEY", "BLS_API_KEY", "CENSUS_API_KEY", "FRED_API_KEY", "CONGRESS_API_KEY"]

# Keep the default python-requests User-Agent: the data.cms.gov provider-data firewall
# returns 403 for some custom or browser-like agents.
SESSION = requests.Session()

TODAY = dt.date.today().isoformat()


class BlockedHost(RuntimeError):
    """Raised when the network proxy or firewall refuses a host."""


# --- Keys ----------------------------------------------------------------------
def get_key(name: str, required: bool = True) -> str | None:
    """Return an API key from the environment without ever echoing it."""
    if name not in KEY_VARS:
        raise ValueError(f"Unknown key variable {name}")
    val = os.environ.get(name, "").strip()
    if not val and required:
        sys.exit(f"Missing environment variable {name}. Set it before running this script.")
    return val or None


def redact(text: str) -> str:
    """Remove any API key value (and key=... query params) from a string."""
    for name in KEY_VARS:
        v = os.environ.get(name)
        if v:
            text = text.replace(v, "***")
    return re.sub(r"(?i)((?:api_?key|registrationkey|UserID|key)=)[^&\s]+", r"\1***", text)


def log(msg: str) -> None:
    print(redact(msg), flush=True)


# --- HTTP ----------------------------------------------------------------------
def _get(url: str, params: dict | None = None, stream: bool = False, timeout: int = 120,
         tries: int = 4) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, stream=stream, timeout=timeout)
            if r.status_code in (403, 407) and ("allowlist" in r.text[:500].lower()
                                                 or "proxy" in r.headers.get("server", "").lower()):
                raise BlockedHost(f"{url.split('/')[2]} refused by network policy")
            if r.status_code == 403:
                raise BlockedHost(f"{url.split('/')[2]} returned 403 Forbidden (site firewall refuses scripted downloads)")
            if r.status_code >= 500 or r.status_code == 429:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r
        except BlockedHost:
            raise
        except requests.exceptions.ProxyError as e:
            raise BlockedHost(f"{url.split('/')[2]} refused by network policy") from e
        except requests.RequestException as e:
            last = e
            time.sleep(2 ** i)
    raise RuntimeError(redact(f"GET failed after {tries} tries: {url}: {last}"))


def get_json(url: str, params: dict | None = None):
    return _get(url, params=params).json()


def download(url: str, dest: Path, force: bool = False) -> Path:
    """Stream a URL to dest (skips if dest exists unless force)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and not force:
        log(f"  cached  {dest.relative_to(ROOT)}")
        return dest
    log(f"  get     {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with _get(url, stream=True, timeout=600) as r, open(tmp, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    tmp.replace(dest)
    log(f"  saved   {dest.relative_to(ROOT)} ({dest.stat().st_size/1e6:.1f} MB)")
    return dest


def raw_dir(source: str) -> Path:
    p = RAW / source
    p.mkdir(parents=True, exist_ok=True)
    return p


# --- data.cms.gov catalog --------------------------------------------------------
_CATALOG = None


def cms_catalog() -> list[dict]:
    """Load (and cache for a day) the data.cms.gov DCAT catalog."""
    global _CATALOG
    if _CATALOG is None:
        p = raw_dir("cms") / "data.json"
        if not p.exists() or time.time() - p.stat().st_mtime > 86400:
            download("https://data.cms.gov/data.json", p, force=True)
        _CATALOG = json.loads(p.read_text())["dataset"]
    return _CATALOG


def cms_versions(base_title: str) -> list[dict]:
    """All versions of a data.cms.gov dataset, oldest to newest.

    Returns dicts with title, vintage (period end date), modified, api, csv, landing.
    """
    out = []
    for d in cms_catalog():
        if d["title"].split(" : ")[0] != base_title:
            continue
        t = d.get("temporal")
        end = t[0].get("endDate") if isinstance(t, list) and t else str(t)
        dist = d.get("distribution", [])
        out.append({
            "title": d["title"],
            "vintage": end,
            "release": d["title"].split(" : ")[-1] if " : " in d["title"] else d.get("modified"),
            "modified": d.get("modified"),
            "api": next((x["accessURL"] for x in dist if x.get("format") == "API"), None),
            "csv": next((x["downloadURL"] for x in dist if x.get("mediaType") == "text/csv"), None),
            "landing": (d.get("landingPage") or {}).get("accessURL"),
            "dictionary": (d.get("describedBy") or {}).get("downloadURL"),
        })
    if not out:
        raise KeyError(f"No data.cms.gov dataset titled {base_title!r}")
    out.sort(key=lambda v: (v["vintage"] or "", v["modified"] or ""))
    # Keep the newest entry per vintage
    dedup = {}
    for v in out:
        dedup[v["vintage"]] = v
    return list(dedup.values())


def cms_latest(base_title: str) -> dict:
    return cms_versions(base_title)[-1]


def cms_api_rows(api_url: str, filters: dict | None = None, page: int = 5000) -> Iterator[dict]:
    """Page through a data.cms.gov data-api endpoint.

    filters: {column: value} for equality, or {column: ("STARTS_WITH", value)}.
    """
    params = {}
    for i, (col, val) in enumerate((filters or {}).items()):
        if isinstance(val, tuple):
            op, v = val
            params[f"filter[f{i}][condition][path]"] = col
            params[f"filter[f{i}][condition][operator]"] = op
            params[f"filter[f{i}][condition][value]"] = v
        else:
            params[f"filter[{col}]"] = val
    offset = 0
    while True:
        rows = get_json(api_url, {**params, "size": page, "offset": offset})
        if not rows:
            return
        yield from rows
        if len(rows) < page:
            return
        offset += page


# --- Reading and writing -----------------------------------------------------------
def read_csv_rows(path: Path, encoding: str = "utf-8-sig") -> Iterator[dict]:
    with open(path, newline="", encoding=encoding, errors="replace") as f:
        yield from csv.DictReader(f)


def write_csv(rows: Iterable[dict], path: Path, columns: list[str] | None = None) -> int:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    if columns is None:
        columns = list(rows[0].keys()) if rows else []
    opener = (lambda: gzip.open(path, "wt", newline="", encoding="utf-8")) if path.suffix == ".gz" \
        else (lambda: open(path, "w", newline="", encoding="utf-8"))
    with opener() as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    log(f"  wrote   {path.relative_to(ROOT)} ({len(rows):,} rows)")
    return len(rows)


def clean_path(state: str, name: str) -> Path:
    return CLEAN / state / name


def zip3(z: str) -> str:
    z = re.sub(r"\D", "", str(z or ""))
    return z.zfill(5)[:3] if z else ""


def zip_state(z: str) -> str | None:
    p = zip3(z)
    for k, s in STATES.items():
        if p in s["zip3"]:
            return k
    return None


def ccn_state(ccn: str) -> str | None:
    c = str(ccn or "").strip().zfill(6)
    for k, s in STATES.items():
        if c.startswith(s["ccn"]):
            return k
    return None


def split_by_state(rows: Iterable[dict], key) -> dict[str, list[dict]]:
    """Split rows into {'ks': [...], 'tn': [...]} using key(row) -> state code or None."""
    out = {k: [] for k in STATES}
    for r in rows:
        s = key(r)
        if s in out:
            out[s].append(r)
    return out


# --- sources.json ---------------------------------------------------------------------
def record_source(key: str, *, name: str, publisher: str, url: str, vintage: str,
                  citation: str, script: str, outputs: list[Path] | None = None,
                  download_url: str | None = None, notes: str | None = None,
                  status: str = "ok") -> None:
    """Add or update one dataset entry in data/sources.json."""
    SOURCES.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(SOURCES.read_text()) if SOURCES.exists() else {}
    entry = {
        "name": name,
        "publisher": publisher,
        "url": redact(url),
        "download_url": redact(download_url) if download_url else None,
        "vintage": vintage,
        "retrieved": TODAY,
        "citation": citation,
        "script": f"scripts/{Path(script).name}",
        "outputs": sorted(str(p.relative_to(ROOT)) for p in (outputs or [])),
        "status": status,
    }
    if notes:
        entry["notes"] = notes
    data[key] = {k: v for k, v in entry.items() if v is not None}
    SOURCES.write_text(json.dumps(dict(sorted(data.items())), indent=2) + "\n")


def cms_citation(name: str, vintage: str, landing: str | None) -> str:
    return (f"Centers for Medicare & Medicaid Services. {name} (data period ending {vintage}). "
            f"data.cms.gov. {landing or 'https://data.cms.gov'}. Accessed {TODAY}.")


def run_main(fn) -> None:
    """Wrap a script's main so blocked hosts produce a clear, non-zero exit."""
    try:
        fn()
    except BlockedHost as e:
        log(f"BLOCKED: {e}. Ask for this domain to be added to the environment's allowed hosts.")
        sys.exit(3)


# --- Generic data.cms.gov state extract -------------------------------------------------
def cms_state_extract(base_title: str, *, slug: str, out_name: str, script: str,
                      state_of, n_versions: int = 1, keep: list[str] | None = None,
                      add_year: bool = True, citation_name: str | None = None,
                      notes: str | None = None) -> dict[str, list[dict]]:
    """Download the newest n_versions of a data.cms.gov dataset as CSV into data/raw/cms/<slug>/,
    then write data/clean/{ks,tn}/<out_name> holding only that state's rows.

    state_of(row) -> 'ks' | 'tn' | None decides each row's state.
    With n_versions > 1 the clean file stacks the years and adds a data_year column.
    """
    versions = cms_versions(base_title)[-n_versions:]
    rd = raw_dir(f"cms/{slug}")
    by_state = {k: [] for k in STATES}
    cols: list[str] = []
    for v in versions:
        if not v["csv"]:
            log(f"  no CSV distribution for {v['title']}; skipping")
            continue
        fname = v["csv"].rsplit("/", 1)[-1]
        p = download(v["csv"], rd / f"{v['vintage']}_{fname}")
        year = (v["vintage"] or "")[:4]
        for r in read_csv_rows(p):
            s = state_of(r)
            if s not in by_state:
                continue
            if keep:
                r = {c: r.get(c, "") for c in keep}
            if add_year:
                r = {"data_year": year, **r}
            by_state[s].append(r)
            for c in r:
                if c not in cols:
                    cols.append(c)
    outputs = []
    for s, rows in by_state.items():
        p = clean_path(s, out_name)
        write_csv(rows, p, cols)
        outputs.append(p)
    latest = versions[-1]
    vint = latest["vintage"] if len(versions) == 1 else f"{versions[0]['vintage'][:4]}-{latest['vintage'][:4]}"
    vint = f"data period {vint}; CMS release {latest['release']}"
    record_source(
        slug, name=citation_name or base_title, publisher="Centers for Medicare & Medicaid Services",
        url=latest["landing"] or "https://data.cms.gov", download_url=latest["csv"], vintage=vint,
        citation=cms_citation(citation_name or base_title, latest["vintage"], latest["landing"]),
        script=script, outputs=outputs, notes=notes)
    return by_state
