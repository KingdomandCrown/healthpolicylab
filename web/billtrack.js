/* Federal bill tracker view. Data: window.BILLDATA from bills_data.js, built by
   scripts/fetch_congress_bills.py + scripts/build_bill_tracker.py (Congress.gov API).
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
const ST = {lev: '', grp: '', home: false, moving: false, q: '', sort: 'stage', n: 60};

function goLab(tab) {
  if (typeof window.goTab === 'function') return window.goTab(tab);
  if (typeof window.go === 'function') return window.go(tab);
  if (typeof go === 'function') return go(tab); // eslint-disable-line no-undef
}

function render(root) {
  const D = window.BILLDATA;
  if (!root) return;
  if (!D) { root.innerHTML = '<div class="card">The bill data did not load.</div>'; return; }
  if (!document.getElementById('bt-css')) { const s = document.createElement('style'); s.id = 'bt-css'; s.textContent = CSS; document.head.append(s); }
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

  let h = '<div class="bt">';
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
