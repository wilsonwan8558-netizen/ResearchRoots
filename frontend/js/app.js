// ResearchRoots frontend: plain JavaScript, no build step. All data comes from /api.
const state = { busy: false, agentIds: new Set(), corpus: null, list: "established", selected: null, compare: null, cy: null, status: null };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (x, d = 3) => (x === null || x === undefined ? "–" : Number(x).toFixed(d));

async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
  if (!res.ok && !data.ai_enabled && data.error) throw new Error(data.message || data.error);
  return data;
}

function notice(text) { $("notice").textContent = text || ""; $("notice").classList.toggle("hidden", !text); }

// ---------- corpus, list, graph ----------
// One teal hue for every node; year only shifts it slightly (old -> new), matching the CSS legend.
// Strength (ranking score) is shown by opacity, not by darker colour.
const RAMP = [[64, 156, 148], [31, 118, 111]];
const mix = (t, k = 0) => `rgb(${RAMP[0].map((a, i) => Math.round(a + (RAMP[1][i] - a) * t + k * (255 - a))).join(",")})`;
const yearColor = (t) => mix(t);
const yearGlow = (t) => mix(t, 0.45);  // lighter centre of the soft radial gradient
const nodeOf = (id) => state.corpus.graph.nodes.find((n) => n.id === id);

function showCorpus(data, keepSelection = false) {
  state.corpus = data;
  if (!keepSelection) { state.selected = null; state.compare = null; }
  const p = data.provenance;
  const anchor = p.anchor && nodeOf(p.anchor);
  const source = (p.mode === "live" ? `OpenAlex · ${data.as_of}` : `frozen MBRL dataset · ${data.as_of}`) + (anchor ? ` · centred on ${anchor.label}` : "");
  $("corpus-title").innerHTML = `${esc(data.topic)}<small>${esc(source)} · top ${Math.min(data.shown, data.corpus_size)} of ${data.corpus_size} papers</small>`;
  refreshNotice();
  renderList(); renderGraph();
  if (!keepSelection || !state.selected) $("details").innerHTML = '<p class="muted">Select a paper in the list or graph.</p>';
}

function refreshNotice() {
  const data = state.corpus;
  notice(data.notice && (data.fallback || data.provenance.mode === "live") ? data.notice : "");
}

function renderList() {
  const rows = state.corpus[state.list];
  $("ranking").innerHTML = rows.length ? rows.map((r) => {
    const n = nodeOf(r.id) || {};
    return `<li data-id="${esc(r.id)}" class="${r.id === state.selected ? "selected" : ""}">
      <span class="rank">#${r.rank}</span> <span class="t">${esc(r.title || r.id)}</span>
      <div class="m"><span>${esc((n.authors || []).join(", "))}</span><span>${esc(n.year || "")}</span></div></li>`;
  }).join("") : '<li class="muted">No eligible papers for this list.</li>';
}

