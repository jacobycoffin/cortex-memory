"use strict";

/* Cortex brain — a separate viewing surface.
   The silhouette is Font Awesome Free's brain mark (CC BY 4.0,
   https://fontawesome.com/license/free), extruded into a hollow 3D volume.
   Memories fill functional regions inside it. Layout is deterministic and
   computed once; idle is still, only input redraws. */

const BRAIN_PATH = "M184 0c30.9 0 56 25.1 56 56l0 400c0 30.9-25.1 56-56 56c-28.9 0-52.7-21.9-55.7-50.1c-5.2 1.4-10.7 2.1-16.3 2.1c-35.3 0-64-28.7-64-64c0-7.4 1.3-14.6 3.6-21.2C21.4 367.4 0 338.2 0 304c0-31.9 18.7-59.5 45.8-72.3C37.1 220.8 32 207 32 192c0-30.7 21.6-56.3 50.4-62.6C80.8 123.9 80 118 80 112c0-29.9 20.6-55.1 48.3-62.1C131.3 21.9 155.1 0 184 0zM328 0c28.9 0 52.6 21.9 55.7 49.9c27.8 7 48.3 32.1 48.3 62.1c0 6-.8 11.9-2.4 17.4c28.8 6.2 50.4 31.9 50.4 62.6c0 15-5.1 28.8-13.8 39.7C493.3 244.5 512 272.1 512 304c0 34.2-21.4 63.4-51.6 74.8c2.3 6.6 3.6 13.8 3.6 21.2c0 35.3-28.7 64-64 64c-5.6 0-11.1-.7-16.3-2.1c-3 28.2-26.8 50.1-55.7 50.1c-30.9 0-56-25.1-56-56l0-400c0-30.9 25.1-56 56-56z";
const MASK = 512;
const CENTER = 256;
const MAX_DEPTH = 120;
const BASE_YAW = -0.44;
const BASE_PITCH = 0.18;
const YAW_LIMIT = 0.32;
const PITCH_LIMIT = 0.18;
const GLYPHS = ["·", "░", "▒", "▓", "█"];
const PARIETAL = new Set(["homelab", "projects", "environment", "finance", "services"]);
const TEMPORAL = new Set(["conversations", "people", "faith"]);
const FALLBACK_REGIONS = ["prefrontal", "temporal_l", "temporal_r", "parietal_l", "parietal_r", "occipital", "hippocampus", "cerebellum"];

const REGION_DEFS = [
  {
    key: "prefrontal", label: "PREFRONTAL",
    zones: [[70, 66, 165, 122], [277, 66, 165, 122]],
    center: [256, 126], side: "left",
    clusters: ["plans", "decision", "prospective", "work"],
  },
  {
    key: "temporal_l", label: "TEMPORAL L",
    zones: [[35, 300, 168, 160]],
    center: [116, 380], side: "left",
    clusters: [],
  },
  {
    key: "temporal_r", label: "TEMPORAL R",
    zones: [[309, 300, 168, 160]],
    center: [396, 380], side: "right",
    clusters: [],
  },
  {
    key: "parietal_l", label: "PARIETAL L",
    zones: [[42, 178, 190, 138]],
    center: [137, 247], side: "left",
    clusters: [],
  },
  {
    key: "parietal_r", label: "PARIETAL R",
    zones: [[280, 178, 190, 138]],
    center: [375, 247], side: "right",
    clusters: [],
  },
  {
    key: "occipital", label: "OCCIPITAL",
    zones: [[95, 386, 152, 108], [265, 386, 152, 108]],
    center: [256, 438], side: "right",
    clusters: ["references", "research", "benchmarks", "vault"],
  },
  {
    key: "hippocampus", label: "HIPPOCAMPUS",
    zones: [[202, 270, 44, 148], [266, 270, 44, 148]],
    center: [256, 344], side: "right",
    clusters: ["daily", "lifelog", "preference", "episode"],
  },
  {
    key: "cerebellum", label: "CEREBELLUM",
    zones: [[98, 402, 108, 84], [306, 402, 108, 84]],
    center: [180, 444], side: "left",
    clusters: ["procedure", "tools", "manual", "engineering", "operational", "agent"],
  },
  {
    key: "brainstem", label: "BRAINSTEM",
    zones: [[214, 430, 34, 58], [264, 430, 34, 58]],
    center: [256, 459], side: "right",
    clusters: ["builtin", "identity"],
  },
];
const REGION_BY_KEY = new Map(REGION_DEFS.map(function map(region) { return [region.key, region]; }));

