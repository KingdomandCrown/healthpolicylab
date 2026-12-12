const NETS = D.nets.map(n => n[0]);
function ticPanel() {
  const w = E('div', ''); w.id = 'rf-ks-tic';
  const T = D.nets[0], B = D.nets[1];
  w.append(E('h2', 'sec', 'BCBSKS full rate files: every Kansas hospital, inpatient and outpatient'));
  w.append(E('p', '', '<strong>Bottom line.</strong> BCBSKS’s own Transparency in Coverage files (December 2026) price ' + D.mainHosp + ' Kansas hospitals. In the Traditional network the median hospital is paid <strong>' + x2(T[2]) + ' Medicare for inpatient care</strong>, <strong>' + x2(T[4]) + ' for outpatient surgery</strong>, and ' + x2(T[6]) + ' for ER visits. Blue Choice and the two Solutions networks pay about ' + Math.round((1 - B[2] / T[2]) * 100) + '% less and are identical to each other. BCBSKS runs close to a statewide fee schedule: ' + D.tier[0] + ' of ' + D.tier[1] + ' hospitals with DRG rates are paid exactly the same DRG rates. The outliers are the large referral centers, led by Stormont Vail and The University of Kansas Health System St. Francis Campus.'));
  w.append(E('div', '', dotChart([
    ['Traditional, inpatient', T[2]], ['Traditional, outpatient surgery', T[4]], ['Traditional, ER visits', T[6]],
    ['Blue Choice / Solutions, inpatient', B[2], '#7a8aa6'], ['Blue Choice / Solutions, outpatient', B[4], '#7a8aa6'], ['Blue Choice / Solutions, ER visits', B[6], '#7a8aa6']],
    {label: 'BCBSKS negotiated rates as a multiple of Medicare, median hospital', max: 2.5})));
  w.append(E('p', 'note', 'Median hospital, price ÷ simulated Medicare payment for the same service at the same hospital. 1.0× equals Medicare.'));
  const t1 = E('div', 'scroll'); t1.innerHTML = table(['Network (plan code 150)', 'Hospitals', 'Inpatient', 'Outpatient surgery', 'ER visits', 'Outpatient, every separately paid code'],
    D.nets.map(n => [n[0], n[1], x2(n[2]) + ' (' + n[3] + ')', x2(n[4]) + ' (' + n[5] + ')', x2(n[6]) + ' (' + n[7] + ')', x2(n[8])]));
  w.append(t1);
  w.append(E('p', 'note', 'Hospital counts with a usable ratio in parentheses.'));
  if (D.posted) {
    w.append(E('h2', 'sec', 'Outpatient prices by payer, from hospitals’ own price files'));
    w.append(E('p', '', 'The hospital price files carry other insurers’ rates for the same outpatient codes. On that measure BCBSKS sits with UnitedHealthcare and the marketplace plans, below Aetna and Cigna. These are medians of hospital medians across the codes each hospital posts, so they run higher than the fixed surgery basket above.'));
    w.append(E('div', '', dotChart(D.posted.map(p => [p[0], p[2], p[0] === 'BCBSKS' ? PAL[0] : '#7a8aa6', p[1] + ' hospitals']), {label: 'Posted outpatient price as a multiple of Medicare, by payer', max: 3})));
  }
  const det = E('details'); det.append(E('summary', '', 'Hospital by hospital (' + D.hosp.length + ' Kansas hospitals in the BCBSKS files)'));
  det.append(hospTable(D.hosp, ['Traditional', 'Blue Choice'], 'scroll tall', 'Traditional'));
  w.append(det);
  w.append(E('h2', 'sec', 'How this was measured'));
  const ul = E('ul', 'srcs');
  ['Rates: BCBSKS Transparency in Coverage in-network files, December 2026, Kansas plan code 150 (Traditional 20D0, Blue Choice 20B0, Solutions Cap 20K0, Solutions Choice 20L0). Institutional (facility) rates only, matched to Kansas hospitals by NPI through the CMS hospital enrollment file. Hospitals in Johnson and Wyandotte counties are in Blue KC’s territory and do not appear.',
   'Inpatient: the 60 MS-DRGs with the most Kansas Medicare discharges, weighted by those discharges, against a simulated FY 2026 IPPS payment (operating $6,752.61 and capital $524.15 per weight, each hospital’s FY 2026 wage index, and its teaching and DSH adjustments). Rows outside 0.4× to 5× are dropped as per diem or percent entries.',
   'Outpatient surgery: a fixed basket of 16 common procedures (colonoscopy, upper endoscopy, cataract, knee arthroscopy, gallbladder, hernia, spine injections, and others). Sum of negotiated rates ÷ sum of CY 2026 OPPS rates, wage-adjusted. A hospital needs 8 of the 16 to get a ratio.',
   'ER visits: CPT 99281 to 99285 facility rates against the OPPS visit rates. Percent-of-charge contract lines are counted but not priced.',
   'Limits: contract rates, not paid claims. Outlier payments, carve-outs, and stop-loss terms are left out, so the ratios understate what BCBSKS pays per case. Use them as the floor of the range, with RAND 5.1 (251%) as the paid-claims level.',
   'Scripts and data: github.com/KingdomandCrown/healthpolicylab, scripts/fetch_bcbs_tic.py and fetch_cms_payment_rates.py (PR #4), outputs in data/clean/ks/.'].forEach(t => ul.append(E('li', '', t)));
  w.append(ul);
  return w;
}
function kcPanel() {
  const w = E('div', ''); w.id = 'rf-ks-kc';
  const C = D.cms64, L = C[C.length - 1], F = C[0];
  w.append(E('h2', 'sec', 'KanCare spending from federal CMS-64 reports, FY ' + F[0] + ' to FY ' + L[0]));
  w.append(E('p', '', '<strong>Bottom line.</strong> Kansas reported <strong>' + mil(L[1]) + '</strong> in net Medicaid medical spending for FY ' + L[0] + ' (state and federal), up from ' + mil(F[1]) + ' in FY ' + F[0] + '. Payments to the three KanCare managed care companies were <strong>' + mil(L[2]) + '</strong>, ' + pct(L[2] / L[1]) + ' of the total. Disproportionate share payments were ' + mil(L[3]) + ' to hospitals and ' + mil(L[4]) + ' to state mental health hospitals. Drug rebates on managed care prescriptions returned ' + mil(L[5]) + '.'));
  w.append(E('div', '', lineChart([
    {name: 'Total net spending', pts: C.map(r => [r[0], r[1]])},
    {name: 'MCO capitation', pts: C.map(r => [r[0], r[2]]), color: PAL[1]},
    {name: 'DSH, all', pts: C.map(r => [r[0], (r[3] || 0) + (r[4] || 0)]), color: PAL[2]}],
    {label: 'KanCare spending by year, millions', fy: v => '$' + (v / 1000).toFixed(1) + 'B', ft: mil, xticks: 6})));
  const t = E('div', 'scroll'); t.innerHTML = table(['Federal fiscal year', 'Total net medical spending', 'Managed care payments', 'Share in managed care', 'DSH, hospitals', 'DSH, mental health hospitals', 'MCO drug rebates returned'],
    C.slice().reverse().map(r => [r[0], mil(r[1]), mil(r[2]), pct(r[2] / r[1]), mil(r[3]), mil(r[4]), mil(r[5])]));
  w.append(t);
  w.append(E('p', 'note', 'Managed care payments include the separate CMS-64 lines for electronic-visit-verified home services and certified community behavioral health clinic payments made through the plans. FY 2025 is the first year those clinic payments appear on an MCO line, which explains part of the jump.'));
  if (D.enroll) {
    w.append(E('h3', '', 'Managed care enrollment by plan, ' + D.enroll.year));
    const t2 = E('div', 'scroll'); t2.innerHTML = table(['Plan', 'Program', 'Enrollees'], D.enroll.rows.map(r => [esc(r[1]), esc(r[0]), r[2].toLocaleString('en-US')]));
    w.append(t2);
  }
  w.append(E('h3', '', 'Two policy checks'));
  const ul0 = E('ul', '');
  ['<b>Not a low-DSH state.</b> Kansas is not among the 16 low-DSH states in federal law (CRS R42865), so its allotment is set the regular way and is exposed to the scheduled federal DSH cuts.',
   '<b>PBM spread pricing.</b> Kansas SB 20, signed April 9, 2026 and effective July 1, 2026, bans spread pricing and requires rebate pass-through. Whether it reaches the KanCare plans’ PBMs (UnitedHealthcare’s is OptumRx) is not yet confirmed.'].forEach(t => ul0.append(E('li', '', t)));
  w.append(ul0);
  const ul = E('ul', 'srcs');
  ['CMS, Medicaid Financial Management Reports (CMS-64 net expenditures), FY 2014 to FY 2025, medicaid.gov. Medical assistance (MAP) lines only; administration excluded.',
   'CMS, Managed Care Enrollment by Program and Plan, data.medicaid.gov.',
   'Capitation rate certifications and encounter detail are posted on kancare.ks.gov, which refuses automated downloads, so this panel uses the federal reports.',
   'Scripts: fetch_cms64_fmr.py and fetch_medicaid_gov.py in github.com/KingdomandCrown/healthpolicylab (PR #4).'].forEach(t => ul.append(E('li', '', t)));
  w.append(ul);
  return w;
}
function mepsPanel() {
  const w = E('div', 'card'); w.id = 'rf-ks-meps'; w.style.marginTop = '18px';
  const ix = mepsIdx(D.mepsCols), g = D.meps['Kansas'], u = D.meps['United States'], L = g[g.length - 1], U = u.find(r => r[0] === L[0]) || [];
  w.append(E('h2', 'sec', 'Employer premiums in Kansas, MEPS-IC ' + g[0][0] + ' to ' + L[0]));
  w.append(E('p', '', '<strong>Bottom line.</strong> In ' + L[0] + ' the average Kansas employer family plan cost <strong>' + usd(L[ix.fam]) + '</strong> (U.S. ' + usd(U[ix.fam]) + '), and the worker paid <strong>' + usd(L[ix.famEe]) + '</strong> of it (U.S. ' + usd(U[ix.famEe]) + '). Single coverage cost ' + usd(L[ix.sin]) + ', with ' + usd(L[ix.sinEe]) + ' from the worker and an average single deductible of ' + usd(L[ix.sinDed]) + '. Kansas premiums sit just under the national average, while Kansas workers pay more of the family premium themselves.'));
  w.append(E('div', '', mepsChart(D.meps, 'Kansas', 'United States', ix, 'Kansas employer premiums by year')));
  const t = E('div', 'scroll'); t.innerHTML = mepsTable(D.meps, 'Kansas', 'United States', ix); w.append(t);
  w.append(E('p', 'note', 'Source: AHRQ, Medical Expenditure Panel Survey, Insurance Component, state Table II workbooks (private-sector establishments), meps.ahrq.gov. Annual premiums per enrolled employee. The survey skipped 2007; years before 2015 are shown every five years. Script: fetch_meps_ic.py (PR #4).'));
  return w;
}
function mount(secId, id, build, after) {
  const sec = document.getElementById(secId); if (!sec) return;
  const ensure = () => {
    if (sec.hidden || document.getElementById(id) || !sec.children.length) return;
    try { const p = build(); const a = after && document.getElementById(after); if (a && a.parentNode) a.parentNode.insertBefore(p, a.nextSibling); else sec.append(p); } catch (e) { console.error('ratefiles', e); }
  };
  new MutationObserver(ensure).observe(sec, {childList: true, subtree: true, attributes: true, attributeFilter: ['hidden']});
  ensure();
}
function boot() {
  mount('payers-view', 'rf-ks-tic', ticPanel, 'bcm-wrap');
  mount('safetynet-view', 'rf-ks-kc', kcPanel);
  mount('afford-view', 'rf-ks-meps', mepsPanel);
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