function renderGraph() {
  const ids = new Set(state.corpus[state.list].map((r) => r.id));
  state.agentIds.forEach((id) => nodeOf(id) && ids.add(id));  // papers cited by the agent are always drawn
  const nodes = state.corpus.graph.nodes.filter((n) => ids.has(n.id));
  const edges = state.corpus.graph.edges.filter((e) => ids.has(e.source) && ids.has(e.target));
  const years = nodes.map((n) => +n.year).filter(Boolean);
  const y0 = Math.min(...years), y1 = Math.max(...years);
  $("year-min").textContent = isFinite(y0) ? y0 : ""; $("year-max").textContent = isFinite(y1) ? y1 : "";
  const cites = nodes.map((n) => Math.sqrt(n.citations || 0));
  const cMin = Math.min(...cites), cSpan = Math.max(...cites) - cMin || 1;
  // Influence = score in the current ranking -> opacity (high influence = more opaque).
  const scores = Object.fromEntries(state.corpus[state.list].map((r) => [r.id, r.score]));
  const sMax = Math.max(...Object.values(scores), 1e-9), sMin = Math.min(...Object.values(scores));
  const influence = (id) => ((scores[id] ?? sMin) - sMin) / (sMax - sMin || 1);
  const top = new Set(state.corpus[state.list].slice(0, 8).map((r) => r.id));  // labelled by default
  const anchorId = state.corpus.provenance.anchor || "";
  if (state.cy) state.cy.destroy();
  state.cy = cytoscape({
    container: $("graph"), minZoom: 0.2, maxZoom: 3,
    elements: [
      ...nodes.map((n) => ({ classes: [state.agentIds.has(n.id) ? "cited" : "", n.id === anchorId ? "anchor" : "",
                                       top.has(n.id) || state.agentIds.has(n.id) || n.id === anchorId ? "key" : ""].join(" "),
        data: { id: n.id, label: n.label,
        size: 16 + 30 * (Math.sqrt(n.citations || 0) - cMin) / cSpan,  // citations -> size, compressed range
        alpha: Math.max(0.22 + 0.78 * influence(n.id), state.agentIds.has(n.id) || n.id === anchorId ? 0.85 : 0),  // ringed papers stay solid
        color: yearColor(+n.year && y1 > y0 ? (+n.year - y0) / (y1 - y0) : 0.5),
        glow: yearGlow(+n.year && y1 > y0 ? (+n.year - y0) / (y1 - y0) : 0.5) } })),
      ...edges.map((e, i) => ({ data: { id: "e" + i, source: e.source, target: e.target } })),
    ],
    style: [
      { selector: "node", style: { width: "data(size)", height: "data(size)", "background-color": "data(color)", "background-opacity": "data(alpha)",
        "background-fill": "radial-gradient", "background-gradient-stop-colors": (n) => `${n.data("glow")} ${n.data("color")}`,
        "background-gradient-stop-positions": "0% 85%",
        label: "", "font-size": 11, color: "#1f2933", "text-valign": "bottom", "text-halign": "center", "text-margin-y": 2,
        "text-outline-color": "#fff", "text-outline-width": 2, "text-outline-opacity": 0.85, "min-zoomed-font-size": 7,
        "border-width": 1, "border-color": "data(color)", "border-opacity": "data(alpha)",
        "transition-property": "opacity, text-opacity", "transition-duration": "0.4s" } },
      // Labels: key papers (anchor, top-ranked, agent-cited) always; others on hover, selection or zoom.
      { selector: "node.key, node.hover, node:selected, node.near, node.nb", style: { label: "data(label)" } },
      { selector: "node.hover", style: { "z-index": 10, "font-weight": 700 } },
      { selector: "node.quiet", style: { "text-opacity": 0 } },
      { selector: "node.faded", style: { opacity: 0.35 } },
      { selector: "node.anchor", style: { "z-index": 9, "border-width": 5, "border-color": "#0e4f4b", "border-opacity": 1, "font-weight": 700, "font-size": 13 } },
      { selector: "node.cited", style: { "border-width": 4, "border-color": "#d97706", "border-opacity": 1, "font-weight": 700 } },
      { selector: "node:selected", style: { "border-width": 4, "border-color": "#8e3b78", "border-opacity": 1, color: "#8e3b78", "font-weight": 700 } },
      { selector: "edge", style: { width: 0.6, "line-color": "#a3b1bc", opacity: 0.12, "curve-style": "straight",
        "target-arrow-shape": "triangle", "target-arrow-color": "#9aa5b1", "arrow-scale": 0.5,
        "transition-property": "opacity", "transition-duration": "0.5s" } },
      { selector: "edge.hidden", style: { opacity: 0 } },
      { selector: "edge.dim", style: { opacity: 0.04 } },
      { selector: "edge.hov", style: { width: 1, opacity: 0.45, "line-color": "#5f7f7c", "target-arrow-color": "#5f7f7c", "z-index": 4 } },
      { selector: "edge.hl", style: { width: 1.3, opacity: 0.7, "line-color": "#1f5f5a", "target-arrow-color": "#1f5f5a", "z-index": 5 } },
    ],
  });
  layoutGraph();
  const cy = state.cy;
  cy.on("tap", "node", (ev) => selectPaper(ev.target.id()));
  cy.on("tap", (ev) => { if (ev.target === cy) clearHighlight(); });
  cy.on("mouseover", "node", (ev) => { ev.target.addClass("hover"); ev.target.connectedEdges().addClass("hov"); });
  cy.on("mouseout", "node", (ev) => { ev.target.removeClass("hover"); ev.target.connectedEdges().removeClass("hov"); });
  cy.on("zoom", () => cy.nodes().toggleClass("near", cy.zoom() > 1.6 * (state.baseZoom || 1)));
  $("graph-info").textContent = `${nodes.length} papers · ${edges.length} citations between them` +
    (anchorId ? " · dark ring = most relevant paper" : "") +
    (state.agentIds.size ? ` · orange ring = cited by the agent (${state.agentIds.size})` : "");
  if (state.selected && ids.has(state.selected)) highlight(state.selected);
}

