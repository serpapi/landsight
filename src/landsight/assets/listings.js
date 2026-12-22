const DIMS = [
  {k: "fit", name: "Skills", note: "asks your CV meets", must: true},
  {k: "wishes", name: "Your flags", note: "what you want, read from the posting"},
  {k: "pay", name: "Pay", note: "midpoint against your target", must: true},
  {k: "place", name: "Place", note: "your places, or remote", must: true},
  {k: "level", name: "Level", note: "seniority asked against yours", must: true},
  {k: "company", name: "Company", note: "Glassdoor, else Indeed"},
  {k: "fresh", name: "Freshness", note: "days since posted"},
  {k: "way", name: "Way in", note: "employer's own board first"},
];
const PRESETS = {
  "Balanced": {fit: 5, wishes: 4, pay: 3, place: 4, level: 3, company: 2, fresh: 1, way: 2},
  "Best fit": {fit: 5, wishes: 2, pay: 1, place: 3, level: 4, company: 1, fresh: 0, way: 1},
  "Pay first": {fit: 3, wishes: 1, pay: 5, place: 3, level: 2, company: 1, fresh: 0, way: 1},
  "Good employer": {fit: 3, wishes: 3, pay: 2, place: 3, level: 2, company: 5, fresh: 0, way: 1},
  "Apply today": {fit: 4, wishes: 2, pay: 2, place: 4, level: 3, company: 1, fresh: 4, way: 5},
};
const KINDS = ["want", "nice", "avoid", "never", "ask", "off"];
const KIND_LABEL = {want: "green flag", nice: "bonus", avoid: "red flag", never: "dealbreaker", ask: "find out", off: "off"};
const PRESENT = ["watching", "open", "drafted"];
const ago = t => { const d = Math.round((Date.now() / 1000 - t) / 86400); return d < 1 ? "today" : d < 14 ? `${d}d ago` : `${Math.round(d / 7)}w ago`; };
const WAY = {found: "On their own board", direct: "Direct link", easy: "Easy apply", board: "Via a job board", not_matched: "Not on their board", aggregator: "Via an aggregator"};
const SOURCE = {google_jobs: "Google Jobs", indeed: "Indeed", glassdoor: "Glassdoor", linkedin: "LinkedIn"};
const listed = xs => xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}` : xs.join("");
const REASONS = [["pay", "Pay"], ["place", "Place"], ["fit", "Stack"], ["level", "Level"], ["company", "Company"], ["none", "Just no"]];
const FILTERS = [...(RUNS.length > 1 ? [["new", "New"]] : []), ["remote", "Remote"], ["pay", "Has pay"], ["graded", "Graded"], ["direct", "Direct way in"], ["tracked", "In funnel"]];
const SORTS = [["score", "Best match"], ["pay", "Pay"], ["rating", "Rating"], ["age", "Newest"]];
const TABS = [["match", "Match"], ["posting", "Posting"], ["company", "Company"], ["ways", "Ways in"]];

const S = {
  w: {...PRESETS.Balanced, ...(PREFS.weights || {})}, unknown: PREFS.unknown || "avg", must: new Set(PREFS.musts || ["place"]),
  sel: null, panel: null, tab: "match", filter: "", quick: new Set(), sort: "score", group: false, showHidden: false, line: PREFS.line ?? 70, showBelow: false,
  hidden: new Set(PROFILE.hidden || []), handled: new Set(), reviews: {}, details: {}, asking: false, order: [],
};
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const link = u => /^https?:\/\//i.test(u || "") ? esc(u) : "#";
const clamp = (x, lo = 0, hi = 10) => Math.max(lo, Math.min(hi, x));
const post = (url, body) => fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
const SYMBOL = {USD: "$", GBP: "£", EUR: "€"};
const CURRENCY = (() => { const n = {}; JOBS.forEach(j => j.pay && (n[j.pay.currency] = (n[j.pay.currency] || 0) + 1)); return Object.keys(n).sort((a, b) => n[b] - n[a])[0] || "USD"; })();
const K = (n, c = CURRENCY) => `${SYMBOL[c] ?? esc(c) + " "}${Math.round(n / 1000)}K`;
const money = p => p ? (p.min === p.max ? K(p.min, p.currency) : `${K(p.min, p.currency)}–${Math.round(p.max / 1000)}K`) : null;
const host = u => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return ""; } };
const site = u => host(u).split(".").slice(-2).join(".");
const place = j => j.mode === "remote" ? "Remote" : (j.location || "").replace(/\s*\d{5}(-\d{4})?/g, "").split(",")[0].trim() || "Place unknown";
const age = j => j.days == null ? "date unknown" : j.days === 0 ? "today" : `${j.days}d ago`;
const presetOf = w => Object.keys(PRESETS).find(n => DIMS.every(d => PRESETS[n][d.k] === w[d.k])) || null;
const verdict = (j, t) => !j.grade ? "Not graded yet" : t >= 80 ? "Strong fit" : t >= 70 ? "Good fit" : t >= 60 ? "Worth a look" : "Long shot";
const tone = t => t >= 80 ? "hi" : t >= 70 ? "ok" : t >= 60 ? "mid" : "lo";
const lower = s => /^\p{Lu}\p{Ll}/u.test(s) ? s[0].toLowerCase() + s.slice(1) : s;
const ATS_NAME = {greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby"};
const signed = v => `${v >= 0 ? "+" : ""}${v}%`;
const day = t => new Date(t * 1000).toLocaleDateString(undefined, {day: "numeric", month: "short"});
const regrade = j => j.grade && j.grade.thin && (!j.thin || (S.fetch !== false && !j.text_tried));
const snippets = jobs => jobs.filter(j => j.thin && !j.text_tried).length;

const ring = t => `<span class="ring ${tone(t)}" role="img" aria-label="${t} match">${t}</span>`;
const initials = c => (c || "").replace(/[^\p{L}\p{N} ]/gu, "").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase() || "?";
const brand = c => c && c === c.toLowerCase() ? c.replace(/(^|\s)\p{L}/gu, m => m.toUpperCase()) : c;
const logo = j => `<div class="logo">${j.logo ? `<img src="${esc(j.logo)}" alt="" loading="lazy" data-i="${esc(initials(j.company))}">` : `<span class="ph">${esc(initials(j.company))}</span>`}</div>`;

// ---- scoring --------------------------------------------------------------------------------------------------------

function wishScore(j) {
  if (!j.grade) return null;
  let got = 0, most = 0;
  for (const w of WISHES) {
    const a = (j.grade.wishes[w.id] || {}).answer || "unknown";
    if (w.kind === "want") { most += 2; if (a === "yes") got += 2; }
    else if (w.kind === "nice") { most += 1; if (a === "yes") got += 1; }
    else if (w.kind === "avoid") { most += 1; got += a === "yes" ? -2 : 1; }
  }
  return most ? clamp(got / most * 10) : null;
}
const dimScore = (j, k) => k === "wishes" ? wishScore(j) : (j.scores[k] ?? null);

function evaluate(j) {
  const parts = []; let sw = 0;
  for (const d of DIMS) {
    const w = S.w[d.k]; let s = dimScore(j, d.k), unk = false;
    if (s == null) { unk = true; if (S.unknown === "skip") { parts.push({d, w, s: null, unk, c: 0}); continue; } s = S.unknown === "avg" ? 5 : 2; }
    sw += w; parts.push({d, w, s, unk, c: w * s});
  }
  const total = sw ? parts.reduce((a, p) => a + p.c, 0) / sw * 10 : 0;
  const fails = [];
  for (const k of S.must) { if (k === "eligible") continue; const s = dimScore(j, k); if (s != null && s < 5) fails.push(DIMS.find(d => d.k === k).name.toLowerCase()); }
  if (S.must.has("eligible") && j.grade && j.grade.eligible === "blocked") fails.push("dealbreaker: " + j.grade.gates.filter(g => g.fits === "no").map(g => g.demand).join(", "));
  for (const w of WISHES) if (w.kind === "never" && j.grade && (j.grade.wishes[w.id] || {}).answer === "yes") fails.push("dealbreaker: " + w.text);
  if (PROFILE.floor && j.pay && j.pay.max < PROFILE.floor) fails.push("pay under your floor");
  if (S.hidden.has(j.company)) fails.push("hidden company");
  if (j.passed) fails.push("not for you");
  return {total, parts, fails};
}

function passesFilters(j) {
  const f = S.filter.trim().toLowerCase();
  if (f && !`${j.title} ${j.company} ${j.location}`.toLowerCase().includes(f)) return false;
  if (S.quick.has("remote") && j.mode !== "remote") return false;
  if (S.quick.has("pay") && !j.pay) return false;
  if (S.quick.has("graded") && !j.grade) return false;
  if (S.quick.has("direct") && !["found", "direct"].includes(j.way)) return false;
  if (S.quick.has("tracked") && !j.stage) return false;
  if (S.quick.has("new") && !j.new) return false;
  return true;
}

function ranked() {
  const all = JOBS.map(j => ({j, e: evaluate(j)}));
  all.sort((a, b) => b.e.total - a.e.total);
  const sorts = {
    score: (a, b) => b.e.total - a.e.total,
    pay: (a, b) => ((b.j.pay ? b.j.pay.min + b.j.pay.max : -1) - (a.j.pay ? a.j.pay.min + a.j.pay.max : -1)),
    rating: (a, b) => ((b.j.rating ? b.j.rating.value : -1) - (a.j.rating ? a.j.rating.value : -1)),
    age: (a, b) => ((a.j.days ?? 999) - (b.j.days ?? 999)),
  };
  const shown = all.filter(r => !r.e.fails.length && passesFilters(r.j)).sort(sorts[S.sort]);
  const hidden = all.filter(r => r.e.fails.length);
  return {shown, hidden, filtered: all.length - shown.length - hidden.length};
}

// ---- toolbar --------------------------------------------------------------------------------------------------------

function renderBar() {
  const preset = presetOf(S.w);
  $("presets").innerHTML = `<div class="seg" role="group" aria-label="Presets">${Object.keys(PRESETS).map(n => `<button class="${preset === n ? "on" : ""}" data-preset="${n}" aria-pressed="${preset === n}">${n}</button>`).join("")}${preset ? "" : `<button class="on" disabled>Custom</button>`}</div>`
    + `<button class="pill${S.panel === "tune" ? " on" : ""}" data-tune="1" aria-expanded="${S.panel === "tune"}">${S.panel === "tune" ? "Close tuning" : "Tune weights"}</button>`
    + [...S.quick].map(k => `<button class="pill on" data-quick="${k}" title="Remove this filter">${FILTERS.find(f => f[0] === k)[1]} ×</button>`).join("")
    + (S.group ? `<button class="pill on" data-group="1" title="Stop grouping">By company ×</button>` : "");
  $("sortLabel").textContent = SORTS.find(s => s[0] === S.sort)[1];
  $("sorts").innerHTML = SORTS.map(([k, l]) => `<button class="${S.sort === k ? "on" : ""}" data-sort="${k}" role="menuitemradio" aria-checked="${S.sort === k}">${l}</button>`).join("");
  $("filters").innerHTML = FILTERS.map(([k, l]) => `<button class="${S.quick.has(k) ? "on" : ""}" data-quick="${k}" role="menuitemcheckbox" aria-checked="${S.quick.has(k)}">${S.quick.has(k) ? "✓ " : ""}${l}</button>`).join("")
    + `<button class="${S.group ? "on" : ""}" data-group="1" role="menuitemcheckbox" aria-checked="${S.group}">${S.group ? "✓ " : ""}Group by company <kbd>g</kbd></button>`;
}

// ---- the grid -------------------------------------------------------------------------------------------------------

function meter(label, value, text, cls = "", title = "", bar = null) {
  bar ??= `<i style="width:${value == null ? 0 : clamp(value * 10, 0, 100)}%"></i>`;
  return `<div class="m ${cls}" title="${esc(title)}"><div class="mh"><span>${label}</span><b>${text}</b></div><div class="mb">${bar}</div></div>`;
}

function rail(t, j) {
  const [lo, hi] = S.axis || [30, 100], x = v => clamp((v - lo) / (hi - lo) * 100, 0, 100).toFixed(1);
  return `<div class="rail ${t >= S.line && !j.gone ? "hi" : ""}" aria-hidden="true"><i class="cut" style="left:${x(S.line)}%"></i><i class="pos" style="left:${x(t)}%"></i></div>`;
}

function askLabel(ask) {
  const core = ask.replace(/^(strong |solid |deep |proven |working |hands-on )?(expertise|experience|proficiency|familiarity|knowledge|understanding|background)( (in|with|of))? /i, "").replace(/ (experience|skills|knowledge)$/i, "");
  const t = core.charAt(0).toUpperCase() + core.slice(1);
  return t.length <= 80 ? t : t.slice(0, 80).replace(/[\s,/]+\S*$/, "") + "…";
}

function chips(j, e) {
  const h = j.history, past = h ? (h.repost_of ? `<span class="chip hist" title="A role you closed ${ago(h.repost_of.updated)}: ${esc(h.repost_of.title)}">↻ looks like a repost</span>` : `<span class="chip hist" title="${esc(h.others.map(o => `${o.title}: ${o.stage === "watching" ? "saved" : o.stage}`).join("; "))}">↗ ${h.others.length > 1 ? `${h.others.length} others here` : `${h.others[0].stage === "watching" ? "saved" : h.others[0].stage} here ${ago(h.others[0].updated)}`}</span>`) : "";
  const row = x => `<div class="chips">${x}</div>`;
  if (e.fails.length) return row(past + `<span class="why bad">Hidden: ${esc(e.fails.join(", "))}.</span>`);
  if (!j.grade) return row(past + (grading && grading.state === "running" && (grading.reading_ids || []).includes(j.id) ? `<span class="why live"><i class="pulse"></i> Being graded now…</span>` : `<span class="why">Not graded against your CV yet.</span>`));
  const gates = j.grade.gates || [], bad = gates.filter(g => g.fits === "no"), open = gates.filter(g => g.fits === "unclear");
  const gate = bad.length ? `<span class="chip n" title="${esc(bad.map(g => g.quote).join(" / "))}">⛔ ${esc(bad[0].demand)}</span>`
    : open.length ? `<span class="chip p" title="${esc(open.map(g => `${g.demand}: ${g.quote}`).join(" / "))}">? ${esc(open[0].demand)}</span>` : "";
  const met = a => a.met === "yes" ? "y" : a.met === "no" ? "n" : "p", rank = {n: 0, p: 1, y: 2};
  const asks = [...j.grade.asks].sort((a, b) => b.must - a.must || rank[met(a)] - rank[met(b)]);
  const shown = asks.slice(0, 4).map(a => `<li class="${met(a)}" title="${esc(a.ask)}${a.must ? ", required" : ", a plus"}"><i>${{y: "✓", n: "✕", p: "~"}[met(a)]}</i>${esc(askLabel(a.ask))}</li>`);
  const more = asks.length - shown.length;
  const snip = j.grade.thin ? `<span class="chip snip" title="Graded from a short snippet; the asks may be incomplete">${j.thin ? "from a snippet" : "snippet, regrade"}</span>` : "";
  return (past + gate + snip ? row(past + gate + snip) : "")
    + `<ul class="asks">${shown.join("")}${more > 0 ? `<li class="more">${more} more ask${more > 1 ? "s" : ""}</li>` : ""}</ul>`;
}

function payMeter(j) {
  const m = j.market || {};
  if (!j.pay) return meter("Pay", null, "not stated", "unk");
  if (m.vs == null) return meter("Pay", null, "no peers", "unk", "Fewer than three jobs in this search state pay");
  const scope = m.scope === "all" ? "all jobs" : `${m.level} jobs`;
  const w = clamp(Math.abs(m.vs), 1, 50);
  return meter("Pay vs market", null, signed(m.vs), m.vs > 4 ? "up" : m.vs < -4 ? "down" : "",
    `Midpoint ${K((j.pay.min + j.pay.max) / 2)} against the ${K(m.median)} median of ${m.n} ${scope} in this search with pay. Base pay as the boards state it, not total compensation.`,
    `<b class="mid"></b><i style="${m.vs < 0 ? `right:50%` : `left:50%`};width:${w}%"></i>`);
}

function payWhere(j) {
  if (!j.pay) return "";
  return j.pays.map(p => `${p.estimate ? `${p.source} estimate` : `Posted on ${p.source}`}: ${p.text || money(p)}`).join("\n") + "\nBase pay; bonus and equity are not included.";
}

function tip(e) {
  return `<span class="tip" role="tooltip"><b>How the ${Math.round(e.total)} is made</b>${e.parts.filter(p => p.w).map(p => `<span><i>${p.d.name}</i><em>${p.unk ? "unknown" : p.s.toFixed(1)}</em><small>×${p.w}</small></span>`).join("")}${e.fails.length ? `<span class="bad">Hidden: ${esc(e.fails.join(", "))}</span>` : ""}</span>`;
}

function card(r) {
  const {j, e} = r, t = Math.round(e.total), g = j.grade;
  const wayCls = ["found", "direct"].includes(j.way) ? "good" : j.way === "not_matched" ? "warn" : "";
  const route = bestRoute(j), m = j.market || {};
  return `<article class="card ${S.sel === j.id ? "sel" : ""} ${e.fails.length ? "out" : ""}" data-id="${j.id}" tabindex="0" aria-label="${esc(j.title)} at ${esc(brand(j.company))}, ${t}">
    ${rail(t, j)}
    <header>${logo(j)}<div class="who"><b>${esc(brand(j.company))}</b><span>${esc(place(j))}${j.mode === "hybrid" ? " · hybrid" : ""} · ${age(j)}${j.stage ? ` · <span class="st">${esc(j.stage === "watching" ? "saved" : j.stage)}</span>` : ""}${j.new ? ` · <span class="new">new</span>` : ""}${j.gone ? ` · <span class="gone" title="Not on any board at the last refresh; it may be closed">not seen since ${day(j.last_seen)}</span>` : ""}${j.unchecked ? ` · <span class="gone" title="A board that listed it couldn't be read at the last refresh, so whether it is still listed is unknown">not checked at the last refresh</span>` : ""}</span></div><span class="rw">${ring(t)}${tip(e)}</span></header>
    <h3>${esc(j.title)}</h3>
    <div class="meters">${g ? meter("Skills", j.scores.fit, `${g.met}/${g.of}`) : meter("Skills", null, "not graded", "unk")}${payMeter(j)}${meter("Company", j.scores.company, j.rating ? `★ ${j.rating.value.toFixed(1)}` : "no rating", j.rating ? "" : "unk", j.rating ? `${j.rating.source}${j.rating.reviews ? `, ${j.rating.reviews.toLocaleString()} reviews` : ""}` : "")}</div>
    ${chips(j, e)}
    <footer><div class="pay ${j.pay ? "" : "none"}" title="${esc(payWhere(j))}">${j.pay ? money(j.pay) + (j.pay.estimate ? "<small class='muted'> est.</small>" : "") + (m.odd ? ` <span class="bad" title="${esc(m.odd)}">⚠</span>` : "") : "Pay not stated"}</div><span class="way ${wayCls}">${WAY[j.way]}</span>
      <div class="acts">${!j.stage ? `<button class="ghost" data-watch="${j.id}">Save</button>` : PRESENT.includes(j.stage) ? `<button class="ghost" data-sent="${j.id}" title="You applied: move it to sent in the funnel">Mark sent</button>` : `<a class="btn ghost" href="/funnel" title="In your funnel">${esc(j.stage)}</a>`}${route ? `<a class="btn go" href="${link(route.url)}" target="_blank" rel="noopener">Apply</a>` : ""}</div></footer>
  </article>`;
}

function renderSight(shown, hiddenCount) {
  const box = $("sight");
  if (!shown.length) { box.hidden = true; return; }
  box.hidden = false;
  const ts = shown.map(r => Math.round(r.e.total)), [lo, hi] = S.span || [Math.floor(Math.min(...ts, S.line) / 10) * 10, Math.min(100, Math.ceil((Math.max(...ts, S.line) + 1) / 10) * 10)];
  const W = Math.max(280, box.clientWidth - 44), x = t => (t - lo) / (hi - lo) * W, stack = {}, tall = Math.max(...ts.map(t => ts.filter(u => u === t).length)), step = Math.min(9, 78 / tall);
  const dots = shown.map((r, i) => { const t = ts[i], n = stack[t] = (stack[t] || 0) + 1;
    return `<circle class="dot ${t >= S.line && !r.j.gone ? "up" : ""} ${S.sel === r.j.id ? "sel" : ""}" data-dot="${r.j.id}" cx="${x(t).toFixed(1)}" cy="${(84 - n * step).toFixed(1)}" r="4"><title>${t} · ${esc(r.j.title)} at ${esc(brand(r.j.company))}${r.j.gone ? ", no longer listed" : ""}</title></circle>`; }).join("");
  const up = shown.filter((r, i) => ts[i] >= S.line && !r.j.gone).length, ticks = [];
  for (let t = lo; t <= hi; t += 10) ticks.push(`<span>${t}</span>`);
  box.dataset.lo = lo; box.dataset.hi = hi; S.axis = [lo, hi];
  box.innerHTML = `<div class="cap"><span><b>${shown.length} matches</b> by score. ${up} at ${S.line} or more; drag the line to move the cut.</span><span>${hiddenCount ? `${hiddenCount} hidden by your dealbreakers` : ""}</span></div>
    <svg viewBox="0 0 ${W} 96" id="sightSvg"><line class="axis" x1="0" x2="${W}" y1="88" y2="88"/><line class="cut" x1="${x(S.line)}" x2="${x(S.line)}" y1="0" y2="96"/><circle class="knob" cx="${x(S.line)}" cy="92" r="5"/>${dots}</svg>
    <div class="ax">${ticks.join("")}</div>`;
}

function dragLine(ev) {
  const box = $("sight"); if (!$("sightSvg") || ev.target.dataset.dot) return;
  S.span = [+box.dataset.lo, +box.dataset.hi];
  let frame = 0, x = ev.clientX;
  const apply = () => { frame = 0; const [lo, hi] = S.span, b = $("sightSvg").getBoundingClientRect(), t = Math.round(lo + Math.max(0, Math.min(1, (x - b.left) / b.width)) * (hi - lo));
    if (t !== S.line) { S.line = t; renderList(false); } };
  const move = e => { x = e.clientX; frame ||= requestAnimationFrame(apply); };
  const up = () => { cancelAnimationFrame(frame); apply(); box.removeEventListener("pointermove", move); box.removeEventListener("pointerup", up); box.removeEventListener("pointercancel", up); S.span = null; renderList(false); savePrefs(); };
  box.setPointerCapture(ev.pointerId);
  box.addEventListener("pointermove", move); box.addEventListener("pointerup", up); box.addEventListener("pointercancel", up); apply();
}

function renderList(animate = true) {
  const box = $("rows");
  const before = animate ? new Map([...box.querySelectorAll(".card")].map(el => { const b = el.getBoundingClientRect(); return [el.dataset.id, [b.left, b.top]]; })) : new Map();
  const {shown, hidden, filtered} = ranked();
  const above = shown.filter(r => Math.round(r.e.total) >= S.line && !r.j.gone), rest = shown.filter(r => !above.includes(r)), below = rest.length;
  const goneUp = rest.filter(r => Math.round(r.e.total) >= S.line).length;
  const kept = S.showBelow ? [...above, ...rest] : above;
  const visible = S.showHidden ? [...kept, ...hidden] : kept;
  S.order = visible.map(r => r.j.id);
  renderSight(shown, hidden.length);
  $("count").textContent = `${shown.length} match${shown.length === 1 ? "" : "es"}`;
  $("filterBtn").innerHTML = S.quick.size || S.group ? `Filters <b>${S.quick.size + S.group}</b>` : "+ Filter";
  const ungraded = shown.filter(r => !r.j.grade).length;
  if (!visible.length) box.innerHTML = `<p class="empty">${below ? `None at ${S.line} or more yet.${ungraded ? ` ${ungraded} of ${shown.length} aren't graded, and a match scores low until it is.` : ""}` : "Nothing matches."} ${S.filter || S.quick.size ? `<button class="linkish" data-clear="1">Clear the filters</button>.` : ""}</p>`;
  else if (S.group) {
    const groups = new Map();
    visible.forEach(r => { if (!groups.has(r.j.company)) groups.set(r.j.company, []); groups.get(r.j.company).push(r); });
    box.innerHTML = [...groups].map(([c, rs]) => `<div class="grouphead">${esc(c)}<span>${rs.length} listing${rs.length > 1 ? "s" : ""}${rs[0].j.rating ? ` · ★ ${rs[0].j.rating.value.toFixed(1)}` : ""}</span></div>` + rs.map(card).join("")).join("");
  } else box.innerHTML = visible.map(card).join("");
  if (below && !S.group) {
    const cut = `<div class="below">${S.showBelow ? `Below the line, under ${S.line}${goneUp ? " or no longer listed" : ""}` : `${below} more under ${S.line}${goneUp ? ` or no longer listed (${goneUp} of them score higher)` : ""}`} <button class="linkish" data-below="1">${S.showBelow ? "Hide them" : "Show them"}</button></div>`;
    const first = S.showBelow && box.querySelectorAll(".card")[above.length];
    if (first) first.insertAdjacentHTML("beforebegin", cut); else box.insertAdjacentHTML("beforeend", cut);
  }
  const reasons = {};
  hidden.forEach(h => h.e.fails.forEach(f => { const k = /^dealbreaker: /.test(f) ? (/contract/i.test(f) ? "contract work" : /days|office|onsite|on-site|on site|based|reside|located|live|must be in|remote|authori[sz]|citizen|in-person|presence|relocat|from /i.test(f) ? "where or how often you'd work" : lower(f.slice(13))) : f; reasons[k] = (reasons[k] || 0) + 1; }));
  const why = Object.entries(reasons).sort((a, b) => b[1] - a[1]);
  $("hidden").innerHTML = [
    hidden.length ? `<span>${hidden.length} hidden: ${why.slice(0, 4).map(([k, v]) => `${esc(k)} ${v}`).join(", ")}${why.length > 4 ? `, and ${why.length - 4} other reasons` : ""}. <button class="linkish" data-showhidden="1">${S.showHidden ? "Hide them again" : "Show them"}</button></span>` : "",
    filtered ? `<span>${filtered} filtered out.</span>` : "",
  ].filter(Boolean).join("");
  for (const el of box.querySelectorAll(".card")) {
    const old = before.get(el.dataset.id); if (!old) continue;
    const b = el.getBoundingClientRect(), dx = old[0] - b.left, dy = old[1] - b.top;
    if (dx || dy) el.animate([{transform: `translate(${dx}px, ${dy}px)`}, {transform: "none"}], {duration: 280, easing: "cubic-bezier(.16,1,.3,1)"});
  }
}

