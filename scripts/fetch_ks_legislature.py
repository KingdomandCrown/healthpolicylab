"""Kansas Legislature health bill feed for the Kansas lab's bill tracker (state bills).

Source: Kansas Legislature bill status API (www.kslegislature.gov/li/api/v13/rev-1/bill_status/), which
serves every bill and resolution of the current biennium with full action history and sponsors. No key.

How it works
  1. Pulls the whole biennium in one call (about 1,500 measures, 8 MB).
  2. Keeps bills (HB/SB, not resolutions) that were referred to a health or insurance committee, or whose
     short or long title matches a health keyword.
  3. Tags each kept bill with the same lab levers as the federal tracker (LEVERS in fetch_congress_bills.py)
     plus state-only levers (KanCare, coverage mandates, workforce and scope of practice, behavioral health).
  4. Derives the furthest stage from the action history on the same 0-6 scale as the federal tracker.

Kansas only. Tennessee has its own legislature site (wapp.capitol.tn.gov), which this environment does not
allow; the Tennessee lab therefore gets no state-bill feed (see README network status).

Output: data/clean/ks/ks_legislature_bills.csv and .json

Usage: python scripts/fetch_ks_legislature.py
"""
from __future__ import annotations

import datetime as dt
import json
import re

from _common import SESSION, TODAY, clean_path, log, raw_dir, record_source, run_main, write_csv
from fetch_congress_bills import EXCLUDE_RE, LAB_TABS, LEVER_RE, LEVERS

API = "https://www.kslegislature.gov/li/api/v13/rev-1/bill_status/"
SITE = "https://www.kslegislature.gov"

HEALTH_COMMITTEES = {
    "Committee on Health and Human Services", "Committee on Public Health and Welfare", "Committee on Insurance",
    "Committee on Financial Institutions and Insurance", "Committee on Welfare Reform",
    "Committee on Social Services Budget", "Committee on Child Welfare and Foster Care",
}
HEALTH_RE = re.compile(
    r"health|medicaid|kancare|medical|hospital|physician|nurs(?:e|ing)|pharmac|prescription|drug|insulin|"
    r"mental|behavioral|substance use|opioid|patient|clinic|dental|dentist|telemedicine|telehealth|"
    r"insurance|insurer|coverage|emergency medical|ems\b|disabilit|long-term care|home and community|"
    r"abortion|pregnan|maternal|newborn|vaccin|immuniz|certificate of need|scope of practice|"
    r"physician assistant|optometr|chiroprac|psycholog|counselor|therap", re.I)

# State-only levers: key -> (label, regex, tab key, tab label). Tab keys are Kansas lab tabs.
STATE_LEVERS = {
    "kancare": ("KanCare and Medicaid eligibility", r"kancare|medicaid|medical assistance|\bCHIP\b|children's health insurance",
                "safetynet", "Rates and safety net"),
    "mandates": ("Insurance coverage mandates and rules",
                 r"(?:require|requiring|mandat)\w* (?:health )?(?:insurance )?coverage|coverage (?:for|of) |"
                 r"health benefit plans?|accident and health|health insurance|insurer|step therapy|prior authorization",
                 "afford", "Affordability tracker*"),
    "workforce": ("Workforce, licensing, and scope of practice",
                  r"licens(?:e|ure|ing) of|licensure|scope of practice|nurse|physician assistant|pharmacist|compact|dentist|optometr|"
                  r"advanced practice|anesthetist|midwi|healing arts|residency", "", ""),
    "behavioral": ("Mental health and substance use", r"mental health|behavioral health|substance (?:use|abuse)|opioid|addiction|psychiatr|crisis (?:center|stabilization|intervention)|\b988\b",
                   "safetynet", "Rates and safety net"),
}
STATE_RE = {k: re.compile(v[1], re.I) for k, v in STATE_LEVERS.items()}

STAGES = ["Introduced", "In committee", "Reported", "Passed one chamber", "Passed both chambers",
          "To Governor", "Became law"]


def biennium(content: list[dict]) -> str:
    years = sorted({h["session_date"][:4] for b in content for h in b.get("HISTORY", []) if h.get("session_date")})
    y0 = int(years[0]) if years else dt.date.today().year
    if y0 % 2 == 0:  # bienniums start in odd years
        y0 -= 1
    return f"b{y0}_{str(y0 + 1)[2:]}"


def stage_of(b: dict) -> tuple[str, int, str]:
    """Furthest stage reached, from the history (newest first in the API)."""
    hist = sorted(b.get("HISTORY", []), key=lambda h: h.get("occurred_datetime", ""))
    origin = "House" if b["BILLNO"].startswith("H") else "Senate"
    best, when = 0, hist[0]["session_date"] if hist else ""
    passed = set()
    for h in hist:
        code, s, ch = h.get("action_code", ""), h.get("status", ""), h.get("chamber", "")
        i = 0
        if code.startswith(("ref_", "cref_")):
            i = 1
        elif code.startswith("cr_"):
            i = 2
        elif re.search(r"Final Action - (?:Substitute bill )?[Pp]assed|Consent Calendar Passed", s) or (
                code.startswith("ccac_") and "Conference Committee Report was adopted" in s):
            passed.add(ch)
            i = 4 if (len(passed) == 2 or ch != origin) else 3
        elif code.startswith("ee_enrb") or "presented to Governor" in s:
            i = 5
        elif (code.startswith("gov_") and re.search(r"Approved by Governor|Became law without|override.*prevailed", s, re.I)):
            i = 6
        if i > best:
            best, when = i, h.get("session_date", "")
    if b.get("STATUS") == "enacted":
        best = 6
    elif best == 6:  # line-item veto overrides and similar: not law unless the API says enacted
        best = 5
    return STAGES[best], best, when