// Force layout computed off-screen, stretched to the pane's shape, then played once as an
// expansion from the most relevant paper: nodes spring out (slight overshoot), edges and labels fade in.
// Papers without citation links sit on a ring around the network.
function layoutGraph() {
  const cy = state.cy;
  const anchor = cy.getElementById(state.corpus.provenance.anchor || "");
  const isolated = cy.nodes().filter((n) => n.degree(false) === 0 && n.id() !== anchor.id());
  const linked = cy.elements().not(isolated);
  // Everything below is arranged around one centre: the anchor paper when there is one.
  const centre = () => (anchor.length ? { ...anchor.position() } : (({ x1, x2, y1, y2 }) => ({ x: (x1 + x2) / 2, y: (y1 + y2) / 2 }))(linked.nodes().boundingBox()));
  const around = (nodes, o, fx, fy = fx) => nodes.forEach((n) => { const p = n.position(); n.position({ x: o.x + (p.x - o.x) * fx(p), y: o.y + (p.y - o.y) * fy(p) }); });
  if (linked.nodes().length) {
    linked.layout({ name: "cose", animate: false, randomize: true, fit: false, padding: 20,
                    nodeRepulsion: (n) => 60000 + 1500 * n.data("size"), idealEdgeLength: () => 90, edgeElasticity: () => 200,
                    nodeOverlap: 40, gravity: 2, numIter: 2500, componentSpacing: 80, nodeDimensionsIncludeLabels: false }).run();
    // Force layouts pack the well-connected core and push stragglers out. Even this out radially
    // around the centre (r -> rmax * (r/rmax)^0.6): the core opens up, outliers come closer, angles are kept.
    const o = centre();
    const rmax = Math.max(...linked.nodes().map((n) => Math.hypot(n.position().x - o.x, n.position().y - o.y)), 1);
    around(linked.nodes(), o, (p) => { const r = Math.hypot(p.x - o.x, p.y - o.y) || 1; return rmax * Math.pow(r / rmax, 0.6) / r; });
    // Fill the pane: stretch the (roughly round) layout towards the pane's aspect ratio.
    const bb = linked.nodes().boundingBox();
    const want = (cy.width() || 1) / (cy.height() || 1), have = (bb.w || 1) / (bb.h || 1);
    const sx = Math.min(Math.max(Math.sqrt(want / have), 0.75), 1.6);
    around(linked.nodes(), o, () => sx, () => 1 / sx);
  }
  const o = centre();
  const reach = (axis) => Math.max(120, ...linked.nodes().map((n) => Math.abs(n.position()[axis] - o[axis])));
  const rx = reach("x") + 50, ry = reach("y") + 50;
  isolated.forEach((node, i) => {
    const angle = i * 2.39996;                      // golden angle
    const r = 1 + 0.15 * ((i * 0.618) % 1);         // slight radial jitter, deterministic
    node.position({ x: o.x + rx * r * Math.cos(angle), y: o.y + ry * r * Math.sin(angle) });
  });
  // Scale positions (not the zoom) so the graph fits with the centre in the middle of the pane;
  // nodes and labels keep their on-screen size.
  const half = (axis) => Math.max(1, ...cy.nodes().map((n) => Math.abs(n.position()[axis] - o[axis]) + n.data("size") / 2));
  const k = Math.min(Math.max(Math.min((cy.width() / 2 - 40) / half("x"), (cy.height() / 2 - 40) / half("y")), 0.3), 1.5);
  around(cy.nodes(), o, () => k);
  if (k > 0.3) cy.viewport({ zoom: 1, pan: { x: cy.width() / 2 - o.x, y: cy.height() / 2 - o.y } });
  else cy.fit(undefined, 40);
  state.baseZoom = cy.zoom();
  // Expansion animation, only here (a new graph); selecting a paper never re-runs it.
  const origin = o;  // the anchor itself never moves
  const finals = cy.nodes().map((n) => [n, { ...n.position() }]);
  cy.edges().addClass("hidden"); cy.nodes().addClass("quiet");
  finals.forEach(([n]) => n.position({ ...origin }));
  const span = Math.max(...finals.map(([, p]) => Math.hypot(p.x - origin.x, p.y - origin.y)), 1);
  finals.forEach(([n, p]) => n.animate({ position: p },
    { duration: 900 + 300 * Math.hypot(p.x - origin.x, p.y - origin.y) / span, easing: "cubic-bezier(0.34, 1.45, 0.64, 1)" }));
  setTimeout(() => cy === state.cy && cy.edges().removeClass("hidden"), 650);
  setTimeout(() => cy === state.cy && cy.nodes().removeClass("quiet"), 1050);
}

