/* Cortex app — plain JS, no build step, no dependency.
   Every number rendered here is read from /api/snapshot, /api/pulse, or the
   fixture file. This file contains labels, thresholds loaded from data, and
   layout maths only. */

"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";
const FRAME_MS = 374;
const BRAIN_FRAMES = [
  "   ▄▄▄▄▄\n  █░░▄░▒█\n  █▒░▀░▄█\n   ▀▀▀▀▀",
  "   ▄▄▄▄▄\n  █░▄░▒░█\n  █░▀░▄░█\n   ▀▀▀▀▀",
  "   ▄▄▄▄▄\n  █▄░▒░▄█\n  █░▀░▄▒█\n   ▀▀▀▀▀",
  "   ▄▄▄▄▄\n  █▒░▄░░█\n  █▄░▀░▒█\n   ▀▀▀▀▀",
];
const SPARK_GLYPHS = ["·", "░", "▒", "▓", "█"];
const VIEWS = ["constellation", "ask", "glance"];

const state = {
  source: "fixture",
  raw: null,
  model: { memories: [], edges: [] },
  metrics: null,
  asOf: new Date(),
  thresholds: {},
  view: "constellation",
  selectedId: null,
  pinned: new Set(),
  query: "",
  active: 0,
  rows: [],
  rankOpen: false,
  api: { snapshot: false, pulse: false },
  brainFrame: 0,
};

const el = {};

function cacheElements() {
  el.input = document.getElementById("ask-input");
  el.askbar = document.getElementById("askbar");
  el.rank = document.getElementById("rank");
  el.rankLg = document.getElementById("rank-lg");
  el.askStatus = document.getElementById("ask-status");
  el.askEcho = document.getElementById("ask-echo");
  el.brain = document.getElementById("brain");
  el.brainLg = document.getElementById("brain-lg");
  el.spark = document.getElementById("spark");
  el.memCount = document.getElementById("mem-count");
  el.source = document.getElementById("source");
  el.graph = document.getElementById("graph");
  el.graphCaption = document.getElementById("graph-caption");
  el.rail = document.getElementById("rail");
  el.railCue = document.getElementById("rail-cue");
  el.railEmpty = document.getElementById("rail-empty");
  el.railBody = document.getElementById("rail-body");
  el.railQuote = document.getElementById("rail-quote");
  el.railId = document.getElementById("rail-id");
  el.railRelevance = document.getElementById("rail-relevance");
  el.railUsed = document.getElementById("rail-used");
  el.railStrength = document.getElementById("rail-strength");
  el.railEdges = document.getElementById("rail-edges");
  el.railNote = document.getElementById("rail-note");
  el.actTrace = document.getElementById("act-trace");
  el.actNeighbours = document.getElementById("act-neighbours");
  el.actPin = document.getElementById("act-pin");
  el.glanceAsOf = document.getElementById("glance-asof");
  el.glanceNote = document.getElementById("glance-note");
}

/* ---- small utilities --------------------------------------------------- */