let grading = null;
const TITLE = document.title;
const span = sec => { const m = Math.round(sec / 60); return m < 90 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`; };
const PER_GRADE = 35;
function renderGrade() {
  const box = $("gradebar"), live = JOBS.filter(j => !evaluate(j).fails.length && (j.snippet || !j.text_tried)), graded = live.filter(j => j.grade && !regrade(j)).length;
  const todo = live.length - graded, snips = snippets(JOBS.filter(j => (!j.grade || j.grade.thin) && !evaluate(j).fails.length));
  const about = n => { const m = Math.round(n * PER_GRADE / 60); return m < 2 ? "a minute or two" : `about ${span(m * 60)}`; };
  const cost = n => S.fetch === false || !snips ? "" : `, up to ${Math.min(n, snips)} search${Math.min(n, snips) > 1 ? "es" : ""}`;
  let body = "";
  const two = n => String(Math.floor(n)).padStart(2, "0");
  const clock = s => s >= 3600 ? `${Math.floor(s / 3600)}:${two(s % 3600 / 60)}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
  box.classList.toggle("live", !!(grading && grading.state === "running"));
  document.title = grading && grading.state === "running" ? `Grading ${grading.done}/${grading.total} · landsight` : TITLE;
  if (grading && grading.state === "running") {
    const spent = Date.now() / 1000 - grading.started, per = grading.done ? spent / grading.done : PER_GRADE, left = Math.max(0, grading.total - grading.done) * per;
    const f = grading.found || {};
    body = `<div class="gb-main"><div class="gb-head"><i class="pulse"></i><b>Grading against your CV</b><span class="muted">${esc(MODEL)}, best matches first; cards re-rank as grades land</span></div>
      <div class="gb-nums"><span><b>${grading.done}</b> of ${grading.total} graded</span><span><b>${span(Math.max(60, left))}</b> left${grading.done ? "" : " (first guess)"}</span><span><b>${clock(spent)}</b> so far</span>${f.tried ? `<span><b>${f.found}</b> of ${f.tried} full postings found</span>` : ""}</div>
      <div class="track"><i style="width:${grading.total ? grading.done / grading.total * 100 : 0}%"></i></div>
      ${(grading.reading || []).length ? `<span class="gb-now">Reading now: ${grading.reading.map(esc).join(" · ")}</span>` : ""}
      ${grading.last ? `<span class="gb-now">Just graded: ${esc(grading.last)}</span>` : ""}</div>`;
  } else if (grading && grading.state === "error") {
    body = `<div class="gb-main"><b class="bad">Grading stopped</b><span>${esc(grading.error)}</span></div>`;
  } else if (todo && !PROFILE.has_cv) {
    body = `<div class="gb-main"><b>${todo} matches aren't graded against you</b><span>Add your CV and flags, and each posting gets read against them: the skills it asks for, your flags, its level.</span></div><a class="btn go sigbtn" href="/profile">Add your CV</a>`;
  } else if (todo && !READY[0]) {
    body = `<div class="gb-main"><b class="bad">Grading can't run</b><span>${esc(READY[1])}</span></div><a class="btn go" href="/setup">Setup</a>`;
  } else if (todo) {
    const next = Math.min(BATCH, todo), lastRun = grading && grading.state === "done" && grading.ended ? `Graded ${grading.graded} in ${span(Math.max(60, grading.ended - grading.started))}. ` : "";
    body = `<div class="gb-main"><b>${graded} of ${live.length} graded against your CV</b><span>${lastRun}</span><span>Until a match is graded, its skills, your flags and its level count as unknown, so the order below is rough. Best matches go first.</span>
      ${snips ? `<label class="check"><input type="checkbox" id="fetchText" ${S.fetch === false ? "" : "checked"}> Find the full posting first for snippets and LinkedIn listings (one search each)</label>` : ""}</div>
      <div class="gb-acts"><button class="go sigbtn" data-grade="${next}">Grade the next ${next}</button><small>${about(next)}${cost(next)}</small>${todo > next ? `<button class="ghost" data-grade="all">Grade all ${todo}</button><small>${about(todo)}${cost(todo)}</small>` : ""}</div>`;
  }
  box.hidden = !body; box.innerHTML = body;
}