function clearHighlight() { state.cy.elements().unselect().removeClass("hl faded dim nb"); }
function highlight(id) {
  clearHighlight();
  const node = state.cy.getElementById(id);
  if (!node.length) return;
  node.select();
  const hood = node.closedNeighborhood();
  state.cy.nodes().not(hood).addClass("faded");
  hood.nodes().addClass("nb");  // label the papers it cites and is cited by
  state.cy.edges().addClass("dim");
  node.connectedEdges().removeClass("dim").addClass("hl");
}

// ---------- paper details ----------
function historySvg(rows) {
  if (!rows.length) return '<p class="muted">No yearly citation data.</p>';
  const max = Math.max(...rows.map((r) => r.cited_by_count), 1), w = 360, h = 90, bw = w / rows.length;
  return `<svg width="${w}" height="${h + 16}">${rows.map((r, i) => {
    const bh = (h * r.cited_by_count) / max;
    return `<rect x="${i * bw + 1}" y="${h - bh}" width="${bw - 2}" height="${bh}" fill="#2a7f7a"><title>${r.year}: ${r.cited_by_count}</title></rect>` +
      (i % Math.ceil(rows.length / 6) === 0 ? `<text x="${i * bw}" y="${h + 12}" font-size="10" fill="#6b7280">${r.year}</text>` : "");
  }).join("")}</svg>`;
}

const links = (items) => items.length ? `<ul class="linklist">${items.slice(0, 15).map((x) => `<li><a data-id="${esc(x.id)}">${esc(x.title || x.id)}</a></li>`).join("")}</ul>${items.length > 15 ? `<small class="muted">+${items.length - 15} more</small>` : ""}` : '<p class="muted">None in this corpus.</p>';