function num(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function oneLine(text) {
  return String(text == null ? "" : text).replace(/\s+/g, " ").trim();
}

function fmtInt(value) {
  return num(value) === null ? "—" : value.toLocaleString("en-US");
}

function fmtScore(value) {
  return num(value) === null ? "—" : value.toFixed(2);
}

function clockOf(iso) {
  if (typeof iso !== "string" || iso.length < 16) return "—";
  return iso.slice(11, 16);
}

function ageHours(iso, atMs) {
  if (typeof iso !== "string") return null;
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return null;
  return (atMs - ms) / 3600000;
}

function relTime(iso, atMs) {
  const hours = ageHours(iso, atMs);
  if (hours === null) return "never";
  if (hours < 1) return "just now";
  if (hours < 24) return Math.round(hours) + " h ago";
  return Math.round(hours / 24) + " d ago";
}

function clamp(value, low, high) {
  return Math.max(low, Math.min(high, value));
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function random() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

async function fetchJSON(url, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(function abort() { controller.abort(); }, timeoutMs || 2500);
  try {
    const response = await fetch(url, {
      signal: controller.signal,
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    });
    if (!response.ok) return null;
    return await response.json();
  } catch (error) {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/* ---- normalisation ----------------------------------------------------- */

function normaliseSnapshots(raw) {
  const source = raw && typeof raw === "object" ? raw : {};
  const memories = Array.isArray(source.memories) ? source.memories : [];
  const edges = Array.isArray(source.edges) ? source.edges : [];

  const model = {
    memories: memories.map(function mapMemory(memory, index) {
      const id = String(memory.id == null ? "memory-" + index : memory.id);
      const title = oneLine(memory.display_title || memory.content || "");
      return {
        id: id,
        title: title || "(untitled memory)",
        text: oneLine(memory.content || memory.display_title || ""),
        kind: String(memory.kind || "memory"),
        state: String(memory.state || "active"),
        used: num(memory.used_count),
        strength: num(memory.strength != null ? memory.strength : memory.importance),
        relevance: num(memory.relevance != null ? memory.relevance : memory.confidence),
        lastUsed: typeof memory.last_used_at === "string" ? memory.last_used_at : null,
        validated: num(memory.validated_count) || 0,
        confirmed: num(memory.confirmed_count) || 0,
        pinned: Boolean(memory.pinned),
        degree: 0,
        x: 0,
        y: 0,
      };
    }),
    edges: [],
  };

  const byId = new Map();
  model.memories.forEach(function index(memory) { byId.set(memory.id, memory); });
  edges.forEach(function mapEdge(edge) {
    const a = String(edge.src_id == null ? "" : edge.src_id);
    const b = String(edge.dst_id == null ? "" : edge.dst_id);
    if (!byId.has(a) || !byId.has(b) || a === b) return;
    model.edges.push({
      a: a,
      b: b,
      relation: String(edge.relation || "related"),
      weight: num(edge.weight) || 0,
    });
  });
  model.edges.forEach(function count(edge) {
    byId.get(edge.a).degree += 1;
    byId.get(edge.b).degree += 1;
  });
  return model;
}

function computeMetrics(raw, model, asOfMs) {
  const source = raw && typeof raw === "object" ? raw : {};
  const stats = source.stats && typeof source.stats === "object" ? source.stats : {};
  const kinds = stats.kinds && typeof stats.kinds === "object" ? stats.kinds : {};
  const thresholds = state.thresholds;
  const pruneWindow = num(thresholds.pruneWindowDays);

  const recentlyUsed = model.memories.filter(function used(memory) {
    const hours = ageHours(memory.lastUsed, asOfMs);
    return hours !== null && hours >= 0 && hours <= 24;
  }).length;

  const procedureTotal = num(kinds.procedure);
  const graded = model.memories.filter(function grade(memory) {
    return memory.kind === "procedure" && (memory.validated > 0 || memory.confirmed > 0);
  }).length;

  const runs = (Array.isArray(source.sleep_runs) ? source.sleep_runs : [])
    .filter(function dated(run) { return run && (run.finished_at || run.started_at); })
    .slice()
    .sort(function descending(a, b) {
      return Date.parse(b.finished_at || b.started_at) - Date.parse(a.finished_at || a.started_at);
    });
  const lastRun = runs.length ? runs[0] : null;
  const dreamAt = lastRun ? (lastRun.finished_at || lastRun.started_at) : null;
  const episodes = lastRun ? num(lastRun.episodes != null ? lastRun.episodes : lastRun.episode_count) : null;
  const changes = lastRun ? num(lastRun.changes != null ? lastRun.changes : lastRun.change_count) : null;

  const lifecycle = Array.isArray(source.lifecycle_events) ? source.lifecycle_events : null;
  const pruned = lifecycle === null ? null : lifecycle.filter(function cooled(event) {
    if (!event) return false;
    const target = String(event.to_state || "");
    if (target !== "cold" && target !== "archived" && target !== "tombstoned") return false;
    const days = ageHours(event.created_at, asOfMs);
    return days !== null && days >= 0 && pruneWindow !== null && days <= pruneWindow * 24;
  }).length;

  const latency = num((source.recall_summary || {}).p95_prepare_ms);
  const dreamAge = ageHours(dreamAt, asOfMs);
  const dreamStaleAfter = num(thresholds.dreamStaleHours);

  return {
    recallUsed: {
      value: model.memories.length ? String(recentlyUsed) : "—",
      note: "memories that shaped replies, 24 h",
      tone: "",
    },
    lastDream: {
      value: dreamAt ? clockOf(dreamAt) : "—",
      note: dreamAt
        ? [
            episodes === null ? null : episodes + " episodes",
            changes === null ? null : changes + " changes",
            dreamAge !== null && dreamStaleAfter !== null && dreamAge > dreamStaleAfter
              ? relTime(dreamAt, asOfMs) + " · stale"
              : null,
          ].filter(Boolean).join(" · ") || "latest completed run"
        : "not run yet",
      tone: dreamStaleAfter !== null && dreamAge !== null && dreamAge > dreamStaleAfter ? "stale" : "",
    },
    latency: {
      value: latency === null ? "—" : Math.round(latency) + " ms",
      note: latency === null
        ? "p95 prepare · not measurable"
        : (num(thresholds.slowLatencyMs) !== null && latency > thresholds.slowLatencyMs
            ? "p95 prepare · creeping up"
            : "p95 prepare"),
      tone: num(thresholds.slowLatencyMs) !== null && latency !== null && latency > thresholds.slowLatencyMs ? "slow" : "",
    },
    graded: {
      value: procedureTotal === null ? "—" : graded + " / " + procedureTotal,
      note: procedureTotal === null ? "procedures with evidence · no count in snapshot" : "procedures with evidence",
      tone: "",
    },
    queue: {
      value: fmtInt(num(stats.sleep_proposals)),
      note: "proposals awaiting you",
      tone: "",
    },
    pruned: {
      value: pruned === null ? "—" : String(pruned),
      note: pruneWindow === null ? "cooled · shadow" : "cooled · shadow · " + pruneWindow + " d",
      tone: "",
    },
  };
}

/* ---- shell ------------------------------------------------------------- */

function setSource() {
  if (!el.source) return;
  if (state.source === "live") {
    el.source.textContent = "◉";
    el.source.classList.add("live");
    el.source.title = "live data";
    el.source.setAttribute("aria-label", "live data from the local cortex service");
    return;
  }
  el.source.textContent = "◌";
  el.source.classList.remove("live");
  if (state.raw) {
    el.source.title = "fixture data";
    el.source.setAttribute("aria-label", "fixture data");
  } else {
    el.source.title = "no data";
    el.source.setAttribute("aria-label", "no data");
  }
}

function setView(name, options) {
  const next = VIEWS.indexOf(name) === -1 ? "constellation" : name;
  state.view = next;
  VIEWS.forEach(function toggle(view) {
    const section = document.getElementById("view-" + view);
    if (section) section.hidden = view !== next;
  });
  document.querySelectorAll(".tab").forEach(function tab(tab) {
    tab.setAttribute("aria-pressed", String(tab.dataset.view === next));
  });
  document.body.dataset.view = next;
  if (window.history && window.history.replaceState) {
    window.history.replaceState(null, "", "#" + next);
  }
  if (next === "ask" && options && options.focus && el.input) {
    el.input.focus();
  }
}

function renderSpark(pulse) {
  if (!el.spark) return;
  el.spark.textContent = "";
  const buckets = pulse && Array.isArray(pulse.buckets) ? pulse.buckets.slice(-40) : [];
  if (!buckets.length) {
    el.spark.textContent = "·";
    return;
  }
  buckets.forEach(function glyph(level) {
    const span = document.createElement("span");
    const safe = clamp(Number(level) | 0, 0, 4);
    span.className = "l" + safe;
    span.textContent = SPARK_GLYPHS[safe];
    el.spark.appendChild(span);
  });
  el.spark.setAttribute("aria-label", "recall spark, last " + buckets.length + " recalls");
}

function memoryCount(pulse, raw) {
  const status = pulse && pulse.status ? pulse.status : null;
  const counts = status && status.memories ? status.memories : null;
  if (counts) {
    let total = 0;
    let seen = false;
    ["active", "cold", "archived", "other"].forEach(function add(key) {
      if (typeof counts[key] === "number") { total += counts[key]; seen = true; }
    });
    if (seen) return total;
  }
  if (raw && raw.stats) return num(raw.stats.memories);
  return null;
}

/* ---- constellation ----------------------------------------------------- */

function layout(model) {
  const width = 1000;
  const height = 620;
  const pad = 64;
  const nodes = model.memories;
  if (!nodes.length) return;
  const random = mulberry32(0x5eed);

  nodes.forEach(function seed(node, index) {
    const angle = (index / nodes.length) * Math.PI * 2;
    const radius = 150 + random() * 90;
    node.x = width / 2 + Math.cos(angle) * radius;
    node.y = height / 2 + Math.sin(angle) * radius * 0.78;
    node.vx = 0;
    node.vy = 0;
  });

  const byId = new Map();
  nodes.forEach(function index(node) { byId.set(node.id, node); });
  const springs = model.edges.map(function pair(edge) {
    return { a: byId.get(edge.a), b: byId.get(edge.b), weight: edge.weight };
  });

  const steps = 520;
  for (let step = 0; step < steps; step += 1) {
    const cooling = 1 - step / steps;

    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = nodes[i];
        const b = nodes[j];
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let dist2 = dx * dx + dy * dy;
        if (dist2 < 1) { dx = 0.7; dy = 0.7; dist2 = 1; }
        const force = (11000 * cooling) / dist2;
        const dist = Math.sqrt(dist2);
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        a.vx += fx; a.vy += fy;
        b.vx -= fx; b.vy -= fy;
      }
    }

    springs.forEach(function pull(spring) {
      const a = spring.a;
      const b = spring.b;
      if (!a || !b) return;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const rest = 170;
      const force = (dist - rest) * 0.012 * (0.4 + spring.weight) * cooling;
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      a.vx += fx; a.vy += fy;
      b.vx -= fx; b.vy -= fy;
    });

    nodes.forEach(function settle(node) {
      node.vx += (width / 2 - node.x) * 0.0025 * cooling;
      node.vy += (height / 2 - node.y) * 0.0032 * cooling;
      node.vx *= 0.86;
      node.vy *= 0.86;
      node.x = clamp(node.x + node.vx, pad, width - pad);
      node.y = clamp(node.y + node.vy, pad, height - pad);
    });
  }

  /* Nodes are the only labels on canvas, so keep their frames from touching:
     one deterministic separation pass, then the graph is frozen. */
  for (let pass = 0; pass < 4; pass += 1) {
    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = nodes[i];
        const b = nodes[j];
        const dx = a.x - b.x;
        const dy = a.y - b.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        if (dist < 70) {
          const push = (70 - dist) / 2;
          const ux = dx / dist;
          const uy = dy / dist;
          a.x = clamp(a.x + ux * push, pad, width - pad);
          a.y = clamp(a.y + uy * push, pad, height - pad);
          b.x = clamp(b.x - ux * push, pad, width - pad);
          b.y = clamp(b.y - uy * push, pad, height - pad);
        }
      }
    }
  }

  /* Fit the viewBox to the node field, not to label text: every claimed node
     must sit inside the pane with padding on every side. */
  let minX = Infinity; let minY = Infinity; let maxX = -Infinity; let maxY = -Infinity;
  nodes.forEach(function extend(node) {
    minX = Math.min(minX, node.x);
    minY = Math.min(minY, node.y);
    maxX = Math.max(maxX, node.x);
    maxY = Math.max(maxY, node.y);
  });
  const marginX = 84;
  const marginY = 54;
  model.viewBox = {
    x: minX - marginX,
    y: minY - marginY,
    w: Math.max(300, maxX - minX + marginX * 2),
    h: Math.max(220, maxY - minY + marginY * 2),
  };
}