function renderNotes() {
  renderGrade();
  const out = [];
  if (grading && grading.failed && grading.failed.length) out.push(`<div class="note bad">${grading.failed.length} couldn't be graded: ${esc(grading.failed.slice(0, 2).join("; "))}</div>`);
  const counts = {};
  JOBS.filter(j => j.passed && j.passed !== "none").forEach(j => counts[j.passed] = (counts[j.passed] || 0) + 1);
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
  if (top && top[1] >= 2 && S.w[top[0]] < 5 && !S.handled.has(top[0])) {
    const d = DIMS.find(x => x.k === top[0]);
    out.push(`<div class="note"><span class="grow">You passed on ${top[1]} matches for ${top[0] === "fit" ? "their stack" : d.name.toLowerCase()}. Count <b>${d.name}</b> more, ${S.w[top[0]]} to ${S.w[top[0]] + 1}?</span><button class="go" data-bump="${top[0]}">Yes</button><button class="ghost" data-dismiss="${top[0]}">Keep it</button></div>`);
  }
  $("notes").innerHTML = out.join("");
}

// ---- tune panel -----------------------------------------------------------------------------------------------------

function renderTune() {
  if (S.panel !== "tune") return;
  const preset = presetOf(S.w);
  const unknownCount = k => JOBS.filter(j => dimScore(j, k) == null).length;
  const rows = DIMS.map(d => {
    const w = S.w[d.k], unk = unknownCount(d.k), cost = JOBS.filter(j => { const s = dimScore(j, d.k); return s != null && s < 5; }).length;
    const steps = [0, 1, 2, 3, 4, 5].map(v => `<button class="${v === 0 ? "zero" : ""} ${(v && v <= w) || (!v && !w) ? "on" : ""}" data-w="${d.k}" data-v="${v}" role="radio" aria-checked="${v === w}" aria-label="${d.name} counts ${v} of 5" title="${v === 0 ? "Doesn't count" : v}"></button>`).join("");
    return `<div class="wt2"><div class="h"><b>${d.name}</b>${d.must ? `<button class="must ${S.must.has(d.k) ? "on" : ""}" data-must="${d.k}" aria-pressed="${S.must.has(d.k)}" title="Hide anything that scores under 5 here">must</button>` : ""}${d.must ? `<span class="cost" title="Listings scoring under 5 here">${S.must.has(d.k) ? "hides" : "would hide"} ${cost}</span>` : ""}<small>${w}/5</small></div>
      <div class="slider" role="radiogroup" aria-label="${d.name} weight">${steps}</div>
      <div class="n">${d.note}${d.k === "pay" && PROFILE.target ? ` (${K(PROFILE.target)})` : ""}${unk ? `, ${unk} unknown` : ""}${d.k === "pay" && !PROFILE.target ? `. <a href="/profile">Set a target</a>` : ""}</div></div>`;
  }).join("");
  const hits = w => JOBS.filter(j => j.grade && (j.grade.wishes[w.id] || {}).answer === "yes").length;
  const floorCost = PROFILE.floor ? JOBS.filter(j => j.pay && j.pay.max < PROFILE.floor).length : 0;
  const wishes = WISHES.length ? WISHES.map(w => `<div class="wish2"><span>${esc(w.text)}${w.kind === "never" ? ` <span class="cost">hides ${hits(w)}</span>` : ""}</span><button class="kind2 ${w.kind}" data-wish="${w.id}" title="Change: green flag, bonus, red flag, dealbreaker, find out, off">${KIND_LABEL[w.kind]}</button></div>`).join("")
    : `<p class="hint">None yet. <a href="/profile">Add a few</a>, like "no heavy on-call".</p>`;
  $("tune").innerHTML = `<button class="closex" data-close="1" aria-label="Close">×</button><div class="tp"><h2>Tune your matches</h2><p class="sub">The order changes as you move these. No new searches, no regrading.</p>
    <div class="seg2">${Object.keys(PRESETS).map(n => `<button class="${preset === n ? "on" : ""}" data-preset="${n}">${n}</button>`).join("")}<button class="${preset ? "" : "on"}" disabled>Custom</button></div>
    ${rows}
    <div class="wt2"><div class="h"><b>Unknown counts as</b></div><div class="seg2" style="margin:8px 0 0">${[["avg", "Average"], ["bad", "Bad"], ["skip", "Nothing"]].map(([k, l]) => `<button class="${S.unknown === k ? "on" : ""}" data-unknown="${k}">${l}</button>`).join("")}</div></div>
    <div class="wt2"><div class="h"><b>Dealbreakers in the posting</b><button class="must ${S.must.has("eligible") ? "on" : ""}" data-must="eligible" aria-pressed="${S.must.has("eligible")}" title="Hide jobs whose stated demands you don't meet">must</button><span class="cost">${S.must.has("eligible") ? "hides" : "would hide"} ${JOBS.filter(j => j.grade && j.grade.eligible === "blocked").length}</span></div>
      <div class="n">residence, authorisation, sponsorship, hours, days on site, read from each posting. <a href="/profile">Where you can work</a></div></div>
    ${PROFILE.floor ? `<div class="wt2"><div class="h"><b>Pay floor ${K(PROFILE.floor)}</b><span class="cost">hides ${floorCost}</span></div><div class="n">listings whose whole range is under it. <a href="/profile">Change</a></div></div>` : ""}
    <h3>Your flags</h3><p class="sub">Tap to change: green flag, bonus, red flag, dealbreaker, find out, off. A dealbreaker hides the job; <i>find out</i> never filters, and when a posting is silent it becomes a question for the first call. <a href="/profile">Edit</a></p>${wishes}</div>`;
}

