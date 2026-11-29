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
  fixture: null,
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

/* Camera for the projected constellation. Only drag and wheel move it; at
   rest it holds one orientation so the canvas is still when idle. */
const camera = {
  yaw: -0.42,
  pitch: 0.24,
  zoom: 1,
  vYaw: 0,
  vPitch: 0,
  timer: 0,
  dragging: false,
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
  el.actPrune = document.getElementById("act-prune");
  el.pruneHint = document.getElementById("prune-hint");
  el.prunePanel = document.getElementById("prune-panel");
  el.pruneScrim = document.getElementById("prune-scrim");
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
        vx: 0,
        vy: 0,
        vz: 0,
        px: 0,
        py: 0,
        depth: 0.5,
        size: 16,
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
  const nodes = model.memories;
  if (!nodes.length) {
    model.center = { x: 0, y: 0, z: 0 };
    model.radius = 1;
    model.viewBox = { x: 0, y: 0, w: 1000, h: 620 };
    return;
  }
  const random = mulberry32(0x5eed);
  const golden = Math.PI * (3 - Math.sqrt(5));

  /* A deterministic spherical seed: golden-angle rings around the y axis, so
     the same fixture set always settles into the same constellation. */
  nodes.forEach(function seed(node, index) {
    const y = 1 - ((index + 0.5) * 2) / nodes.length;
    const ring = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * index;
    const radius = 190 + random() * 70;
    node.x = Math.cos(theta) * ring * radius;
    node.y = y * radius * 0.82;
    node.z = Math.sin(theta) * ring * radius;
    node.vx = 0;
    node.vy = 0;
    node.vz = 0;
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
        let dz = a.z - b.z;
        let dist2 = dx * dx + dy * dy + dz * dz;
        if (dist2 < 1) { dx = 0.7; dy = 0.7; dz = 0.4; dist2 = 1; }
        const force = (11000 * cooling) / dist2;
        const dist = Math.sqrt(dist2);
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        const fz = (dz / dist) * force;
        a.vx += fx; a.vy += fy; a.vz += fz;
        b.vx -= fx; b.vy -= fy; b.vz -= fz;
      }
    }

    springs.forEach(function pull(spring) {
      const a = spring.a;
      const b = spring.b;
      if (!a || !b) return;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dz = b.z - a.z;
      const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
      const rest = 165;
      const force = (dist - rest) * 0.012 * (0.4 + spring.weight) * cooling;
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      const fz = (dz / dist) * force;
      a.vx += fx; a.vy += fy; a.vz += fz;
      b.vx -= fx; b.vy -= fy; b.vz -= fz;
    });

    nodes.forEach(function settle(node) {
      node.vx += -node.x * 0.0025 * cooling;
      node.vy += -node.y * 0.0032 * cooling;
      node.vz += -node.z * 0.0025 * cooling;
      node.vx *= 0.87;
      node.vy *= 0.87;
      node.vz *= 0.87;
      node.x += node.vx;
      node.y += node.vy;
      node.z += node.vz;
    });
  }

  /* Frames must not overlap, so run one deterministic 3D separation pass
     before projecting. Then freeze: no simulation runs after this. */
  for (let pass = 0; pass < 4; pass += 1) {
    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = nodes[i];
        const b = nodes[j];
        const dx = a.x - b.x;
        const dy = a.y - b.y;
        const dz = a.z - b.z;
        const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
        if (dist < 74) {
          const push = (74 - dist) / 2;
          const ux = dx / dist;
          const uy = dy / dist;
          const uz = dz / dist;
          a.x += ux * push; a.y += uy * push; a.z += uz * push;
          b.x -= ux * push; b.y -= uy * push; b.z -= uz * push;
        }
      }
    }
  }

  /* Normalise to a unit sphere so projection math is independent of how many
     memories happened to arrive. Force layouts flatten along one axis; lift y
     back to the same extent as x/z so the cloud reads volumetric, not a disc. */
  let cx = 0; let cy = 0; let cz = 0;
  nodes.forEach(function sum(node) { cx += node.x; cy += node.y; cz += node.z; });
  cx /= nodes.length; cy /= nodes.length; cz /= nodes.length;
  let maxXZ = 1; let maxY = 1;
  nodes.forEach(function centre(node) {
    node.x -= cx; node.y -= cy; node.z -= cz;
    maxXZ = Math.max(maxXZ, Math.abs(node.x), Math.abs(node.z));
    maxY = Math.max(maxY, Math.abs(node.y));
  });
  const lift = clamp(maxXZ / maxY, 1, 1.8);
  let maxR = 1;
  nodes.forEach(function liftY(node) {
    node.y *= lift;
    maxR = Math.max(maxR, Math.sqrt(node.x * node.x + node.y * node.y + node.z * node.z));
  });
  nodes.forEach(function unit(node) {
    node.x /= maxR; node.y /= maxR; node.z /= maxR;
  });

  model.center = { x: 0, y: 0, z: 0 };
  model.radius = 1;
  model.viewBox = { x: 0, y: 0, w: 1000, h: 620 };
}