function glyphFor(degree) {
  if (degree >= 5) return "█";
  if (degree >= 4) return "▓";
  if (degree >= 3) return "▒";
  if (degree >= 2) return "░";
  return "·";
}

function renderGraph() {
  const svg = el.graph;
  if (!svg) return;
  svg.textContent = "";
  layout(state.model);
  if (state.model.viewBox) {
    const box = state.model.viewBox;
    svg.setAttribute("viewBox", [box.x, box.y, box.w, box.h].map(function round(n) { return Math.round(n); }).join(" "));
  }

  state.model.edges.forEach(function drawEdge(edge) {
    const line = document.createElementNS(SVG_NS, "line");
    const a = state.model.memories.find(function match(node) { return node.id === edge.a; });
    const b = state.model.memories.find(function match(node) { return node.id === edge.b; });
    if (!a || !b) return;
    line.setAttribute("x1", a.x.toFixed(1));
    line.setAttribute("y1", a.y.toFixed(1));
    line.setAttribute("x2", b.x.toFixed(1));
    line.setAttribute("y2", b.y.toFixed(1));
    line.setAttribute("class", "edge");
    line.dataset.a = edge.a;
    line.dataset.b = edge.b;
    svg.appendChild(line);
  });

  state.model.memories.forEach(function drawNode(node) {
    const group = document.createElementNS(SVG_NS, "g");
    group.setAttribute("class", "node");
    group.setAttribute("data-id", node.id);
    group.setAttribute("tabindex", "0");
    group.setAttribute("role", "button");
    group.setAttribute(
      "aria-label",
      node.title + " · relevance " + fmtScore(node.relevance) + " · " + node.degree + " edges"
    );
    const tooltip = document.createElementNS(SVG_NS, "title");
    tooltip.textContent = node.title;
    group.appendChild(tooltip);

    const hit = document.createElementNS(SVG_NS, "circle");
    hit.setAttribute("class", "node-hit");
    hit.setAttribute("cx", node.x.toFixed(1));
    hit.setAttribute("cy", node.y.toFixed(1));
    hit.setAttribute("r", "22");
    group.appendChild(hit);

    const frame = document.createElementNS(SVG_NS, "rect");
    frame.setAttribute("class", "node-frame");
    frame.setAttribute("x", (node.x - 10).toFixed(1));
    frame.setAttribute("y", (node.y - 10).toFixed(1));
    frame.setAttribute("width", "20");
    frame.setAttribute("height", "20");
    frame.setAttribute("rx", "1");
    group.appendChild(frame);

    const ring = document.createElementNS(SVG_NS, "rect");
    ring.setAttribute("class", "node-ring");
    ring.setAttribute("x", (node.x - 14).toFixed(1));
    ring.setAttribute("y", (node.y - 14).toFixed(1));
    ring.setAttribute("width", "28");
    ring.setAttribute("height", "28");
    ring.setAttribute("rx", "2");
    group.appendChild(ring);

    const glyph = document.createElementNS(SVG_NS, "text");
    glyph.setAttribute("class", "node-glyph");
    glyph.setAttribute("x", node.x.toFixed(1));
    glyph.setAttribute("y", node.y.toFixed(1));
    glyph.setAttribute("font-size", String(14 + Math.min(6, node.degree) * 1.1));
    glyph.textContent = glyphFor(node.degree);
    group.appendChild(glyph);

    const pin = document.createElementNS(SVG_NS, "text");
    pin.setAttribute("class", "pin-mark");
    pin.setAttribute("x", node.x.toFixed(1));
    pin.setAttribute("y", (node.y - 15).toFixed(1));
    pin.textContent = "●";
    group.appendChild(pin);

    group.addEventListener("click", function click() { select(node.id); });
    group.addEventListener("keydown", function key(event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select(node.id);
      }
    });
    svg.appendChild(group);
  });

  el.graphCaption.textContent =
    "constellation · " + state.model.memories.length + " nodes · " + state.model.edges.length + " edges";
  paintGraphSelection();
}

