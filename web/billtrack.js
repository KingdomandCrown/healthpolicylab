/* Bill tracker view: federal bills (Congress.gov), state bills (the state legislature's own feed, where the
   environment can reach it), and federal rules (Federal Register, with GovInfo PDFs).
   Data: window.BILLDATA, window.STATEBILLDATA, and window.RULEDATA from bills_data.js, built by
   scripts/fetch_congress_bills.py, fetch_ks_legislature.py, fetch_federal_rules.py + scripts/build_bill_tracker.py.
   Generic code: the state, its delegation, and the lever-to-tab map come from the data file.
   Exposes window.renderBillTracker(el), plus window.renderBillsLab() and window.pBills(el) hooks. */
(function () {
'use strict';
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const fmtD = d => { if (!d) return '—'; const t = new Date(d + 'T12:00:00'); return isNaN(t) ? d : t.toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric'}); };
const daysAgo = d => d ? Math.round((Date.now() - new Date(d + 'T12:00:00')) / 864e5) : 1e9;
// Stage groups (ordinal, one blue hue; validated light and dark)
const GROUPS = [
  {k: 'intro', n: 'Introduced or in committee', test: i => i <= 1},
  {k: 'rep', n: 'Reported from committee', test: i => i === 2},
  {k: 'pass', n: 'Passed one or both chambers', test: i => i >= 3 && i <= 5},
  {k: 'law', n: 'Became law', test: i => i === 6}
];
const grpOf = i => GROUPS.findIndex(g => g.test(i));
const CSS = `
.bt{--bt0:#84b9f3;--bt1:#338ced;--bt2:#1b64be;--bt3:#0e3d7e;--btl:var(--line,#d8deea);--btm:var(--mut,#55627b);font-variant-numeric:tabular-nums}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .bt{--bt0:#1757ac;--bt1:#257de0;--bt2:#6aabf1;--bt3:#b6d5f8}}
:root[data-theme="dark"] .bt{--bt0:#1757ac;--bt1:#257de0;--bt2:#6aabf1;--bt3:#b6d5f8}
.bt .bt-lede{max-width:80ch;line-height:1.5;margin:4px 0 12px}
.bt .bt-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:0 0 14px}
.bt .bt-card{border:1px solid var(--btl);border-radius:10px;padding:10px 12px;background:var(--card,transparent)}
.bt .bt-card b{display:block;font-size:26px;line-height:1.15;margin:2px 0}.bt .bt-card span{font-size:12.5px;color:var(--btm)}
.bt h3{margin:16px 0 6px;font-size:16px}
.bt .bt-chart{display:grid;grid-template-columns:minmax(150px,240px) 1fr 44px;gap:4px 10px;align-items:center;font-size:13px;margin:4px 0 6px}
.bt .bt-chart button.lv{all:unset;cursor:pointer;text-align:right;padding:2px 0;border-radius:4px}
.bt .bt-chart button.lv:hover,.bt .bt-chart button.lv.on{text-decoration:underline;font-weight:600}
.bt .bt-bar{display:flex;gap:2px;height:14px;cursor:pointer}.bt .bt-bar i{display:block;height:100%;min-width:3px}
.bt .bt-bar i:last-child{border-radius:0 4px 4px 0}
.bt .bt-leg{display:flex;flex-wrap:wrap;gap:14px;font-size:12.5px;color:var(--btm);margin:6px 0 10px}
.bt .bt-leg i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-2px}
.bt .g0{background:var(--bt0)}.bt .g1{background:var(--bt1)}.bt .g2{background:var(--bt2)}.bt .g3{background:var(--bt3)}
.bt .bt-ctl{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:end;margin:8px 0 10px;font-size:13px}
.bt .bt-ctl label{display:grid;gap:3px}.bt .bt-ctl label.ck{display:flex;gap:6px;align-items:center}
.bt .bt-ctl select,.bt .bt-ctl input[type=search]{font:inherit;padding:4px 6px;border:1px solid var(--btl);border-radius:6px;background:var(--card,transparent);color:inherit;min-width:160px}
.bt .bt-tw{overflow-x:auto}.bt table{border-collapse:collapse;width:100%;font-size:13px}
.bt th,.bt td{border-bottom:1px solid var(--btl);padding:6px 8px;text-align:left;vertical-align:top}
.bt th{font-size:12px;color:var(--btm);font-weight:600;white-space:nowrap}
.bt td.t{min-width:260px;max-width:520px}.bt td.a{min-width:220px;max-width:380px}.bt td.n{white-space:nowrap}
.bt details summary{cursor:pointer;color:var(--btm);font-size:12px;margin-top:3px}.bt details p{margin:4px 0;font-size:12.5px;line-height:1.45}
.bt td.lv{min-width:200px;max-width:240px}
.bt .chip{display:inline-block;text-align:left;line-height:1.3;border:1px solid var(--btl);border-radius:10px;padding:2px 8px;margin:2px 4px 2px 0;font-size:12px;cursor:pointer;background:transparent;color:inherit;font-family:inherit}
.bt .chip:hover{border-color:currentColor}
.bt .stg{display:flex;gap:2px;margin:3px 0 2px}.bt .stg i{width:12px;height:6px;border-radius:2px;background:var(--btl)}
.bt .stg i.on{background:var(--bt2)}
.bt .pin{font-size:11px;font-weight:700;letter-spacing:.03em;text-transform:uppercase;color:var(--btm)}
.bt .home{font-weight:600}.bt .mut{color:var(--btm);font-size:12px}
.bt .bt-tip{position:fixed;pointer-events:none;z-index:50;background:var(--card,#fff);color:inherit;border:1px solid var(--btl);border-radius:8px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);max-width:260px}
.bt .bt-src{font-size:12px;color:var(--btm);line-height:1.5;max-width:100ch}
`;
const ST = {lev: '', grp: '', home: false, moving: false, q: '', sort: 'stage', n: 60, mode: 'fed'};
const SS = {lev: '', grp: '', out: '', q: '', sort: 'stage', n: 60};
const RS = {top: '', type: '', q: '', open: false, n: 40};
const CSS2 = `
.bt .bt-mode{display:flex;flex-wrap:wrap;gap:6px;margin:2px 0 12px}
.bt .bt-mode button{font:inherit;font-size:13px;border:1px solid var(--btl);background:transparent;color:inherit;border-radius:16px;padding:5px 12px;cursor:pointer}
.bt .bt-mode button.on{background:var(--bt2);border-color:var(--bt2);color:#fff;font-weight:600}
.bt .oc{display:inline-block;font-size:11px;font-weight:700;border-radius:8px;padding:1px 7px;border:1px solid var(--btl)}
.bt .oc.law{background:var(--bt2);color:#fff;border-color:var(--bt2)}.bt .oc.veto{border-color:currentColor}
`;
function modeBar() {
  const S = window.STATEBILLDATA, R = window.RULEDATA, D = window.BILLDATA;
  const b = [['fed', 'Federal bills' + (D ? ' (' + D.bills.length + ')' : '')]];
  if (S) b.push(['state', (S.state_name || 'State') + ' Legislature' + (S.bills ? ' (' + S.bills.length + ')' : '')]);
  if (R) b.push(['rules', 'Federal rules (' + R.rules.length + ')']);
  if (b.length < 2) return '';
  return '<div class="bt-mode" role="tablist">' + b.map(x => `<button type="button" role="tab" data-mode="${x[0]}" class="${ST.mode === x[0] ? 'on' : ''}" aria-selected="${ST.mode === x[0]}">${esc(x[1])}</button>`).join('') + '</div>';
}
function bindMode(root) {
  root.querySelectorAll('[data-mode]').forEach(x => x.addEventListener('click', () => { ST.mode = x.dataset.mode; render(root); }));
}
function tipBind(root) {
  const tip = root.querySelector('.bt-tip'); if (!tip) return;
  root.querySelectorAll('[data-tip]').forEach(x => {
    x.addEventListener('mousemove', e => { tip.hidden = false; tip.textContent = x.dataset.tip; tip.style.left = (e.clientX + 12) + 'px'; tip.style.top = (e.clientY + 12) + 'px'; });
    x.addEventListener('mouseleave', () => { tip.hidden = true; });
  });
}

function renderState(root) {
  const S = window.STATEBILLDATA;
  let h = '<div class="bt">' + modeBar();
  if (!S.bills) { root.innerHTML = h + `<p class="bt-lede">${esc(S.note || 'No state bill feed is available for this lab yet.')}</p></div>`; bindMode(root); return; }
  const L = S.levers, B = S.bills;
  const rows = B.filter(b => (!SS.lev || b.levers.includes(SS.lev)) && (SS.grp === '' || grpOf(b.stage_index) === +SS.grp) && (!SS.out || b.outcome === SS.out) &&
    (!SS.q || (b.bill + ' ' + b.title + ' ' + b.long_title + ' ' + b.sponsor + ' ' + b.committees).toLowerCase().includes(SS.q.toLowerCase())));
  const sorters = {
    stage: (a, b) => (b.stage_index - a.stage_index) || (b.latest_action_date > a.latest_action_date ? 1 : -1),
    recent: (a, b) => (b.latest_action_date > a.latest_action_date ? 1 : b.latest_action_date < a.latest_action_date ? -1 : 0),
    bill: (a, b) => a.billno.localeCompare(b.billno, 'en', {numeric: true})
  };
  rows.sort(sorters[SS.sort]);
  const cnt = k => B.filter(b => b.outcome === k).length;
  h += `<p class="bt-lede">Health bills in the ${esc(S.session_label)}, pulled from the Legislature’s own bill status feed on ${fmtD(S.generated.slice(0, 10))}. A bill counts as health if it went to a health or insurance committee or its title names a health topic. Each bill is tagged with the same levers as the federal list, plus state-only levers, and links to the tab that models its lever where one exists.</p>`;
  h += '<div class="bt-cards">' +
    `<div class="bt-card"><span>Health bills</span><b>${B.length}</b><span>House and Senate bills, resolutions excluded</span></div>` +
    `<div class="bt-card"><span>Enacted</span><b>${cnt('Enacted') + cnt('Enacted (veto overridden)')}</b><span>${cnt('Enacted (veto overridden)')} over a veto</span></div>` +
    `<div class="bt-card"><span>Vetoed and sustained</span><b>${cnt('Vetoed')}</b><span>reached the Governor, not law</span></div>` +
    `<div class="bt-card"><span>Died or pending</span><b>${cnt('Died') + cnt('Pending')}</b><span>${cnt('Pending')} still listed as pending</span></div></div>`;
  const levKeys = Object.keys(L).map(k => ({k, list: B.filter(b => b.levers.includes(k))})).filter(x => x.list.length).sort((a, b) => (a.k === 'other') - (b.k === 'other') || b.list.length - a.list.length);
  const mx = Math.max(1, ...levKeys.map(x => x.list.length));
  h += '<h3>State health bills by lever and how far they moved</h3><div class="bt-leg">' + GROUPS.map((g, i) => `<span><i class="g${i}"></i>${g.n}</span>`).join('') + '</div><div class="bt-chart">';
  levKeys.forEach(x => {
    const c = GROUPS.map(g => x.list.filter(b => g.test(b.stage_index)).length);
    h += `<button type="button" class="lv${SS.lev === x.k ? ' on' : ''}" data-slev="${x.k}">${esc(L[x.k].label)}</button><div class="bt-bar" data-slev="${x.k}">` +
      c.map((n, i) => n ? `<i class="g${i}" style="width:${(n / mx * 100).toFixed(2)}%" data-tip="${esc(L[x.k].label)}: ${n} ${GROUPS[i].n.toLowerCase()}"></i>` : '').join('') + `</div><div>${x.list.length}</div>`;
  });
  h += '</div>';
  const outs = [...new Set(B.map(b => b.outcome))];
  h += '<div class="bt-ctl">' +
    `<label>Lever<select data-s="lev"><option value="">All levers</option>${levKeys.map(x => `<option value="${x.k}"${SS.lev === x.k ? ' selected' : ''}>${esc(L[x.k].label)}</option>`).join('')}</select></label>` +
    `<label>Stage<select data-s="grp"><option value="">Any stage</option>${GROUPS.map((g, i) => `<option value="${i}"${SS.grp === String(i) ? ' selected' : ''}>${g.n}</option>`).join('')}</select></label>` +
    `<label>Outcome<select data-s="out"><option value="">Any outcome</option>${outs.map(o => `<option${SS.out === o ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select></label>` +
    `<label>Sort<select data-s="sort">${[['stage', 'Furthest along first'], ['recent', 'Latest action first'], ['bill', 'Bill number']].map(o => `<option value="${o[0]}"${SS.sort === o[0] ? ' selected' : ''}>${o[1]}</option>`).join('')}</select></label>` +
    `<label>Search<input type="search" data-s="q" value="${esc(SS.q)}" placeholder="Bill, title, sponsor, committee"></label></div>`;
  const show = rows.slice(0, SS.n);
  h += `<p class="mut">${rows.length} of ${B.length} bills shown${rows.length > SS.n ? `, first ${SS.n}` : ''}.</p>`;
  h += '<div class="bt-tw"><table><thead><tr><th>Bill</th><th>Title</th><th>Lab levers</th><th>Stage and outcome</th><th>Last action</th><th>Sponsor</th><th>Committees</th></tr></thead><tbody>';
  show.forEach(b => {
    const chips = b.levers.filter(l => L[l]).map(l => L[l].tab ? `<button type="button" class="chip" data-go="${esc(L[l].tab)}" title="Open ${esc(L[l].tab_label)}">${esc(L[l].label)}</button>` : `<span class="chip">${esc(L[l].label)}</span>`).join('');
    const dots = [1, 2, 3, 4, 6].map(i => `<i class="${b.stage_index >= i ? 'on' : ''}"></i>`).join('');
    const oc = /^Enacted/.test(b.outcome) ? 'law' : b.outcome === 'Vetoed' ? 'veto' : '';
    h += `<tr><td class="n"><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.bill)}</a><div class="mut">Introduced ${fmtD(b.introduced)}</div></td>` +
      `<td class="t">${esc(b.title)}${b.long_title ? `<details><summary>Full title</summary><p>${esc(b.long_title)}</p></details>` : ''}</td><td class="lv">${chips}</td>` +
      `<td class="n">${esc(b.stage)}<div class="stg" aria-hidden="true">${dots}</div><span class="oc ${oc}">${esc(b.outcome)}</span></td>` +
      `<td class="a"><b>${fmtD(b.latest_action_date)}</b>${b.latest_chamber ? ` <span class="mut">${esc(b.latest_chamber)}</span>` : ''}<div>${esc(b.latest_action.length > 150 ? b.latest_action.slice(0, 145).replace(/\s\S*$/, '') + '…' : b.latest_action)}</div></td>` +
      `<td>${esc(b.sponsor.split('; ').slice(0, 3).join('; '))}${b.sponsor.split('; ').length > 3 ? ` <span class="mut">+${b.sponsor.split('; ').length - 3}</span>` : ''}</td><td class="mut">${esc(b.committees)}</td></tr>`;
  });
  h += '</tbody></table></div>';
  if (rows.length > SS.n) h += `<p><button type="button" class="chip" data-smore="1">Show ${Math.min(60, rows.length - SS.n)} more</button></p>`;
  h += `<p class="bt-src"><b>Source and method.</b> ${esc(S.source)}, ${esc(S.session_label)}, pulled ${esc(S.generated)}. Stage is the furthest step in each bill’s action history (committee report, final action in each chamber, presentment, signature). Outcome is the Legislature’s own status. Lever tags come from keyword rules on each bill’s short title, so treat them as a guide. Script: scripts/fetch_ks_legislature.py in the healthpolicylab repository.</p>`;
  h += '<div class="bt-tip" hidden></div></div>';
  root.innerHTML = h; bindMode(root); tipBind(root);
  const rr = () => render(root);
  root.querySelectorAll('[data-slev]').forEach(x => x.addEventListener('click', () => { SS.lev = SS.lev === x.dataset.slev ? '' : x.dataset.slev; SS.n = 60; rr(); }));
  root.querySelectorAll('.bt-ctl [data-s]').forEach(x => x.addEventListener('change', () => { SS[x.dataset.s] = x.value; SS.n = 60; rr(); }));
  root.querySelectorAll('[data-go]').forEach(x => x.addEventListener('click', e => { e.stopPropagation(); goLab(x.dataset.go); }));
  const more = root.querySelector('[data-smore]'); if (more) more.addEventListener('click', () => { SS.n += 60; rr(); });
}

function renderRules(root) {
  const R = window.RULEDATA, T = R.topics, today = new Date().toISOString().slice(0, 10);
  const open = r => r.comments_close_on && r.comments_close_on >= today;
  const rows = R.rules.filter(r => (!RS.top || r.topics.includes(RS.top)) && (!RS.type || r.type === RS.type) && (!RS.open || open(r)) &&
    (!RS.q || (r.title + ' ' + r.abstract + ' ' + r.agencies + ' ' + r.docket + ' ' + r.citation).toLowerCase().includes(RS.q.toLowerCase())));
  const fin = R.rules.filter(r => r.type === 'Final rule').length, pro = R.rules.filter(r => r.type === 'Proposed rule').length;
  const yr = R.rules.filter(r => r.publication_date >= new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10)).length;
  let h = '<div class="bt">' + modeBar();
  h += `<p class="bt-lede">Final and proposed federal rules since ${fmtD(R.since)} that touch rural hospitals, price transparency, the No Surprises Act, the ACA marketplace, 340B, site-neutral and outpatient payment, and Medicaid financing. Pulled from the Federal Register on ${fmtD(R.generated.slice(0, 10))}; each rule links to its Federal Register page and its official PDF on GovInfo.</p>`;
  h += '<div class="bt-cards">' +
    `<div class="bt-card"><span>Rules tracked</span><b>${R.rules.length}</b><span>${fin} final, ${pro} proposed, ${R.rules.length - fin - pro} notices</span></div>` +
    `<div class="bt-card"><span>Published in the last year</span><b>${yr}</b><span>since ${fmtD(new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10))}</span></div>` +
    `<div class="bt-card"><span>Open for comment</span><b>${R.rules.filter(open).length}</b><span>comment deadline today or later</span></div>` +
    `<div class="bt-card"><span>Significant rules</span><b>${R.rules.filter(r => r.significant).length}</b><span>flagged significant under E.O. 12866</span></div></div>`;
  const tk = Object.keys(T).map(k => ({k, list: R.rules.filter(r => r.topics.includes(k))})).sort((a, b) => b.list.length - a.list.length);
  const mx = Math.max(1, ...tk.map(x => x.list.length)), TY = ['Final rule', 'Proposed rule', 'Notice'];
  h += '<h3>Rules by topic</h3><div class="bt-leg">' + TY.map((t, i) => `<span><i class="g${3 - i}"></i>${t}</span>`).join('') + '</div><div class="bt-chart">';
  tk.forEach(x => {
    h += `<button type="button" class="lv${RS.top === x.k ? ' on' : ''}" data-rtop="${x.k}">${esc(T[x.k].label)}</button><div class="bt-bar" data-rtop="${x.k}">` +
      TY.map((t, i) => { const n = x.list.filter(r => r.type === t).length; return n ? `<i class="g${3 - i}" style="width:${(n / mx * 100).toFixed(2)}%" data-tip="${esc(T[x.k].label)}: ${n} ${t.toLowerCase()}${n > 1 ? 's' : ''}"></i>` : ''; }).join('') + `</div><div>${x.list.length}</div>`;
  });
  h += '</div><p class="mut">A rule can touch more than one topic. Click a topic to filter.</p>';
  h += '<div class="bt-ctl">' +
    `<label>Topic<select data-r="top"><option value="">All topics</option>${tk.map(x => `<option value="${x.k}"${RS.top === x.k ? ' selected' : ''}>${esc(T[x.k].label)}</option>`).join('')}</select></label>` +
    `<label>Type<select data-r="type"><option value="">Any type</option>${TY.map(t => `<option${RS.type === t ? ' selected' : ''}>${t}</option>`).join('')}</select></label>` +
    `<label>Search<input type="search" data-r="q" value="${esc(RS.q)}" placeholder="Title, agency, docket"></label>` +
    `<label class="ck"><input type="checkbox" data-r="open"${RS.open ? ' checked' : ''}>Open for comment</label></div>`;
  const show = rows.slice(0, RS.n);
  h += `<p class="mut">${rows.length} of ${R.rules.length} shown${rows.length > RS.n ? `, first ${RS.n}` : ''}, newest first.</p>`;
  h += '<div class="bt-tw"><table><thead><tr><th>Published</th><th>Rule</th><th>Topics</th><th>Type</th><th>Effective or comments due</th><th>Agency</th><th>Documents</th></tr></thead><tbody>';
  show.forEach(r => {
    const chips = r.topics.filter(t => T[t]).map(t => `<button type="button" class="chip" data-go="${esc(T[t].tab)}" title="Open ${esc(T[t].tab_label)}">${esc(T[t].label)}</button>`).join('');
    h += `<tr><td class="n">${fmtD(r.publication_date)}${r.significant ? '<div class="pin">Significant</div>' : ''}</td>` +
      `<td class="t">${esc(r.title)}${r.abstract ? `<details><summary>Summary</summary><p>${esc(r.abstract)}</p></details>` : ''}</td><td class="lv">${chips}</td>` +
      `<td class="n">${esc(r.type)}${r.action && r.action !== r.type ? `<div class="mut">${esc(r.action.length > 60 ? r.action.slice(0, 57) + '…' : r.action)}</div>` : ''}</td>` +
      `<td class="n">${r.effective_on ? 'Effective ' + fmtD(r.effective_on) : ''}${r.comments_close_on ? `<div class="${open(r) ? 'home' : 'mut'}">Comments ${open(r) ? 'due' : 'closed'} ${fmtD(r.comments_close_on)}</div>` : ''}</td>` +
      `<td class="mut">${esc(r.agencies)}</td>` +
      `<td class="n"><a href="${esc(r.url)}" target="_blank" rel="noopener">Federal Register</a>${r.govinfo_pdf ? `<div><a href="${esc(r.govinfo_pdf)}" target="_blank" rel="noopener">GovInfo PDF</a></div>` : ''}<div class="mut">${esc(r.citation)}</div></td></tr>`;
  });
  h += '</tbody></table></div>';
  if (rows.length > RS.n) h += `<p><button type="button" class="chip" data-rmore="1">Show ${Math.min(40, rows.length - RS.n)} more</button></p>`;
  h += `<p class="bt-src"><b>Source and method.</b> ${esc(R.source)}, pulled ${esc(R.generated)}. Full-text searches of CMS, HHS, HRSA, IRS, Labor (EBSA), and OPM documents for each topic, kept when the title or summary names the topic; 340B includes HRSA program notices. Script: scripts/fetch_federal_rules.py in the healthpolicylab repository.</p>`;
  h += '<div class="bt-tip" hidden></div></div>';
  root.innerHTML = h; bindMode(root); tipBind(root);
  const rr = () => render(root);
  root.querySelectorAll('[data-rtop]').forEach(x => x.addEventListener('click', () => { RS.top = RS.top === x.dataset.rtop ? '' : x.dataset.rtop; RS.n = 40; rr(); }));
  root.querySelectorAll('.bt-ctl [data-r]').forEach(x => x.addEventListener('change', () => { RS[x.dataset.r] = x.type === 'checkbox' ? x.checked : x.value; RS.n = 40; rr(); }));
  root.querySelectorAll('[data-go]').forEach(x => x.addEventListener('click', e => { e.stopPropagation(); goLab(x.dataset.go); }));
  const more = root.querySelector('[data-rmore]'); if (more) more.addEventListener('click', () => { RS.n += 40; rr(); });
}

function goLab(tab) {
  if (typeof window.goTab === 'function') return window.goTab(tab);
  if (typeof window.go === 'function') return window.go(tab);
  if (typeof go === 'function') return go(tab); // eslint-disable-line no-undef
}

function render(root) {
  const D = window.BILLDATA;
  if (!root) return;
  if (!D) { root.innerHTML = '<div class="card">The bill data did not load.</div>'; return; }
  if (!document.getElementById('bt-css')) { const s = document.createElement('style'); s.id = 'bt-css'; s.textContent = CSS + CSS2; document.head.append(s); }
  if (ST.mode === 'state' && window.STATEBILLDATA) return renderState(root);
  if (ST.mode === 'rules' && window.RULEDATA) return renderRules(root);
  const L = D.levers, B = D.bills, st = D.state, stN = D.state_name;
  const moving = b => daysAgo(b.latest_action_date) <= 30;
  const homeOf = b => b.home_sponsor || b.home_cosponsors > 0;
  const rows = B.filter(b => (!ST.lev || b.levers.includes(ST.lev)) && (ST.grp === '' || grpOf(b.stage_index) === +ST.grp) &&
    (!ST.home || homeOf(b)) && (!ST.moving || moving(b)) &&
    (!ST.q || (b.bill + ' ' + b.title + ' ' + b.sponsor + ' ' + b.summary + ' ' + b.note).toLowerCase().includes(ST.q.toLowerCase())));
  const sorters = {
    stage: (a, b) => (b.pinned - a.pinned) || (b.stage_index - a.stage_index) || (b.latest_action_date > a.latest_action_date ? 1 : -1),
    recent: (a, b) => (b.latest_action_date > a.latest_action_date ? 1 : b.latest_action_date < a.latest_action_date ? -1 : 0),
    cos: (a, b) => b.cosponsors - a.cosponsors,
    home: (a, b) => ((b.home_sponsor ? 100 : 0) + b.home_cosponsors) - ((a.home_sponsor ? 100 : 0) + a.home_cosponsors)
  };
  rows.sort(sorters[ST.sort]);
  const passed = B.filter(b => b.stage_index >= 3 && b.stage_index < 6).length, laws = B.filter(b => b.stage_index === 6).length;
  const mv = B.filter(moving).length, hm = B.filter(homeOf).length, hs = B.filter(b => b.home_sponsor).length;

  let h = '<div class="bt">' + modeBar();
  h += `<p class="bt-lede">Federal bills in the ${D.congress}th Congress that would move one of this lab’s levers, pulled from Congress.gov on ${fmtD(D.generated.slice(0, 10))}. Each bill links to the tab that models its lever. The ${esc(stN)} columns count the state’s own members of Congress who sponsor or cosponsor it.</p>`;
  h += '<div class="bt-cards">' +
    `<div class="bt-card"><span>Bills tracked</span><b>${B.length}</b><span>across ${Object.keys(L).length} levers</span></div>` +
    `<div class="bt-card"><span>Moving now</span><b>${mv}</b><span>an action in the last 30 days</span></div>` +
    `<div class="bt-card"><span>Passed a chamber</span><b>${passed}</b><span>not yet law; ${laws} enacted ${laws === 1 ? 'law' : 'laws'} tracked as baseline</span></div>` +
    `<div class="bt-card"><span>${esc(stN)} delegation on board</span><b>${hm}</b><span>${hs} sponsored by a ${esc(st)} member</span></div></div>`;

  // Lever chart: bills per lever, stacked by stage group
  const levKeys = Object.keys(L).map(k => ({k, list: B.filter(b => b.levers.includes(k))})).filter(x => x.list.length).sort((a, b) => b.list.length - a.list.length);
  const mx = Math.max(1, ...levKeys.map(x => x.list.length));
  h += '<h3>Bills by lever and how far they have moved</h3><div class="bt-leg">' + GROUPS.map((g, i) => `<span><i class="g${i}"></i>${g.n}</span>`).join('') + '</div>';
  h += '<div class="bt-chart" role="table" aria-label="Bills by lever and stage">';
  levKeys.forEach(x => {
    const cnt = GROUPS.map(g => x.list.filter(b => g.test(b.stage_index)).length);
    h += `<button type="button" class="lv${ST.lev === x.k ? ' on' : ''}" data-lev="${x.k}" role="rowheader">${esc(L[x.k].label)}</button>`;
    h += `<div class="bt-bar" data-lev="${x.k}" role="cell">` + cnt.map((c, i) => c ? `<i class="g${i}" style="width:${(c / mx * 100).toFixed(2)}%" data-tip="${esc(L[x.k].label)}: ${c} ${GROUPS[i].n.toLowerCase()}"></i>` : '').join('') + '</div>';
    h += `<div role="cell">${x.list.length}</div>`;
  });
  h += '</div><p class="mut">Click a lever to filter the table. A bill can touch more than one lever, so the bars add up to more than the bill count.</p>';

  // Controls
  h += '<div class="bt-ctl">' +
    `<label>Lever<select data-k="lev"><option value="">All levers</option>${levKeys.map(x => `<option value="${x.k}"${ST.lev === x.k ? ' selected' : ''}>${esc(L[x.k].label)}</option>`).join('')}</select></label>` +
    `<label>Stage<select data-k="grp"><option value="">Any stage</option>${GROUPS.map((g, i) => `<option value="${i}"${ST.grp === String(i) ? ' selected' : ''}>${g.n}</option>`).join('')}</select></label>` +
    `<label>Sort<select data-k="sort">${[['stage', 'Furthest along first'], ['recent', 'Latest action first'], ['cos', 'Most cosponsors'], ['home', stN + ' delegation support']].map(o => `<option value="${o[0]}"${ST.sort === o[0] ? ' selected' : ''}>${esc(o[1])}</option>`).join('')}</select></label>` +
    `<label>Search<input type="search" data-k="q" value="${esc(ST.q)}" placeholder="Bill, title, sponsor"></label>` +
    `<label class="ck"><input type="checkbox" data-k="moving"${ST.moving ? ' checked' : ''}>Moving in the last 30 days</label>` +
    `<label class="ck"><input type="checkbox" data-k="home"${ST.home ? ' checked' : ''}>${esc(stN)} delegation sponsors or cosponsors</label></div>`;

  // Table
  const show = rows.slice(0, ST.n);
  h += `<p class="mut">${rows.length} of ${B.length} bills shown${rows.length > ST.n ? `, first ${ST.n}` : ''}.</p>`;
  h += '<div class="bt-tw"><table><thead><tr><th>Bill</th><th>Title and summary</th><th>Lab levers</th><th>Stage</th><th>Last action</th><th>Sponsor</th><th>Cosponsors (D / R)</th><th>' + esc(st) + ' delegation</th></tr></thead><tbody>';
  show.forEach(b => {
    const chips = b.levers.filter(l => L[l]).map(l => `<button type="button" class="chip" data-go="${esc(L[l].tab)}" title="Open ${esc(L[l].tab_label)}">${esc(L[l].label)}</button>`).join('');
    const dots = [1, 2, 3, 4, 6].map(i => `<i class="${b.stage_index >= i ? 'on' : ''}"></i>`).join('');
    const home = b.home_sponsor ? `<span class="home">Sponsor</span>${b.home_cosponsors ? `, +${b.home_cosponsors}` : ''}` : (b.home_cosponsors ? `<span class="home">${b.home_cosponsors} cosponsor${b.home_cosponsors > 1 ? 's' : ''}</span>` : '<span class="mut">None</span>');
    h += `<tr><td class="n">${b.pinned ? '<div class="pin">Watch list</div>' : ''}<a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.bill)}</a><div class="mut">Introduced ${fmtD(b.introduced)}</div></td>` +
      `<td class="t">${esc(b.title)}${b.note ? `<div class="mut">${esc(b.note)}</div>` : ''}${b.summary ? `<details><summary>CRS summary</summary><p>${esc(b.summary)}</p></details>` : ''}</td>` +
      `<td class="lv">${chips}</td>` +
      `<td class="n">${esc(b.stage)}<div class="stg" aria-hidden="true">${dots}</div>${b.stage_date && b.stage_index > 1 ? `<div class="mut">${fmtD(b.stage_date)}</div>` : ''}</td>` +
      `<td class="a"><b>${fmtD(b.latest_action_date)}</b>${moving(b) ? ' <span class="pin">new</span>' : ''}<div title="${esc(b.latest_action)}">${esc(b.latest_action.length > 170 ? b.latest_action.slice(0, 165).replace(/\s\S*$/, '') + '…' : b.latest_action)}</div></td>` +
      `<td class="n">${esc(b.sponsor.replace(/^(Rep\.|Sen\.)\s*/, '$1 '))}</td>` +
      `<td class="n">${b.cosponsors} (${b.cosponsors_d} / ${b.cosponsors_r})</td>` +
      `<td>${home}${b.home_members ? `<div class="mut">${esc(b.home_members)}</div>` : ''}</td></tr>`;
  });
  h += '</tbody></table></div>';
  if (rows.length > ST.n) h += `<p><button type="button" class="chip" data-more="1">Show ${Math.min(60, rows.length - ST.n)} more</button></p>`;
  h += `<p class="bt-src"><b>Source and method.</b> ${esc(D.source)}, pulled ${esc(D.generated)}. The pipeline lists every House and Senate bill in the ${D.congress}th Congress, keeps those whose titles match a lever’s keywords (plus a pinned watch list), and drops matches outside health, tax, and related policy areas. Stage is the furthest step in each bill’s action history. Summaries are the Congressional Research Service’s latest, where one exists. Keyword matching can miss bills with unusual titles and can catch bills that touch a lever only lightly; treat the list as a starting point. Script: scripts/fetch_congress_bills.py in the healthpolicylab repository.</p>`;
  h += '<div class="bt-tip" hidden></div></div>';
  root.innerHTML = h;
  bindMode(root);

  const rr = () => render(root);
  root.querySelectorAll('[data-lev]').forEach(x => x.addEventListener('click', () => { ST.lev = ST.lev === x.dataset.lev ? '' : x.dataset.lev; ST.n = 60; rr(); }));
  root.querySelectorAll('.bt-ctl [data-k]').forEach(x => {
    const k = x.dataset.k;
    if (x.type === 'checkbox') x.addEventListener('change', () => { ST[k] = x.checked; rr(); });
    else if (x.type === 'search') x.addEventListener('change', () => { ST.q = x.value; rr(); });
    else x.addEventListener('change', () => { ST[k] = x.value; ST.n = 60; rr(); });
  });
  root.querySelectorAll('[data-go]').forEach(x => x.addEventListener('click', e => { e.stopPropagation(); goLab(x.dataset.go); }));
  const more = root.querySelector('[data-more]'); if (more) more.addEventListener('click', () => { ST.n += 60; rr(); });
  const tip = root.querySelector('.bt-tip');
  root.querySelectorAll('[data-tip]').forEach(x => {
    x.addEventListener('mousemove', e => { tip.hidden = false; tip.textContent = x.dataset.tip; tip.style.left = (e.clientX + 12) + 'px'; tip.style.top = (e.clientY + 12) + 'px'; });
    x.addEventListener('mouseleave', () => { tip.hidden = true; });
  });
}

window.renderBillTracker = render;
window.renderBillsLab = () => render(document.getElementById('bills-view'));
window.pBills = el => render(el);
})();