/* Perspective projection. Depth is the only thing that scales a node: nearer
   means a larger frame, a denser glyph and an edge that reads brighter. */
const PERSPECTIVE = 2.6;

function projectNodes(model) {
  const cy = Math.cos(camera.yaw);
  const sy = Math.sin(camera.yaw);
  const cp = Math.cos(camera.pitch);
  const sp = Math.sin(camera.pitch);
  const spread = 350 * camera.zoom;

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

  model.memories.forEach(function project(node) {
    node.px = 500 + node.rotX * spread * node.persp;
    node.py = 310 + node.rotY * spread * node.persp * 0.78;
    node.depth = clamp((node.persp - far) / span, 0, 1);
    node.size = (22 + node.depth * 34) * (0.88 + camera.zoom * 0.12);
  });
}

function glyphFor(degree, depth) {
  const density = Math.round(((num(degree) || 0) / 6) * 1.8 + depth * 3);
  return SPARK_GLYPHS[clamp(density, 0, 4)];
}

function buildGraph() {
  const svg = el.graph;
  const model = state.model;
  svg.textContent = "";
  model.edgeEls = [];
  model.nodeEls = new Map();

  model.edges.forEach(function drawEdge(edge) {
    const line = document.createElementNS(SVG_NS, "line");
    line.setAttribute("class", "edge");
    line.dataset.a = edge.a;
    line.dataset.b = edge.b;
    svg.appendChild(line);
    model.edgeEls.push({ el: line, edge: edge });
  });

  model.memories.forEach(function drawNode(node) {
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
    hit.setAttribute("cx", "0");
    hit.setAttribute("cy", "0");
    group.appendChild(hit);

    const ring = document.createElementNS(SVG_NS, "rect");
    ring.setAttribute("class", "node-ring");
    ring.setAttribute("rx", "2");
    group.appendChild(ring);

    const frame = document.createElementNS(SVG_NS, "rect");
    frame.setAttribute("class", "node-frame");
    frame.setAttribute("rx", "1");
    group.appendChild(frame);

    const glyph = document.createElementNS(SVG_NS, "text");
    glyph.setAttribute("class", "node-glyph");
    glyph.setAttribute("x", "0");
    glyph.setAttribute("y", "0");
    group.appendChild(glyph);

    const pin = document.createElementNS(SVG_NS, "text");
    pin.setAttribute("class", "pin-mark");
    pin.setAttribute("x", "0");
    pin.textContent = "●";
    group.appendChild(pin);

    group.addEventListener("click", function click() {
      if (performance.now() < state.suppressClickUntil) return;
      select(node.id);
    });
    group.addEventListener("keydown", function key(event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select(node.id);
      }
    });
    svg.appendChild(group);

    node.groupEl = group;
    node.hitEl = hit;
    node.ringEl = ring;
    node.frameEl = frame;
    node.glyphEl = glyph;
    node.pinEl = pin;
    model.nodeEls.set(node.id, group);
  });
}