function paintGraphSelection() {
  if (!el.graph) return;
  const id = state.selectedId;
  el.graph.querySelectorAll(".node").forEach(function nodeEl(group) {
    const isSelected = group.dataset.id === id;
    group.classList.toggle("selected", isSelected);
    group.classList.toggle("hot", isSelected || state.pinned.has(group.dataset.id));
    group.classList.toggle("pinned", state.pinned.has(group.dataset.id));
  });
  el.graph.querySelectorAll(".edge").forEach(function edgeEl(line) {
    line.classList.toggle("hot", Boolean(id) && (line.dataset.a === id || line.dataset.b === id));
  });

  updateRailCue();
}

function updateRailCue() {
  if (!el.rail || !el.railCue) return;
  el.railCue.hidden = el.rail.scrollHeight <= el.rail.clientHeight + 2;
}

function nodeRelations(id) {
  const counts = new Map();
  state.model.edges.forEach(function count(edge) {
    if (edge.a !== id && edge.b !== id) return;
    counts.set(edge.relation, (counts.get(edge.relation) || 0) + 1);
  });
  return Array.from(counts.entries()).sort(function byCount(a, b) { return b[1] - a[1]; });
}

function select(id) {
  const memory = state.model.memories.find(function match(node) { return node.id === id; });
  if (!memory) return;
  state.selectedId = id;
  el.railEmpty.hidden = true;
  el.railBody.hidden = false;
  el.railQuote.textContent = '"' + memory.title + '"';
  el.railId.textContent = "id " + memory.id + " · " + memory.kind + " · " + memory.state;

  setMetricBlock(el.railRelevance, fmtScore(memory.relevance), "how well it fits now");
  setMetricBlock(
    el.railUsed,
    memory.used === null ? "—" : memory.used + "×",
    "last: " + relTime(memory.lastUsed, state.asOf.getTime())
  );
  setMetricBlock(el.railStrength, fmtScore(memory.strength), "decays without use");

  const relations = nodeRelations(memory.id);
  const RELATION_LABELS = {
    co_used: "co-use",
    co_observed: "co-observed",
    sleep_replay: "sleep",
    related: "related",
    contradicts: "contradicts",
  };
  const breakdown = relations.slice(0, 2).map(function label(entry) {
    return entry[1] + " " + (RELATION_LABELS[entry[0]] || entry[0].replace(/_/g, " "));
  }).join(" · ");
  setMetricBlock(el.railEdges, String(memory.degree), breakdown || "no edges");

  el.actPin.setAttribute("aria-pressed", String(state.pinned.has(memory.id)));
  el.actPin.textContent = state.pinned.has(memory.id) ? "unpin" : "pin";
  el.railNote.textContent = "";
  el.railNote.classList.remove("flash");
  paintGraphSelection();
}