// ---- detail panel ---------------------------------------------------------------------------------------------------

function bestRoute(j, d) {
  const b = j.board || {};
  if (b.status === "found") return {title: `${j.company}'s board`, url: b.url};
  const rs = (d && d.routes) || j.routes || [];
  return rs.find(r => r.kind === "direct" || r.kind === "ats") || rs.find(r => r.kind === "board") || rs[0] || null;
}

function highlight(text, quotes) {
  const lower = text.toLowerCase(), marks = [];
  for (const {q, c} of quotes) for (const piece of q.split(/\.\.\.|…/).map(x => x.trim()).filter(x => x.length > 3)) {
    const i = lower.indexOf(piece.toLowerCase());
    if (i >= 0) marks.push([i, i + piece.length, c]);
  }
  marks.sort((a, b) => a[0] - b[0]);
  let out = "", at = 0;
  for (const [a, b, c] of marks) { if (a < at) continue; out += esc(text.slice(at, a)) + `<mark class="${c}">${esc(text.slice(a, b))}</mark>`; at = b; }
  return out + esc(text.slice(at));
}

function evidence(j, k) {
  const g = j.grade;
  return {
    fit: g ? `${g.met} of ${g.of} asks` : "not graded",
    wishes: g ? `${Object.values(g.wishes).filter(w => w.answer !== "unknown").length} of ${WISHES.filter(w => w.kind !== "off").length} answered` : "not graded",
    level: g ? g.level.why : "not graded",
  }[k];
}

