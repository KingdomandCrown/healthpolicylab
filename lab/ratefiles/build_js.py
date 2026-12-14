"""Assemble ratefiles.js per lab. Usage: python3 build_js.py <ks|tn> <data.json> <out.js>"""
import sys, pathlib
st, data, out = sys.argv[1:4]
here = pathlib.Path(__file__).parent
js = ("/* ratefiles.js: insurer rate files, Medicaid spending, and MEPS-IC employer premiums (" + ("Kansas" if st == "ks" else "Tennessee") +
      " only). Built Dec 12, 2026 from github.com/KingdomandCrown/healthpolicylab data/clean/" + st + "/ (PR #4). Reference data; feeds no lab calculation. */\n(function () {\n'use strict';\nconst D = " +
      open(data).read() + ";\n" + (here / "core.js").read_text() + (here / f"{st}_part.js").read_text() + "})();\n")
bad = ["tennessee", "tenncare", "bcbst", "memphis", "nashville", "tn "] if st == "ks" else ["kansas", "kancare", "bcbsks", "wichita", "topeka"]
low = js.lower()
hit = [b for b in bad if b in low]
if hit: raise SystemExit(f"cross-state words in {st}: {hit}")
open(out, "w").write(js); print(st, len(js))