const path = new Path2D(BRAIN_PATH);
const probe = document.createElement("canvas").getContext("2d");
const FIELD_N = 128;
const FIELD_CELL = MASK / FIELD_N;

const state = {
  model: null,
  shell: [],
  field: null,
  selectedId: null,
  hoverId: null,
  focusRegion: null,
  source: "live",
  fitScale: 1,
};

const view = {
  yaw: BASE_YAW,
  pitch: BASE_PITCH,
  scale: 1,
  panX: 0,
  panY: 0,
  width: 0,
  height: 0,
  dragging: false,
};

const el = {};

function cache() {
  el.canvas = document.getElementById("brain");
  el.caption = document.getElementById("brain-caption");
  el.count = document.getElementById("brain-count");
  el.state = document.getElementById("brain-state");
  el.source = document.getElementById("brain-source");
  el.stat = document.getElementById("brain-stat");
  el.lod = document.getElementById("brain-lod");
  el.zoom = document.getElementById("brain-zoom");
  el.zoomIn = document.getElementById("brain-zoom-in");
  el.zoomOut = document.getElementById("brain-zoom-out");
  el.fit = document.getElementById("brain-fit");
  el.regions = document.getElementById("region-list");
  el.selected = document.getElementById("brain-selected");
  el.quote = document.getElementById("brain-quote");
  el.meta = document.getElementById("brain-meta");
  el.region = document.getElementById("brain-region");
  el.strength = document.getElementById("brain-strength");
  el.edges = document.getElementById("brain-edges");
  el.kind = document.getElementById("brain-kind");
}

