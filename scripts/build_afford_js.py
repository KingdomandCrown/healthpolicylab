"""Write the Affordability tracker tab script for each lab from lab/afford_template.js and
data/clean/<st>/affordability_lab.json. Each file carries one state's data and wording only.

Outputs: lab/build/afford_ks.js (Kansas lab, renders into #afford-view via window.renderAffordKS)
         lab/build/afford_tn.js (Tennessee lab, tab renderer window.pAfford(el))
Usage: python scripts/build_afford_js.py
"""
import json
import re

from _common import ROOT, clean_path, log

HOOKS = {
    "ks": "window.renderAffordKS=function(){render(document.getElementById('afford-view'))};"
          "{const v=document.getElementById('afford-view');if(v&&!v.hidden)window.renderAffordKS();}",
    "tn": "window.pAfford=function(el){el.innerHTML='<div class=\"card devnote\"><h3>Under development</h3><p>There is no state CPI, "
          "so South region and East South Central division prices stand in for Tennessee. Premiums per member are as filed "
          "with CMS. Employer premiums by year will be added when the pipeline can reach the MEPS-IC survey site.</p></div>"
          "<div class=\"card\"></div>';render(el.lastChild)};",
}
OTHER = {"ks": re.compile(r"tennessee|\bTN\b", re.I), "tn": re.compile(r"kansas|\bKS\b", re.I)}

tpl = (ROOT / "lab" / "afford_template.js").read_text()
for st, hook in HOOKS.items():
    data = clean_path(st, "affordability_lab.json").read_text().strip()
    js = tpl.replace("/*DATA*/null", data).replace("/*HOOKCODE*/", hook)
    bad = OTHER[st].findall(js)
    if bad:
        raise SystemExit(f"{st}: other state's name found in output: {sorted(set(bad))[:5]}")
    out = ROOT / "lab" / "build" / f"afford_{st}.js"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(js)
    log(f"wrote {out.relative_to(ROOT)} ({len(js):,} bytes)")