function paintGraph() {
  const svg = el.graph;
  const model = state.model;
  if (!svg || !model.memories.length) return;
  projectNodes(model);

  const byId = new Map();
  model.memories.forEach(function index(node) { byId.set(node.id, node); });
  const selected = state.selectedId;

  model.edgeEls.forEach(function paintEdge(record) {
    const a = byId.get(record.edge.a);
    const b = byId.get(record.edge.b);
    if (!a || !b) return;
    const line = record.el;
    const hot = Boolean(selected) && (record.edge.a === selected || record.edge.b === selected);
    line.setAttribute("x1", a.px.toFixed(1));
    line.setAttribute("y1", a.py.toFixed(1));
    line.setAttribute("x2", b.px.toFixed(1));
    line.setAttribute("y2", b.py.toFixed(1));
    line.setAttribute("stroke-opacity", hot ? "1" : (0.3 + ((a.depth + b.depth) / 2) * 0.6).toFixed(3));
    line.classList.toggle("hot", hot);
  });

  /* Draw far nodes first so a near frame always wins the overlap. */
  const ordered = model.memories.slice().sort(function byDepth(a, b) {
    return a.depth - b.depth;
  });
  ordered.forEach(function paintNode(node) {
    const group = node.groupEl;
    if (!group) return;
    const hot = node.id === selected || state.pinned.has(node.id);
    const size = node.size;
    const half = size / 2;

    group.setAttribute("transform", "translate(" + node.px.toFixed(1) + " " + node.py.toFixed(1) + ")");
    group.setAttribute("opacity", (hot ? 1 : 0.74 + node.depth * 0.26).toFixed(3));

    node.hitEl.setAttribute("r", String(Math.max(18, size * 0.72)));
    node.frameEl.setAttribute("x", (-half).toFixed(1));
    node.frameEl.setAttribute("y", (-half).toFixed(1));
    node.frameEl.setAttribute("width", size.toFixed(1));
    node.frameEl.setAttribute("height", size.toFixed(1));
    node.frameEl.setAttribute("stroke-opacity", (0.85 + node.depth * 0.15).toFixed(3));

    node.ringEl.setAttribute("x", (-half - 5).toFixed(1));
    node.ringEl.setAttribute("y", (-half - 5).toFixed(1));
    node.ringEl.setAttribute("width", (size + 10).toFixed(1));
    node.ringEl.setAttribute("height", (size + 10).toFixed(1));

    node.glyphEl.setAttribute("font-size", (size * 0.58).toFixed(1));
    node.glyphEl.textContent = glyphFor(node.degree, node.depth);
    node.pinEl.setAttribute("y", (-half - 4).toFixed(1));

    svg.appendChild(group);
  });

  el.graphCaption.textContent =
    "constellation · " + model.memories.length + " nodes · " + model.edges.length + " edges · depth by size";
}

function renderGraph() {
  const svg = el.graph;
  if (!svg) return;
  layout(state.model);
  if (state.model.viewBox) {
    const box = state.model.viewBox;
    svg.setAttribute("viewBox", [box.x, box.y, box.w, box.h].map(function round(n) { return Math.round(n); }).join(" "));
  }
  camera.yaw = -0.42;
  camera.pitch = 0.24;
  camera.zoom = 1;
  buildGraph();
  paintGraph();
  paintGraphSelection();
}

/* ---- orbit ------------------------------------------------------------- */

function settleOrbit() {
  if (camera.timer) return;
  const tick = function settleFrame() {
    camera.yaw += camera.vYaw * 0.016;
    camera.pitch = clamp(camera.pitch + camera.vPitch * 0.016, -1.15, 1.15);
    camera.vYaw *= 0.9;
    camera.vPitch *= 0.9;
    paintGraph();
    if (Math.abs(camera.vYaw) > 0.0004 || Math.abs(camera.vPitch) > 0.0004) {
      camera.timer = window.setTimeout(settleFrame, 16);
    } else {
      camera.timer = 0;
      camera.vYaw = 0;
      camera.vPitch = 0;
    }
  };
  camera.timer = window.setTimeout(tick, 16);
}