function payStrip(j) {
  const mids = JOBS.filter(x => x.pay).map(x => ({id: x.id, v: (x.pay.min + x.pay.max) / 2, lv: x.market && x.market.level}));
  if (!j.pay || mids.length < 3) return "";
  const m = j.market, me = (j.pay.min + j.pay.max) / 2, step = 20000;
  const vals = mids.map(x => x.v).concat(PROFILE.target ? [PROFILE.target] : []);
  const lo = Math.floor(Math.min(...vals) / step) * step, hi = Math.ceil(Math.max(...vals) / step) * step;
  const pos = v => ((v - lo) / (hi - lo || 1) * 100).toFixed(1);
  const dots = mids.filter(x => x.id !== j.id).map(x => `<i class="${m.scope !== "all" && x.lv === m.level ? "peer" : ""}" style="left:${pos(x.v)}%"></i>`).join("");
  const med = m.median ? `<div class="med" style="left:${pos(m.median)}%"></div><span class="ml" style="left:${pos(m.median)}%">median${m.scope === "all" ? "" : " " + m.level} ${K(m.median)}</span>` : "";
  const tgt = PROFILE.target ? `<i class="tgt" style="left:${pos(PROFILE.target)}%" title="Your target, ${K(PROFILE.target)}"></i>` : "";
  const what = m.scope === "all" ? `all ${mids.length} jobs with pay` : `darker: the ${m.n} ${m.level} jobs, of ${mids.length} with pay`;
  return `<div class="sec"><h4>Pay against this search <span>${what}</span></h4>
    <div class="strip">${dots}${med}${tgt}<i class="me" style="left:${pos(me)}%"></i><span class="lab" style="left:${pos(me)}%">this job ${K(me)}</span><div class="axis"></div></div>
    <div class="scale"><span>${K(lo)}</span><span>${K((lo + hi) / 2)}</span><span>${K(hi)}</span></div>
    <p class="hint">${m.vs == null ? "" : `${signed(m.vs)} against the median for ${m.scope === "all" ? "the search" : m.level + " roles"}. `}${PROFILE.target ? `The green tick is your ${K(PROFILE.target)} target.` : `<a href="/profile">Set a pay target</a> to score pay.`}${j.pays.length > 1 ? ` Boards say: ${j.pays.map(p => `${esc(p.source)} ${money(p)}`).join(", ")}.` : ""}</p></div>`;
}

function pastSection(j) {
  const h = j.history; if (!h) return "";
  return `<div class="sec"><h4>You and ${esc(brand(j.company))} <span><a href="/funnel">funnel</a></span></h4>
    ${h.repost_of ? `<p class="notice bad" style="margin:0 0 10px">This looks like a repost of "${esc(h.repost_of.title)}", which you closed ${ago(h.repost_of.updated)}.</p>` : ""}
    ${h.others.map(o => `<div class="route2">${esc(o.title)}<span>${o.stage === "watching" ? "saved" : esc(o.stage)} · ${ago(o.updated)}</span></div>`).join("")}</div>`;
}

const VERDICT = {blocked: ["You can't take it as you've described yourself", "bad"], unclear: ["It states demands your profile doesn't settle", ""], clears: ["You clear everything it demands", "good"], "not stated": ["It states no residence, authorisation, hours or on-site demands", ""]};

function gateSection(j) {
  const g = j.grade; if (!g || !g.gates) return "";
  const [v, cls] = VERDICT[g.eligible];
  const mk = f => f === "yes" ? ["y", "✓"] : f === "no" ? ["n", "✕"] : ["u", "?"];
  return `<div class="sec"><h4>Dealbreakers <span class="${cls}">${v}${PROFILE.has_elig ? "" : `. <a href="/profile">Say where you can work</a>`}</span></h4>
    ${g.gates.map(x => { const [c, s] = mk(x.fits); return `<div class="ask2"><span class="mk ${c}">${s}</span><div><b>${esc(x.demand)}</b><span class="req">${esc(x.kind)}</span><div class="q2"><span>Posting</span><div>“${esc(x.quote)}”</div></div></div></div>`; }).join("")}</div>`;
}