def outcome(b: dict) -> str:
    s = b.get("STATUS", "")
    vetoed = any("Vetoed by Governor" in h.get("status", "") for h in b.get("HISTORY", []))
    overridden = any(re.search(r"override.*prevailed", h.get("status", ""), re.I) for h in b.get("HISTORY", []))
    if s == "enacted":
        return "Enacted (veto overridden)" if vetoed and overridden else "Enacted"
    if vetoed:
        return "Vetoed"
    return {"dead": "Died", "introduced": "Pending"}.get(s, s.title())


def levers_of(text: str) -> list[str]:
    if EXCLUDE_RE.search(text):
        return []
    out = [k for k, r in LEVER_RE.items() if r.search(text)]
    out += [k for k, r in STATE_RE.items() if r.search(text)]
    return out


def main():
    rd = raw_dir("ks_legislature")
    r = SESSION.get(API, timeout=180)
    r.raise_for_status()
    (rd / "bill_status.json").write_bytes(r.content)
    content = r.json()["content"]
    bi = biennium(content)
    log(f"  {len(content)} measures in biennium {bi}")

    rows = []
    for b in content:
        no = b["BILLNO"]
        if not no.startswith(("HB", "SB")):
            continue
        comms = sorted({n for h in b.get("HISTORY", []) for n in h.get("committee_names", [])})
        title = (b.get("SHORTTITLE") or "").strip()
        text = title + " " + (b.get("LONGTITLE") or "")
        health = bool(HEALTH_COMMITTEES & set(comms)) or bool(HEALTH_RE.search(title))
        if not health:
            continue
        lev = levers_of(title)
        if not lev:
            lev = ["other"]
        st, si, sd = stage_of(b)
        hist = sorted(b.get("HISTORY", []), key=lambda h: h.get("occurred_datetime", ""), reverse=True)
        last = hist[0] if hist else {}
        intro = hist[-1]["session_date"] if hist else ""
        sponsors = b.get("ORIGINAL_SPONSOR") or b.get("SPONSOR_NAMES") or []
        rows.append({
            "bill": re.sub(r"^(HB|SB)(\d+)", r"\1 \2", no), "billno": no, "title": title,
            "long_title": re.sub(r";? ?amending K\.S\.A\..*$", "", b.get("LONGTITLE") or "").strip()[:600],
            "levers": lev, "introduced": intro,
            "sponsor": "; ".join(sponsors),
            "committees": "; ".join(c.replace("Committee on ", "") for c in comms),
            "stage": st, "stage_index": si, "stage_date": sd, "outcome": outcome(b),
            "latest_action_date": last.get("session_date", ""),
            "latest_action": re.sub(r"\s+", " ", (last.get("status", "") + " " + " ".join(last.get("committee_names", []))).strip()),
            "latest_chamber": last.get("chamber", ""),
            "url": f"{SITE}/li/{bi}/measures/{no.lower()}/",
        })
    rows.sort(key=lambda x: (-x["stage_index"], x["latest_action_date"]), reverse=False)

    levers = {k: {"label": LEVERS[k][0], "tab": LAB_TABS["ks"][k][0], "tab_label": LAB_TABS["ks"][k][1]} for k in LEVERS}
    for k, v in STATE_LEVERS.items():
        levers[k] = {"label": v[0], "tab": v[2], "tab_label": v[3]}
    levers["other"] = {"label": "Other health bills", "tab": "", "tab_label": ""}
    used = {l for x in rows for l in x["levers"]}
    levers = {k: v for k, v in levers.items() if k in used}

    out_json = clean_path("ks", "ks_legislature_bills.json")
    out_csv = clean_path("ks", "ks_legislature_bills.csv")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "biennium": bi,
        "session_label": f"{bi[1:5]}-{int(bi[1:5]) + 1} Kansas Legislature",
        "source": "Kansas Legislature bill status API (kslegislature.gov)", "stages": STAGES,
        "levers": levers, "bills": rows}, indent=1, ensure_ascii=False))
    write_csv(({**x, "levers": "|".join(x["levers"])} for x in rows), out_csv)
    n_law = sum(1 for x in rows if x["stage_index"] == 6)
    log(f"  kept {len(rows)} health bills ({n_law} enacted) -> {out_csv.name}")

    record_source(
        "ks_legislature_bills", name="Kansas Legislature bill status (health bills)",
        publisher="Kansas Legislature, Kansas Legislative Information Systems and Services",
        url=f"{SITE}/li/", download_url=API, vintage=f"{bi[1:5]}-{int(bi[1:5]) + 1} biennium, pulled {TODAY}",
        citation=f"Kansas Legislature. Bill status API, {bi[1:5]}-{int(bi[1:5]) + 1} biennium. kslegislature.gov. Retrieved {TODAY}.",
        script=__file__, outputs=[out_csv, out_json],
        notes="Health bills = HB/SB referred to a health or insurance committee, or with a health keyword in the short title. "
              "Kansas only; the Tennessee legislature host is not reachable from this environment.")


if __name__ == "__main__":
    run_main(main)