function num(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function oneLine(text) {
  return String(text == null ? "" : text).replace(/\s+/g, " ").trim();
}

function clamp(value, low, high) {
  return Math.max(low, Math.min(high, value));
}

function fmtInt(value) {
  return num(value) === null ? "—" : value.toLocaleString("en-US");
}

function fmtScore(value) {
  return num(value) === null ? "—" : value.toFixed(2);
}

function hashString(text) {
  let hash = 2166136261;
  const value = String(text);
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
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

function insideBrain(x, y) {
  return probe.isPointInPath(path, x, y);
}

async function fetchJSON(url, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(function abort() { controller.abort(); }, timeoutMs || 5000);
  try {
    const response = await fetch(url, {
      signal: controller.signal,
      cache: "no-store",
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

function buildField() {
  const inside = new Uint8Array(FIELD_N * FIELD_N);
  for (let row = 0; row < FIELD_N; row += 1) {
    for (let col = 0; col < FIELD_N; col += 1) {
      const x = (col + 0.5) * FIELD_CELL;
      const y = (row + 0.5) * FIELD_CELL;
      inside[row * FIELD_N + col] = insideBrain(x, y) ? 1 : 0;
    }
  }
  const dist = new Int16Array(FIELD_N * FIELD_N).fill(-1);
  const queue = new Int32Array(FIELD_N * FIELD_N);
  let head = 0;
  let tail = 0;
  for (let row = 0; row < FIELD_N; row += 1) {
    for (let col = 0; col < FIELD_N; col += 1) {
      const index = row * FIELD_N + col;
      if (!inside[index]) continue;
      const edge = row === 0 || col === 0 || row === FIELD_N - 1 || col === FIELD_N - 1
        || !inside[index - 1] || !inside[index + 1]
        || !inside[index - FIELD_N] || !inside[index + FIELD_N];
      if (!edge) continue;
      dist[index] = 0;
      queue[tail] = index;
      tail += 1;
    }
  }
  while (head < tail) {
    const index = queue[head];
    head += 1;
    const row = Math.floor(index / FIELD_N);
    const col = index % FIELD_N;
    const next = dist[index] + 1;
    const neighbours = [
      col > 0 ? index - 1 : -1,
      col + 1 < FIELD_N ? index + 1 : -1,
      row > 0 ? index - FIELD_N : -1,
      row + 1 < FIELD_N ? index + FIELD_N : -1,
    ];
    for (let k = 0; k < neighbours.length; k += 1) {
      const other = neighbours[k];
      if (other < 0 || !inside[other] || dist[other] !== -1) continue;
      dist[other] = next;
      queue[tail] = other;
      tail += 1;
    }
  }
  let maxD = 1;
  for (let index = 0; index < dist.length; index += 1) maxD = Math.max(maxD, dist[index]);
  return { inside: inside, dist: dist, maxD: maxD };
}

function thicknessAt(x, y) {
  if (!state.field) return 30;
  const col = clamp(Math.floor(x / FIELD_CELL), 0, FIELD_N - 1);
  const row = clamp(Math.floor(y / FIELD_CELL), 0, FIELD_N - 1);
  const d = state.field.dist[row * FIELD_N + col];
  if (d < 0) return 0;
  return MAX_DEPTH * Math.sqrt(d / state.field.maxD);
}

function buildShell() {
  const random = mulberry32(0x0b4a1);
  const points = [];
  let attempts = 0;
  while (points.length < 12000 && attempts < 70000) {
    attempts += 1;
    const x = random() * MASK;
    const y = random() * MASK;
    if (!insideBrain(x, y)) continue;
    const h = thicknessAt(x, y);
    if (h < 2) continue;
    const fold = 1 + 0.05 * Math.sin(x * 0.12 + y * 0.03) * Math.cos(y * 0.10);
    const z = h * fold;
    const sulci = 0.5 + 0.5 * Math.sin(x * 0.075 + 1.2) * Math.cos(y * 0.065 - 0.6);
    const alpha = (0.08 + random() * 0.10) * (0.55 + sulci * 0.75);
    points.push({ x: x, y: y, z: z, alpha: alpha, rim: false });
    points.push({ x: x, y: y, z: -z, alpha: alpha * 0.78, rim: false });
  }
  for (let row = 1; row < FIELD_N - 1; row += 1) {
    for (let col = 1; col < FIELD_N - 1; col += 1) {
      const index = row * FIELD_N + col;
      if (!state.field.inside[index]) continue;
      const edge = !state.field.inside[index - 1] || !state.field.inside[index + 1]
        || !state.field.inside[index - FIELD_N] || !state.field.inside[index + FIELD_N];
      if (!edge) continue;
      points.push({
        x: (col + 0.5) * FIELD_CELL,
        y: (row + 0.5) * FIELD_CELL,
        z: 0,
        alpha: 0.20 + random() * 0.12,
        rim: true,
      });
    }
  }
  return points;
}

function regionFor(node) {
  const cluster = String(node.cluster || "other");
  if (PARIETAL.has(cluster)) {
    return REGION_BY_KEY.get((hashString(node.id) & 1) ? "parietal_r" : "parietal_l");
  }
  if (TEMPORAL.has(cluster)) {
    return REGION_BY_KEY.get((hashString(node.id) & 1) ? "temporal_r" : "temporal_l");
  }
  for (let index = 0; index < REGION_DEFS.length; index += 1) {
    if (REGION_DEFS[index].clusters.indexOf(cluster) !== -1) {
      return REGION_BY_KEY.get(REGION_DEFS[index].key);
    }
  }
  return REGION_BY_KEY.get(FALLBACK_REGIONS[hashString(node.id) % FALLBACK_REGIONS.length]);
}

function sampleRegion(def, node) {
  const random = mulberry32(hashString(node.id));
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const zone = def.zones[Math.floor(random() * def.zones.length)];
    const x = zone[0] + random() * zone[2];
    const y = zone[1] + random() * zone[3];
    if (insideBrain(x, y)) return { x: x, y: y };
  }
  return { x: def.center[0], y: def.center[1] };
}

function buildModel(raw) {
  const memories = Array.isArray(raw.memories) ? raw.memories : [];
  const rawEdges = Array.isArray(raw.edges) ? raw.edges : [];
  const nodes = memories.map(function map(memory, index) {
    return {
      id: String(memory.id == null ? "memory-" + index : memory.id),
      title: oneLine(memory.content || ""),
      kind: String(memory.kind || "memory"),
      cluster: String(memory.cluster || "other"),
      state: String(memory.state || "active"),
      strength: num(memory.strength != null ? memory.strength : memory.importance),
      degree: 0,
      region: null,
      x: 0, y: 0, z: 0,
      px: 0, py: 0, depth: 0.5,
    };
  });
  const byId = new Map();
  nodes.forEach(function index(node) { byId.set(node.id, node); });
  const edges = [];
  rawEdges.forEach(function map(edge) {
    const a = byId.get(String(edge.src_id || ""));
    const b = byId.get(String(edge.dst_id || ""));
    if (!a || !b || a === b) return;
    edges.push({
      a: a.id, b: b.id, aNode: a, bNode: b,
      relation: String(edge.relation || "related"),
      weight: num(edge.weight) || 0.2,
    });
    a.degree += 1;
    b.degree += 1;
  });
  const model = {
    nodes: nodes,
    edges: edges,
    byId: byId,
    stats: raw.stats || {},
    fitScale: 1,
    regions: REGION_DEFS.map(function region(def) {
      return {
        key: def.key, label: def.label, count: 0, nodes: [],
        center: def.center, side: def.side || null,
        px: 0, py: 0,
      };
    }),
  };
  model.regionByKey = new Map(model.regions.map(function map(region) { return [region.key, region]; }));
  nodes.forEach(function assign(node) {
    const def = regionFor(node);
    const region = model.regionByKey.get(def.key);
    const point = sampleRegion(def, node);
    const random = mulberry32(hashString(node.id + "z"));
    node.region = region;
    node.x = point.x;
    node.y = point.y;
    node.z = (random() * 2 - 1) * thicknessAt(point.x, point.y) * 0.86;
    node.depth = (hashString(node.id + "d") / 4294967296) * 0.7 + 0.15;
    region.nodes.push(node);
    region.count += 1;
  });
  return model;
}

function projectPoint(x, y, z) {
  const cy = Math.cos(view.yaw);
  const sy = Math.sin(view.yaw);
  const cp = Math.cos(view.pitch);
  const sp = Math.sin(view.pitch);
  const wx = x - CENTER;
  const wy = CENTER - y;
  const wz = z;
  const x1 = wx * cy + wz * sy;
  const z1 = -wx * sy + wz * cy;
  const y1 = wy * cp - z1 * sp;
  const z2 = wy * sp + z1 * cp;
  const persp = 3.4 / (3.4 + z2 / 260);
  const base = Math.min(view.width, view.height) * 0.92 * view.scale / MASK;
  return {
    x: view.width / 2 + x1 * base * persp + view.panX,
    y: view.height / 2 - y1 * base * persp + view.panY,
    depth: persp,
  };
}

function projectAll() {
  let near = -Infinity;
  let far = Infinity;
  state.shell.forEach(function place(point) {
    const screen = projectPoint(point.x, point.y, point.z);
    point.px = screen.x;
    point.py = screen.y;
    point.persp = screen.depth;
    near = Math.max(near, screen.depth);
    far = Math.min(far, screen.depth);
  });
  state.model.nodes.forEach(function place(node) {
    const screen = projectPoint(node.x, node.y, node.z);
    node.px = screen.x;
    node.py = screen.y;
    node.persp = screen.depth;
    near = Math.max(near, screen.depth);
    far = Math.min(far, screen.depth);
  });
  const span = Math.max(0.0001, near - far);
  state.shell.forEach(function depth(point) {
    point.depth = clamp((point.persp - far) / span, 0, 1);
  });
  state.model.nodes.forEach(function depth(node) {
    node.depth = clamp((node.persp - far) / span, 0, 1);
  });
  state.model.regions.forEach(function place(region) {
    const screen = projectPoint(region.center[0], region.center[1], 0);
    region.px = screen.x;
    region.py = screen.y;
  });
}

function bounds() {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  state.shell.forEach(function include(point) {
    minX = Math.min(minX, point.px);
    minY = Math.min(minY, point.py);
    maxX = Math.max(maxX, point.px);
    maxY = Math.max(maxY, point.py);
  });
  if (!Number.isFinite(minX)) return { minX: 0, minY: 0, maxX: 1, maxY: 1 };
  return { minX: minX, minY: minY, maxX: maxX, maxY: maxY };
}

function ratio() {
  return view.scale / Math.max(0.0001, state.fitScale);
}

function lod() {
  const value = ratio();
  if (value < 1.9) return "regions";
  if (value < 3.4) return "mixed";
  return "memories";
}

function updateZoom() {
  if (el.zoom) el.zoom.value = clamp(ratio(), 1, 6).toFixed(1);
}

function fit() {
  if (!state.model) return;
  view.yaw = BASE_YAW;
  view.pitch = BASE_PITCH;
  view.scale = 1;
  view.panX = 0;
  view.panY = 0;
  projectAll();
  let box = bounds();
  const pad = 58;
  const usableW = Math.max(1, view.width - pad * 2);
  const usableH = Math.max(1, view.height - pad * 2);
  const spanX = Math.max(1, box.maxX - box.minX);
  const spanY = Math.max(1, box.maxY - box.minY);
  view.scale = clamp(Math.min(usableW / spanX, usableH / spanY), 0.3, 8);
  projectAll();
  box = bounds();
  view.panX += (view.width - (box.minX + box.maxX)) / 2;
  view.panY += (view.height - (box.minY + box.maxY)) / 2;
  projectAll();
  state.fitScale = view.scale;
  updateZoom();
  draw();
}

function setRatio(value, focusX, focusY) {
  const target = clamp(value, 1, 6) * state.fitScale;
  const previous = view.scale || target;
  const factor = target / previous;
  if (Number.isFinite(focusX) && Number.isFinite(focusY)) {
    view.panX = focusX - (focusX - view.panX) * factor;
    view.panY = focusY - (focusY - view.panY) * factor;
  }
  view.scale = target;
  updateZoom();
  draw();
}

function glyphFor(degree, depth) {
  const density = Math.round(((num(degree) || 0) / 14) * 1.6 + depth * 1.8);
  return GLYPHS[clamp(density, 0, 4)];
}

function regionAlpha(region) {
  return state.focusRegion && state.focusRegion !== region.key ? 0.20 : 1;
}

function drawShell(ctx, level) {
  const alphaScale = level === "memories" ? 0.55 : 1;
  ctx.fillStyle = "#9696b4";
  state.shell.forEach(function draw(point) {
    if (point.px < -2 || point.px > view.width + 2 || point.py < -2 || point.py > view.height + 2) return;
    ctx.globalAlpha = point.alpha * alphaScale * (point.rim ? 1.35 : 0.72 + point.depth * 0.4);
    const size = point.rim ? 1.5 : 1;
    ctx.fillRect(point.px, point.py, size, size);
  });
  ctx.globalAlpha = 1;
}

function drawEdges(ctx, level) {
  const model = state.model;
  const selected = state.selectedId;
  const max = level === "regions" ? 260 : 700;
  const candidates = [];
  model.edges.forEach(function collect(edge) {
    const a = edge.aNode;
    const b = edge.bNode;
    const hot = selected && (edge.a === selected || edge.b === selected);
    if (level === "regions" && !hot) {
      if (a.region === b.region) return;
      if (edge.weight < 0.32) return;
    } else if (!hot && a.region === b.region && edge.weight < 0.45) {
      return;
    }
    if ((a.px < -60 && b.px < -60) || (a.px > view.width + 60 && b.px > view.width + 60)) return;
    if ((a.py < -60 && b.py < -60) || (a.py > view.height + 60 && b.py > view.height + 60)) return;
    candidates.push(edge);
  });
  const step = Math.max(1, Math.ceil(candidates.length / max));
  ctx.strokeStyle = "#7c7c96";
  ctx.lineWidth = 0.6;
  for (let index = 0; index < candidates.length; index += step) {
    const edge = candidates[index];
    const hot = selected && (edge.a === selected || edge.b === selected);
    ctx.globalAlpha = hot ? 0.7 : 0.035 + ((edge.aNode.depth + edge.bNode.depth) / 2) * 0.08;
    ctx.strokeStyle = hot ? "#a78bfa" : "#7c7c96";
    ctx.lineWidth = hot ? 1.2 : 0.6;
    ctx.beginPath();
    ctx.moveTo(edge.aNode.px, edge.aNode.py);
    ctx.lineTo(edge.bNode.px, edge.bNode.py);
    ctx.stroke();
  }
  if (selected) {
    ctx.beginPath();
    let any = false;
    model.edges.forEach(function hotEdge(edge) {
      if (edge.a !== selected && edge.b !== selected) return;
      any = true;
      ctx.moveTo(edge.aNode.px, edge.aNode.py);
      ctx.lineTo(edge.bNode.px, edge.bNode.py);
    });
    if (any) {
      ctx.globalAlpha = 0.8;
      ctx.strokeStyle = "#a78bfa";
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
}

function drawRegionLabels(ctx, level) {
  if (!state.model) return;
  ctx.save();
  ctx.font = '9.5px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  ctx.textBaseline = "middle";
  const margin = 18;

  if (level === "memories") {
    if (!state.focusRegion) { ctx.restore(); return; }
    const region = state.model.regionByKey.get(state.focusRegion);
    if (!region) { ctx.restore(); return; }
    const text = region.label + " · " + region.count;
    ctx.textAlign = "center";
    ctx.strokeStyle = "rgba(10,10,15,0.94)";
    ctx.lineWidth = 3;
    ctx.strokeText(text, region.px, region.py - 16);
    ctx.fillStyle = "#a78bfa";
    ctx.fillText(text, region.px, region.py - 16);
    ctx.restore();
    return;
  }

  const left = [];
  const right = [];
  state.model.regions.forEach(function collect(region) {
    const text = region.label + " · " + region.count;
    const width = ctx.measureText(text).width;
    const item = { region: region, text: text, width: width, y: region.py };
    if (region.side ? region.side === "left" : region.px < view.width / 2) left.push(item);
    else right.push(item);
  });

  function place(items, align) {
    items.sort(function order(a, b) { return a.y - b.y; });
    const top = 28;
    const bottom = view.height - 28;
    let last = top - 18;
    items.forEach(function assign(item) {
      item.y = clamp(Math.max(item.y, last + 18), top, bottom);
      last = item.y;
    });
    for (let index = items.length - 1; index >= 0; index -= 1) {
      if (items[index].y > bottom - (items.length - 1 - index) * 18) {
        items[index].y = bottom - (items.length - 1 - index) * 18;
      }
    }
    items.forEach(function draw(item) {
      const region = item.region;
      const active = state.focusRegion === region.key;
      const x = align === "left" ? margin : view.width - margin;
      ctx.globalAlpha = regionAlpha(region) * (active ? 1 : 0.78);
      ctx.textAlign = align;
      ctx.fillStyle = active ? "#a78bfa" : "rgba(215,215,224,0.74)";
      ctx.fillText(item.text, x, item.y);
      const startX = align === "left" ? x + item.width + 8 : x - item.width - 8;
      ctx.globalAlpha = regionAlpha(region) * (active ? 0.55 : 0.16);
      ctx.strokeStyle = active ? "#a78bfa" : "#7c7c96";
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      ctx.moveTo(startX, item.y);
      ctx.lineTo(region.px, region.py);
      ctx.stroke();
    });
  }
  place(left, "left");
  place(right, "right");
  ctx.restore();
}

function drawNodes(ctx, level) {
  const model = state.model;
  const selected = state.selectedId;
  const hovered = state.hoverId;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  if (level === "memories") {
    ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  }
  model.nodes.forEach(function draw(node) {
    if (node.px < -12 || node.px > view.width + 12 || node.py < -12 || node.py > view.height + 12) return;
    const alphaScale = node.region ? regionAlpha(node.region) : 1;
    if (alphaScale < 0.3 && node.id !== selected && node.id !== hovered) return;
    const hot = node.id === selected || node.id === hovered;
    const alpha = (hot ? 1 : 0.32 + node.depth * 0.44) * alphaScale;
    if (level === "regions") {
      const dot = 1.5 + (num(node.strength) || 0.5) * 1.3;
      ctx.fillStyle = hot ? "#e9e4ff" : (node.degree >= 8 ? "#a78bfa" : "#9696b4");
      ctx.globalAlpha = alpha;
      ctx.fillRect(node.px - dot / 2, node.py - dot / 2, dot, dot);
      if (hot) {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1;
        ctx.strokeRect(node.px - 4, node.py - 4, 8, 8);
      }
      return;
    }
    const size = level === "mixed" ? 2 + node.depth * 2 : 10 + node.depth * 3;
    ctx.fillStyle = hot ? "#e9e4ff" : (node.degree >= 8 ? "#a78bfa" : "#d7d7e0");
    ctx.globalAlpha = alpha;
    if (level === "mixed") {
      ctx.fillRect(node.px - size / 2, node.py - size / 2, size, size);
    } else {
      ctx.fillText(glyphFor(node.degree, node.depth), node.px, node.py);
    }
    if (hot) {
      ctx.globalAlpha = 1;
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 1.2;
      ctx.strokeRect(node.px - size * 0.62, node.py - size * 0.68, size * 1.24, size * 1.32);
    }
  });
  ctx.globalAlpha = 1;

  if (level === "memories") {
    const labels = model.nodes.slice().sort(function byDegree(a, b) { return b.degree - a.degree; }).slice(0, 8);
    [selected, hovered].forEach(function add(id) {
      if (!id) return;
      const node = model.byId.get(id);
      if (node && labels.indexOf(node) === -1) labels.push(node);
    });
    ctx.textAlign = "left";
    ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
    labels.forEach(function label(node) {
      const text = oneLine(node.title).slice(0, 46);
      if (!text) return;
      ctx.globalAlpha = node.id === selected ? 0.96 : 0.66;
      ctx.fillStyle = node.id === selected ? "#e9e4ff" : "rgba(215,215,224,0.76)";
      ctx.fillText(text, node.px + 9, node.py - 8);
    });
    ctx.globalAlpha = 1;
  }
}

function updateCaption(level) {
  if (!state.model) return;
  const stats = state.model.stats || {};
  const caption = "brain · 3d · " + fmtInt(stats.nodes || state.model.nodes.length)
    + " memories · " + fmtInt(stats.edges || state.model.edges.length)
    + " edges · " + state.model.regions.length + " regions";
  if (el.caption && el.caption.textContent !== caption) el.caption.textContent = caption;
  if (el.lod) el.lod.textContent = "lod: " + level;
  if (el.stat) {
    el.stat.textContent = fmtInt(stats.nodes || state.model.nodes.length)
      + " recallable · " + fmtInt(stats.edges || state.model.edges.length) + " edges";
  }
  if (el.count) el.count.textContent = fmtInt(stats.memories) + " memories";
}

function draw() {
  const canvas = el.canvas;
  if (!canvas || !state.model) return;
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
  projectAll();
  const level = lod();
  updateCaption(level);
  drawShell(ctx, level);
  drawEdges(ctx, level);
  drawRegionLabels(ctx, level);
  drawNodes(ctx, level);
}

function canvasPoint(event) {
  const rect = el.canvas.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function hitTest(x, y) {
  let best = null;
  let bestDistance = 13;
  state.model.nodes.forEach(function candidate(node) {
    const distance = Math.hypot(x - node.px, y - node.py);
    if (distance < bestDistance) {
      bestDistance = distance;
      best = node;
    }
  });
  return best;
}

function select(id) {
  const node = state.model && state.model.byId.get(id);
  if (!node) return;
  state.selectedId = id;
  if (el.selected) el.selected.hidden = false;
  if (el.quote) el.quote.textContent = '"' + node.title.slice(0, 420) + '"';
  if (el.meta) el.meta.textContent = "id " + node.id + " · " + node.kind + " · " + node.state;
  if (el.region) el.region.textContent = node.region ? node.region.label : "—";
  if (el.strength) el.strength.textContent = fmtScore(node.strength);
  if (el.edges) el.edges.textContent = String(node.degree);
  if (el.kind) el.kind.textContent = node.kind;
  draw();
}

function clearSelection() {
  state.selectedId = null;
  if (el.selected) el.selected.hidden = true;
  draw();
}

function renderRegions() {
  if (!el.regions || !state.model) return;
  el.regions.textContent = "";
  state.model.regions.slice().sort(function byCount(a, b) { return b.count - a.count; }).forEach(function add(region) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.region = region.key;
    button.setAttribute("aria-pressed", String(state.focusRegion === region.key));
    button.addEventListener("click", function focus() {
      state.focusRegion = state.focusRegion === region.key ? null : region.key;
      renderRegions();
      draw();
    });
    const name = document.createElement("span");
    name.textContent = region.label;
    const count = document.createElement("span");
    count.className = "count";
    count.textContent = fmtInt(region.count);
    button.appendChild(name);
    button.appendChild(count);
    item.appendChild(button);
    el.regions.appendChild(item);
  });
}

function bind() {
  const canvas = el.canvas;
  let drag = null;
  canvas.addEventListener("pointerdown", function down(event) {
    if (event.button !== 0) return;
    drag = { x: event.clientX, y: event.clientY, moved: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", function move(event) {
    if (drag) {
      const dx = event.clientX - drag.x;
      const dy = event.clientY - drag.y;
      if (!drag.moved && Math.abs(dx) + Math.abs(dy) > 3) {
        drag.moved = true;
        view.dragging = true;
        canvas.classList.add("dragging");
      }
      if (!drag.moved) return;
      view.yaw = BASE_YAW + clamp(view.yaw - BASE_YAW - dx * 0.004, -YAW_LIMIT, YAW_LIMIT);
      view.pitch = BASE_PITCH + clamp(view.pitch - BASE_PITCH - dy * 0.003, -PITCH_LIMIT, PITCH_LIMIT);
      drag.x = event.clientX;
      drag.y = event.clientY;
      draw();
      return;
    }
    const point = canvasPoint(event);
    const hit = hitTest(point.x, point.y);
    const next = hit ? hit.id : null;
    if (next !== state.hoverId) {
      state.hoverId = next;
      if (lod() !== "regions") draw();
    }
  });
  function release(event) {
    if (!drag) return;
    const moved = drag.moved;
    drag = null;
    view.dragging = false;
    canvas.classList.remove("dragging");
    if (moved) return;
    const point = canvasPoint(event);
    const hit = hitTest(point.x, point.y);
    if (hit) select(hit.id);
    else clearSelection();
  }
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("wheel", function wheel(event) {
    event.preventDefault();
    const point = canvasPoint(event);
    setRatio(ratio() * Math.exp(-event.deltaY * 0.0012), point.x, point.y);
  }, { passive: false });
  canvas.addEventListener("keydown", function keys(event) {
    let handled = true;
    if (event.key === "ArrowLeft") view.yaw = BASE_YAW + clamp(view.yaw - BASE_YAW - 0.04, -YAW_LIMIT, YAW_LIMIT);
    else if (event.key === "ArrowRight") view.yaw = BASE_YAW + clamp(view.yaw - BASE_YAW + 0.04, -YAW_LIMIT, YAW_LIMIT);
    else if (event.key === "ArrowUp") view.pitch = BASE_PITCH + clamp(view.pitch - BASE_PITCH - 0.03, -PITCH_LIMIT, PITCH_LIMIT);
    else if (event.key === "ArrowDown") view.pitch = BASE_PITCH + clamp(view.pitch - BASE_PITCH + 0.03, -PITCH_LIMIT, PITCH_LIMIT);
    else if (event.key === "+" || event.key === "=") setRatio(ratio() * 1.16);
    else if (event.key === "-" || event.key === "_") setRatio(ratio() / 1.16);
    else if (event.key === "f" || event.key === "F") fit();
    else if (event.key === "Escape") clearSelection();
    else handled = false;
    if (handled) {
      event.preventDefault();
      draw();
    }
  });
  if (el.zoomIn) el.zoomIn.addEventListener("click", function zoomIn() { setRatio(ratio() * 1.24); });
  if (el.zoomOut) el.zoomOut.addEventListener("click", function zoomOut() { setRatio(ratio() / 1.24); });
  if (el.fit) el.fit.addEventListener("click", fit);
  if (el.zoom) el.zoom.addEventListener("input", function slider() { setRatio(Number(el.zoom.value) || 1); });
  if (window.ResizeObserver) {
    new ResizeObserver(function resized() { draw(); }).observe(canvas);
  } else {
    window.addEventListener("resize", draw);
  }
}

async function load() {
  const raw = await fetchJSON("/api/snapshot", 6000);
  if (!raw || !Array.isArray(raw.memories) || !raw.stats) {
    if (el.caption) el.caption.textContent = "brain · server unavailable";
    if (el.stat) el.stat.textContent = "cortex server not answering";
    if (el.state) el.state.textContent = "offline";
    return;
  }
  state.field = buildField();
  state.model = buildModel(raw);
  state.shell = buildShell();
  if (el.state) el.state.textContent = "static 3d";
  if (el.source) {
    el.source.textContent = "◉";
    el.source.classList.add("live");
    el.source.title = "live snapshot";
    el.source.setAttribute("aria-label", "live data");
  }
  renderRegions();
  fit();
  document.body.dataset.ready = "true";
  window.__brain = {
    state: state,
    view: view,
    fit: fit,
    draw: draw,
    ratio: ratio,
    lod: lod,
    regions: REGION_DEFS,
  };
}

document.addEventListener("DOMContentLoaded", function boot() {
  cache();
  bind();
  load();
});