function setMetricBlock(block, value, note) {
  if (!block) return;
  const valueEl = block.querySelector(".v");
  const noteEl = block.querySelector(".n");
  if (valueEl) valueEl.textContent = value;
  if (noteEl) noteEl.textContent = note;
}

/* ---- ask --------------------------------------------------------------- */
/* Server-side search over the whole table, not just the rendered graph. */
let remoteTimer = null;
let remoteAbort = null;
function remoteSearch(query) {
  if (remoteTimer) clearTimeout(remoteTimer);
  const q = query.trim().toLowerCase();
  if (q.length < 2) { state.remote = { q: q, rows: [] }; return; }
  remoteTimer = setTimeout(function fire() {
    const url = "/api/memories?limit=8&q=" + encodeURIComponent(q);
    fetchJSON(url, 2500)
      .then(function got(payload) {
        const rows = (payload.memories || []).map(function toRow(m) {
          const preview = String(m.preview || "");
          return {
            id: m.id,
            title: preview.slice(0, 48) + (preview.length > 48 ? "\u2026" : ""),
            text: preview,
            kind: m.kind || "",
            relevance: typeof m.importance === "number" ? Math.round(m.importance * 100) : null,
            remote: true
          };
        });
        state.remote = { q: q, rows: rows };
        renderAsk();
      })
      .catch(function failed() { /* keep the local model */ });
  }, 120);
}


