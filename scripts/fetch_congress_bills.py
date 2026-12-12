"""Federal health bill tracker: finds bills in the current Congress that touch each lab's policy
levers, then records status, last action, sponsor, and the home-state delegation's support.
Source: Congress.gov API (api.congress.gov, Library of Congress). Reads CONGRESS_API_KEY.

How it works
  1. Lists every House and Senate bill in the Congress (about 70 calls of 250 bills each).
  2. Matches each title against the lever keyword rules in LEVERS, and always keeps PINNED bills.
  3. For each match, pulls the bill record, its actions (to derive the furthest stage reached),
     its cosponsors (to count the home delegation), and the latest CRS summary.
  4. Writes one file pair per state. Bills are the same; the lever-to-tab map and the delegation
     columns are each state's own, so a Kansas file never names Tennessee (and the reverse).

Outputs per state:
  congress_bills.csv    one row per bill
  congress_bills.json   the same rows plus the lever map, for the lab's Federal bill tracker view

The key travels only in the X-Api-Key header, never in a URL, and is never printed.

Usage: python scripts/fetch_congress_bills.py [--congress 119] [--refresh]
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from _common import (SESSION, STATES, TODAY, BlockedHost, clean_path, get_key, log, raw_dir,
                     record_source, redact, run_main, write_csv)

API = "https://api.congress.gov/v3"

# Lever rules: key -> label, title regex (case-insensitive). Order sets the primary lever.
LEVERS = {
    "aca": ("ACA premium tax credits and marketplace",
            r"premium tax credit|health insurance (?:premium )?(?:tax )?credit|affordable care act|\bACA\b|"
            r"health (?:insurance )?marketplace|health care affordability|lower health care premiums|"
            r"cost[- ]sharing reduction|enhanced (?:premium )?(?:tax )?credit|obamacare|health insurance affordability"),
    "medicaid": ("Medicaid financing and H.R. 1 changes",
                 r"\bmedicaid (?:cuts?|coverage|expansion|eligibility|financing|work|provider tax|directed|"
                 r"redetermination|restoration|protection)|protect\w* medicaid|restor\w* medicaid|save medicaid|"
                 r"one big beautiful bill|work requirements?|community engagement requirement|provider taxes|"
                 r"state directed payments?|keep (?:americans )?covered|medicaid and chip|"
                 r"public law 119-21|medicaid program integrity"),
    "340b": ("340B drug pricing program", r"\b340B\b"),
    "siteneutral": ("Site-neutral payment and facility fees",
                    r"site[- ]neutral|facility fees?|off[- ]campus|hospital outpatient department|"
                    r"equal pay for equal care|same care,? same price"),
    "dsh": ("Medicaid DSH payments", r"disproportionate share|\bDSH\b"),
    "choice": ("CHOICE arrangements and ICHRA",
               r"\bICHRA\b|individual coverage (?:health )?reimbursement|(?-i:\bCHOICE\b)|choice arrangement|"
               r"health (?:care |coverage )?(?:freedom and )?choice|"
               r"custom health option|health reimbursement arrangement|association health plan|"
               r"small business health|short[- ]term(?:,? limited[- ]duration)? (?:insurance|plans?)"),
    "pbm": ("PBM reform", r"pharmacy benefits? managers?|\bPBMs?\b|spread pricing|delink"),
    "transparency": ("Price transparency and surprise bills",
                     r"price transparency|transparen\w+ (?:in|of|for) (?:health|hospital|price|cost)|"
                     r"hospital price|patient right to know|lower costs,? more transparency|surprise bill|"
                     r"no surprises|health care (?:price|cost) transparency|healthy competition"),
    "pricecap": ("Hospital price caps and competition",
                 r"price caps?|reference pric|cap\w* (?:on )?(?:hospital|provider) (?:prices|rates)|"
                 r"hospital (?:consolidation|mergers?)|health (?:care )?(?:consolidation|competition)|"
                 r"anti-?competitive (?:contract|hospital|health)|out-of-network (?:rates?|billing)"),
    "drug": ("Drug prices", r"drug pric|most[- ]favored[- ]nation|prescription drug|\binsulin\b|"
                            r"negotiat\w+ (?:of )?(?:drug|prescription)|trumprx|generic drug|biosimilar"),
    "ahead": ("AHEAD, global budgets, and CMMI models",
              r"\bAHEAD\b|global budgets?|all[- ]payer|innovation center|\bCMMI\b|"
              r"center for medicare and medicaid innovation|value-based (?:care|payment)|accountable care"),
    "kids": ("Kids and young adult coverage to 26",
             r"(?:age|until|up to|through) 26|young adult (?:coverage|health insurance)|children'?s health insurance|(?-i:\bCHIP\b)|"
             r"kids'? (?:coverage|health)|children'?s (?:health )?coverage|continuous eligibility|"
             r"dependent coverage"),
    "extenders": ("Health extenders and safety-net funding",
                  r"extenders?|community health centers?|teaching health center|national health service corps|"
                  r"telehealth|hospital at home|special diabetes program"),
    "rural": ("Rural hospitals and critical access",
              r"rural (?:hospital|health|emergency|access)|critical access|frontier"),
}
LEVER_RE = {k: re.compile(v[1], re.I) for k, v in LEVERS.items()}
# Titles that hit a keyword but are not health policy (school choice, energy credits, and so on).
EXCLUDE_RE = re.compile(r"school choice|vehicle|voter|one vote|investor choice|payment choice|flood insurance|"
                        r"retirement investment|algorithmic|energy-related|young adult cancers?|young adult tax|"
                        r"(?-i:MARKET CHOICE)|vision lab", re.I)

# Bills tracked no matter what the keyword rules say: (congress, type, number) -> levers and note.
PINNED = {
    (119, "hr", 11321): (["extenders", "transparency", "pbm", "dsh", "siteneutral"],
                         "Health Care Extenders and Improvement Act. Bipartisan; the CR runs health extenders to Mar 31, 2027."),
    (119, "s", 5911): (["extenders", "transparency", "pbm", "dsh", "siteneutral"],
                       "Senate companion to H.R. 11321."),
    (119, "hr", 9393): (["transparency", "siteneutral", "pbm"],
                        "Lower Costs, More Transparency Act of 2026: hospital price transparency, site-neutral billing, PBM rules."),
    (119, "s", 2875): (["choice"], "CHOICE Act: codifies ICHRA as CHOICE arrangements."),
    (119, "hr", 6703): (["choice", "aca", "pbm", "transparency"],
                        "Lower Health Care Premiums for All Americans Act. Passed the House Dec 2025."),
    (119, "hr", 1): (["medicaid", "aca", "rural", "dsh"],
                     "One Big Beautiful Bill Act, Public Law 119-21 (July 4, 2025). Enacted baseline for Medicaid and ACA changes."),
}

# Policy areas that keep a keyword match. A pinned bill skips this check.
KEEP_AREAS = {"Health", "Taxation", "Economics and Public Finance", "Social Welfare", "Families",
              "Commerce", "Labor and Employment", "Finance and Financial Sector", "Government Operations and Politics",
              "Agriculture and Food", ""}

# Each lab's tab for each lever: key -> (tab key, tab label). Kept per state so neither lab names the other.
LAB_TABS = {
    "ks": {
        "aca": ("dempri", "Democrat Priorities*: ACA subsidies"),
        "medicaid": ("fedcuts", "Federal cuts by hospital*"),
        "340b": ("fedcuts", "Federal cuts by hospital*"),
        "siteneutral": ("fedcuts", "Federal cuts by hospital*"),
        "dsh": ("fedcuts", "Federal cuts by hospital*"),
        "choice": ("choice", "CHOICE (ICHRA) accounts*"),
        "pbm": ("cl_pbm", "PBM reform"),
        "transparency": ("cl_priceTransp", "Shopping and reference pricing"),
        "pricecap": ("cl_hospPrice", "Hospital prices: site-neutral and caps"),
        "drug": ("rxcost", "Hospital costs and TrumpRx*"),
        "ahead": ("ahead", "AHEAD-style model*"),
        "kids": ("kids26", "Medicaid and CHIP to age 26"),
        "extenders": ("dempri", "Democrat Priorities*: extenders bill"),
        "rural": ("parhm", "Pennsylvania rural model*"),
    },
    "tn": {
        "aca": ("dcp", "Democrat Congress Priorities"),
        "medicaid": ("fedcuts", "Federal cuts by hospital*"),
        "340b": ("fedcuts", "Federal cuts by hospital*"),
        "siteneutral": ("fedcuts", "Federal cuts by hospital*"),
        "dsh": ("fedcuts", "Federal cuts by hospital*"),
        "choice": ("m_choice", "CHOICE plans (ICHRA)*"),
        "pbm": ("m_cl_pbm", "PBM reform"),
        "transparency": ("m_cl_priceTransp", "Shopping and reference pricing"),
        "pricecap": ("m_cl_hospPrice", "Hospital prices: site-neutral and caps"),
        "drug": ("rxcost", "Hospital costs and TrumpRx*"),
        "ahead": ("ahead", "AHEAD-style model*"),
        "kids": ("m_chip26", "Medicaid and CHIP to age 26"),
        "extenders": ("dcp", "Democrat Congress Priorities"),
        "rural": ("parhm", "Pennsylvania rural model*"),
    },
}

STAGES = ["Introduced", "In committee", "Reported", "Passed one chamber", "Passed both chambers",
          "To President", "Became law"]


def current_congress(d: dt.date | None = None) -> int:
    d = d or dt.date.today()
    y = d.year - (1 if (d.month == 1 and d.day < 3) else 0)
    return (y - 1789) // 2 + 1


class Client:
    def __init__(self, key: str):
        self.h = {"X-Api-Key": key, "Accept": "application/json"}
        self.calls = 0

    def get(self, path: str, **params):
        url = path if path.startswith("http") else f"{API}/{path}"
        url = re.sub(r"([?&])api_key=[^&]*&?", r"\1", url)
        params.setdefault("format", "json")
        for i in range(5):
            try:
                r = SESSION.get(url, params=params, headers=self.h, timeout=60)
            except Exception as e:  # network hiccup; the proxy can reset a busy connection
                if "allowlist" in str(e).lower():
                    raise BlockedHost("api.congress.gov refused by network policy") from e
                time.sleep(2 ** i + 1)
                continue
            self.calls += 1
            if r.status_code == 403 and "allowlist" in r.text[:500].lower():
                raise BlockedHost("api.congress.gov refused by network policy")
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** i + (30 if r.status_code == 429 else 0))
                continue
            if r.status_code == 403:
                raise SystemExit("Congress.gov rejected CONGRESS_API_KEY (HTTP 403). Check the key at api.data.gov.")
            r.raise_for_status()
            return r.json()
        raise RuntimeError(redact(f"GET failed: {url}"))

    def pages(self, path: str, item: str, limit: int = 250, **params):
        off = 0
        while True:
            d = self.get(path, limit=limit, offset=off, **params)
            rows = d.get(item, [])
            yield from rows
            if not d.get("pagination", {}).get("next") or not rows:
                return
            off += limit


def list_bills(c: Client, congress: int, refresh: bool) -> list[dict]:
    p = raw_dir("congress") / f"bill_list_{congress}.json"
    if p.exists() and not refresh and time.time() - p.stat().st_mtime < 20 * 3600:
        log(f"  cached  {p.name}")
        return json.loads(p.read_text())
    out = []
    for t in ("hr", "s"):
        n0 = len(out)
        out += list(c.pages(f"bill/{congress}/{t}", "bills"))
        log(f"  listed  {len(out) - n0:,} {t.upper()} bills in the {congress}th Congress")
    p.write_text(json.dumps(out))
    return out


def stage_of(actions: list[dict], latest_text: str) -> tuple[str, int, str]:
    """Furthest stage reached, its index, and the date it was reached."""
    best, when = 0, ""
    h_pass = s_pass = False
    for a in sorted(actions, key=lambda a: a.get("actionDate", "")):
        t = (a.get("text") or "")
        tl = t.lower()
        d = a.get("actionDate", "")
        k = 0
        if re.search(r"became public law|signed by president", tl):
            k = 6
        elif re.search(r"vetoed|presented to president", tl):
            k = 5
        else:
            if re.search(r"passed/agreed to in house|passed house|received in the senate|"
                         r"on passage passed|motion to suspend the rules and pass the bill.*agreed", tl) and \
                    (a.get("actionCode", "").startswith(("8", "H3")) or "house" in tl or "received in the senate" in tl):
                h_pass = True
            if re.search(r"passed/agreed to in senate|passed senate|received in the house|passed senate with", tl):
                s_pass = True
            if h_pass and s_pass:
                k = 4
            elif h_pass or s_pass:
                k = 3
            elif re.search(r"reported by|ordered to be reported|placed on (?:the )?(?:senate legislative|union) calendar|"
                           r"placed on calendar", tl):
                k = 2
            elif re.search(r"referred to|subcommittee|hearings? held|committee", tl):
                k = 1
        if k > best:
            best, when = k, d
    if "became public law" in latest_text.lower():
        best = 6
    return STAGES[best], best, when


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def short_summary(text: str, n: int = 420) -> str:
    t = strip_html(text)
    t = re.sub(r"^This bill\b", "This bill", t)
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def match_levers(title: str) -> list[str]:
    if EXCLUDE_RE.search(title or ""):
        return []
    return [k for k, rx in LEVER_RE.items() if rx.search(title or "")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--congress", type=int, default=None)
    ap.add_argument("--refresh", action="store_true", help="re-list all bills even if the cached list is recent")
    ap.add_argument("--workers", type=int, default=6, help="parallel API requests (the API answers in ~3 s each)")
    ap.add_argument("--max", type=int, default=600, help="cap on bills pulled in detail")
    a = ap.parse_args()
    key = get_key("CONGRESS_API_KEY")
    c = Client(key)
    congress = a.congress or current_congress()
    log(f"Congress.gov: {congress}th Congress")
    allb = list_bills(c, congress, a.refresh)

    cand = {}
    for b in allb:
        t = b.get("type", "").lower()
        n = int(b["number"])
        lev = match_levers(b.get("title", ""))
        pin = PINNED.get((congress, t, n))
        if lev or pin:
            cand[(congress, t, n)] = (b, lev)
    for (cg, t, n) in PINNED:
        if (cg, t, n) not in cand:
            cand[(cg, t, n)] = (None, [])
    log(f"  {len(cand):,} bills match a lever rule or are pinned")
    if len(cand) > a.max:
        log(f"  more than --max {a.max}; keeping pinned bills and the most recently acted on")
        keys = sorted(cand, key=lambda k: (k in PINNED, (cand[k][0] or {}).get("latestAction", {}).get("actionDate", "")),
                      reverse=True)[:a.max]
        cand = {k: cand[k] for k in keys}

    cache_dir = raw_dir("congress") / f"detail_{congress}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    def detail(k):
        cg, t, n = k
        lb = cand[k][0]
        cp = cache_dir / f"{t}{n}.json"
        upd = (lb or {}).get("updateDateIncludingText") or (lb or {}).get("updateDate") or ""
        rec = json.loads(cp.read_text()) if cp.exists() else None
        if rec and rec.get("_update") == upd and not (k in PINNED and a.refresh):
            return k, rec
        d = c.get(f"bill/{cg}/{t}/{n}")["bill"]
        acts = list(c.pages(f"bill/{cg}/{t}/{n}/actions", "actions"))
        cos = list(c.pages(f"bill/{cg}/{t}/{n}/cosponsors", "cosponsors")) if d.get("cosponsors", {}).get("count") else []
        summ = ""
        if d.get("summaries", {}).get("count"):
            ss = c.get(f"bill/{cg}/{t}/{n}/summaries").get("summaries", [])
            if ss:
                summ = sorted(ss, key=lambda s: s.get("updateDate", ""))[-1].get("text", "")
        rec = {"_update": upd, "bill": d, "actions": acts, "cosponsors": cos, "summary": summ}
        cp.write_text(json.dumps(rec))
        return k, rec

    recs = {}
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, (k, rec) in enumerate(ex.map(detail, sorted(cand))):
            recs[k] = rec
            if (i + 1) % 50 == 0:
                log(f"  detail  {i + 1:,}/{len(cand):,} ({c.calls:,} API calls)")
    rows = []
    for (cg, t, n), (lb, lev) in sorted(cand.items()):
        rec = recs[(cg, t, n)]
        d = rec["bill"]
        pin = PINNED.get((cg, t, n))
        area = (d.get("policyArea") or {}).get("name", "")
        if not pin and area not in KEEP_AREAS:
            continue
        lev = list(dict.fromkeys((pin[0] if pin else []) + (lev or match_levers(d.get("title", "")))))
        if not lev:
            continue
        la = d.get("latestAction") or {}
        stage, si, sdate = stage_of(rec["actions"], la.get("text", ""))
        sp = (d.get("sponsors") or [{}])[0]
        laws = d.get("laws") or []
        rows.append({
            "bill": f"{'H.R.' if t == 'hr' else 'S.'} {n}",
            "congress": cg, "type": t.upper(), "number": n,
            "title": d.get("title", ""),
            "levers": lev,
            "policy_area": area,
            "introduced": d.get("introducedDate", ""),
            "sponsor": sp.get("fullName", ""),
            "sponsor_party": sp.get("party", ""),
            "sponsor_state": sp.get("state", ""),
            "cosponsors": len(rec["cosponsors"]),
            "cosponsors_d": sum(1 for x in rec["cosponsors"] if x.get("party") == "D"),
            "cosponsors_r": sum(1 for x in rec["cosponsors"] if x.get("party") == "R"),
            "_cos_states": [(x.get("state"), x.get("fullName"), bool(x.get("sponsorshipWithdrawnDate"))) for x in rec["cosponsors"]],
            "stage": stage, "stage_index": si, "stage_date": sdate,
            "latest_action_date": la.get("actionDate", ""),
            "latest_action": la.get("text", ""),
            "law": ", ".join(f"{x.get('type', '')} {x.get('number', '')}".strip() for x in laws),
            "committees": d.get("committees", {}).get("count", 0),
            "pinned": bool(pin),
            "note": pin[1] if pin else "",
            "summary": short_summary(rec.get("summary", "")),
            "url": f"https://www.congress.gov/bill/{cg}th-congress/{'house' if t == 'hr' else 'senate'}-bill/{n}",
        })
    log(f"  kept    {len(rows):,} bills after the policy-area check ({c.calls:,} API calls this run)")
    rows.sort(key=lambda r: (not r["pinned"], -r["stage_index"], r["latest_action_date"]), reverse=False)
    rows.sort(key=lambda r: r["latest_action_date"], reverse=True)
    rows.sort(key=lambda r: (not r["pinned"], -r["stage_index"]))

    outs = []
    gen = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    for s, m in STATES.items():
        st = m["abbr"]
        tabs = LAB_TABS[s]
        others = [o for o in STATES.values() if o is not m]
        other_name = re.compile("|".join(re.escape(o["name"]) for o in others)) if others else None
        out = []
        for r in rows:
            # No-cross rule: skip bills written for another lab state, and drop that state's tag from names.
            if other_name and other_name.search(r["title"] + " " + r["note"]):
                continue
            home = [(nm) for (cs, nm, wd) in r["_cos_states"] if cs == st and not wd]
            o = {k: v for k, v in r.items() if not k.startswith("_")}
            for ob in others:
                if o["sponsor_state"] == ob["abbr"]:
                    o["sponsor"] = re.sub(r"\[(\w)-%s(?:-\w+)?\]" % ob["abbr"], r"[\1]", o["sponsor"])
                    o["sponsor_state"] = ""
            o["home_sponsor"] = r["sponsor_state"] == st
            o["home_cosponsors"] = len(home)
            o["home_members"] = "; ".join(home)
            o["lab_tabs"] = [tabs[l][0] for l in r["levers"] if l in tabs]
            out.append(o)
        csv_rows = [{**o, "levers": "; ".join(o["levers"]), "lab_tabs": "; ".join(dict.fromkeys(o["lab_tabs"]))} for o in out]
        p1 = clean_path(s, "congress_bills.csv")
        write_csv(csv_rows, p1)
        p2 = clean_path(s, "congress_bills.json")
        p2.write_text(json.dumps({
            "generated": gen, "congress": congress, "state": st, "state_name": m["name"],
            "source": "Congress.gov API, Library of Congress (api.congress.gov/v3)",
            "stages": STAGES,
            "levers": {k: {"label": LEVERS[k][0], "tab": tabs[k][0], "tab_label": tabs[k][1]} for k in LEVERS},
            "bills": out,
        }, indent=1, ensure_ascii=False) + "\n")
        log(f"  wrote   {p2.relative_to(p2.parents[3])}")
        outs += [p1, p2]
    record_source(
        "congress_bills", name="Congress.gov bill data (bills, actions, cosponsors, CRS summaries)",
        publisher="Library of Congress", url="https://api.congress.gov/",
        download_url=f"{API}/bill/{congress}", vintage=f"{congress}th Congress, pulled {TODAY}",
        citation=f"Library of Congress. Congress.gov API, bill data for the {congress}th Congress. "
                 f"https://api.congress.gov/. Accessed {TODAY}.",
        script=__file__, outputs=outs,
        notes="Bills are matched to lab levers by title keywords (LEVERS) plus a pinned list. "
              "Stage is derived from the action history. Home delegation counts use the state's own members only.")


if __name__ == "__main__":
    run_main(main)