async function selectPaper(id) {
  state.selected = id; renderList(); if (state.cy) highlight(id);
  document.querySelector(`#ranking li[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "nearest" });
  const p = await api(`/api/corpus/${state.corpus.corpus_id}/paper/${encodeURIComponent(id)}`);
  const authors = p.authors.map((a) => a.name).filter(Boolean);
  const comparing = state.compare && state.compare !== id;
  $("details").innerHTML = `
    <h2>${esc(p.title)}</h2>
    <div class="authors">${esc(authors.slice(0, 6).join(", "))}${authors.length > 6 ? ` +${authors.length - 6} authors` : ""}</div>
    <div class="facts"><span>${esc((p.publication_date || "").slice(0, 4) || "n.d.")}</span><span>${p.citation_count ?? "?"} citations</span>
      ${p.ranks.established ? `<span class="chip">Rank #${p.ranks.established}</span>` : ""}
      <a href="${esc(p.id)}" target="_blank">OpenAlex</a>${p.doi ? `<a href="${esc(p.doi)}" target="_blank">DOI</a>` : ""}</div>
    <div class="abstract">${p.abstract ? esc(p.abstract) : '<span class="muted">No abstract available.</span>'}</div>
    <div class="section"><h3>AI analysis</h3><div class="btn-row">
      <button id="btn-summary">Summarize</button>
      <button id="btn-compare">${comparing ? "Compare with A" : "Set as paper A to compare"}</button></div>
      <div id="summary-out"></div>
      <div id="relation-out">${comparing ? `<small class="muted">A: ${esc(titleOf(state.compare))}</small>` : ""}</div></div>
    <div class="section"><h3>Citations per year</h3>${historySvg(p.counts_by_year)}</div>
    <div class="section"><h3>Cites (shown corpus)</h3>${links(p.references_in_corpus)}</div>
    <div class="section"><h3>Cited by (shown corpus)</h3>${links(p.cited_by_in_corpus)}</div>`;
  $("btn-summary").onclick = () => runSummary(id);
  $("btn-compare").onclick = () => (comparing ? runRelation(state.compare, id) : ((state.compare = id), selectPaper(id)));
}

const titleOf = (id) => nodeOf(id)?.title || id;

function aiMessage(d) { return `<div class="ai-box">${esc(d.message || d.error || "AI unavailable")}</div>`; }

async function runSummary(id) {
  const out = $("summary-out"); out.innerHTML = '<div class="ai-box">Generating…</div>';
  try {
    const d = await api(`/api/corpus/${state.corpus.corpus_id}/summary`, { paper_id: id });
    if (d.ai_enabled === false || d.error) return (out.innerHTML = aiMessage(d));
    if (!d.available) return (out.innerHTML = `<div class="ai-box">${esc(d.reason)}</div>`);
    out.innerHTML = `<div class="ai-box"><span class="tag inferred">AI-generated · ${esc(d.model)}</span>
      <p>${esc(d.summary)}</p><p><b>Contribution:</b> ${esc(d.contribution)}</p>
      ${d.evidence_verified ? `<p><span class="tag verified">quote found in abstract</span> “${esc(d.evidence_quote)}”</p>` : '<p><span class="tag">evidence quote could not be verified</span></p>'}</div>`;
  } catch (e) { out.innerHTML = aiMessage({ message: e.message }); }
}

async function runRelation(a, b) {
  const out = $("relation-out"); out.innerHTML = '<div class="ai-box">Analysing…</div>';
  try {
    const d = await api(`/api/corpus/${state.corpus.corpus_id}/relation`, { a, b });
    const cites = d.verified_citations.length
      ? d.verified_citations.map((e) => `<p><span class="tag verified">verified citation</span> ${esc(titleOf(e.citing_id))} → cites → ${esc(titleOf(e.cited_id))}</p>`).join("")
      : '<p><span class="tag">no direct citation in OpenAlex data</span></p>';
    const inferred = d.inferred
      ? `<p><span class="tag inferred">LLM inferred · ${esc(d.inferred.model)}</span> <b>${esc(d.inferred.relationship)}</b>: ${esc(d.inferred.explanation)}</p>`
      : `<p class="muted">${esc(d.message || "")}</p>`;
    out.innerHTML = `<div class="ai-box"><small class="muted">A: ${esc(titleOf(a))}<br>B: ${esc(titleOf(b))}</small>${cites}<p>Shared references: ${d.shared_references}</p>${inferred}</div>`;
  } catch (e) { out.innerHTML = aiMessage({ message: e.message }); }
  state.compare = null;
}

let filterTimer;
async function filterCorpus() {
  clearTimeout(filterTimer);
  filterTimer = setTimeout(async () => {
    const q = $("filter").value.trim();
    if (!q) return renderList();
    const d = await api(`/api/corpus/${state.corpus.corpus_id}/search?q=${encodeURIComponent(q)}`);
    $("ranking").innerHTML = d.items.map((r) => `<li data-id="${esc(r.id)}"><span class="t">${esc(r.title)}</span><div class="m"><span>match ${fmt(r.lexical_overlap, 2)}</span><span>${esc((r.publication_date || "").slice(0, 4))}</span></div></li>`).join("") || '<li class="muted">No matches.</li>';
  }, 250);
}

// ---------- other pages ----------
async function loadStatus() {
  const s = await api("/api/status"); state.status = s;
  const ai = s.llm.enabled;
  $("ai-badge").textContent = ai ? `AI: ${s.llm.provider} (${s.llm.model})` : "AI: off";
  $("ai-badge").className = ai ? "on" : "";
  document.querySelector('#agent-mode option[value="compact"]').textContent = `Compact pipeline · Ollama ${s.llm.ollama_model}`;
  document.querySelector('#agent-mode option[value="native"]').textContent = ai ? `Native agent · ${s.llm.provider} ${s.llm.model}` : "AI off: papers and graph only";
  $("status").innerHTML = `<h2>System status</h2><table>
    <tr><th>Component</th><th>State</th></tr>
    <tr><td>Application</td><td>${esc(s.status)} · v${esc(s.version)}</td></tr>
    <tr><td>Data source</td><td>live OpenAlex · fallback: frozen ${esc(s.data.snapshot.topic)} dataset (${s.data.snapshot.papers} papers, ${esc(s.data.snapshot.as_of)})</td></tr>
    <tr><td>OpenAlex API key</td><td>${s.data.openalex_key_present ? "present" : "not set (anonymous access)"}</td></tr>
    <tr><td>LLM provider</td><td>${esc(s.llm.provider)} ${ai ? "· " + esc(s.llm.model) : "· AI features disabled"} ${s.llm.error ? "· " + esc(s.llm.error) : ""}
      ${s.llm.credentials_present === false ? "· API key missing" : ""}</td></tr>
    <tr><td>MCP</td><td>${esc(s.mcp.transport)} · ${s.mcp.tools} tools · <button id="btn-ready">Run MCP check</button> <span id="ready-out"></span></td></tr></table>`;
  $("btn-ready").onclick = async () => { $("ready-out").textContent = "checking…"; const r = await fetch("/ready").then((x) => x.json()); $("ready-out").textContent = `${r.status}${r.tools ? ` · ${r.tools} tools` : ""}`; };
}

async function loadEvaluation() {
  const d = await api("/api/evaluation");
  $("evaluation").innerHTML = `<h2>Agent evaluation (existing results)</h2><p class="muted">${esc(d.note)}</p>
    <table><tr><th>System</th><th>Model</th><th>Agent tasks passed</th><th>MCP protocol</th><th>Schema-invalid outputs</th><th>Unsupported evidence</th><th>Mean latency</th></tr>
    ${d.evaluations.map((e) => `<tr><td>${esc(e.provider)}</td><td>${esc(e.model)}</td><td><b>${e.agent_task_passed}/${e.agent_task_total}</b></td><td>${e.protocol_passed}/${e.protocol_total}</td><td>${e.schema_invalid_outputs}</td><td>${e.unsupported_evidence_outputs}</td><td>${fmt(e.mean_task_latency_s, 1)} s</td></tr>`).join("")}</table>
    ${d.evaluations.map((e) => `<h3>${esc(e.name)} <small class="muted">${esc(e.file)}</small></h3><p>${e.cases.map((c) => `<span class="tag ${c.passed ? "verified" : "inferred"}" title="${esc(c.failures.join("; "))}">${esc(c.id)} ${c.passed ? "✓" : "✗"}</span>`).join(" ")}</p>`).join("")}`;
}

const FAILURES = {
  rate_limit: "The LLM provider's free-tier rate limit was hit. Wait a minute and try again.",
  quota_exhausted: "The free-tier LLM quota is used up, so AI is paused. Papers, ranking and the graph still work.",
  tool_use_failed: "The model produced a malformed tool call twice. Try rephrasing the question.",
  http_error: "The LLM provider rejected the request.",
  authentication: "The API key was rejected. Check the key in .env.",
  credentials: "No API key is configured for this provider (.env).",
  network: "The LLM provider could not be reached (network or local Ollama not running).",
  timeout: "The LLM provider did not answer in time.",
  invalid_or_ungrounded_answer: "The model's answer cited evidence it had not seen, even after one repair attempt, so it was rejected.",
  step_budget: "The agent used all its steps without producing a final answer.",
  tool_budget: "The agent made too many tool calls.",
  context_budget: "The conversation grew past the context budget.",
  execution_error: "The MCP tool server failed.",
};

function agentFailure(m) {
  if (!m) return "Agent failed.";
  return `Agent failed: ${FAILURES[m.failure] || m.failure}` + (m.failure_detail ? `\nDetail: ${m.failure_detail}` : "") +
    `\n\n${m.model_calls} model calls · ${m.valid_tool_calls}/${m.tool_calls} valid tool calls · ${fmt(m.wall_seconds, 1)} s · ${m.provider} ${m.model}`;
}

const shortId = (id) => String(id).replace("https://openalex.org/", "");
function paperLink(id, title) { return `<a data-id="${esc(id)}">${esc(title || titleOf(id) || shortId(id))}</a>`; }

function agentHtml(a, m) {
  const titles = Object.fromEntries(a.assessments.map((p) => [p.paper_id, p.title]));
  const name = (id) => titles[id] || nodeOf(id)?.title || shortId(id);
  const papers = a.assessments.map((p) => `<div class="paper"><b>${paperLink(p.paper_id, p.title)}</b>
      <div class="muted">${esc(p.contribution_category)} · uncertainty ${esc(p.uncertainty)}${p.abstained ? " · abstained" : ""}</div>
      <p>${esc(p.contribution_summary)}</p>
      ${p.supporting_evidence.map((e) => `<blockquote><span class="tag verified">quote from ${esc(e.field)}</span> “${esc(e.quote)}”</blockquote>`).join("")}</div>`).join("");
  const rels = a.relationships.length ? `<h3>Relationships</h3><ul>${a.relationships.map((r) =>
      `<li>${paperLink(r.source_id, name(r.source_id))} → ${paperLink(r.target_id, name(r.target_id))} <span class="tag ${r.kind === "verified_citation" ? "verified" : "inferred"}">${r.kind === "verified_citation" ? "cites (verified)" : "LLM inferred"}</span>${r.kind === "verified_citation" ? "" : " " + esc(r.explanation)}</li>`).join("")}</ul>` : "";
  const limits = [...new Set(a.limitations)];
  return `<p>${esc(a.answer)}</p>${papers}${rels}<h3>Limitations</h3><ul>${limits.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
    <p class="muted">${m ? `${m.model_calls} model calls · ${m.valid_tool_calls} tool calls · ${fmt(m.wall_seconds, 1)} s · ${esc(m.provider)} ${esc(m.model)} ` : ""}</p>`;
}

// ---------- ask flow: keywords -> OpenAlex -> ranking + graph -> agent ----------
function showPage(name) {
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("hidden", p.id !== "page-" + name));
  document.querySelectorAll("nav button").forEach((x) => x.classList.toggle("active", x.dataset.page === name));
  $("mini-form").classList.toggle("hidden", name === "home");
  if (name === "evaluation") loadEvaluation();
  if (name === "status") loadStatus();
  if (name === "results" && state.cy) state.cy.resize();
}
function showPane(name) {
  document.querySelectorAll(".list-pane .tabs button").forEach((x) => x.classList.toggle("active", x.dataset.pane === name));
  $("answer-pane").classList.toggle("hidden", name !== "answer");
  $("papers-pane").classList.toggle("hidden", name !== "papers");
}

async function ask(question) {
  question = question.trim();
  if (!question || state.busy) return;
  state.busy = true; state.agentIds = new Set();
  $("mini-question").value = question; $("nav-results").classList.remove("hidden");
  showPage("results"); notice("");
  $("corpus-title").innerHTML = esc(question);
  // Nothing intermediate is drawn: progress only, then the final graph, list and answer at once.
  $("workspace").classList.add("hidden"); $("loading").classList.remove("hidden"); $("loading-steps").innerHTML = "";
  const step = (text) => { $("loading-text").textContent = text; $("loading-steps").insertAdjacentHTML("beforeend", `<li>${esc(text)}</li>`); };
  let corpus = null, answerHtml = "", result = null;
  try {
    step("Choosing search queries…");
    const kw = await api("/api/keywords", { topic: question }).catch(() => ({ keywords: [question] }));
    const keywords = kw.keywords && kw.keywords.length > 1 ? kw.keywords.slice(1) : [question];
    step(`Searching OpenAlex for seed papers (${keywords.join(" · ")}), then following their citations`);
    corpus = await api("/api/explore", { topic: question, keywords, source: "openalex" });
    step(`Ranking ${corpus.corpus_size} papers and building the citation graph`);
    if (!state.status?.llm.enabled && $("agent-mode").value === "native") {
      answerHtml = '<p class="muted">AI is off (LLM_PROVIDER=none), so there is no written answer. The ranked papers and their citation graph are shown.</p>';
    } else {
      step("The agent is reading the papers… (local models can take a few minutes)");
      const d = await api(`/api/corpus/${corpus.corpus_id}/agent`, { query: question, mode: $("agent-mode").value });
      if (d.ai_enabled === false) answerHtml = `<p class="muted">${esc(d.message)}</p>`;
      else {
        if (d.corpus) { corpus = Object.assign(d.corpus, { notice: corpus.notice, fallback: corpus.fallback }); state.agentIds = new Set(d.agent_papers || []); }
        result = d;  // rendered after the final corpus is in place (titles come from it)
      }
    }
  } catch (e) {
    answerHtml = `<p class="fail">${esc(e.message)}</p>`;
  } finally {
    state.busy = false;
    $("loading").classList.add("hidden"); $("workspace").classList.remove("hidden");
    if (corpus) {
      showCorpus(corpus);
      if (result) answerHtml = result.answer ? agentHtml(result.answer, result.metrics) : `<p class="fail">${esc(agentFailure(result.metrics))}</p>`;
      $("answer-pane").innerHTML = answerHtml;
      const first = corpus.provenance.anchor || [...state.agentIds][0] || corpus.established[0]?.id;
      if (first) selectPaper(first);
    } else { $("answer-pane").innerHTML = answerHtml; }
    showPane("answer");
  }
}

// ---------- wiring ----------
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => showPage(b.dataset.page)));
document.querySelectorAll(".list-pane .tabs button").forEach((b) => (b.onclick = () => showPane(b.dataset.pane)));
$("home-link").onclick = () => { showPage("home"); $("question").focus(); };
$("ask-form").onsubmit = (ev) => { ev.preventDefault(); ask($("question").value); };
$("question").onkeydown = (ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); ask($("question").value); } };
$("mini-form").onsubmit = (ev) => { ev.preventDefault(); ask($("mini-question").value); };
$("ranking").onclick = (ev) => { const li = ev.target.closest("li[data-id]"); if (li) selectPaper(li.dataset.id); };
$("details").onclick = (ev) => { const a = ev.target.closest("a[data-id]"); if (a) selectPaper(a.dataset.id); };
$("answer-pane").onclick = (ev) => { const a = ev.target.closest("a[data-id]"); if (a) selectPaper(a.dataset.id); };
$("filter").oninput = filterCorpus;

loadStatus().catch((e) => notice("Status unavailable: " + e.message));
showPage("home"); $("question").focus();