function ranking() {
  const query = state.query.trim().toLowerCase();
  const tokens = query ? query.split(/\s+/).filter(Boolean) : [];
  if (tokens.length && state.remote && state.remote.q === query && state.remote.rows.length) {
    return { rows: state.remote.rows.slice(0, 4), empty: false, query: query };
  }
  const haystack = function of(memory) {
    return (memory.title + " " + memory.text + " " + memory.kind).toLowerCase();
  };
  let rows = state.model.memories.slice();
  if (tokens.length) {
    rows = rows.filter(function matches(memory) {
      const hay = haystack(memory);
      return tokens.every(function token(t) { return hay.indexOf(t) !== -1; });
    });
  }
  rows.sort(function rank(a, b) {
    const ar = a.relevance === null ? -1 : a.relevance;
    const br = b.relevance === null ? -1 : b.relevance;
    if (br !== ar) return br - ar;
    return a.title.localeCompare(b.title);
  });
  return { rows: rows.slice(0, 4), empty: tokens.length > 0 && rows.length === 0, query: query };
}

function makeRow(memory, index, mode) {
  const row = document.createElement("div");
  row.className = "rank-row" + (index === 0 ? " is-top" : "");
  row.dataset.id = memory.id;
  if (mode === "list") {
    row.id = "opt-" + index;
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", String(index === state.active));
  } else {
    row.setAttribute("role", "listitem");
    row.setAttribute("tabindex", "0");
  }
  const score = document.createElement("span");
  score.className = "score";
  score.textContent = fmtScore(memory.relevance);
  const text = document.createElement("span");
  text.className = "txt";
  text.textContent = '"' + memory.title + '"';
  const kind = document.createElement("span");
  kind.className = "kind";
  kind.textContent = memory.kind;
  row.appendChild(score);
  row.appendChild(text);
  row.appendChild(kind);

  row.addEventListener("mousedown", function keepFocus(event) {
    if (mode === "list") event.preventDefault();
  });
  row.addEventListener("click", function choose() { openMemory(memory.id); });
  row.addEventListener("keydown", function key(event) {
    if (mode !== "lg") return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openMemory(memory.id);
    }
  });
  return row;
}

function renderRank(container, rows, mode) {
  if (!container) return;
  container.textContent = "";
  if (mode === "list") container.hidden = !(state.rankOpen || state.query.length > 0);
  if (!rows.length) {
    const empty = document.createElement("p");
    empty.className = "rank-empty";
    empty.textContent = state.query ? "no memories match · " + state.query.trim() : "no memories loaded";
    container.appendChild(empty);
    return;
  }
  if (mode === "lg") {
    const head = document.createElement("p");
    head.className = "eyebrow";
    head.textContent = state.query ? "found · ranked" : "recent · ranked";
    container.appendChild(head);
  }
  rows.forEach(function add(memory, index) {
    container.appendChild(makeRow(memory, index, mode));
  });
}

function renderAsk() {
  const result = ranking();
  state.rows = result.rows;
  if (state.active >= state.rows.length) state.active = 0;

  renderRank(el.rank, state.rows, "list");
  renderRank(el.rankLg, state.rows, "lg");
  if (el.input) {
    el.input.setAttribute("aria-expanded", String(!el.rank.hidden));
    const active = state.rows[state.active];
    if (active) {
      el.input.setAttribute("aria-activedescendant", "opt-" + state.active);
    } else {
      el.input.removeAttribute("aria-activedescendant");
    }
  }
  if (el.askStatus) {
    el.askStatus.textContent = result.query
      ? (result.empty ? "no matches · esc to clear" : state.rows.length + " found · ↓↑ to walk · ⏎ to open")
      : "ready · type to filter · ⌘K focuses me";
    el.askStatus.classList.toggle("live", result.query.length > 0 && !result.empty);
  }
  renderEcho();
}

