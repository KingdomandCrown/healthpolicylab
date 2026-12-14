# Rural-urban layer (rural.js) and MEPS-IC affordability patch

Built Dec 14, 2026, after www.cms.gov, meps.ahrq.gov, and ers.usda.gov were opened to the pipeline.

1. `python scripts/fetch_usda_ers.py` (RUCC 2023, UIC 2024, RUCA 2020 ZIP + tract; falls back to curl because the
   ERS firewall answers 403 to python-requests).
2. `python3 -I lab/rural/build_rural.py data/clean/<st> <st> rural_<st>.json` (one state per run; refuses the other
   state's words).
3. `rural.js` = header + `window.RURAL=<json>;` + `rural_core.js`. Load right after `pipeline.js` in the lab's
   index.html. It hooks `PIPELINE.renderFlow`, `PIPELINE.hospHTML`, and wraps `fetch` for county.json.
4. `python3 -I lab/afford_meps_patch.py <live afford.js> data/clean/<st>/meps_ic_premiums.csv <st> out.js` writes
   MEPS-IC family premiums into the Affordability tracker's data (Tennessee had none; Kansas gains 2010-2015 and
   switches from the KFF copy to AHRQ directly, same values 2016-2025).
5. Offline exports: `python3 -I lab/rural/patch_export.py <in.html> <out.html> afford.js=... rural.js=...`.
