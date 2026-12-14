/* Rural-urban layer (USDA ERS RUCA 2020, RUCC 2023, UIC 2024), built Dec 14, 2026 from github.com/KingdomandCrown/healthpolicylab
   data/clean/<state>/ by lab/rural/build_rural.py. Load right after pipeline.js. Adds: (1) a rural/urban section to the Medicare
   patient-flow panel, (2) location and patient-mix lines on each hospital's service-area card, (3) RUCA county metrics on the
   County map. Data for this state only. Reference data; feeds no lab calculation. */
(function () {
'use strict';
const R = window.RURAL, PL = window.PIPELINE, C = window.PIPE_CFG || {};
if (!R) return;
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const nf = v => v == null || !isFinite(v) ? '—' : Math.round(v).toLocaleString('en-US');
const p1 = v => v == null || !isFinite(v) ? '—' : (+v).toFixed(1) + '%';
const people = C.people || 'residents', adj = C.adj || R.st;
const CLD = ['RUCA 1-3: metropolitan core, high and low commuting', 'RUCA 4-6: micropolitan (towns of 10,000-49,999)', 'RUCA 7-9: small town (2,500-9,999)', 'RUCA 10: rural (no town of 2,500 or more)'];
const ruc = code => code == null ? null : code <= 3 ? 0 : code <= 6 ? 1 : code <= 9 ? 2 : code === 10 ? 3 : null;
// destinations in fixed order (validated categorical slots 1-4; gray for not coded)
const DEST = [[0, 'Metro hospital in state', '#257de0'], [2, 'Non-metro hospital in state (not a CAH)', '#f47230'], [3, 'Critical access hospital in state', '#00b894'], [4, 'Hospital in another state', '#f2a600'], [5, 'In state, location not coded', '#b5b5b5']];
const SRC = esc(R.src.ruca) + '; ' + esc(R.src.hsa) + ' (Medicare inpatient stays; ZIP and hospital pairs with 10 or fewer stays are hidden, which hides more stays at small rural hospitals)';

const css = `.rr-stack{display:flex;height:18px;border-radius:4px;overflow:hidden;gap:2px;background:transparent}
.rr-stack i{display:block;height:100%}
.rr-row{display:grid;grid-template-columns:minmax(110px,170px) 1fr 70px;gap:8px;align-items:center;font-size:13px;margin:5px 0}
.rr-lg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;margin:4px 0 8px}.rr-lg span{display:inline-flex;align-items:center;gap:5px}.rr-lg i{width:11px;height:11px;border-radius:2px;display:inline-block}
.rr-tip{position:fixed;z-index:9999;pointer-events:none;background:#222;color:#fff;font-size:12px;padding:4px 7px;border-radius:4px;display:none;max-width:260px}`;
const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
let tip = null;
function showTip(e, t) { if (!tip) { tip = document.createElement('div'); tip.className = 'rr-tip'; document.body.appendChild(tip); } tip.textContent = t; tip.style.display = 'block'; tip.style.left = (e.clientX + 12) + 'px'; tip.style.top = (e.clientY + 12) + 'px'; }
function hideTip() { if (tip) tip.style.display = 'none'; }

// ---- 1. rural/urban section of the patient-flow panel
function flowHTML() {
  const y = R.ly, M = R.split[y], sh = (row, j) => { const t = row.reduce((a, b) => a + b, 0); return t ? row[j] / t * 100 : null; };
  const rural = M[3], st7 = M[2], metro = M[0];
  const legend = '<div class="rr-lg">' + DEST.map(d => `<span><i style="background:${d[2]}"></i>${esc(d[1])}</span>`).join('') + '</div>';
  const bars = M.map((row, i) => { const t = row.reduce((a, b) => a + b, 0);
    return `<div class="rr-row"><span>${esc(R.cls[i])} ZIPs</span><span class="rr-stack">${DEST.map(d => { const v = row[d[0]]; return v ? `<i data-tip="${esc(R.cls[i] + ' residents: ' + d[1] + ', ' + nf(v) + ' stays (' + p1(v / t * 100) + ')')}" style="width:${(v / t * 100).toFixed(2)}%;background:${d[2]}"></i>` : ''; }).join('')}</span><span style="text-align:right">${nf(t)}</span></div>`; }).join('');
  const tbl = `<table><thead><tr><th class="l">Residents of</th><th>Stays</th>${DEST.map(d => `<th>${esc(d[1])}</th>`).join('')}</tr></thead><tbody>${M.map((row, i) => `<tr><td class="l">${esc(R.cls[i])}</td><td>${nf(row.reduce((a, b) => a + b, 0))}</td>${DEST.map(d => `<td>${p1(sh(row, d[0]))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  const tt = (j, from) => `<table><thead><tr><th class="l">Year</th>${R.cls.slice(from).map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${R.years.map(yy => `<tr><td class="l">${yy}</td>${R.split[yy].slice(from).map(row => `<td>${p1(sh(row, j))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  const trend = `<p class="pp-note" style="margin:2px 0">Share of each group’s stays out of state</p>${tt(4, 0)}<p class="pp-note" style="margin:8px 0 2px">Share at critical access hospitals</p>${tt(3, 1)}`;
  const zs = `<table><thead><tr><th class="l">ZIP type (25+ visible stays)</th><th>ZIPs</th><th>Median flow HHI</th><th>HHI over 2,500</th><th>10%+ out of state</th></tr></thead><tbody>${R.zstat.map((z, i) => `<tr><td class="l">${esc(R.cls[i])}</td><td>${nf(z[0])}</td><td>${nf(z[1])}</td><td>${p1(z[2])}</td><td>${p1(z[3])}</td></tr>`).join('')}</tbody></table>`;
  const hl = `<table><thead><tr><th class="l">Hospital location (ZIP RUCA)</th><th>Hospitals</th><th>CAHs</th></tr></thead><tbody>${R.hl.map((h, i) => `<tr><td class="l">${i < 4 ? esc(R.cls[i]) : 'Not coded'}</td><td>${nf(h[0])}</td><td>${nf(h[1])}</td></tr>`).join('')}</tbody></table>`;
  return `<h3 style="margin-top:18px">Rural and urban ${esc(people)}: where they are hospitalized, ${y}</h3>
  <p class="pp-note">Each patient ZIP code is tagged with its USDA Rural-Urban Commuting Area (RUCA) code; each in-state hospital with the RUCA code of its own ZIP code.</p>
  <div class="pp-tiles">
   <div class="pp-tile"><b>${p1(sh(rural, 0))}</b><span>of rural-ZIP residents’ visible Medicare stays were at metro hospitals in ${esc(adj)} (${p1(sh(metro, 0))} for metro residents)</span></div>
   <div class="pp-tile"><b>${p1(sh(rural, 3))}</b><span>of rural-ZIP residents’ stays were at critical access hospitals (${p1(sh(st7, 3))} for small-town ZIPs)</span></div>
   <div class="pp-tile"><b>${p1(sh(rural, 4))}</b><span>of rural-ZIP residents’ stays were out of state (${p1(sh(st7, 4))} small town, ${p1(sh(metro, 4))} metro)</span></div>
   <div class="pp-tile"><b>${nf(R.hl[3][0])}</b><span>hospitals with visible stays sit in rural ZIP codes, ${nf(R.hl[3][1])} of them critical access hospitals</span></div>
  </div>
  <h4>Where each group’s Medicare stays went</h4>${legend}<div data-rr="bars">${bars}</div>
  <div class="pp-scroll" style="max-height:none;margin-top:8px">${tbl}</div>
  <div class="pp-two" style="margin-top:12px"><div><h4>Trend by year</h4><div class="pp-scroll" style="max-height:none">${trend}</div></div><div><h4>How concentrated each ZIP type’s choices are</h4><div style="overflow-x:auto">${zs}</div><h4 style="margin-top:10px">Hospitals by location</h4><div style="overflow-x:auto">${hl}</div></div></div>
  <p class="pp-note">${CLD.map(esc).join('. ')}. Sources: ${SRC}. Read the CAH share as a floor.</p>`;
}
function addFlow(el) {
  if (!el || el.querySelector('[data-rr="flow"]')) return;
  const d = document.createElement('div'); d.setAttribute('data-rr', 'flow'); d.innerHTML = flowHTML(); el.appendChild(d);
  d.querySelectorAll('[data-tip]').forEach(n => { n.addEventListener('mousemove', e => showTip(e, n.getAttribute('data-tip'))); n.addEventListener('mouseleave', hideTip); });
}

// ---- 2. hospital card lines
function hospExtra(ccn) {
  const h = R.hosp[ccn]; if (!h) return '';
  const k = ruc(h[1]), v = h[2], t = v ? v.reduce((a, b) => a + b, 0) : 0;
  const mix = t ? `<dt>Stays from metro / micropolitan / small-town / rural ZIPs</dt><dd>${[0, 1, 2, 3].map(i => p1(v[i] / t * 100)).join(' / ')}</dd><dt>Stays from out-of-state residents</dt><dd>${p1(v[4] / t * 100)}</dd>` : '';
  return `<div data-rr="hosp"><h4>Rural or urban (USDA RUCA 2020)</h4><dl><dt>Hospital ZIP code</dt><dd>${esc(h[0] || '—')}</dd><dt>RUCA code of that ZIP</dt><dd>${h[1] == null ? '—' : h[1] + ' · ' + esc(R.cls[k] || '')}</dd>${mix}</dl><p class="pp-note">Patient mix uses visible ${esc(R.ly)} Medicare stays, each patient ZIP tagged by RUCA. ${esc(R.src.ruca)}.</p></div>`;
}

// ---- 3. County map metrics
const G = 'USDA rural-urban codes (data pipeline)';
const MET = [
  {k: 'rr_nonmetro', label: 'Residents in non-metro census tracts (RUCA 4-10)', i: 7, unit: 'percent'},
  {k: 'rr_rural', label: 'Residents in rural census tracts (RUCA 10)', i: 3, unit: 'percent'},
  {k: 'rr_smallrural', label: 'Residents in small-town or rural tracts (RUCA 7-10)', i: 'sr', unit: 'percent'}];
function augment(d) {
  if (!d || !d.rows || d._rr) return d; d._rr = 1;
  if (Array.isArray(d.groups) && !d.groups.includes(G)) d.groups.push(G);
  MET.forEach(m => d.metrics.push({k: m.k, label: m.label, group: G, unit: m.unit, hi: 'neutral', src: R.src.ruca + ', census tracts weighted by 2020 population; lab data pipeline'}));
  Object.entries(d.rows).forEach(([f, r]) => { const c = R.county[f]; if (!c || !r.v) return;
    r.v.rr_nonmetro = c[6] ? c[7] / c[6] : null; r.v.rr_rural = c[3] == null ? null : c[3] / 100; r.v.rr_smallrural = c[2] == null ? null : (c[2] + c[3]) / 100;
    if (Array.isArray(r.det)) r.det.push([G, [['Rural-Urban Continuum Code 2023', c[4] == null ? '—' : String(c[4])], ['Urban Influence Code 2024', c[5] == null ? '—' : String(c[5])],
      ['Residents in metro tracts (RUCA 1-3)', p1(c[0])], ['Micropolitan tracts (RUCA 4-6)', p1(c[1])], ['Small-town tracts (RUCA 7-9)', p1(c[2])], ['Rural tracts (RUCA 10)', p1(c[3])]]]);
  });
  return d;
}
(function () {
  const of = window.fetch; if (!of || of._rr) return;
  const wf = function (u) {
    const p = of.apply(this, arguments), url = typeof u === 'string' ? u : (u && u.url) || '';
    if (!/(^|\/)county\.json(\?|$)/.test(url)) return p;
    return p.then(r => r && r.ok ? r.json().then(d => { const j = augment(d); return {ok: true, status: r.status || 200, statusText: r.statusText || 'OK', headers: r.headers, json: () => Promise.resolve(j), text: () => Promise.resolve(JSON.stringify(j))}; }) : r);
  };
  wf._rr = 1; wf._pp = of._pp; window.fetch = wf;
})();

// ---- hooks on the pipeline layer (it calls PIPELINE.renderFlow / hospHTML by property, so wrapping here is enough)
if (PL) {
  const rf = PL.renderFlow; PL.renderFlow = function (el) { const r = rf.apply(this, arguments); try { addFlow(el); } catch (e) { if (window.console) console.warn('rural', e); } return r; };
  const hh = PL.hospHTML; PL.hospHTML = function (ccn) { let s = hh.apply(this, arguments); try { const x = hospExtra(ccn); if (x) s = s ? s.replace(/<\/div><\/div>$/, x + '</div></div>') : `<div class="pp"><div class="pp-two">${x}</div></div>`; } catch (e) {} return s; };
  document.querySelectorAll('#pipe-flow').forEach(addFlow);
}
window.RURAL_LAYER = {augment, hospExtra, flowHTML};
})();
