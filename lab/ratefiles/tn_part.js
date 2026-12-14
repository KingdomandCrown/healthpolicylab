const NETS = D.nets.map(n => n[0]);
const sub = (h, t) => { const c = E('div', 'card'); if (h) c.append(E('h3', '', h)); if (t) c.append(E('p', '', t)); return c; };
function ticPanel() {
  const w = E('div', ''); w.id = 'rf-tn-tic';
  const P = D.nets[0], S = D.nets[1];
  const top = D.hosp.filter(h => h[3] != null).sort((a, b) => b[3] - a[3]).slice(0, 5).map(h => esc(h[0]) + ' ' + x2(h[3])).join(', ');
  const c1 = sub('BCBST full rate files: hospital prices against Medicare', '<b>Bottom line.</b> BlueCross BlueShield of Tennessee’s own Transparency in Coverage files price ' + D.mainHosp + ' Tennessee hospitals in its broadest commercial network, Network P. There the median hospital is paid <b>' + x2(P[2]) + ' Medicare for inpatient care</b> and <b>' + x2(P[4]) + ' for outpatient surgery</b>. The narrower networks pay less: Network S ' + x2(S[2]) + ' inpatient and ' + x2(S[4]) + ' outpatient. The highest inpatient prices in Network P: ' + top + '.');
  c1.append(E('div', '', dotChart(D.nets.flatMap((n, i) => [[n[0] + ', inpatient', n[2], PAL[i % 2 ? 4 : 0]], [n[0] + ', outpatient surgery', n[4], PAL[i % 2 ? 4 : 0]]]), {label: 'BCBST negotiated rates as a multiple of Medicare, median hospital', max: 2.5})));
  c1.append(E('p', 'note', 'Median hospital, price ÷ simulated Medicare payment for the same service at the same hospital. 1.0× equals Medicare.'));
  const t1 = E('div', 'tw'); t1.innerHTML = table(['Network (plan code 890)', 'Hospitals', 'Inpatient', 'Outpatient surgery', 'Outpatient, every separately paid code'],
    D.nets.map(n => [n[0], n[1], x2(n[2]) + ' (' + n[3] + ')', x2(n[4]) + ' (' + n[5] + ')', x2(n[8])]));
  c1.append(t1);
  c1.append(E('p', 'note', 'Hospital counts with a usable ratio in parentheses. The last column reads high because BCBST pays hundreds of small procedures at flat surgical group rates of about $1,700 to $2,500, far above Medicare’s rate for minor procedures; the fixed surgery basket is the fairer outpatient measure. BCBST’s files list no facility dollar rates for ER visit codes, so there is no ER ratio.'));
  w.append(c1);
  const c2 = sub('Hospital by hospital', null);
  const det = E('details'); det.append(E('summary', '', D.hosp.length + ' Tennessee hospitals in the BCBST files'));
  det.append(hospTable(D.hosp, NETS, 'tw', 'Network P'));
  c2.append(det); w.append(c2);
  const c3 = sub('How this was measured', null); const ul = E('ul', '');
  ['Rates: BCBST Transparency in Coverage in-network files, index dated November 27, 2026, plan code 890 (Network P 58B0, Network S 58A0, Network E 58M0, and 58Q0). Institutional (facility) rates only, matched to Tennessee hospitals by NPI through the CMS hospital enrollment file. BlueCard files for out-of-state Blue members are excluded.',
   'Inpatient: the 60 MS-DRGs with the most Tennessee Medicare discharges, weighted by those discharges, against a simulated FY 2026 IPPS payment (operating $6,752.61 and capital $524.15 per weight, each hospital’s FY 2026 wage index, and its teaching and DSH adjustments). Rows outside 0.4× to 5× are dropped as per diem or percent entries.',
   'Outpatient surgery: a fixed basket of 16 common procedures (colonoscopy, upper endoscopy, cataract, knee arthroscopy, gallbladder, hernia, spine injections, and others). Sum of negotiated rates ÷ sum of CY 2026 OPPS rates, wage-adjusted. A hospital needs 8 of the 16 to get a ratio.',
   'Limits: contract rates, not paid claims. Outlier payments, carve-outs, and stop-loss terms are left out, so the ratios understate what BCBST pays per case. Use them as the floor of the range, with RAND 5.1 (234%) as the paid-claims level.',
   'Scripts and data: github.com/KingdomandCrown/healthpolicylab, scripts/fetch_bcbs_tic.py (PR #4), outputs in data/clean/tn/.'].forEach(t => ul.append(E('li', 'note', t)));
  c3.append(ul); w.append(c3);
  return w;
}
function tcPanel() {
  const w = E('div', ''); w.id = 'rf-tn-tc';
  const T = D.tc, F = T[0], L = T[T.length - 1];
  const c1 = sub('TennCare capitation per member per month, FY ' + F[0] + ' to FY ' + L[0], '<b>Bottom line.</b> TennCare’s managed care spending per member per month rose from <b>' + usd2(F[1]) + '</b> in FY ' + F[0] + ' to <b>' + usd2(L[1]) + '</b> in FY ' + L[0] + ' (+' + pct(L[1] / F[1] - 1) + '), while member months fell after the pandemic enrollment unwinding. Directed payments to hospitals and other providers paid outside the base rates (separate payment terms) reached <b>' + usd2(L[6]) + ' per member per month</b> in FY ' + L[0] + ', up from ' + usd2(T.find(r => r[6] != null)[6]) + ' in FY ' + T.find(r => r[6] != null)[0] + '.');
  c1.append(E('div', '', lineChart([
    {name: 'Total PMPM', pts: T.map(r => [r[0], r[1]])},
    {name: 'Medical and CHOICES', pts: T.map(r => [r[0], r[2]]), color: PAL[2]},
    {name: 'Pharmacy', pts: T.map(r => [r[0], r[3]]), color: PAL[3]},
    {name: 'Directed payments (separate)', pts: T.map(r => [r[0], r[6]]), color: PAL[1]}],
    {label: 'TennCare per member per month spending by fiscal year', fy: v => '$' + v, ft: usd2, xticks: 6})));
  const t = E('div', 'tw'); t.innerHTML = table(['State fiscal year', 'Total PMPM', 'Medical and CHOICES', 'Pharmacy', 'Member months', 'Directed payments, separate terms', 'Directed payments, rate add-on'],
    T.slice().reverse().map(r => [r[0], usd2(r[1]), usd2(r[2]), usd2(r[3]), r[4] ? Math.round(r[4]).toLocaleString('en-US') : '—', usd2(r[6]), usd2(r[7])]));
  c1.append(t);
  c1.append(E('p', 'note', 'Excludes CoverKids (CHIP). The latest years are projections in each review. Directed payments before FY 2023 were reported as one total and are shown in the source file.'));
  w.append(c1);
  const G = D.tcGroups;
  if (G) { const c2 = sub('Medical PMPM by eligibility group and region, FY ' + G.fy + ' (excluding pharmacy)', null);
    const tt = E('div', 'tw'); tt.innerHTML = table(['Group'].concat(G.cols), G.rows.map(r => [esc(r[0])].concat(r.slice(1).map(usd2)))); c2.append(tt);
    c2.append(E('p', 'note', 'From the FY ' + G.report + ' actuarial review. TennCare Select serves children in state custody and other special groups, which explains its high per-member cost.')); w.append(c2); }
  const C = D.cms64, CL = C[C.length - 1], CF = C[0];
  const c3 = sub('TennCare spending from federal CMS-64 reports, FY ' + CF[0] + ' to FY ' + CL[0], 'Tennessee reported <b>' + mil(CL[1]) + '</b> in net Medicaid medical spending for federal FY ' + CL[0] + ', with <b>' + mil(CL[2]) + '</b> (' + pct(CL[2] / CL[1]) + ') paid to managed care plans and ' + mil(CL[3]) + ' in disproportionate share payments to hospitals. Tennessee has its own DSH allotment written into federal law.');
  c3.append(E('div', '', lineChart([{name: 'Total net spending', pts: C.map(r => [r[0], r[1]])}, {name: 'MCO capitation', pts: C.map(r => [r[0], r[2]]), color: PAL[1]}],
    {label: 'TennCare spending by federal fiscal year', fy: v => '$' + (v / 1000).toFixed(0) + 'B', ft: mil, xticks: 6})));
  const t3 = E('div', 'tw'); t3.innerHTML = table(['Federal fiscal year', 'Total net medical spending', 'Managed care payments', 'Share in managed care', 'DSH, hospitals'], C.slice().reverse().map(r => [r[0], mil(r[1]), mil(r[2]), pct(r[2] / r[1]), mil(r[3])]));
  c3.append(t3); w.append(c3);
  if (D.enroll) { const c4 = sub('Managed care enrollment by plan, ' + D.enroll.year, null);
    const t4 = E('div', 'tw'); t4.innerHTML = table(['Plan', 'Program', 'Enrollees'], D.enroll.rows.map(r => [esc(r[1]), esc(r[0]), r[2].toLocaleString('en-US')])); c4.append(t4);
    c4.append(E('p', 'note', 'DentaQuest (dental) and OptumRx (pharmacy) are statewide carve-out contractors, so their counts overlap the medical plans.')); w.append(c4); }
  const c5 = sub('Sources', null); const ul = E('ul', '');
  ['TennCare actuarial reviews of the managed care capitation rates, FY 2021 to FY 2026 (Guidehouse), tn.gov. Used in place of rate certifications, which are not posted.',
   'CMS, Medicaid Financial Management Reports (CMS-64 net expenditures), FY 2014 to FY 2025, medicaid.gov. Medical assistance lines only.',
   'CMS, Managed Care Enrollment by Program and Plan, data.medicaid.gov.',
   'Scripts: fetch_tenncare_actuarial.py, fetch_cms64_fmr.py, fetch_medicaid_gov.py in github.com/KingdomandCrown/healthpolicylab (PR #4).'].forEach(t => ul.append(E('li', 'note', t)));
  c5.append(ul); w.append(c5);
  return w;
}
function mepsPanel() {
  const ix = mepsIdx(D.mepsCols), g = D.meps['Tennessee'], u = D.meps['United States'], L = g[g.length - 1], U = u.find(r => r[0] === L[0]) || [];
  const w = sub('Employer premiums in Tennessee, MEPS-IC ' + g[0][0] + ' to ' + L[0], '<b>Bottom line.</b> In ' + L[0] + ' the average Tennessee employer family plan cost <b>' + usd(L[ix.fam]) + '</b> (U.S. ' + usd(U[ix.fam]) + '), and the worker paid <b>' + usd(L[ix.famEe]) + '</b> of it (U.S. ' + usd(U[ix.famEe]) + '). Single coverage cost ' + usd(L[ix.sin]) + ', with ' + usd(L[ix.sinEe]) + ' from the worker and an average single deductible of ' + usd(L[ix.sinDed]) + '.');
  w.id = 'rf-tn-meps';
  w.append(E('div', '', mepsChart(D.meps, 'Tennessee', 'United States', ix, 'Tennessee employer premiums by year')));
  const t = E('div', 'tw'); t.innerHTML = mepsTable(D.meps, 'Tennessee', 'United States', ix); w.append(t);
  w.append(E('p', 'note', 'Source: AHRQ, Medical Expenditure Panel Survey, Insurance Component, state Table II workbooks (private-sector establishments), meps.ahrq.gov. Annual premiums per enrolled employee. The survey skipped 2007; years before 2015 are shown every five years. Script: fetch_meps_ic.py (PR #4).'));
  return w;
}
function wrap(name, id, build, fix) {
  const orig = window[name]; if (typeof orig !== 'function' || orig.__rf) return false;
  const f = function (el) { const r = orig.apply(this, arguments); try { if (el && !el.querySelector('#' + id)) { if (fix) fix(el); el.append(build()); } } catch (e) { console.error('ratefiles', e); } return r; };
  f.__rf = 1; window[name] = f; return true;
}
function boot() {
  wrap('pPayers', 'rf-tn-tic', ticPanel);
  wrap('pIns', 'rf-tn-tc', tcPanel);
  wrap('pAfford', 'rf-tn-meps', mepsPanel, el => el.querySelectorAll('.devnote p').forEach(p => { p.innerHTML = p.innerHTML.replace(/\s*Employer premiums by year will be added[^.]*\./, ' Employer premiums by year (MEPS-IC) are at the bottom of this tab.'); }));
  try { if (typeof S !== 'undefined' && ['payers', 'ins', 'afford'].indexOf(S.tab) >= 0 && typeof render === 'function') render(); } catch (e) {}
}
boot();