function renderEcho() {
  if (!el.askEcho) return;
  el.askEcho.textContent = "";
  const text = state.query;
  if (text) {
    el.askEcho.appendChild(document.createTextNode(text + " "));
  } else {
    const prompt = document.createElement("span");
    prompt.className = "prompt";
    prompt.textContent = "search your memories…";
    el.askEcho.appendChild(prompt);
  }
  const caret = document.createElement("span");
  caret.className = "caret";
  caret.setAttribute("aria-hidden", "true");
  el.askEcho.appendChild(caret);
}

function openMemory(id) {
  select(id);
  setView("constellation");
  if (el.askStatus) el.askStatus.textContent = "opened · " + id;
  state.rankOpen = false;
  renderAsk();
  if (el.input) el.input.blur();
}

/* ---- glance ------------------------------------------------------------ */

function renderMetrics() {
  const metrics = state.metrics || {};
  Object.keys(metrics).forEach(function paint(key) {
    const metric = metrics[key];
    const value = document.getElementById("metric-" + key);
    const note = document.getElementById("note-" + key);
    const tile = document.querySelector('[data-metric="' + key + '"]');
    if (value) value.textContent = metric.value;
    if (note) note.textContent = metric.note;
    if (tile) {
      tile.classList.remove("slow", "stale", "good");
      if (metric.tone) tile.classList.add(metric.tone);
    }
  });
  if (el.glanceAsOf) {
    const generated = state.raw && typeof state.raw.generated_at === "string"
      ? state.raw.generated_at.replace("T", " ").slice(0, 16) + " UTC"
      : "no timestamp";
    el.glanceAsOf.textContent = "as of " + generated;
  }
}

/* ---- brain ------------------------------------------------------------- */

function paintBrain() {
  const frame = BRAIN_FRAMES[state.brainFrame % BRAIN_FRAMES.length];
  if (el.brain) el.brain.textContent = frame;
  if (el.brainLg) el.brainLg.textContent = frame;
}

function animateBrain() {
  paintBrain();
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduced) return;
  window.setInterval(function tick() {
    state.brainFrame = (state.brainFrame + 1) % BRAIN_FRAMES.length;
    paintBrain();
  }, FRAME_MS);
}

/* ---- bindings ---------------------------------------------------------- */

function bindUI() {
  document.querySelectorAll(".tab").forEach(function bind(tab) {
    tab.addEventListener("click", function click() {
      setView(tab.dataset.view, { focus: tab.dataset.view === "ask" });
    });
  });

  el.input.addEventListener("input", function input() {
    state.query = el.input.value;
    state.active = 0;
    state.rankOpen = true;
    remoteSearch(state.query);
    renderAsk();
  });

  el.input.addEventListener("focus", function focus() {
    state.rankOpen = true;
    renderAsk();
  });

  el.input.addEventListener("blur", function blur() {
    state.rankOpen = false;
    renderAsk();
  });

  el.input.addEventListener("keydown", function key(event) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (!state.rows.length) return;
      event.preventDefault();
      const delta = event.key === "ArrowDown" ? 1 : -1;
      state.active = (state.active + delta + state.rows.length) % state.rows.length;
      state.rankOpen = true;
      renderAsk();
      const option = document.getElementById("opt-" + state.active);
      if (option) option.scrollIntoView({ block: "nearest" });
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      const active = state.rows[state.active];
      if (active) openMemory(active.id);
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      state.query = "";
      el.input.value = "";
      state.active = 0;
      state.rankOpen = false;
      renderAsk();
      el.input.blur();
      if (el.askStatus) el.askStatus.textContent = "closed · nothing touched";
    }
  });

  document.addEventListener("keydown", function globalKey(event) {
    const target = event.target;
    const typing = target instanceof HTMLInputElement
      || target instanceof HTMLTextAreaElement
      || (target && target.isContentEditable);
    const meta = event.metaKey || event.ctrlKey;

    if (meta && (event.key === "k" || event.key === "K")) {
      event.preventDefault();
      setView("ask", { focus: true });
      return;
    }
    if (!meta && !typing && event.key === "/") {
      event.preventDefault();
      setView("ask", { focus: true });
      return;
    }
    if (!meta && !typing && (event.key === "1" || event.key === "2" || event.key === "3")) {
      const names = { "1": "constellation", "2": "ask", "3": "glance" };
      setView(names[event.key], { focus: names[event.key] === "ask" });
    }
  });

  el.actTrace.addEventListener("click", function trace() {
    flashRailNote("trace · not wired in this build");
  });
  el.actNeighbours.addEventListener("click", function neighbours() {
    flashRailNote("neighbours · not wired in this build");
  });
  el.actPin.addEventListener("click", function pin() {
    if (!state.selectedId) return;
    if (state.pinned.has(state.selectedId)) {
      state.pinned.delete(state.selectedId);
    } else {
      state.pinned.add(state.selectedId);
    }
    const pressed = state.pinned.has(state.selectedId);
    el.actPin.setAttribute("aria-pressed", String(pressed));
    el.actPin.textContent = pressed ? "unpin" : "pin";
    el.railNote.textContent = pressed ? "pinned for this session" : "unpinned";
    el.railNote.classList.add("flash");
    paintGraphSelection();
  });

  document.querySelectorAll("[data-action]").forEach(function bind(button) {
    button.addEventListener("click", function press() {
      const labels = {
        sleep: "start sleep cycle",
        prune: "run pruning (shadow)",
        review: "review proposals",
        snapshot: "snapshot now",
      };
      if (el.glanceNote) {
        el.glanceNote.textContent = labels[button.dataset.action] + " · not wired in this build";
      }
    });
  });

  window.addEventListener("resize", updateRailCue);

  window.addEventListener("hashchange", function hash() {
    const name = window.location.hash.replace("#", "");
    if (VIEWS.indexOf(name) !== -1) setView(name);
  });
}