function bindOrbit() {
  const svg = el.graph;
  if (!svg) return;
  let drag = null;

  svg.addEventListener("pointerdown", function down(event) {
    if (event.button !== 0) return;
    drag = {
      x: event.clientX,
      y: event.clientY,
      yaw: camera.yaw,
      pitch: camera.pitch,
      lastX: event.clientX,
      lastY: event.clientY,
      lastT: performance.now(),
    };
    camera.vYaw = 0;
    camera.vPitch = 0;
    camera.dragging = false;

    function move(moveEvent) {
      if (!drag) return;
      const dx = moveEvent.clientX - drag.x;
      const dy = moveEvent.clientY - drag.y;
      if (!camera.dragging && Math.abs(dx) + Math.abs(dy) > 3) {
        camera.dragging = true;
        svg.classList.add("dragging");
      }
      if (!camera.dragging) return;
      const now = performance.now();
      const dt = Math.max(1, now - drag.lastT);
      const yaw = drag.yaw + dx * 0.008;
      const pitch = clamp(drag.pitch + dy * 0.006, -1.15, 1.15);
      camera.vYaw = ((yaw - camera.yaw) / dt) * 1.6;
      camera.vPitch = ((pitch - camera.pitch) / dt) * 1.6;
      camera.yaw = yaw;
      camera.pitch = pitch;
      drag.lastT = now;
      paintGraph();
    }

    function up() {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      const moved = camera.dragging;
      camera.dragging = false;
      svg.classList.remove("dragging");
      if (moved) {
        state.suppressClickUntil = performance.now() + 260;
        if (Math.abs(camera.vYaw) > 0.0004 || Math.abs(camera.vPitch) > 0.0004) settleOrbit();
      } else {
        camera.vYaw = 0;
        camera.vPitch = 0;
      }
      drag = null;
    }

    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up, { once: true });
  });

  svg.addEventListener("wheel", function wheel(event) {
    event.preventDefault();
    const next = camera.zoom * Math.exp(-event.deltaY * 0.0012);
    camera.zoom = clamp(next, 0.7, 1.3);
    paintGraph();
  }, { passive: false });

  svg.addEventListener("keydown", function orbitKeys(event) {
    const step = 0.12;
    let handled = true;
    if (event.key === "ArrowLeft") camera.yaw -= step;
    else if (event.key === "ArrowRight") camera.yaw += step;
    else if (event.key === "ArrowUp") camera.pitch = clamp(camera.pitch - step, -1.15, 1.15);
    else if (event.key === "ArrowDown") camera.pitch = clamp(camera.pitch + step, -1.15, 1.15);
    else if (event.key === "+" || event.key === "=") camera.zoom = clamp(camera.zoom * 1.12, 0.7, 1.3);
    else if (event.key === "-" || event.key === "_") camera.zoom = clamp(camera.zoom / 1.12, 0.7, 1.3);
    else handled = false;
    if (handled) {
      event.preventDefault();
      paintGraph();
    }
  });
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

  paintGraph();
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
    bits.push(source === "live" ? "live preview" : "saved preview from fixtures.json");
    if (candidates.length) bits.push(candidates.length + " candidates");
    el.pruneMode.textContent = bits.join(" · ");
  }

  let reason = "";
  if (source !== "live") {
    reason = "GET /api/prune/preview is absent · fixtures payload · confirm disabled";
  } else if (preview.available === false) {
    reason = preview.reason || "server returned no preview · confirm disabled";
  } else if (!preview.run_id) {
    reason = "server returned no run id · confirm disabled";
  } else if (!candidates.length && preview.association_only) {
    /* The cascade found neighbours but nothing whose text needs changing. Saying so
       is the whole point; an empty list reads as a broken feature. */
    reason = "no text to redact · " + preview.association_only
      + " associations left alone · confirm disabled";
  }
  state.prune.blocked = Boolean(reason);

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
    el.pruneLoading.textContent = "reading cascade…";
  }
  if (el.pruneTitle) el.pruneTitle.textContent = "prune " + id;
  if (el.pruneMode) el.pruneMode.textContent = "GET /api/prune/preview?id=" + encodeURIComponent(id);
  if (el.pruneCancel) el.pruneCancel.focus();

  const live = await fetchJSON("/api/prune/preview?id=" + encodeURIComponent(id), 4000);
  if (!state.prune.open) return;

  let preview = null;
  let source = "live";
  if (live && live.target && Array.isArray(live.candidates)) {
    preview = live;
  } else if (state.fixture && state.fixture.prune_previews && state.fixture.prune_previews[id]) {
    preview = state.fixture.prune_previews[id];
    source = "fixture";
  } else if (state.fixture && state.fixture.prune_preview) {
    preview = state.fixture.prune_preview;
    source = "fixture";
  }

  if (!preview) {
    if (el.pruneLoading) el.pruneLoading.hidden = true;
    state.prune.blocked = true;
    if (el.pruneMode) el.pruneMode.textContent = "no preview available";
    if (el.pruneReason) {
      el.pruneReason.textContent = "GET /api/prune/preview returned nothing and no fixture preview is loaded · confirm disabled";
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
  }, 6000);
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
  bindOrbit();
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
  animateBrain();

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
