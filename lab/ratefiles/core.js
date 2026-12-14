const x2 = v => v == null ? '—' : v.toFixed(2) + '×';
const usd = v => v == null ? '—' : '$' + Math.round(v).toLocaleString('en-US');
const usd2 = v => v == null ? '—' : '$' + v.toFixed(2);
const mil = v => v == null ? '—' : (Math.abs(v) >= 1000 ? '$' + (v / 1000).toFixed(2) + 'B' : '$' + Math.round(v) + 'M');
const pct = v => v == null ? '—' : Math.round(v * 100) + '%';
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
function E(t, c, h) { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; }
const PAL = ['#00205B', '#B33A3A', '#2E8B57', '#C07A00', '#6A4C93'];
/* line chart: series = [{name, pts:[[x,y],...], color, dash}] */
function lineChart(series, o) {
  o = o || {}; const W = 820, H = o.h || 260, L = 64, R = 210, T = 14, B = 30;
  const xs = [], ys = [0];
  series.forEach(s => s.pts.forEach(p => { if (p[1] != null) { xs.push(p[0]); ys.push(p[1]); } }));
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y1 = Math.max(...ys) * 1.08;
  const X = x => L + (x - x0) / Math.max(1, x1 - x0) * (W - L - R), Y = y => T + (1 - y / y1) * (H - T - B);
  const step = Math.pow(10, Math.floor(Math.log10(y1 / 4))); const nice = [1, 2, 2.5, 5, 10].map(m => m * step).find(s => y1 / s <= 6) || step * 10;
  let s = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" role="img" aria-label="' + esc(o.label || 'chart') + '">';
  for (let v = 0; v <= y1; v += nice) s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="currentColor" opacity=".12"/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" font-size="11" text-anchor="end" fill="currentColor">' + (o.fy ? o.fy(v) : v) + '</text>';
  const xt = o.xticks || 5, xstep = Math.max(1, Math.round((x1 - x0) / xt));
  for (let x = x0; x <= x1; x += xstep) s += '<text x="' + X(x) + '" y="' + (H - 10) + '" font-size="11" text-anchor="middle" fill="currentColor">' + (o.fx ? o.fx(x) : x) + '</text>';
  const ends = [];
  series.forEach((se, i) => {
    const c = se.color || PAL[i % PAL.length]; const P = se.pts.filter(p => p[1] != null);
    if (!P.length) return;
    s += '<polyline fill="none" stroke="' + c + '" stroke-width="2.2"' + (se.dash ? ' stroke-dasharray="5 4"' : '') + ' points="' + P.map(p => X(p[0]) + ',' + Y(p[1])).join(' ') + '"/>';
    P.forEach(p => { s += '<circle cx="' + X(p[0]) + '" cy="' + Y(p[1]) + '" r="2.6" fill="' + c + '"><title>' + esc(se.name) + ', ' + (o.fx ? o.fx(p[0]) : p[0]) + ': ' + (o.ft ? o.ft(p[1]) : p[1]) + '</title></circle>'; });
    const last = P[P.length - 1]; ends.push([Y(last[1]), se.name + ' ' + (o.ft ? o.ft(last[1]) : last[1]), c]);
  });
  ends.sort((a, b) => a[0] - b[0]); for (let i = 1; i < ends.length; i++) if (ends[i][0] - ends[i - 1][0] < 14) ends[i][0] = ends[i - 1][0] + 14;
  ends.forEach(e => { s += '<text x="' + (W - R + 6) + '" y="' + (e[0] + 4) + '" font-size="11" fill="' + e[2] + '">' + esc(e[1]) + '</text>'; });
  return s + '</svg>';
}
/* horizontal dot chart of ratios */
function dotChart(rows, o) {
  o = o || {}; const W = 760, x0 = 250, bw = 420, rh = 28, mx = o.max || Math.max(2.5, ...rows.map(r => r[1] || 0)) * 1.05, sc = bw / mx;
  let s = '<svg viewBox="0 0 ' + W + ' ' + (rows.length * rh + 40) + '" width="100%" role="img" aria-label="' + esc(o.label || 'chart') + '">';
  for (let t = 0.5; t <= mx; t += 0.5) s += '<line x1="' + (x0 + t * sc) + '" x2="' + (x0 + t * sc) + '" y1="6" y2="' + (rows.length * rh + 12) + '" stroke="currentColor" opacity="' + (t === 1 ? .45 : .12) + '"/><text x="' + (x0 + t * sc) + '" y="' + (rows.length * rh + 28) + '" font-size="11" text-anchor="middle" fill="currentColor">' + t.toFixed(1) + '×</text>';
  rows.forEach((r, i) => { const y = i * rh + 20, c = r[2] || PAL[0];
    s += '<text x="' + (x0 - 10) + '" y="' + (y + 4) + '" font-size="12" text-anchor="end" fill="currentColor">' + esc(r[0]) + '</text>';
    if (r[1] == null) { s += '<text x="' + (x0 + 6) + '" y="' + (y + 4) + '" font-size="11" fill="currentColor" opacity=".7">not priced in the files</text>'; return; }
    s += '<rect x="' + x0 + '" y="' + (y - 3) + '" width="' + (r[1] * sc) + '" height="6" rx="3" fill="' + c + '" opacity=".3"/><circle cx="' + (x0 + r[1] * sc) + '" cy="' + y + '" r="6" fill="' + c + '"/><text x="' + (x0 + r[1] * sc + 10) + '" y="' + (y + 4) + '" font-size="11" fill="currentColor">' + x2(r[1]) + (r[3] ? ' · ' + esc(r[3]) : '') + '</text>'; });
  return s + '</svg>';
}
function table(head, rows, cls) {
  return '<table><thead><tr>' + head.map((h, i) => '<th' + (i ? ' class="n"' : '') + '>' + h + '</th>').join('') + '</tr></thead><tbody>' +
    rows.map(r => '<tr' + (r.cls ? ' class="' + r.cls + '"' : '') + '>' + r.map((c, i) => '<td' + (i ? ' class="n"' : '') + '>' + (c == null ? '—' : c) + '</td>').join('') + '</tr>').join('') + '</tbody></table>';
}
const shade = v => v == null ? '' : v >= 2 ? ' style="background:rgba(210,70,60,.22)"' : v < 1.2 ? ' style="background:rgba(40,160,90,.22)"' : '';
function hospTable(H, nets, wrapCls, mainLabel) {
  let sortK = 3, dir = -1;
  const box = E('div', wrapCls);
  const draw = () => {
    const rows = H.slice().sort((a, b) => ((a[sortK] == null ? -9 : a[sortK]) - (b[sortK] == null ? -9 : b[sortK])) * dir || String(a[0]).localeCompare(b[0]));
    const hd = ['Hospital', 'Type', mainLabel + ' inpatient', mainLabel + ' outpatient', mainLabel + ' ER visits'].concat(nets.slice(1).map(n => n + ' inpatient / outpatient'));
    box.innerHTML = '<p class="note">Click a column to sort. Shading: red at 2× Medicare or more, green under 1.2×.</p><table><thead><tr>' + hd.map((h, i) => '<th' + (i > 1 ? ' class="n"' : '') + ' data-k="' + [0, 2, 3, 4, 5][i] + '" style="cursor:' + (i < 5 ? 'pointer' : 'default') + '">' + h + (i < 5 && [0, 2, 3, 4, 5][i] === sortK ? (dir < 0 ? ' ▾' : ' ▴') : '') + '</th>').join('') + '</tr></thead><tbody>' +
      rows.map(h => '<tr><td>' + esc(h[0]) + '</td><td>' + h[2] + '</td><td class="n"' + shade(h[3]) + '>' + x2(h[3]) + '</td><td class="n"' + shade(h[4]) + '>' + x2(h[4]) + '</td><td class="n">' + x2(h[5]) + '</td>' +
        nets.slice(1).map((n, j) => '<td class="n">' + x2(h[6][j + 1]) + ' / ' + x2(h[7][j + 1]) + '</td>').join('') + '</tr>').join('') + '</tbody></table>';
    box.querySelectorAll('th[data-k]').forEach(th => th.onclick = () => { const k = +th.dataset.k; if (k > 5) return; if (k === sortK) dir = -dir; else { sortK = k; dir = k === 0 ? 1 : -1; } draw(); });
  };
  draw(); return box;
}
function mepsChart(M, geo, us, idx, label) {
  const g = M[geo] || [], u = M[us] || [];
  return lineChart([
    {name: 'Family premium', pts: g.map(r => [r[0], r[idx.fam]])},
    {name: 'Family, worker share', pts: g.map(r => [r[0], r[idx.famEe]]), color: PAL[1]},
    {name: 'Single premium', pts: g.map(r => [r[0], r[idx.sin]]), color: PAL[2]},
    {name: 'U.S. family premium', pts: u.map(r => [r[0], r[idx.fam]]), color: '#8a94a6', dash: 1}
  ], {label: label, fy: v => '$' + (v / 1000) + 'k', ft: usd, xticks: 6});
}
function mepsIdx(cols) { const f = n => cols.indexOf(n) + 1; return {sin: f('single_premium'), fam: f('family_premium'), sinEe: f('single_employee_contribution'), famEe: f('family_employee_contribution'), sinDed: f('single_deductible'), famDed: f('family_deductible'), hdhp: f('pct_single_in_hdhp')}; }
function mepsTable(M, geo, us, ix) {
  const g = M[geo] || [], u = M[us] || []; const uy = {}; u.forEach(r => uy[r[0]] = r);
  const pick = g.filter(r => r[0] >= 2015 || r[0] % 5 === 0).reverse();
  return table(['Year', 'Single premium', 'Family premium', 'Worker pays, single', 'Worker pays, family', 'Single deductible', 'Share of single enrollees in an HDHP', 'U.S. family premium', 'U.S. worker pays, family'],
    pick.map(r => [r[0], usd(r[ix.sin]), usd(r[ix.fam]), usd(r[ix.sinEe]), usd(r[ix.famEe]), usd(r[ix.sinDed]), pct(r[ix.hdhp]), usd((uy[r[0]] || [])[ix.fam]), usd((uy[r[0]] || [])[ix.famEe])]));
}