function tabMatch(j, e) {
  const g = j.grade, t = Math.round(e.total);
  const brk = e.parts.map(p => `<div class="${p.unk ? "u" : ""}" title="${esc(p.d.name)}: ${p.unk ? "unknown" : p.s.toFixed(1)} × ${p.w}${evidence(j, p.d.k) ? " · " + esc(evidence(j, p.d.k)) : ""}"><span>${p.d.name}${S.must.has(p.d.k) ? `<span class="must" style="box-shadow:none;padding:0 0 0 4px">must</span>` : ""}</span><span class="bt"><i style="width:${p.unk ? 0 : p.s * 10}%"></i></span><b>${p.unk ? "unknown" : p.s.toFixed(1)}</b><em>×${p.w}</em></div>`).join("");
  let out = pastSection(j) + gateSection(j) + `<div class="sec"><h4>Why it scores ${t} <span>by your weights · <button class="linkish" data-tune="1">tune</button></span></h4><div class="brk">${brk}</div></div>`;
  if (!g) return out + `<div class="sec"><p class="muted">${PROFILE.has_cv ? "Grade this match to fill in skills, flags and level." : `Add <a href="/profile">your CV</a> to grade it.`}</p></div>` + payStrip(j);
  const mk = m => m === "yes" ? ["y", "✓"] : m === "no" ? ["n", "✕"] : ["p", "~"];
  out += `<div class="sec"><h4>Skills <span>${g.met} of ${g.of} met, every quote checked</span></h4>` + g.asks.map(a => { const [c, s] = mk(a.met); return `<div class="ask2"><span class="mk ${c}">${s}</span><div><b>${esc(a.ask)}</b><span class="req">${a.must ? "required" : "a plus"}</span>
    <div class="q2"><span>Posting</span><div>“${esc(a.posting_quote)}”</div></div>${a.cv_quote ? `<div class="q2 cv"><span>Your CV</span><div>“${esc(a.cv_quote)}”</div></div>` : ""}</div></div>`; }).join("") + `</div>`;
  const wishes = WISHES.filter(w => w.kind !== "off").map(w => {
    const a = g.wishes[w.id] || {answer: "unknown"};
    const good = a.answer === "unknown" || w.kind === "ask" ? null : ["want", "nice"].includes(w.kind) ? a.answer === "yes" : a.answer === "no";
    const [c, s] = good === null ? ["u", "?"] : good ? ["y", "✓"] : ["n", "✕"];
    return `<div class="ask2"><span class="mk ${c}">${s}</span><div><b>${esc(w.text)}</b><span class="req">${KIND_LABEL[w.kind]} · ${a.answer === "unknown" ? "not stated" : a.answer}</span>${a.quote ? `<div class="q2"><span>Posting</span><div>“${esc(a.quote)}”</div></div>` : ""}</div></div>`;
  }).join("");
  if (wishes) out += `<div class="sec"><h4>Your flags</h4>${wishes}</div>`;
  const questions = [...(g.gates || []).filter(x => x.fits === "unclear").map(x => `${x.demand}: does it fit you?`),
    ...WISHES.filter(w => w.kind === "ask" && (g.wishes[w.id] || {answer: "unknown"}).answer === "unknown").map(w => w.text)];
  if (questions.length) out += `<div class="sec"><h4>Ask them on the first call <span>the posting is unclear or silent</span></h4><ul class="qs">${questions.map(q => `<li>${esc(q)}</li>`).join("")}</ul></div>`;
  out += `<div class="sec"><h4>Level <span>${g.level.score == null ? "unknown" : `${g.level.score} of 10`}</span></h4><p>${esc(g.level.why)}</p></div>`;
  out += payStrip(j);
  return out + `<div class="sec"><p class="hint" style="margin:0">Graded by ${esc(g.model)}${g.thin ? " from a snippet only" : ""}. Every quote was checked against the posting and your CV${g.dropped ? `; ${g.dropped} claim${g.dropped > 1 ? "s" : ""} that didn't check out ${g.dropped > 1 ? "were" : "was"} dropped` : ""}.</p></div>`;
}

function tabPosting(j, d) {
  if (!d) return `<div class="sec"><p class="muted">Loading…</p></div>`;
  const quotes = j.grade ? [...j.grade.asks.map(a => ({q: a.posting_quote, c: a.met === "yes" ? "y" : a.met === "no" ? "n" : "p"})), ...Object.values(j.grade.wishes).filter(w => w.quote).map(w => ({q: w.quote, c: "w"}))] : [];
  const hl = (d.highlights || []).map(h => `<h5>${esc(h.title)}</h5><ul>${(h.items || []).map(i => `<li>${highlight(i, quotes)}</li>`).join("")}</ul>`).join("");
  const text = d.description || d.snippet;
  const find = j.text_tried ? `No full posting was found for it.` : `<button class="linkish" data-fulltext="${j.id}">Find the full posting</button> (1 search).`;
  if (!text && !hl) return `<div class="sec"><p class="muted">The boards gave no text for this job. ${find}</p></div>`;
  return `<div class="sec">${quotes.length ? `<p class="hint" style="margin:0 0 12px">What the grade quoted: <mark class="y">you meet it</mark> <mark class="p">partly</mark> <mark class="n">you miss it</mark> <mark class="w">read for a wish</mark></p>` : ""}
    ${!d.description ? `<p class="hint" style="margin:0 0 12px">Only a snippet. ${find}</p>` : ""}
    <div class="posting">${hl}${text ? highlight(text, quotes) : ""}</div></div>`;
}

function tabCompany(j, d) {
  const info = (d && d.company_info) || j.company_info;
  const ratings = [...(j.ratings || [])];
  if (info && info.rating && !ratings.some(r => r.source === "Glassdoor")) ratings.push({source: "Glassdoor", value: info.rating, reviews: info.reviews});
  const rev = S.reviews[j.id], c = (rev && !rev.loading && !rev.error && rev.company) || {};
  const lower = rev && rev.newest_avg != null && c.rating && rev.newest_avg < c.rating - 0.2;
  const stats = ratings.map(r => `<div class="stat"><b>${r.value.toFixed(1)}</b><span>${esc(r.source)}${r.reviews ? `, ${r.reviews.toLocaleString()} reviews` : ""}</span></div>`)
    .concat(rev && rev.newest_avg != null ? [`<div class="stat ${lower ? "warn" : ""}"><b>${rev.newest_avg}</b><span>${rev.newest_n} newest ${esc(rev.role)}s</span></div>`] : [])
    .concat(c.recommend_to_friend_percentage != null ? [`<div class="stat"><b>${esc(c.recommend_to_friend_percentage)}%</b><span>would recommend</span></div>`] : []);
  let out = `<div class="sec"><h4>${esc(brand(j.company))} <span>${info ? "Glassdoor" : ""}</span></h4>
    ${stats.length ? `<div class="stats3">${stats.join("")}</div>` : `<p class="muted">No rating on Glassdoor or Indeed.</p>`}
    ${info ? `<dl class="kv" style="margin-top:14px">${info.industry ? `<dt>Industry</dt><dd>${esc(info.industry)}</dd>` : ""}${info.size ? `<dt>Size</dt><dd>${esc(info.size)}</dd>` : ""}${info.headquarters ? `<dt>Headquarters</dt><dd>${esc(info.headquarters)}</dd>` : ""}</dl>` : ""}
    ${info && info.ratings ? `<div style="margin-top:14px">${Object.entries(info.ratings).map(([k, v]) => `<div class="sub2"><span>${esc(k.replace(/_/g, " ").replace(/^\w/, c => c.toUpperCase()))}</span><span class="bt"><i style="width:${v / 5 * 100}%"></i></span><b>${v.toFixed(1)}</b></div>`).join("")}</div>` : ""}</div>`;
  out += `<div class="sec"><h4>What people in this role say ${rev && rev.total != null ? `<span>${rev.total} reviews by ${esc(rev.role)}s, newest first</span>` : ""}</h4>`;
  if (!rev) out += `<button class="ghost" data-reviews="${j.id}">Read the newest reviews · 2 searches</button>`;
  else if (rev.loading) out += `<p class="muted">Reading…</p>`;
  else if (rev.error) out += `<p class="muted">${esc(rev.error)}</p>`;
  else out += rev.reviews.slice(0, 8).map(v => `<div class="rev"><div class="rm">${"★".repeat(Math.round(v.rating || 0))}${"☆".repeat(5 - Math.round(v.rating || 0))} · ${esc((v.date || "").slice(0, 10))}${v.location ? ` · ${esc(v.location)}` : ""}${v.current_employee ? " · current" : ""}</div>${v.pros ? `<div class="p">${esc(v.pros.slice(0, 220))}</div>` : ""}${v.cons ? `<div class="c">${esc(v.cons.slice(0, 220))}</div>` : ""}</div>`).join("");
  return out + `</div><div class="sec"><button class="ghost" data-hide="${esc(brand(j.company))}">Hide every ${esc(brand(j.company))} listing <kbd>h</kbd></button></div>`;
}

