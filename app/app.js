/* Cortex app — plain JS, no build step, no dependency.
   Every number rendered here is read from /api/snapshot, /api/pulse, or the
   fixture file. This file contains labels, thresholds loaded from data, and
   layout maths only. */

"use strict";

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
  fixture: null,
  model: { memories: [], edges: [] },
  metrics: null,
  asOf: new Date(),
  thresholds: {},
  view: "constellation",
  selectedId: null,
  hoverId: null,
  projected: [],
  sources: null,
  pinned: new Set(),
  query: "",
  active: 0,
  rows: [],
  rankOpen: false,
  api: { snapshot: false, pulse: false },
  brainFrame: 0,
  suppressClickUntil: 0,
  prune: {
    open: false,
    preview: null,
    source: null,
    selected: new Set(),
    blocked: true,
    busy: false,
    returnFocus: null,
  },
};

/* Camera for the projected constellation. Only pointer, wheel, slider and
   keyboard input move it. At rest it holds one orientation, so the canvas is
   still and the page does no drawing work while idle. */
const view = {
  yaw: -0.42,
  pitch: 0.22,
  scale: 1,
  panX: 0,
  panY: 0,
  width: 0,
  height: 0,
  dragging: false,
  suppressClickUntil: 0,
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
  el.openBrain = document.getElementById("open-brain");
  el.graph = document.getElementById("graph");
  el.graphCaption = document.getElementById("graph-caption");
  el.zoomIn = document.getElementById("zoom-in");
  el.zoomOut = document.getElementById("zoom-out");
  el.zoomFit = document.getElementById("zoom-fit");
  el.zoomSlider = document.getElementById("zoom-slider");
  el.lodState = document.getElementById("lod-state");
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
  el.actPrune = document.getElementById("act-prune");
  el.pruneHint = document.getElementById("prune-hint");
  el.prunePanel = document.getElementById("prune-panel");
  el.pruneScrim = document.getElementById("prune-scrim");
  el.pruneEyebrow = document.getElementById("prune-eyebrow");
  el.pruneTitle = document.getElementById("prune-title");
  el.pruneMode = document.getElementById("prune-mode");
  el.pruneLoading = document.getElementById("prune-loading");
  el.pruneTarget = document.getElementById("prune-target");
  el.pruneCandidates = document.getElementById("prune-candidates");
  el.pruneCandidatesWrap = document.getElementById("prune-candidates-wrap");
  el.pruneCandidateCount = document.getElementById("prune-candidate-count");
  el.pruneMore = document.getElementById("prune-more");
  el.pruneBody = document.getElementById("prune-body");
  el.pruneEffect = document.getElementById("prune-effect");
  el.pruneReason = document.getElementById("prune-reason");
  el.pruneConfirm = document.getElementById("prune-confirm");
  el.pruneCancel = document.getElementById("prune-cancel");
  el.pruneVerify = document.getElementById("prune-verify");
  el.pruneChecks = document.getElementById("prune-checks");
  el.sourcesList = document.getElementById("sources-list");
  el.sourcesNote = document.getElementById("sources-note");
  el.sourcesSync = document.getElementById("sources-sync");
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

async function postJSON(url, body, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(function abort() { controller.abort(); }, timeoutMs || 5000);
  try {
    const response = await fetch(url, {
      method: "POST",
      signal: controller.signal,
      cache: "no-store",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(function noBody() { return null; });
    return { ok: response.ok, status: response.status, data: data };
  } catch (error) {
    return { ok: false, status: 0, data: null };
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
        cluster: String(memory.cluster || memory.kind || "other").toLowerCase(),
        clusterLabel: String(memory.cluster_label || memory.cluster || memory.kind || "other").toUpperCase(),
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
        z: 0,
        px: 0,
        py: 0,
        depth: 0.5,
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
  model.nodeById = byId;
  model.edges.forEach(function link(edge) {
    edge.aNode = byId.get(edge.a);
    edge.bNode = byId.get(edge.b);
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
      note: "sleep proposals awaiting review",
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
  if (next === "constellation") {
    window.setTimeout(drawGraph, 0);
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
  if (raw && raw.stats && typeof raw.stats.memories === "number") {
    return raw.stats.memories;
  }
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
/* The layout is deterministic and computed once per data load. There is no
   force simulation and no animation loop: pointer/keyboard input draws, and
   the canvas is still while the app is idle. */

const PERSPECTIVE = 2.9;
const MIN_CLUSTER_NODES = 30;
const CLUSTER_LABEL_FALLBACK = {
  semantic: "SEMANTIC",
  procedure: "PROCEDURE",
  preference: "PREFERENCE",
  episode: "EPISODE",
  operational: "OPERATIONAL",
  decision: "DECISION",
  prospective: "PROSPECTIVE",
  identity: "IDENTITY",
  other: "OTHER",
};

function safeCluster(node) {
  return String(node.cluster || node.kind || "other").toLowerCase();
}

function glyphFor(degree, depth) {
  const density = Math.round(((num(degree) || 0) / 14) * 1.6 + depth * 1.6);
  return SPARK_GLYPHS[clamp(density, 0, 4)];
}

function clusterLabelFor(key, node) {
  if (node && node.clusterLabel) return node.clusterLabel;
  const fallback = CLUSTER_LABEL_FALLBACK[key] || key.toUpperCase();
  return fallback.replace(/[^A-Z0-9 _-]/g, "").slice(0, 24) || "OTHER";
}

function layout(model) {
  const nodes = model.memories;
  if (!nodes.length) {
    model.clusters = [];
    model.clusterEdges = [];
    model.fitScale = 1;
    return;
  }
  const groups = new Map();
  nodes.forEach(function group(node) {
    const key = safeCluster(node);
    if (!groups.has(key)) {
      groups.set(key, { key: key, label: clusterLabelFor(key, node), nodes: [] });
    }
    groups.get(key).nodes.push(node);
  });

  /* Very small tail clusters become OTHER so the default view has legible
     labels instead of a crowd of one- and two-node names. Fixture sets stay
     untouched: their whole point is to show every kind. */
  let list = Array.from(groups.values());
  if (nodes.length >= 200 && list.length > 13) {
    const big = list.filter(function big(group) { return group.nodes.length >= MIN_CLUSTER_NODES; });
    const small = list.filter(function small(group) { return group.nodes.length < MIN_CLUSTER_NODES; });
    if (small.length) {
      const existing = list.find(function find(group) { return group.key === "other"; });
      const other = existing || { key: "other", label: "OTHER", nodes: [] };
      small.forEach(function merge(group) {
        if (group !== other) other.nodes.push.apply(other.nodes, group.nodes);
      });
      other.nodes.forEach(function tag(node) { node.cluster = "other"; });
      list = big.filter(function keep(group) { return group !== other; }).concat([other]);
    }
  }
  list.sort(function order(a, b) {
    return b.nodes.length - a.nodes.length || a.key.localeCompare(b.key);
  });

  const count = list.length;
  const golden = Math.PI * (3 - Math.sqrt(5));
  const largest = Math.max(1, list[0].nodes.length);
  list.forEach(function place(group, index) {
    const y = count === 1 ? 0 : 1 - ((index + 0.5) * 2) / count;
    const ring = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * index;
    const orbit = 0.64;
    group.cx = Math.cos(theta) * ring * orbit;
    group.cy = y * orbit * 0.94;
    group.cz = Math.sin(theta) * ring * orbit;
    group.radius = 0.065 + 0.16 * Math.sqrt(group.nodes.length / largest);
    group.nodes.forEach(function placeNode(node, position) {
      const t = (position + 0.5) / group.nodes.length;
      const spread = group.radius * Math.cbrt(t);
      const ny = 1 - ((position + 0.5) * 2) / group.nodes.length;
      const nr = Math.sqrt(Math.max(0, 1 - ny * ny));
      const nt = golden * position;
      node.x = group.cx + Math.cos(nt) * nr * spread;
      node.y = group.cy + ny * spread * 0.9;
      node.z = group.cz + Math.sin(nt) * nr * spread;
    });
  });

  model.clusters = list.map(function summary(group) {
    return {
      key: group.key,
      label: group.label,
      count: group.nodes.length,
      cx: group.cx,
      cy: group.cy,
      cz: group.cz,
      radius: group.radius,
      px: 0,
      py: 0,
      depth: 0.5,
      screenR: 24,
    };
  });

  const byId = new Map();
  nodes.forEach(function index(node) { byId.set(node.id, node); });
  const clusterOf = new Map();
  model.clusters.forEach(function mapCluster(cluster) {
    nodes.forEach(function tag(node) {
      if (safeCluster(node) === cluster.key) clusterOf.set(node.id, cluster);
    });
  });
  const pairCounts = new Map();
  model.edges.forEach(function countPair(edge) {
    const a = byId.get(edge.a);
    const b = byId.get(edge.b);
    if (!a || !b) return;
    const ca = clusterOf.get(a.id);
    const cb = clusterOf.get(b.id);
    if (!ca || !cb || ca.key === cb.key) return;
    const first = ca.key < cb.key ? ca.key : cb.key;
    const second = ca.key < cb.key ? cb.key : ca.key;
    const key = first + "\u0000" + second;
    pairCounts.set(key, (pairCounts.get(key) || 0) + 1);
  });
  const byKey = new Map();
  model.clusters.forEach(function index(cluster) { byKey.set(cluster.key, cluster); });
  model.clusterEdges = Array.from(pairCounts.entries()).map(function pair(entry) {
    const parts = entry[0].split("\u0000");
    return { a: byKey.get(parts[0]), b: byKey.get(parts[1]), count: entry[1] };
  }).filter(function valid(item) { return item.a && item.b; });
  model.topNodes = nodes.slice().sort(function byDegree(a, b) {
    return b.degree - a.degree;
  }).slice(0, 12);
  model.fitScale = 1;
}

function project(model) {
  const width = view.width || 1;
  const height = view.height || 1;
  const cy = Math.cos(view.yaw);
  const sy = Math.sin(view.yaw);
  const cp = Math.cos(view.pitch);
  const sp = Math.sin(view.pitch);
  const unit = Math.min(width, height) * 0.40;
  const base = unit * view.scale;

  let near = -Infinity;
  let far = Infinity;
  model.memories.forEach(function measure(node) {
    const z1 = -node.x * sy + node.z * cy;
    const y1 = node.y * cp - z1 * sp;
    const z2 = node.y * sp + z1 * cp;
    node.persp = PERSPECTIVE / (PERSPECTIVE + z2);
    node.rotX = node.x * cy + node.z * sy;
    node.rotY = y1;
    near = Math.max(near, node.persp);
    far = Math.min(far, node.persp);
  });
  const span = Math.max(0.0001, near - far);
  model.memories.forEach(function place(node) {
    node.px = width / 2 + node.rotX * base * node.persp + view.panX;
    node.py = height / 2 + node.rotY * base * node.persp * 0.94 + view.panY;
    node.depth = clamp((node.persp - far) / span, 0, 1);
  });
  (model.clusters || []).forEach(function placeCluster(cluster) {
    const z1 = -cluster.cz * sy + cluster.cx * cy;
    const y1 = cluster.cy * cp - z1 * sp;
    const z2 = cluster.cy * sp + z1 * cp;
    const persp = PERSPECTIVE / (PERSPECTIVE + z2);
    cluster.px = width / 2 + (cluster.cx * cy + cluster.cz * sy) * base * persp + view.panX;
    cluster.py = height / 2 + y1 * base * persp * 0.94 + view.panY;
    cluster.depth = clamp((persp - far) / span, 0, 1);
    cluster.screenR = Math.max(12, cluster.radius * base * persp);
  });
}

function zoomRatio() {
  return view.scale / Math.max(0.0001, state.model.fitScale || 1);
}

function levelOfDetail() {
  const ratio = zoomRatio();
  if (ratio < 1.9) return "clusters";
  if (ratio < 3.6) return "mixed";
  return "nodes";
}

function graphBounds(model) {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  model.memories.forEach(function include(node) {
    minX = Math.min(minX, node.px);
    minY = Math.min(minY, node.py);
    maxX = Math.max(maxX, node.px);
    maxY = Math.max(maxY, node.py);
  });
  if (!Number.isFinite(minX)) return { minX: 0, minY: 0, maxX: 1, maxY: 1 };
  return { minX: minX, minY: minY, maxX: maxX, maxY: maxY };
}

function fitView() {
  const model = state.model;
  if (!model.memories.length) return;
  view.scale = 1;
  view.panX = 0;
  view.panY = 0;
  project(model);
  let bounds = graphBounds(model);
  const pad = 52;
  const usableW = Math.max(1, view.width - pad * 2);
  const usableH = Math.max(1, view.height - pad * 2);
  const spanX = Math.max(1, bounds.maxX - bounds.minX);
  const spanY = Math.max(1, bounds.maxY - bounds.minY);
  view.scale = clamp(Math.min(usableW / spanX, usableH / spanY), 0.4, 10);
  project(model);
  bounds = graphBounds(model);
  view.panX += (view.width - (bounds.minX + bounds.maxX)) / 2;
  view.panY += (view.height - (bounds.minY + bounds.maxY)) / 2;
  project(model);
  model.fitScale = view.scale;
  updateZoomControls();
  drawGraph();
}

function setZoomRatio(ratio, focusX, focusY) {
  const target = clamp(ratio, 1, 8) * (state.model.fitScale || 1);
  const previous = view.scale || target;
  const factor = target / previous;
  if (Number.isFinite(focusX) && Number.isFinite(focusY)) {
    view.panX = focusX - (focusX - view.panX) * factor;
    view.panY = focusY - (focusY - view.panY) * factor;
  }
  view.scale = target;
  updateZoomControls();
  drawGraph();
}

function updateZoomControls() {
  const ratio = clamp(zoomRatio(), 1, 8);
  if (el.zoomSlider) el.zoomSlider.value = ratio.toFixed(1);
}

function drawEdges(ctx, lod) {
  const model = state.model;
  const selected = state.selectedId;
  if (lod === "clusters") {
    const strongest = Math.max(1, ...model.clusterEdges.map(function count(item) { return item.count; }));
    model.clusterEdges.forEach(function draw(item) {
      ctx.beginPath();
      ctx.strokeStyle = "rgba(124,124,150," + (0.06 + (item.count / strongest) * 0.22).toFixed(3) + ")";
      ctx.lineWidth = 0.6 + (item.count / strongest) * 1.2;
      ctx.moveTo(item.a.px, item.a.py);
      ctx.lineTo(item.b.px, item.b.py);
      ctx.stroke();
    });
    return;
  }
  const margin = 80;
  const cap = lod === "nodes" ? 900 : 1800;
  let eligible = 0;
  model.edges.forEach(function count(edge) {
    const a = edge.aNode;
    const b = edge.bNode;
    if (!a || !b) return;
    if ((a.px < -margin && b.px < -margin) || (a.px > view.width + margin && b.px > view.width + margin)) return;
    if ((a.py < -margin && b.py < -margin) || (a.py > view.height + margin && b.py > view.height + margin)) return;
    const hot = Boolean(selected) && (edge.a === selected || edge.b === selected);
    if (lod === "mixed" && !hot && Math.min(a.depth, b.depth) < 0.18) return;
    eligible += 1;
  });
  const step = Math.max(1, Math.ceil(eligible / cap));
  const buckets = 6;
  const span = 0.22;

  /* Batch hairlines into a handful of depth buckets and stroke each bucket
     once. Thousands of one-line strokes flush the canvas on every frame; six
     paths keep the frame budget and still encode depth as opacity. */
  ctx.strokeStyle = "#7c7c96";
  ctx.lineWidth = 0.7;
  for (let bucket = 0; bucket < buckets; bucket += 1) {
    ctx.beginPath();
    let seen = 0;
    model.edges.forEach(function add(edge) {
      const a = edge.aNode;
      const b = edge.bNode;
      if (!a || !b) return;
      if ((a.px < -margin && b.px < -margin) || (a.px > view.width + margin && b.px > view.width + margin)) return;
      if ((a.py < -margin && b.py < -margin) || (a.py > view.height + margin && b.py > view.height + margin)) return;
      if (Boolean(selected) && (edge.a === selected || edge.b === selected)) return;
      if (lod === "mixed" && Math.min(a.depth, b.depth) < 0.18) return;
      seen += 1;
      if (seen % step !== 0) return;
      const depth = (a.depth + b.depth) / 2;
      const index = Math.min(buckets - 1, Math.floor(depth * buckets));
      if (index !== bucket) return;
      ctx.moveTo(a.px, a.py);
      ctx.lineTo(b.px, b.py);
    });
    ctx.globalAlpha = 0.08 + ((bucket + 0.5) / buckets) * span;
    ctx.stroke();
  }

  if (selected) {
    ctx.beginPath();
    let any = false;
    model.edges.forEach(function add(edge) {
      if (edge.a !== selected && edge.b !== selected) return;
      const a = edge.aNode;
      const b = edge.bNode;
      if (!a || !b) return;
      any = true;
      ctx.moveTo(a.px, a.py);
      ctx.lineTo(b.px, b.py);
    });
    if (any) {
      ctx.globalAlpha = 0.9;
      ctx.strokeStyle = "#a78bfa";
      ctx.lineWidth = 1.4;
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
}

function drawClusters(ctx, lod) {
  if (lod === "nodes") return;
  ctx.save();
  ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";

  const visible = [];
  state.model.clusters.forEach(function collect(cluster) {
    const radius = Math.max(18, Math.min(150, cluster.screenR));
    if (cluster.px < -radius * 2 || cluster.px > view.width + radius * 2) return;
    if (cluster.py < -radius * 2 || cluster.py > view.height + radius * 2) return;
    visible.push({ cluster: cluster, radius: radius });
  });

  if (lod === "clusters") {
    visible.forEach(function circle(item) {
      ctx.beginPath();
      ctx.setLineDash([1, 5]);
      ctx.strokeStyle = "rgba(124,124,150,0.22)";
      ctx.lineWidth = 1;
      ctx.arc(item.cluster.px, item.cluster.py, item.radius, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
    });
  }

  const placed = [];
  const ordered = visible.slice().sort(function byCount(a, b) {
    return b.cluster.count - a.cluster.count;
  }).slice(0, lod === "clusters" ? 18 : 8);
  ctx.lineJoin = "round";
  ordered.forEach(function label(item) {
    const cluster = item.cluster;
    const text = cluster.label + " · " + cluster.count;
    const width = ctx.measureText(text).width;
    const height = 12;
    const candidates = [0, -15, 15, -30, 30, -45, 45].map(function offset(shift) {
      return {
        x: clamp(cluster.px - width / 2, 4, view.width - width - 4),
        y: clamp(cluster.py + shift - height / 2, 8, view.height - 10),
        width: width,
        height: height,
      };
    });
    let chosen = null;
    for (let index = 0; index < candidates.length; index += 1) {
      const box = candidates[index];
      const hit = placed.some(function overlap(other) {
        return box.x < other.x + other.width + 8
          && box.x + box.width + 8 > other.x
          && box.y < other.y + other.height + 4
          && box.y + box.height + 4 > other.y;
      });
      if (!hit) { chosen = box; break; }
    }
    chosen = chosen || candidates[candidates.length - 1];
    placed.push(chosen);
    /* A near-black halo keeps the label legible over the dot field without a
       card, fill, or shadow. */
    ctx.strokeStyle = "rgba(10,10,15,0.92)";
    ctx.lineWidth = 3;
    ctx.strokeText(text, chosen.x, chosen.y + height / 2);
    ctx.fillStyle = lod === "clusters" ? "rgba(215,215,224,0.82)" : "rgba(215,215,224,0.52)";
    ctx.fillText(text, chosen.x, chosen.y + height / 2);
  });
  ctx.restore();
}

function drawNodes(ctx, lod) {
  const model = state.model;
  const selected = state.selectedId;
  const hovered = state.hoverId;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  if (lod === "nodes") {
    ctx.font = '11px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  }
  model.memories.forEach(function draw(node) {
    const radius = 1 + node.depth * 2.4;
    if (node.px < -16 || node.px > view.width + 16 || node.py < -16 || node.py > view.height + 16) return;
    const hot = node.id === selected || node.id === hovered;
    const pinned = state.pinned.has(node.id);
    if (lod === "clusters") {
      ctx.fillStyle = hot || pinned ? "#a78bfa" : "#9696b4";
      ctx.globalAlpha = hot || pinned ? 0.95 : 0.18 + node.depth * 0.30;
      ctx.fillRect(node.px - radius / 2, node.py - radius / 2, radius, radius);
      if (hot || pinned) {
        ctx.strokeStyle = "#e9e4ff";
        ctx.globalAlpha = 0.9;
        ctx.lineWidth = 1;
        ctx.strokeRect(node.px - 4.5, node.py - 4.5, 9, 9);
      }
      return;
    }
    const size = lod === "mixed" ? 2 + node.depth * 2 : 10 + node.depth * 3;
    ctx.fillStyle = hot ? "#e9e4ff" : (node.degree >= 8 ? "#a78bfa" : "#d7d7e0");
    ctx.globalAlpha = hot ? 1 : 0.35 + node.depth * 0.50;
    if (lod === "mixed") {
      ctx.fillRect(node.px - size / 2, node.py - size / 2, size, size);
    } else {
      ctx.fillText(glyphFor(node.degree, node.depth), node.px, node.py);
    }
    if (hot || pinned) {
      ctx.strokeStyle = hot ? "#ffffff" : "#a78bfa";
      ctx.lineWidth = 1.2;
      ctx.strokeRect(node.px - size * 0.62, node.py - size * 0.68, size * 1.24, size * 1.32);
      if (pinned && lod === "nodes") {
        ctx.globalAlpha = 1;
        ctx.fillStyle = "#a78bfa";
        ctx.font = '7px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
        ctx.fillText("●", node.px, node.py - size * 1.05);
        ctx.font = '11px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
      }
    }
  });
  ctx.globalAlpha = 1;
  if (lod === "nodes") {
    const labelNodes = (model.topNodes || []).slice();
    [selected, hovered].forEach(function add(id) {
      if (!id) return;
      const node = model.nodeById ? model.nodeById.get(id) : null;
      if (node && labelNodes.indexOf(node) === -1) labelNodes.push(node);
    });
    ctx.textAlign = "left";
    ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
    labelNodes.forEach(function draw(node) {
      const text = oneLine(node.title).slice(0, 42);
      if (!text) return;
      ctx.fillStyle = node.id === selected ? "rgba(233,228,255,0.95)" : "rgba(215,215,224,0.72)";
      ctx.fillText(text, node.px + 10, node.py - 8);
    });
  }
}

function updateGraphCaption(lod) {
  if (!el.graphCaption) return;
  const model = state.model;
  const clusters = model.clusters || [];
  const caption = "constellation · " + model.memories.length
    + " nodes · " + model.edges.length + " edges · clusters " + clusters.length;
  if (el.graphCaption.textContent !== caption) el.graphCaption.textContent = caption;
  if (el.lodState && el.lodState.textContent !== "lod: " + lod) {
    el.lodState.textContent = "lod: " + lod;
  }
}

function drawGraph() {
  const canvas = el.graph;
  if (!canvas) return;
  const model = state.model;
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const dpr = window.devicePixelRatio || 1;
  const pixelW = Math.max(1, Math.round(rect.width * dpr));
  const pixelH = Math.max(1, Math.round(rect.height * dpr));
  if (canvas.width !== pixelW || canvas.height !== pixelH) {
    canvas.width = pixelW;
    canvas.height = pixelH;
  }
  view.width = rect.width;
  view.height = rect.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);
  if (!model.memories.length || !model.clusters) {
    updateGraphCaption("clusters");
    return;
  }
  project(model);
  const lod = levelOfDetail();
  drawEdges(ctx, lod);
  drawClusters(ctx, lod);
  drawNodes(ctx, lod);
  updateGraphCaption(lod);
  state.projected = model.memories;
}

function canvasPoint(event) {
  const rect = el.graph.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function hitTest(x, y) {
  const lod = levelOfDetail();
  if (lod === "clusters") {
    let found = null;
    state.model.clusters.forEach(function candidate(cluster) {
      const radius = Math.max(24, Math.min(150, cluster.screenR));
      const distance = Math.hypot(x - cluster.px, y - cluster.py);
      if (distance <= radius && (!found || cluster.depth > found.depth)) found = cluster;
    });
    return found ? { cluster: found } : null;
  }
  let best = null;
  let bestDistance = 16;
  state.model.memories.forEach(function candidate(node) {
    const distance = Math.hypot(x - node.px, y - node.py);
    if (distance < bestDistance) {
      bestDistance = distance;
      best = node;
    }
  });
  return best ? { node: best } : null;
}

function bindCanvas() {
  const canvas = el.graph;
  if (!canvas) return;
  let drag = null;

  canvas.addEventListener("pointerdown", function down(event) {
    if (event.button !== 0) return;
    drag = {
      x: event.clientX,
      y: event.clientY,
      yaw: view.yaw,
      pitch: view.pitch,
      startX: event.clientX,
      startY: event.clientY,
      moved: false,
    };
    canvas.setPointerCapture(event.pointerId);
  });

  canvas.addEventListener("pointermove", function move(event) {
    if (drag) {
      const dx = event.clientX - drag.x;
      const dy = event.clientY - drag.y;
      if (!drag.moved && Math.abs(event.clientX - drag.startX) + Math.abs(event.clientY - drag.startY) > 3) {
        drag.moved = true;
        view.dragging = true;
        canvas.classList.add("dragging");
      }
      if (!drag.moved) return;
      view.yaw = drag.yaw + (event.clientX - drag.startX) * 0.008;
      view.pitch = clamp(drag.pitch + (event.clientY - drag.startY) * 0.006, -1.12, 1.12);
      drag.x = event.clientX;
      drag.y = event.clientY;
      drawGraph();
      return;
    }
    const point = canvasPoint(event);
    const hit = hitTest(point.x, point.y);
    const next = hit && hit.node ? hit.node.id : null;
    if (next !== state.hoverId) {
      state.hoverId = next;
      if (levelOfDetail() === "nodes") drawGraph();
    }
  });

  function release(event) {
    if (!drag) return;
    const moved = drag.moved;
    drag = null;
    view.dragging = false;
    canvas.classList.remove("dragging");
    if (moved) {
      state.suppressClickUntil = performance.now() + 220;
      return;
    }
    const point = canvasPoint(event);
    const hit = hitTest(point.x, point.y);
    if (!hit) {
      state.selectedId = null;
      state.hoverId = null;
      el.railBody.hidden = true;
      el.railEmpty.hidden = false;
      if (el.actPrune) el.actPrune.disabled = true;
      drawGraph();
      return;
    }
    if (hit.cluster) {
      setZoomRatio(Math.max(3.8, zoomRatio() * 2.4), hit.cluster.px, hit.cluster.py);
      return;
    }
    if (hit.node && performance.now() >= state.suppressClickUntil) select(hit.node.id);
  }

  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);

  canvas.addEventListener("wheel", function wheel(event) {
    event.preventDefault();
    const point = canvasPoint(event);
    const factor = Math.exp(-event.deltaY * 0.0012);
    setZoomRatio((view.scale * factor) / (state.model.fitScale || 1), point.x, point.y);
  }, { passive: false });

  canvas.addEventListener("keydown", function keys(event) {
    const step = 0.12;
    let handled = true;
    if (event.key === "ArrowLeft") view.yaw -= step;
    else if (event.key === "ArrowRight") view.yaw += step;
    else if (event.key === "ArrowUp") view.pitch = clamp(view.pitch - step, -1.12, 1.12);
    else if (event.key === "ArrowDown") view.pitch = clamp(view.pitch + step, -1.12, 1.12);
    else if (event.key === "+" || event.key === "=") setZoomRatio(zoomRatio() * 1.16);
    else if (event.key === "-" || event.key === "_") setZoomRatio(zoomRatio() / 1.16);
    else if (event.key === "f" || event.key === "F") fitView();
    else if (event.key === "Escape") {
      state.selectedId = null;
      state.hoverId = null;
      el.railBody.hidden = true;
      el.railEmpty.hidden = false;
      if (el.actPrune) el.actPrune.disabled = true;
    } else if (event.key === "Enter") {
      event.preventDefault();
      const point = { x: view.width / 2, y: view.height / 2 };
      const hit = hitTest(point.x, point.y);
      if (hit && hit.node) select(hit.node.id);
      else if (hit && hit.cluster) setZoomRatio(Math.max(3.8, zoomRatio() * 2.4), hit.cluster.px, hit.cluster.py);
      return;
    } else handled = false;
    if (handled) {
      event.preventDefault();
      drawGraph();
    }
  });
}

function renderGraph() {
  const canvas = el.graph;
  if (!canvas) return;
  layout(state.model);
  view.yaw = -0.42;
  view.pitch = 0.22;
  view.scale = 1;
  view.panX = 0;
  view.panY = 0;
  fitView();
}

function paintGraphSelection() {
  drawGraph();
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
    supports: "supports",
    extends: "extends",
    refines: "refines",
    prerequisite: "prerequisite",
    example_of: "example of",
    generalizes: "generalizes",
    vault_link: "vault link",
  };
  const breakdown = relations.slice(0, 2).map(function label(entry) {
    return entry[1] + " " + (RELATION_LABELS[entry[0]] || entry[0].replace(/_/g, " "));
  }).join(" · ");
  setMetricBlock(el.railEdges, String(memory.degree), breakdown || "no edges");
  el.actPin.setAttribute("aria-pressed", String(state.pinned.has(memory.id)));
  el.actPin.textContent = state.pinned.has(memory.id) ? "unpin" : "pin";
  el.railNote.textContent = "";
  el.railNote.classList.remove("flash");
  if (state.prune.open) closePrune();
  if (el.actPrune) {
    el.actPrune.disabled = false;
    if (el.pruneHint) el.pruneHint.textContent = "preview the cascade before anything is applied";
  }
  paintGraphSelection();
}

function setMetricBlock(block, value, note) {
  if (!block) return;
  const valueEl = block.querySelector(".v");
  const noteEl = block.querySelector(".n");
  if (valueEl) valueEl.textContent = value;
  if (noteEl) noteEl.textContent = note;
}

/* ---- prune: preview, then confirm -------------------------------------- */

function tokenFragment(before, after) {
  const a = String(before == null ? "" : before).split(/\s+/).filter(Boolean);
  const b = String(after == null ? "" : after).split(/\s+/).filter(Boolean);
  const n = a.length;
  const m = b.length;
  const table = [];
  for (let i = 0; i <= n; i += 1) table.push(new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i -= 1) {
    for (let j = m - 1; j >= 0; j -= 1) {
      table[i][j] = a[i] === b[j]
        ? table[i + 1][j + 1] + 1
        : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }
  const fragment = document.createDocumentFragment();
  let i = 0;
  let j = 0;
  while (i < n) {
    if (j < m && a[i] === b[j]) {
      fragment.appendChild(document.createTextNode(a[i] + " "));
      i += 1;
      j += 1;
    } else if (j < m && table[i][j + 1] >= table[i + 1][j]) {
      /* present only in the after text; the after line carries it */
      j += 1;
    } else {
      const removed = document.createElement("del");
      removed.textContent = a[i];
      fragment.appendChild(removed);
      fragment.appendChild(document.createTextNode(" "));
      i += 1;
    }
  }
  return fragment;
}

function buildPruneRow(item, isTarget) {
  const row = document.createElement("li");
  row.className = "prune-row";
  if (isTarget) row.dataset.pruneTarget = item.id;
  else row.dataset.candidate = item.id;

  const head = document.createElement("div");
  head.className = "prune-row-head";

  const pick = document.createElement("label");
  pick.className = "prune-pick";
  pick.textContent = "";
  if (!isTarget) {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = true;
    box.dataset.candidateId = item.id;
    box.setAttribute("aria-label", "include " + item.id + " in this prune");
    box.addEventListener("change", updatePruneEffect);
    pick.appendChild(box);
  }
  const pid = document.createElement("span");
  pid.className = "prune-pid";
  pid.textContent = item.id;
  const action = document.createElement("span");
  action.className = "prune-action";
  action.textContent = item.action || "change";
  pick.appendChild(pid);
  pick.appendChild(action);
  head.appendChild(pick);

  if (item.state_before || item.state_after) {
    const stateMove = document.createElement("span");
    stateMove.className = "prune-state";
    stateMove.textContent = (item.state_before || "?" ) + " → " + (item.state_after || "?");
    head.appendChild(stateMove);
  }

  const reason = document.createElement("span");
  reason.className = "prune-reason";
  reason.textContent = item.reason || (isTarget ? "target" : "");
  head.appendChild(reason);
  row.appendChild(head);

  const diff = document.createElement("dl");
  diff.className = "prune-diff";

  const beforeLabel = document.createElement("dt");
  beforeLabel.textContent = "before";
  const beforeText = document.createElement("dd");
  beforeText.className = "before";
  beforeText.appendChild(tokenFragment(item.before, item.after));
  const afterLabel = document.createElement("dt");
  afterLabel.textContent = "→ after";
  const afterText = document.createElement("dd");
  afterText.className = "after";
  if (isTarget && item.before === item.after) {
    afterText.textContent = "unchanged text · state " + (item.state_after || "kept");
  } else {
    afterText.textContent = item.after || "";
  }

  diff.appendChild(beforeLabel);
  diff.appendChild(beforeText);
  if (!(isTarget && item.before === item.after)) {
    diff.appendChild(afterLabel);
    diff.appendChild(afterText);
  }
  row.appendChild(diff);
  return row;
}

function pruneEffect(preview, selected) {
  const order = ["archive", "redact", "supersede", "tombstone", "delete", "decay"];
  const counts = new Map();
  const add = function add(action) {
    if (!action) return;
    counts.set(action, (counts.get(action) || 0) + 1);
  };
  if (preview && preview.target) add(preview.target.action);
  const candidates = preview && Array.isArray(preview.candidates) ? preview.candidates : [];
  candidates.forEach(function count(candidate) {
    if (selected.has(candidate.id)) add(candidate.action);
  });
  const known = order.filter(function named(action) { return counts.has(action); });
  const rest = Array.from(counts.keys())
    .filter(function unknown(action) { return order.indexOf(action) === -1; })
    .sort();
  const parts = known.concat(rest).map(function label(action) {
    return action + " " + counts.get(action);
  });
  return parts.join(" · ") || "nothing selected";
}

function updatePruneEffect() {
  if (!state.prune.preview || !el.pruneEffect) return;
  const selected = new Set();
  if (el.pruneCandidates) {
    el.pruneCandidates.querySelectorAll("input[data-candidate-id]").forEach(function read(box) {
      if (box.checked) selected.add(box.dataset.candidateId);
    });
  }
  state.prune.selected = selected;
  const label = pruneEffect(state.prune.preview, selected);
  el.pruneEffect.textContent = label;
  if (el.pruneConfirm) {
    el.pruneConfirm.textContent = label;
    el.pruneConfirm.setAttribute("aria-label", "confirm prune · " + label);
    el.pruneConfirm.disabled = state.prune.blocked || state.prune.busy;
  }
}

function updatePruneMore() {
  if (!el.pruneMore || !el.pruneBody) return;
  const body = el.pruneBody;
  const more = body.scrollHeight > body.scrollTop + body.clientHeight + 4;
  el.pruneMore.hidden = !more;
}

function resetPrunePanel() {
  if (el.pruneEyebrow) el.pruneEyebrow.textContent = "prune preview · nothing applied yet";
  if (el.pruneMore) el.pruneMore.hidden = true;
  if (el.pruneTarget) {
    el.pruneTarget.textContent = "";
    el.pruneTarget.hidden = true;
  }
  if (el.pruneCandidates) el.pruneCandidates.textContent = "";
  if (el.pruneCandidatesWrap) el.pruneCandidatesWrap.hidden = true;
  if (el.pruneCandidateCount) el.pruneCandidateCount.textContent = "—";
  if (el.pruneEffect) el.pruneEffect.textContent = "—";
  if (el.pruneReason) el.pruneReason.textContent = "";
  if (el.pruneVerify) {
    el.pruneVerify.textContent = "";
    el.pruneVerify.classList.remove("failed");
  }
  if (el.pruneChecks) el.pruneChecks.textContent = "";
  if (el.pruneCancel) el.pruneCancel.textContent = "cancel · esc";
  if (el.pruneConfirm) {
    el.pruneConfirm.disabled = true;
    el.pruneConfirm.textContent = "confirm";
  }
}

function renderPrunePreview(preview, source, requestedId) {
  if (el.pruneLoading) el.pruneLoading.hidden = true;
  const target = preview && preview.target ? preview.target : null;
  const candidates = preview && Array.isArray(preview.candidates) ? preview.candidates : [];
  state.prune.preview = preview;
  state.prune.source = source;

  if (el.pruneTitle) {
    const memory = target
      ? state.model.memories.find(function match(node) { return node.id === target.id; })
      : null;
    el.pruneTitle.textContent = target
      ? "prune " + target.id + " · " + ((memory && memory.title) || target.title || "selected memory")
      : "prune " + requestedId;
  }
  if (el.pruneMode) {
    const bits = [];
    if (target) bits.push("target " + target.id);
    if (requestedId && target && target.id !== requestedId) bits.push("requested " + requestedId);
    if (preview && preview.run_id) bits.push("run " + preview.run_id);
    bits.push(source === "live"
      ? (preview && preview.mode === "sandbox" ? "sandbox preview · live snapshot unchanged" : "live preview")
      : "saved preview from fixtures.json");
    if (candidates.length) bits.push(candidates.length + " candidates");
    el.pruneMode.textContent = bits.join(" · ");
  }

  let reason = "";
  if (source !== "live") {
    reason = "fixture preview · confirm disabled";
  } else if (preview.available === false) {
    reason = preview.reason || "server returned no preview · confirm disabled";
  } else if (!preview.run_id) {
    reason = "server returned no run id · confirm disabled";
  } else if (!candidates.length && preview.association_only) {
    /* Nothing needs text redaction, but the target itself can still be archived. */
    reason = "no text to redact · " + preview.association_only
      + " associations left alone · confirm archives the target only";
  }
  state.prune.blocked = Boolean(
    source !== "live" || preview.available === false || !preview.run_id
  );

  if (target && el.pruneTarget) {
    el.pruneTarget.hidden = false;
    el.pruneTarget.appendChild(buildPruneRow(target, true));
  }
  if (el.pruneCandidates) {
    candidates.forEach(function add(candidate) {
      el.pruneCandidates.appendChild(buildPruneRow(candidate, false));
    });
  }
  if (el.pruneCandidatesWrap) el.pruneCandidatesWrap.hidden = candidates.length === 0;
  if (el.pruneCandidateCount) {
    el.pruneCandidateCount.textContent = candidates.length + (candidates.length === 1 ? " row" : " rows");
  }
  if (el.pruneReason) el.pruneReason.textContent = reason;

  state.prune.selected = new Set(candidates.map(function idOf(candidate) { return candidate.id; }));
  updatePruneEffect();
  if (el.pruneCancel) el.pruneCancel.focus();
  window.setTimeout(updatePruneMore, 0);
}

async function openPrunePreview() {
  const id = state.selectedId;
  if (!id || !el.prunePanel) return;
  state.prune.open = true;
  state.prune.preview = null;
  state.prune.source = null;
  state.prune.selected = new Set();
  state.prune.blocked = true;
  state.prune.busy = false;
  state.prune.returnFocus = document.activeElement;

  document.body.classList.add("prune-open");
  el.prunePanel.hidden = false;
  if (el.pruneScrim) el.pruneScrim.hidden = false;
  resetPrunePanel();
  if (el.pruneLoading) {
    el.pruneLoading.hidden = false;
    el.pruneLoading.textContent = "preparing sandbox and reading cascade…";
  }
  if (el.pruneTitle) el.pruneTitle.textContent = "prune " + id;
  if (el.pruneMode) el.pruneMode.textContent = "GET /api/prune/preview?id=" + encodeURIComponent(id);
  if (el.pruneCancel) el.pruneCancel.focus();

  const live = await fetchJSON("/api/prune/preview?id=" + encodeURIComponent(id), 30000);
  if (!state.prune.open) return;

  let preview = null;
  let source = "live";
  if (live && live.target && Array.isArray(live.candidates)) {
    preview = live;
  } else if (state.source === "fixture" && state.fixture
             && state.fixture.prune_previews && state.fixture.prune_previews[id]) {
    preview = state.fixture.prune_previews[id];
    source = "fixture";
  } else if (state.source === "fixture" && state.fixture && state.fixture.prune_preview) {
    preview = state.fixture.prune_preview;
    source = "fixture";
  }

  if (!preview) {
    if (el.pruneLoading) el.pruneLoading.hidden = true;
    state.prune.blocked = true;
    if (el.pruneMode) el.pruneMode.textContent = "no preview available";
    if (el.pruneReason) {
      el.pruneReason.textContent = live && live.kind === "prune_unavailable"
        ? (live.error || "sandbox not ready · close and reopen in a moment")
        : "GET /api/prune/preview returned nothing · confirm disabled";
    }
    updatePruneEffect();
    return;
  }
  renderPrunePreview(preview, source, id);
}

function renderVerification(data) {
  if (!el.pruneVerify) return;
  const body = data && typeof data === "object" ? data : {};
  const verification = body.verification && typeof body.verification === "object"
    ? body.verification
    : body;
  const parts = [];
  if (verification.summary) parts.push(String(verification.summary));
  if (num(verification.applied) !== null) parts.push("applied " + verification.applied);
  if (num(verification.failed) !== null) parts.push("failed " + verification.failed);
  if (verification.receipt_id) parts.push("receipt " + verification.receipt_id);
  if (verification.checked_at) parts.push("checked " + verification.checked_at);
  const prefix = verification.verified === true
    ? "verified"
    : verification.verified === false ? "not verified" : "result";
  el.pruneVerify.classList.toggle("failed", verification.verified === false);
  el.pruneVerify.textContent = parts.length
    ? prefix + " · " + parts.join(" · ")
    : prefix + " · server returned no verification fields";
  if (el.pruneChecks) {
    el.pruneChecks.textContent = "";
    (verification.checks || []).forEach(function add(check) {
      const row = document.createElement("li");
      const mark = document.createElement("span");
      mark.className = check.ok ? "ok" : "bad";
      mark.textContent = check.ok ? "█" : "!";
      const name = document.createElement("span");
      name.textContent = String(check.name || "check").replace(/_/g, " ");
      row.appendChild(mark);
      row.appendChild(name);
      el.pruneChecks.appendChild(row);
    });
  }
  if (data && data.note && el.pruneMode) {
    el.pruneMode.textContent = data.note;
  }
}

async function confirmPrune() {
  const preview = state.prune.preview;
  if (!preview || state.prune.blocked || state.prune.busy) return;
  const ids = (preview.candidates || [])
    .filter(function picked(candidate) { return state.prune.selected.has(candidate.id); })
    .map(function idOf(candidate) { return candidate.id; });

  state.prune.busy = true;
  if (el.pruneConfirm) {
    el.pruneConfirm.disabled = true;
    el.pruneConfirm.textContent = "applying…";
  }
  if (el.pruneVerify) {
    el.pruneVerify.textContent = "POST /api/prune · " + ids.length + " candidate ids";
    el.pruneVerify.classList.remove("failed");
  }

  const result = await postJSON("/api/prune", {
    run_id: preview.run_id,
    candidate_ids: ids,
    confirm: true,
  }, 20000);
  state.prune.busy = false;

  if (!result.ok || !result.data || result.data.ok === false) {
    if (el.pruneVerify) {
      const body = result.data && typeof result.data === "object" ? result.data : {};
      const why = body.error || body.reason || "";
      el.pruneVerify.classList.add("failed");
      const status = result.status ? "http " + result.status : "no response from /api/prune";
      el.pruneVerify.textContent = "apply failed · " + status + (why ? " · " + why : "") + " · nothing shown as applied";
    }
    updatePruneEffect();
    return;
  }

  if (el.pruneVerify) el.pruneVerify.textContent = "POST /api/prune · " + preview.run_id;
  renderVerification(result.data);
  if (el.pruneConfirm) {
    el.pruneConfirm.disabled = true;
    el.pruneConfirm.textContent = "applied";
  }
  if (el.pruneEyebrow) el.pruneEyebrow.textContent = "prune applied · sandbox copy";
  if (el.pruneCancel) el.pruneCancel.textContent = "close · esc";
}

function closePrune() {
  if (!state.prune.open) return;
  state.prune.open = false;
  state.prune.preview = null;
  state.prune.busy = false;
  document.body.classList.remove("prune-open");
  if (el.prunePanel) el.prunePanel.hidden = true;
  if (el.pruneScrim) el.pruneScrim.hidden = true;
  const back = state.prune.returnFocus;
  state.prune.returnFocus = null;
  if (back && typeof back.focus === "function" && document.contains(back)) back.focus();
  else if (el.actPrune) el.actPrune.focus();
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
      : ("ready · type to filter · " + MOD_LABEL + "K focuses me");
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

/* The brain mark is static. Idle animation was both a design-law breach and a
   permanent timer wakeup; the constellation is the only thing that moves, and
   only while the pointer is down. */

/* ---- sources ----------------------------------------------------------- */

function sourceAge(hours) {
  if (hours === null || hours === undefined) return "never";
  if (hours < 1) return "just now";
  if (hours < 24) return Math.round(hours) + " h ago";
  return Math.round(hours / 24) + " d ago";
}

function sourceGlyph(source) {
  if (source.status === "blocked") return "!";
  if (source.status === "running") return "▒";
  if (source.stale) return "░";
  return "█";
}

function renderSources(payload) {
  state.sources = payload || null;
  if (!el.sourcesList) return;
  el.sourcesList.textContent = "";
  const sources = payload && Array.isArray(payload.sources) ? payload.sources : [];
  sources.forEach(function add(source) {
    const row = document.createElement("li");
    row.className = source.stale ? "stale" : "";
    const name = document.createElement("span");
    name.className = "name";
    const glyph = document.createElement("span");
    glyph.className = "glyph";
    glyph.textContent = sourceGlyph(source);
    name.appendChild(glyph);
    name.appendChild(document.createTextNode(" " + String(source.label || source.name || "")));
    const age = document.createElement("span");
    age.className = "age";
    age.textContent = source.stale
      ? (source.status === "blocked" ? "blocked" : source.status === "missing" ? "missing" : "stale")
      : sourceAge(source.age_hours);
    row.appendChild(name);
    row.appendChild(age);
    el.sourcesList.appendChild(row);
  });
  if (!sources.length) {
    const row = document.createElement("li");
    row.textContent = "no sources configured";
    el.sourcesList.appendChild(row);
  }
  if (el.sourcesNote) {
    const collector = payload && payload.collector ? payload.collector : null;
    if (collector && collector.last_error) {
      el.sourcesNote.textContent = collector.last_error;
      el.sourcesNote.classList.add("stale");
    } else if (collector && collector.running && collector.backfill && collector.backfill.rows_total) {
      el.sourcesNote.textContent = "collecting · " + fmtInt(collector.backfill.current_rowid)
        + " / " + fmtInt(collector.backfill.rows_total) + " messages";
      el.sourcesNote.classList.remove("stale");
    } else if (collector && collector.staged_total) {
      el.sourcesNote.textContent = fmtInt(collector.staged_total) + " proposals staged · "
        + (collector.running ? "collector running" : "collector idle");
      el.sourcesNote.classList.remove("stale");
    } else {
      el.sourcesNote.textContent = "collector has not staged anything yet";
      el.sourcesNote.classList.remove("stale");
    }
  }
}

async function loadSources() {
  const payload = await fetchJSON("/api/sources", 4000);
  renderSources(payload);
  return payload;
}

function scheduleSourcesPoll() {
  if (state.sources && state.sources.collector
      && state.sources.collector.running) {
    window.setTimeout(function poll() {
      loadSources().then(scheduleSourcesPoll);
    }, 5000);
  }
}

async function syncSources() {
  if (el.sourcesNote) el.sourcesNote.textContent = "collector queued…";
  const result = await postJSON("/api/sources/sync", { confirm: true }, 5000);
  if (el.sourcesNote && !result.ok) {
    el.sourcesNote.textContent = "sync failed · the app server did not accept the request";
    el.sourcesNote.classList.add("stale");
  }
  window.setTimeout(function refresh() {
    loadSources().then(scheduleSourcesPoll);
  }, 1200);
}

/* Actions the native menu bar can invoke after opening the window. */
window.cortexMenuAction = function cortexMenuAction(action) {
  const name = String(action || "");
  if (name === "constellation" || name === "open") {
    setView("constellation");
    return "constellation";
  }
  if (name === "sleep") {
    setView("glance");
    if (el.glanceNote) el.glanceNote.textContent = "sleep runs on the brain · not available in this read-only app";
    return "glance";
  }
  if (name === "prune") {
    setView("constellation");
    if (!state.selectedId && state.model.topNodes && state.model.topNodes.length) {
      select(state.model.topNodes[0].id);
    }
    if (state.selectedId) openPrunePreview();
    else flashRailNote("select a memory first · prune preview");
    return "prune";
  }
  if (name === "sync") {
    syncSources();
    return "sync";
  }
  return "unknown";
};

/* ---- bindings ---------------------------------------------------------- */

function bindUI() {
  bindCanvas();

  if (el.zoomIn) {
    el.zoomIn.addEventListener("click", function zoomIn() {
      setZoomRatio(zoomRatio() * 1.25);
    });
  }
  if (el.zoomOut) {
    el.zoomOut.addEventListener("click", function zoomOut() {
      setZoomRatio(zoomRatio() / 1.25);
    });
  }
  if (el.zoomFit) {
    el.zoomFit.addEventListener("click", function fit() {
      fitView();
    });
  }
  if (el.zoomSlider) {
    el.zoomSlider.addEventListener("input", function slider() {
      setZoomRatio(Number(el.zoomSlider.value) || 1);
    });
  }
  if (el.sourcesSync) {
    el.sourcesSync.addEventListener("click", function sync() {
      syncSources();
    });
  }
  if (el.openBrain) {
    el.openBrain.addEventListener("click", function brain() {
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.cortex) {
        window.webkit.messageHandlers.cortex.postMessage("brain");
        return;
      }
      const opened = window.open("/brain", "_blank");
      if (!opened) window.location.href = "/brain";
    });
  }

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

  document.addEventListener("keydown", function pruneEscape(event) {
    if (!state.prune.open) return;
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    closePrune();
  }, true);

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

  if (el.actPrune) {
    el.actPrune.addEventListener("click", function prune() {
      openPrunePreview();
    });
  }
  if (el.pruneCancel) {
    el.pruneCancel.addEventListener("click", function cancel() {
      closePrune();
    });
  }
  if (el.pruneScrim) {
    el.pruneScrim.addEventListener("click", function dismiss() {
      closePrune();
    });
  }
  if (el.pruneBody) {
    el.pruneBody.addEventListener("scroll", updatePruneMore);
  }
  if (el.pruneConfirm) {
    el.pruneConfirm.addEventListener("click", function apply() {
      confirmPrune();
    });
    /* Destroying memory is never a keyboard default: Enter and Space are
       swallowed here so only a real click can confirm. */
    el.pruneConfirm.addEventListener("keydown", function refuseKey(event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      event.stopPropagation();
      if (el.pruneReason && !state.prune.blocked) {
        el.pruneReason.textContent = "confirm needs a click · esc cancels";
      }
    });
  }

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

  window.addEventListener("resize", function resized() {
    updateRailCue();
    drawGraph();
  });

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


/* The app shipped a macOS-only symbol into a Linux build, and it pointed at ⌘K
   while Omarchy already owns SUPER+K for its keybinding guide. The modifier shown
   must match the platform, and the global chord is stated separately. */
const IS_MAC = /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent || "");
const MOD_LABEL = IS_MAC ? "\u2318" : "ctrl+";
function applyPlatformKeys() {
  const nodes = document.querySelectorAll(".mod-key");
  for (let i = 0; i < nodes.length; i += 1) nodes[i].textContent = MOD_LABEL + "K";
  const hint = document.getElementById("global-chord");
  if (hint) hint.textContent = IS_MAC ? "" : "super+shift+c opens cortex";
}

async function boot() {
  cacheElements();
  applyPlatformKeys();
  bindUI();
  paintBrain();
  if (window.ResizeObserver && el.graph) {
    new ResizeObserver(function resized() {
      drawGraph();
      updateRailCue();
    }).observe(el.graph);
  }

  const results = await Promise.all([
    fetchJSON("/api/pulse", 2000),
    fetchJSON("/api/snapshot", 3000),
    fetchJSON("./fixtures.json", 3000),
  ]);
  const livePulse = results[0];
  const liveSnapshot = results[1];
  const fixture = results[2];
  state.fixture = fixture && typeof fixture === "object" ? fixture : null;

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

  const thresholdsSource = (state.raw && state.raw.thresholds)
    || (state.source === "fixture" && fixture && fixture.thresholds)
    || {};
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

  /* A missing live pulse must not borrow fixture counts. That bug made the
     header say 1,284 while the snapshot held 8,417. */
  const pulse = pulseOk
    ? livePulse
    : (state.source === "fixture" && fixture && fixture.pulse ? fixture.pulse : null);
  renderSpark(pulse);
  const count = memoryCount(pulse, state.raw);
  if (el.memCount) el.memCount.textContent = fmtInt(count) + " memories";
  setSource();
  renderMetrics();
  renderGraph();
  renderAsk();
  loadSources().then(scheduleSourcesPoll);

  const ranked = state.model.memories.slice().sort(function rank(a, b) {
    const ad = a.degree; const bd = b.degree;
    if (bd !== ad) return bd - ad;
    return (b.relevance === null ? -1 : b.relevance) - (a.relevance === null ? -1 : a.relevance);
  });
  if (ranked.length) select(ranked[0].id);

  const hash = window.location.hash.replace("#", "");
  if (VIEWS.indexOf(hash) !== -1) setView(hash);
  document.body.dataset.ready = "true";

  /* Local inspection hook for the performance/fit checks. No network, no
     private data leaves the page. */
  window.__cortex = {
    state: state,
    view: view,
    fitView: fitView,
    drawGraph: drawGraph,
    layout: layout,
    project: project,
    zoomRatio: zoomRatio,
    levelOfDetail: levelOfDetail,
    graphBounds: graphBounds,
    select: select,
  };
}

document.addEventListener("DOMContentLoaded", boot);