function flashRailNote(text) {
  if (!el.railNote) return;
  el.railNote.textContent = text;
  el.railNote.classList.add("flash");
  window.setTimeout(function calm() {
    el.railNote.classList.remove("flash");
  }, 1200);
}

/* ---- boot -------------------------------------------------------------- */

async function boot() {
  cacheElements();
  bindUI();
  animateBrain();

  const results = await Promise.all([
    fetchJSON("/api/pulse", 2000),
    fetchJSON("/api/snapshot", 3000),
    fetchJSON("./fixtures.json", 3000),
  ]);
  const livePulse = results[0];
  const liveSnapshot = results[1];
  const fixture = results[2];

  const pulseOk = livePulse && livePulse.schema_version === 1 && Array.isArray(livePulse.buckets);
  const snapshotOk = liveSnapshot && typeof liveSnapshot === "object"
    && Array.isArray(liveSnapshot.memories) && liveSnapshot.stats;

  if (snapshotOk) {
    state.raw = liveSnapshot;
    state.source = "live";
    state.api.snapshot = true;
  } else if (fixture && fixture.snapshot) {
    state.raw = fixture.snapshot;
    state.source = "fixture";
  }

  const thresholdsSource = fixture && fixture.thresholds ? fixture.thresholds : (state.raw && state.raw.thresholds) || {};
  state.thresholds = thresholdsSource;
  state.asOf = state.raw && state.raw.generated_at && Number.isFinite(Date.parse(state.raw.generated_at))
    ? new Date(state.raw.generated_at)
    : new Date();

  if (!state.raw) {
    setSource();
    if (el.graphCaption) el.graphCaption.textContent = "constellation · 0 nodes";
    return;
  }

  state.model = normaliseSnapshots(state.raw);
  state.model.memories.forEach(function seed(memory) {
    if (memory.pinned) state.pinned.add(memory.id);
  });
  state.metrics = computeMetrics(state.raw, state.model, state.asOf.getTime());

  const pulse = pulseOk ? livePulse : (fixture && fixture.pulse ? fixture.pulse : null);
  renderSpark(pulse);
  const count = memoryCount(pulse, state.raw);
  if (el.memCount) el.memCount.textContent = fmtInt(count) + " memories";
  setSource();
  renderMetrics();
  renderGraph();
  renderAsk();

  const ranked = state.model.memories.slice().sort(function rank(a, b) {
    const ad = a.degree; const bd = b.degree;
    if (bd !== ad) return bd - ad;
    return (b.relevance === null ? -1 : b.relevance) - (a.relevance === null ? -1 : a.relevance);
  });
  if (ranked.length) select(ranked[0].id);

  const hash = window.location.hash.replace("#", "");
  if (VIEWS.indexOf(hash) !== -1) setView(hash);
  document.body.dataset.ready = "true";
}

document.addEventListener("DOMContentLoaded", boot);