function tabWays(j, d) {
  const b = j.board || {};
  const routes = (d && d.routes) || j.routes || [];
  const best = bestRoute(j, d);
  const kinds = {direct: "the employer", ats: "the employer's system", board: "a job board", aggregator: "an aggregator"};
  let out = `<div class="sec">`;
  if (b.status === "found") out += `<p class="notice">On ${esc(brand(j.company))}'s own ${ATS_NAME[b.ats] || esc(b.ats)} board, one of ${b.open} open roles. <a href="${link(b.url)}" target="_blank" rel="noopener">Open it</a>.</p>`;
  else if (b.status === "not_matched") out += `<p class="notice bad">${esc(brand(j.company))}'s ${ATS_NAME[b.ats] || esc(b.ats)} board has ${b.open} open roles and none with this title. Closest: ${(b.closest || []).map(c => `<a href="${link(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a>`).join(", ")}. Boards rename jobs, so check before you skip it.</p>`;
  else out += `<p class="hint" style="margin:0 0 12px">No public Greenhouse, Lever or Ashby board found for ${esc(brand(j.company))}.</p>`;
  out += `<h4>Apply routes</h4>` + (routes.map(r => `<a class="route2 ${best && best.url === r.url ? "best" : ""}" href="${link(r.url)}" target="_blank" rel="noopener">${esc(r.title || host(r.url))}<span>${kinds[r.kind] || r.kind} · ${esc(site(r.url))}</span></a>`).join("") || `<p class="muted">None found.</p>`) + `</div>`;
  if (d && d.sources) out += `<div class="sec"><h4>Found on</h4>` + d.sources.map(s => s.link ? `<a class="route2" href="${link(s.link)}" target="_blank" rel="noopener">${SOURCE[s.source] || s.source}<span>${s.via ? "via " + esc(s.via) : ""}</span></a>` : `<div class="route2">${SOURCE[s.source] || s.source}<span>${s.via ? "via " + esc(s.via) : ""}</span></div>`).join("") + `</div>`;
  return out;
}

async function loadDetail(id) {
  if (S.details[id]) return;
  S.details[id] = await (await fetch(`/api/job/${id}`)).json();
  if (S.sel === id) renderDetail();
}

function renderDetail() {
  if (S.panel !== "detail") return;
  const box = $("detail"), j = JOBS.find(x => x.id === S.sel);
  if (!j) { box.innerHTML = ""; return; }
  const e = evaluate(j), d = S.details[j.id], route = bestRoute(j, d), t = Math.round(e.total), m = j.market || {};
  const facts = [
    j.pay ? `<span class="fact" title="${esc(payWhere(j))}">${money(j.pay)} base${j.pay.estimate ? `, ${esc(j.pay.source)} estimate` : ""}</span>` : `<span class="fact">Pay not stated</span>`,
    m.odd ? `<span class="fact bad">Check the pay: ${esc(m.odd)}</span>` : "",
    m.vs != null ? `<span class="fact ${m.vs > 4 ? "good" : m.vs < -4 ? "bad" : ""}">${signed(m.vs)} vs market</span>` : "",
    j.rating ? `<span class="fact">★ ${j.rating.value.toFixed(1)} ${esc(j.rating.source)}</span>` : "",
    j.grade ? `<span class="fact">${j.grade.met} of ${j.grade.of} skills</span>` : "",
    `<span class="fact ${["found", "direct"].includes(j.way) ? "good" : j.way === "not_matched" ? "bad" : ""}">${WAY[j.way]}</span>`,
    j.mode === "hybrid" ? `<span class="fact">Hybrid</span>` : "",
  ].join("");
  const body = {match: () => tabMatch(j, e), posting: () => tabPosting(j, d), company: () => tabCompany(j, d), ways: () => tabWays(j, d)}[S.tab]();
  box.innerHTML = `<button class="closex" data-close="1" aria-label="Close">×</button>
    <div class="ph-head"><div class="ph-top">${logo(j)}<div class="who"><b>${esc(brand(j.company))}</b><span>${esc(j.mode === "remote" ? "Remote" : j.location || "Place unknown")} · ${j.days == null ? "date unknown" : j.days === 0 ? "posted today" : `posted ${j.days} days ago`} · found on ${listed(j.sources.map(s => SOURCE[s] || s))}</span></div>${ring(t)}</div>
      <h2>${esc(j.title)}</h2>
      <p class="verdict">${e.fails.length ? `<b class="bad">Hidden: ${esc(e.fails.join(", "))}.</b>` : `<b>${verdict(j, t)}.</b>`} ${j.grade ? esc(j.grade.summary) : "Skills, flags and level count as unknown until it's graded."}</p>
      <div class="facts">${facts}</div>
      <div class="ph-acts">
        ${route ? `<a class="btn go" href="${link(route.url)}" target="_blank" rel="noopener" id="applyBtn">Apply on ${esc(site(route.url) || route.title)} <kbd>↵</kbd></a>` : ""}
        ${!j.stage ? `<button class="ghost" data-watch="${j.id}">Save <kbd>s</kbd></button>` : PRESENT.includes(j.stage) ? `<button class="ghost" data-sent="${j.id}">Mark sent <kbd>m</kbd></button>` : `<a class="btn ghost" href="/funnel">In funnel: ${esc(j.stage)}</a>`}
        ${j.passed ? `<button class="ghost" data-unpass="${j.id}">Undo not for me</button>` : `<button class="ghost" data-ask="1">Not for me <kbd>x</kbd></button>`}
      </div>
      ${route && j.way === "found" ? `<p class="hint" style="margin:10px 0 0">Apply opens the employer's own posting; the ${listed(j.sources.map(s => SOURCE[s] || s))} listing is under Ways in.</p>` : ""}
      ${S.asking ? `<div class="reasons"><span>Why not?</span>${REASONS.map(([k, l], i) => `<button data-reason="${k}">${l} <kbd>${i + 1}</kbd></button>`).join("")}<button class="linkish" data-ask="0">cancel</button></div>` : ""}
    </div>
    <nav class="tabs2" role="tablist">${TABS.map(([k, l], i) => `<button role="tab" aria-selected="${S.tab === k}" class="${S.tab === k ? "on" : ""}" data-tab="${k}" title="Key ${i + 1}">${l}</button>`).join("")}</nav>
    ${body}
    <div class="sec"><p class="keys"><span><kbd>j</kbd> <kbd>k</kbd> next, previous</span><span><kbd>1</kbd>–<kbd>4</kbd> tabs</span><span><kbd>↵</kbd> apply</span><span><kbd>s</kbd> save</span><span><kbd>m</kbd> mark sent</span><span><kbd>x</kbd> not for me</span><span><kbd>h</kbd> hide company</span><span><kbd>esc</kbd> close</span></p></div>`;
  if (!d) loadDetail(j.id);
}

function openPanel(which) {
  S.panel = which;
  $("detail").classList.toggle("open", which === "detail");
  $("tune").classList.toggle("open", which === "tune");
  document.body.classList.toggle("with-detail", which === "detail");
  document.body.classList.toggle("with-tune", which === "tune");
  if (which === "tune") renderTune();
  if (which === "detail") renderDetail();
  if (which !== "detail") history.replaceState(null, "", location.pathname + (which === "tune" ? "#tune" : ""));
  renderBar();
}

function select(id, open = S.panel === "detail") {
  S.sel = id; S.asking = false;
  document.querySelectorAll(".card.sel").forEach(el => el.classList.remove("sel"));
  const el = document.querySelector(`.card[data-id="${id}"]`);
  if (el) { el.classList.add("sel"); el.scrollIntoView({block: "nearest", behavior: "smooth"}); }
  if (open) { openPanel("detail"); $("detail").scrollTop = 0; history.replaceState(null, "", `#open=${id}&tab=${S.tab}`); }
}

// ---- actions --------------------------------------------------------------------------------------------------------

let saveTimer;
function savePrefs() { clearTimeout(saveTimer); saveTimer = setTimeout(() => post("/api/prefs", {weights: S.w, unknown: S.unknown, musts: [...S.must], line: S.line}), 400); }
function rerank() { renderBar(); renderTune(); renderList(); renderNotes(); renderDetail(); }
function sent(j) { j.stage = "sent"; post(`/api/job/${j.id}/track`, {stage: "sent"}); renderList(false); renderDetail(); }
function watch(j) { if (!j.stage) { j.stage = "watching"; post(`/api/job/${j.id}/track`, {stage: "watching"}); renderList(false); renderDetail(); } }
function pass(j, reason) { const next = S.order[S.order.indexOf(j.id) + 1]; j.passed = reason; S.asking = false; post(`/api/job/${j.id}/pass`, {reason}); renderList(); renderNotes(); if (next) select(next); else renderDetail(); }
function hideCompany(name) { S.hidden.add(name); post("/api/company/hide", {name}); renderList(); renderNotes(); renderDetail(); }
async function refresh() { JOBS = await (await fetch(`/api/s/${SID}/jobs`)).json(); }
async function pollGrade() {
  const s = await (await fetch(`/api/s/${SID}`)).json();
  grading = s.grading;
  if (grading && grading.state === "running") {
    if (grading.done !== S.lastDone) { S.lastDone = grading.done; await refresh(); renderTune(); renderList(); renderDetail(); }
    else if (String(grading.reading_ids) !== S.lastReading) renderList(false);
    S.lastReading = String(grading.reading_ids);
    renderNotes();
    setTimeout(pollGrade, 2000);
  } else { await refresh(); rerank(); }
}
const closeMenus = () => document.querySelectorAll(".menu.open").forEach(m => m.classList.remove("open"));

document.addEventListener("click", async ev => {
  const dot = ev.target.closest("[data-dot]");
  if (dot) return select(dot.dataset.dot, true);
  const t = ev.target.closest("button, a, .card");
  if (!ev.target.closest(".menu")) closeMenus();
  if (!t) return;
  const sel = JOBS.find(x => x.id === S.sel), d = t.dataset;
  if (t.tagName === "A") return;
  if (t.classList.contains("card")) return select(d.id, true);
  if (d.menu) { const m = $(d.menu), was = m.classList.contains("open"); closeMenus(); m.classList.toggle("open", !was); return; }
  if (d.preset) { S.w = {...PRESETS[d.preset]}; savePrefs(); return rerank(); }
  if (d.tune) return openPanel(S.panel === "tune" ? null : "tune");
  if (d.w) { S.w[d.w] = +d.v; savePrefs(); return rerank(); }
  if (d.must) { S.must.has(d.must) ? S.must.delete(d.must) : S.must.add(d.must); savePrefs(); return rerank(); }
  if (d.unknown) { S.unknown = d.unknown; savePrefs(); return rerank(); }
  if (d.wish) { const w = WISHES.find(x => x.id === d.wish); w.kind = KINDS[(KINDS.indexOf(w.kind) + 1) % KINDS.length]; post("/api/wishes/kind", {id: w.id, kind: w.kind}); return rerank(); }
  if (d.quick) { S.quick.has(d.quick) ? S.quick.delete(d.quick) : S.quick.add(d.quick); renderBar(); return renderList(); }
  if (d.group) { S.group = !S.group; renderBar(); return renderList(false); }
  if (d.sort) { S.sort = d.sort; closeMenus(); renderBar(); return renderList(); }
  if (d.clear) { S.filter = ""; $("filter").value = ""; S.quick.clear(); renderBar(); return renderList(); }
  if (d.showhidden) { S.showHidden = !S.showHidden; return renderList(false); }
  if (d.below) { S.showBelow = !S.showBelow; return renderList(false); }
  if (d.grade) { grading = await (await post(`/api/s/${SID}/grade`, {fetch: !$("fetchText") || $("fetchText").checked, limit: d.grade === "all" ? null : +d.grade})).json(); renderNotes(); return pollGrade(); }
  if (d.bump) { S.w[d.bump] = Math.min(5, S.w[d.bump] + 1); S.handled.add(d.bump); savePrefs(); return rerank(); }
  if (d.dismiss) { S.handled.add(d.dismiss); return renderNotes(); }
  if (d.tab) { S.tab = d.tab; history.replaceState(null, "", `#open=${S.sel}&tab=${S.tab}`); return renderDetail(); }
  if (d.close) return openPanel(null);
  if (d.sent) { const j = JOBS.find(x => x.id === d.sent); return j && sent(j); }
  if (d.watch) { ev.stopPropagation(); const j = JOBS.find(x => x.id === d.watch); return j && watch(j); }
  if (d.ask) { S.asking = d.ask === "1"; return renderDetail(); }
  if (d.reason && sel) return pass(sel, d.reason);
  if (d.unpass && sel) { sel.passed = null; post(`/api/job/${sel.id}/unpass`); renderList(); return renderDetail(); }
  if (d.hide) return hideCompany(d.hide);
  if (d.reviews) { const id = d.reviews; S.reviews[id] = {loading: true}; renderDetail(); S.reviews[id] = await (await fetch(`/api/job/${id}/reviews`)).json(); return renderDetail(); }
  if (d.fulltext) {
    t.disabled = true; t.textContent = "Looking…";
    const r = await (await post(`/api/job/${d.fulltext}/fulltext`)).json();
    delete S.details[d.fulltext]; await refresh(); renderList(false); renderNotes(); renderDetail();
  }
});

$("filter").addEventListener("input", e => { S.filter = e.target.value; renderList(false); });
document.addEventListener("change", e => { if (e.target.id === "fetchText") { S.fetch = e.target.checked; renderNotes(); } });

document.addEventListener("keydown", ev => {
  if (["INPUT", "TEXTAREA", "SELECT"].includes(ev.target.tagName)) { if (ev.key === "Escape") { ev.target.value = ""; S.filter = ""; ev.target.blur(); renderList(false); } return; }
  if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
  const o = S.order, i = o.indexOf(S.sel), j = JOBS.find(x => x.id === S.sel), k = ev.key;
  if (S.asking && j && /^[1-6]$/.test(k)) { pass(j, REASONS[+k - 1][0]); ev.preventDefault(); return; }
  if (k === "j" || k === "ArrowDown" || k === "ArrowRight") { if (o.length) select(o[Math.min(o.length - 1, i + 1)]); }
  else if (k === "k" || k === "ArrowUp" || k === "ArrowLeft") { if (o.length) select(o[Math.max(0, i - 1)]); }
  else if (k === "/") $("filter").focus();
  else if (k === "Enter" || k === "o") { if (S.panel === "detail" && k === "Enter" && $("applyBtn")) $("applyBtn").click(); else if (j) select(j.id, true); }
  else if ((k === "s" || k === "w") && j) watch(j);
  else if (k === "m" && j && PRESENT.includes(j.stage)) sent(j);
  else if (k === "x" && j) { if (S.panel !== "detail") select(j.id, true); S.asking = !S.asking; renderDetail(); }
  else if (k === "h" && j) hideCompany(j.company);
  else if (k === "g") { S.group = !S.group; renderBar(); renderList(false); }
  else if (k === "t") openPanel(S.panel === "tune" ? null : "tune");
  else if (/^[1-4]$/.test(k) && S.panel === "detail") { S.tab = TABS[+k - 1][0]; renderDetail(); }
  else if (k === "Escape") { if (S.asking) { S.asking = false; renderDetail(); } else { closeMenus(); openPanel(null); } }
  else return;
  ev.preventDefault();
});

$("sight").addEventListener("pointerdown", dragLine);
addEventListener("resize", () => renderList(false));
const hash = new URLSearchParams(location.hash.slice(1));
const opened = hash.get("open");
if (TABS.some(t => t[0] === hash.get("tab"))) S.tab = hash.get("tab");
renderBar(); renderList(false);
S.sel = opened && JOBS.find(x => x.id === opened) ? opened : S.order[0] || null;
renderList(false); renderNotes();
if (opened && S.sel === opened) { select(opened, true); document.querySelector(`.card[data-id="${S.sel}"]`)?.scrollIntoView({block: "center"}); }
if (hash.has("tune")) openPanel("tune");
fetch(`/api/s/${SID}`).then(r => r.json()).then(s => { grading = s.grading; renderNotes(); if (s.grading && s.grading.state === "running") pollGrade(); });
