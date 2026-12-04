/* Cortex brain — a separate viewing surface.
   Brain mesh: Grab3D "Human Brain" (CC0 1.0), surface-sampled for Cortex.
   The shell is a real 3D brain; memories fill functional regions inside it.
   Layout is deterministic and computed once; idle is still, only input redraws. */

const BASE_YAW = -0.61;
const BASE_PITCH = 0.26;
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


const state = {
  model: null,
  wire: [],
  slots: {},
  slotCursor: {},
  selectedId: null,
  hoverId: null,
  focusRegion: null,
  source: "live",
  fitScale: 1,
  live: "connecting",
  search: { q: "", rows: [], active: 0, timer: 0 },
  anims: { flashes: new Map(), flights: [], waves: [] },
  archived: new Set(),
  neighbors: new Set(),
  hotEdges: [],
  cameraFrame: 0,
  inertiaFrame: 0,
  animFrame: 0,
  activity: [],
  infoTimer: 0,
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
  vYaw: 0,
  vPitch: 0,
  saved: null,
};

const el = {};

function cache() {
  el.canvas = document.getElementById("brain");
  el.stage = document.getElementById("brain-stage");
  el.drawer = document.getElementById("brain-drawer");
  el.drawerClose = document.getElementById("drawer-close");
  el.regionsToggle = document.getElementById("brain-regions-toggle");
  el.regionsPopover = document.getElementById("region-popover");
  el.shell = document.getElementById("brain-shell");
  el.count = document.getElementById("brain-count");
  el.source = document.getElementById("brain-source");
  el.stat = document.getElementById("brain-stat");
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
  el.constellation = document.getElementById("open-constellation");
  el.liveLine = document.getElementById("brain-live");
  el.infoDot = document.getElementById("info-dot");
  el.infoState = document.getElementById("info-state");
  el.infoTotal = document.getElementById("info-total");
  el.infoRecallable = document.getElementById("info-recallable");
  el.infoEdges = document.getElementById("info-edges");
  el.infoArchived = document.getElementById("info-archived");
  el.infoEvents = document.getElementById("info-events");
  el.infoCollector = document.getElementById("info-collector");
  el.search = document.getElementById("brain-search");
  el.results = document.getElementById("brain-results");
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

function decodeBase64(b64) {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return new Int16Array(bytes.buffer);
}

function buildWireFromAsset() {
  const values = decodeBase64(BRAIN_WIRE_B64);
  const edges = [];
  const count = values.length / 6;
  for (let index = 0; index < count; index += 1) {
    const base = index * 6;
    const a = {
      x: values[base] / BRAIN_SCALE,
      y: values[base + 1] / BRAIN_SCALE,
      z: values[base + 2] / BRAIN_SCALE,
    };
    const b = {
      x: values[base + 3] / BRAIN_SCALE,
      y: values[base + 4] / BRAIN_SCALE,
      z: values[base + 5] / BRAIN_SCALE,
    };
    edges.push({ a: a, b: b, alpha: 0.045 + ((hashString(index + "w") % 1000) / 1000) * 0.075 });
  }
  return edges;
}

function buildSlots() {
  const values = decodeBase64(BRAIN_SLOTS_B64);
  const slots = {};
  let offset = 0;
  BRAIN_REGION_ORDER.forEach(function region(key, regionIndex) {
    const count = BRAIN_REGION_COUNTS[regionIndex];
    const points = [];
    for (let index = 0; index < count; index += 1) {
      const base = (offset + index) * 3;
      points.push({
        x: values[base] / BRAIN_SCALE,
        y: values[base + 1] / BRAIN_SCALE,
        z: values[base + 2] / BRAIN_SCALE,
      });
    }
    slots[key] = points;
    offset += count;
  });
  return slots;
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

function buildModel(raw) {
  const memories = Array.isArray(raw.memories) ? raw.memories : [];
  const rawEdges = Array.isArray(raw.edges) ? raw.edges : [];
  const nodes = memories.map(function map(memory, index) {
    return {
      id: String(memory.id == null ? "memory-" + index : memory.id),
      title: oneLine(memory.content || "") || ("new memory " + String(memory.id || "").slice(0, 8)),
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
      const pool = state.slots[def.key] || [{ x: 0, y: 0, z: 0 }];
      const center = pool.reduce(function sum(total, point) {
        return [total[0] + point.x, total[1] + point.y, total[2] + point.z];
      }, [0, 0, 0]).map(function mean(value) { return value / pool.length; });
      return {
        key: def.key, label: def.label, count: 0, nodes: [],
        center: center, side: def.side || null,
        px: 0, py: 0,
      };
    }),
  };
  model.regionByKey = new Map(model.regions.map(function map(region) { return [region.key, region]; }));
  nodes.forEach(function assign(node) {
    const def = regionFor(node);
    const region = model.regionByKey.get(def.key);
    const pool = state.slots[def.key] || [{ x: 0, y: 0, z: 0 }];
    const cursor = state.slotCursor[def.key] || 0;
    const slot = pool[cursor % pool.length];
    state.slotCursor[def.key] = cursor + 1;
    const jitter = (hashString(node.id + "j") / 4294967296 - 0.5) * 0.0018;
    node.region = region;
    node.x = slot.x + jitter;
    node.y = slot.y - jitter * 0.6;
    node.z = slot.z;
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
  const wx = x;
  const wy = y;
  const wz = z;
  const x1 = wx * cy + wz * sy;
  const z1 = -wx * sy + wz * cy;
  const y1 = wy * cp - z1 * sp;
  const z2 = wy * sp + z1 * cp;
  const persp = 3.4 / (3.4 + z2 * 0.9);
  const base = Math.min(view.width, view.height) * 0.92 * view.scale;
  return {
    x: view.width / 2 + x1 * base * persp + view.panX,
    y: view.height / 2 - y1 * base * persp + view.panY,
    depth: persp,
  };
}

function projectAll() {
  let near = -Infinity;
  let far = Infinity;
  state.wire.forEach(function place(edge) {
    const a = projectPoint(edge.a.x, edge.a.y, edge.a.z);
    const b = projectPoint(edge.b.x, edge.b.y, edge.b.z);
    edge.ax = a.x; edge.ay = a.y; edge.bx = b.x; edge.by = b.y;
    edge.persp = (a.depth + b.depth) / 2;
    near = Math.max(near, edge.persp);
    far = Math.min(far, edge.persp);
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
  state.wire.forEach(function depth(edge) {
    edge.depth = clamp((edge.persp - far) / span, 0, 1);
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
  state.wire.forEach(function include(edge) {
    minX = Math.min(minX, edge.ax, edge.bx);
    minY = Math.min(minY, edge.ay, edge.by);
    maxX = Math.max(maxX, edge.ax, edge.bx);
    maxY = Math.max(maxY, edge.ay, edge.by);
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
    const originX = view.width / 2;
    const originY = view.height / 2;
    view.panX = (focusX - originX) - ((focusX - originX) - view.panX) * factor;
    view.panY = (focusY - originY) - ((focusY - originY) - view.panY) * factor;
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

function drawWire(ctx, level) {
  const buckets = 5;
  const alphaScale = level === "memories" ? 0.55 : 1;
  ctx.strokeStyle = "#9696b4";
  ctx.lineWidth = 0.7;
  for (let bucket = 0; bucket < buckets; bucket += 1) {
    ctx.beginPath();
    state.wire.forEach(function add(edge) {
      const index = Math.min(buckets - 1, Math.floor(edge.depth * buckets));
      if (index !== bucket) return;
      if ((edge.ax < -40 && edge.bx < -40) || (edge.ax > view.width + 40 && edge.bx > view.width + 40)) return;
      if ((edge.ay < -40 && edge.by < -40) || (edge.ay > view.height + 40 && edge.by > view.height + 40)) return;
      ctx.moveTo(edge.ax, edge.ay);
      ctx.lineTo(edge.bx, edge.by);
    });
    ctx.globalAlpha = (0.11 + ((bucket + 1) / buckets) * 0.30) * alphaScale;
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
}

function drawContour(ctx, level) {
  if (level === "memories") return;
  const cell = 6;
  const cols = Math.max(1, Math.ceil(view.width / cell));
  const rows = Math.max(1, Math.ceil(view.height / cell));
  const occupied = new Uint8Array(cols * rows);
  state.wire.forEach(function mark(edge) {
    [ [edge.ax, edge.ay], [edge.bx, edge.by] ].forEach(function point(pair) {
      if (pair[0] < 0 || pair[0] >= view.width || pair[1] < 0 || pair[1] >= view.height) return;
      const col = Math.min(cols - 1, Math.floor(pair[0] / cell));
      const row = Math.min(rows - 1, Math.floor(pair[1] / cell));
      occupied[row * cols + col] = 1;
    });
  });
  const filled = new Uint8Array(cols * rows);
  for (let row = 1; row < rows - 1; row += 1) {
    for (let col = 1; col < cols - 1; col += 1) {
      const index = row * cols + col;
      if (!occupied[index]) continue;
      filled[index] = 1;
      filled[index - 1] = 1;
      filled[index + 1] = 1;
      filled[index - cols] = 1;
      filled[index + cols] = 1;
    }
  }
  ctx.save();
  ctx.fillStyle = "#b8b4c8";
  ctx.globalAlpha = level === "regions" ? 0.34 : 0.26;
  for (let row = 1; row < rows - 1; row += 1) {
    for (let col = 1; col < cols - 1; col += 1) {
      const index = row * cols + col;
      if (!filled[index]) continue;
      if (filled[index - 1] && filled[index + 1] && filled[index - cols] && filled[index + cols]) continue;
      ctx.fillRect(col * cell + cell / 2, row * cell + cell / 2, 1.4, 1.4);
    }
  }
  ctx.restore();
}

function drawEdges(ctx, level) {
  const model = state.model;
  const selected = state.selectedId;
  const max = level === "regions" ? 260 : 700;
  const candidates = [];
  model.edges.forEach(function collect(edge) {
    const a = edge.aNode;
    const b = edge.bNode;
    if (selected && (edge.a === selected || edge.b === selected)) return;
    const hot = false;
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
  if (selected && state.hotEdges.length) {
    ctx.globalAlpha = 1;
    state.hotEdges.forEach(function hotEdge(edge) {
      const a = edge.aNode;
      const b = edge.bNode;
      const gradient = ctx.createLinearGradient(a.px, a.py, b.px, b.py);
      gradient.addColorStop(0, "rgba(167,139,250,0.78)");
      gradient.addColorStop(0.38, "rgba(167,139,250,0.26)");
      gradient.addColorStop(1, "rgba(167,139,250,0.04)");
      ctx.strokeStyle = gradient;
      ctx.lineWidth = 1.0;
      ctx.beginPath();
      ctx.moveTo(a.px, a.py);
      ctx.lineTo(b.px, b.py);
      ctx.stroke();
    });
  }
  ctx.globalAlpha = 1;
}

function drawRegionLabels(ctx, level) {
  if (!state.model) return;
  const selected = state.selectedId ? state.model.byId.get(state.selectedId) : null;
  const key = state.focusRegion || (selected && selected.region ? selected.region.key : null);
  if (!key) return;
  const region = state.model.regionByKey.get(key);
  if (!region) return;
  const text = region.label + " · " + region.count;
  ctx.save();
  ctx.font = '9.5px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.strokeStyle = "rgba(10,10,15,0.94)";
  ctx.lineWidth = 3;
  ctx.strokeText(text, region.px, region.py - 16);
  ctx.fillStyle = "#a78bfa";
  ctx.fillText(text, region.px, region.py - 16);
  ctx.restore();
}

function drawNeuron(ctx, node, radius, alpha, hot, strong, simple) {
  const count = simple ? 3 : 5;
  const seed = hashString(node.id + "neuron") / 4294967296;
  const color = hot ? "#ffffff" : strong ? "#c4b5fd" : "#b9b5d2";
  ctx.strokeStyle = color;
  ctx.lineWidth = hot ? 1.15 : simple ? 0.55 : 0.75;
  ctx.globalAlpha = alpha * (hot ? 0.95 : simple ? 0.46 : 0.72);
  ctx.beginPath();
  for (let index = 0; index < count; index += 1) {
    const angle = (index / count) * Math.PI * 2 + seed * 1.2
      + (hashString(node.id + "a" + index) / 4294967296 - 0.5) * 0.55;
    const length = radius * (2.0 + (hashString(node.id + "l" + index) / 4294967296) * 1.2);
    const sx = node.px + Math.cos(angle) * radius * 0.9;
    const sy = node.py + Math.sin(angle) * radius * 0.9;
    const ex = node.px + Math.cos(angle) * length;
    const ey = node.py + Math.sin(angle) * length;
    ctx.moveTo(sx, sy);
    ctx.lineTo(ex, ey);
    if (index % 2 === 0) {
      const bx = node.px + Math.cos(angle + 0.35) * length * 0.76;
      const by = node.py + Math.sin(angle + 0.35) * length * 0.76;
      ctx.moveTo((sx + ex) / 2, (sy + ey) / 2);
      ctx.lineTo(bx, by);
    }
  }
  if (!simple) {
    const axon = seed * Math.PI * 2 + 0.9;
    const axonLength = radius * 3.1;
    ctx.moveTo(node.px + Math.cos(axon) * radius, node.py + Math.sin(axon) * radius);
    ctx.lineTo(node.px + Math.cos(axon) * axonLength, node.py + Math.sin(axon) * axonLength);
  }
  ctx.stroke();

  ctx.beginPath();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = color;
  ctx.arc(node.px, node.py, radius, 0, Math.PI * 2);
  ctx.fill();

  if (radius > 2.1 && !simple) {
    ctx.beginPath();
    ctx.globalAlpha = alpha * 0.52;
    ctx.fillStyle = "#0a0a0f";
    ctx.arc(node.px, node.py, radius * 0.45, 0, Math.PI * 2);
    ctx.fill();
  }
}

function drawNodes(ctx, level) {
  const model = state.model;
  const selected = state.selectedId;
  const hovered = state.hoverId;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  model.nodes.forEach(function draw(node) {
    if (node.px < -12 || node.px > view.width + 12 || node.py < -12 || node.py > view.height + 12) return;
    const alphaScale = node.region ? regionAlpha(node.region) : 1;
    if (alphaScale < 0.3 && node.id !== selected && node.id !== hovered) return;
    const hot = node.id === selected || node.id === hovered;
    const archived = state.archived.has(node.id);
    const strength = clamp(num(node.strength) || 0.5, 0, 1);
    const depth = clamp(node.depth || 0.5, 0, 1);
    const alpha = (hot ? 1 : 0.12 + depth * 0.28) * alphaScale * (archived ? 0.20 : 1);
    if (alpha < 0.02) return;

    const strong = (num(node.degree) || 0) >= 8;
    let radius;
    if (level === "regions") radius = 0.55 + strength * 0.60;
    else if (level === "mixed") radius = 1.2 + strength * 1.2;
    else radius = strong ? 2.1 + strength * 1.3 : 1.3 + strength * 0.9;
    radius *= 0.78 + depth * 0.44;

    const baseColor = archived ? "#55556a" : strong ? "#c4b5fd" : "#b9b5d2";

    if (level !== "regions") {
      ctx.beginPath();
      ctx.globalAlpha = alpha * 0.10;
      ctx.fillStyle = archived ? "#444455" : "#a78bfa";
      ctx.arc(node.px, node.py, radius * 2.2, 0, Math.PI * 2);
      ctx.fill();
    }

    const neuron = hot || state.neighbors.has(node.id) || level === "memories";
    const simple = neuron && !hot && !strong && !state.neighbors.has(node.id);
    const markRadius = neuron
      ? (hot ? Math.max(radius * 3.2, 7.0) : simple ? Math.max(radius, 1.5) : Math.max(radius, 2.1))
      : radius;
    if (neuron) {
      if (hot) {
        ctx.beginPath();
        ctx.globalAlpha = 0.16;
        ctx.fillStyle = "#a78bfa";
        ctx.arc(node.px, node.py, markRadius * 2.0, 0, Math.PI * 2);
        ctx.fill();
      }
      drawNeuron(ctx, node, markRadius, alpha, hot, strong, simple);
    } else {
      ctx.beginPath();
      ctx.globalAlpha = alpha;
      ctx.fillStyle = hot ? "#ffffff" : baseColor;
      ctx.arc(node.px, node.py, radius, 0, Math.PI * 2);
      ctx.fill();

      if (level !== "regions" && radius > 1.4) {
        ctx.beginPath();
        ctx.globalAlpha = alpha * 0.72;
        ctx.fillStyle = "#ffffff";
        ctx.arc(node.px - radius * 0.28, node.py - radius * 0.30, radius * 0.34, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    if (strong && level === "memories" && !neuron) {
      ctx.beginPath();
      ctx.globalAlpha = alpha * 0.42;
      ctx.strokeStyle = "#a78bfa";
      ctx.lineWidth = 0.8;
      ctx.arc(node.px, node.py, radius + 1.2, 0, Math.PI * 2);
      ctx.stroke();
    }

    if (hot) {
      ctx.globalAlpha = 0.55;
      ctx.strokeStyle = "#c4b5fd";
      ctx.lineWidth = 0.9;
      ctx.beginPath();
      ctx.arc(node.px, node.py, markRadius * 3.4, 0, Math.PI * 2);
      ctx.stroke();
    }
  });
  ctx.globalAlpha = 1;

  if (level === "memories") {
    const labels = [];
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
      ctx.fillText(text, node.px + 12, node.py - 10);
    });
    ctx.globalAlpha = 1;
  }
}

function updateCaption() {
  if (!state.model) return;
  const stats = state.model.stats || {};
  if (el.stat) {
    el.stat.textContent = fmtInt(stats.nodes || state.model.nodes.length)
      + " shown · " + fmtInt(stats.edges || state.model.edges.length) + " edges";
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
  const shell = window.CortexShell && window.CortexShell.state;
  if (shell && shell.ready) {
    shell.opacity = clamp(1 - (ratio() - 1.6) / 3.4, 0.16, 1);
    window.CortexShell.draw(view);
  } else {
    drawWire(ctx, level);
    drawContour(ctx, level);
  }
  drawEdges(ctx, level);
  drawRegionLabels(ctx, level);
  drawNodes(ctx, level);
  drawAnimations(ctx);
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

function animateCameraTo(target, duration) {
  if (!target) return;
  if (state.cameraFrame) cancelAnimationFrame(state.cameraFrame);
  if (state.inertiaFrame) cancelAnimationFrame(state.inertiaFrame);
  state.cameraFrame = 0;
  state.inertiaFrame = 0;
  view.vYaw = 0;
  view.vPitch = 0;
  const start = { panX: view.panX, panY: view.panY, scale: view.scale };
  const started = performance.now();
  const time = Math.max(1, duration || 460);
  const step = function step(now) {
    const t = clamp((now - started) / time, 0, 1);
    const ease = 1 - Math.pow(1 - t, 3);
    view.panX = start.panX + (target.panX - start.panX) * ease;
    view.panY = start.panY + (target.panY - start.panY) * ease;
    view.scale = start.scale + (target.scale - start.scale) * ease;
    draw();
    if (t < 1) {
      state.cameraFrame = requestAnimationFrame(step);
    } else {
      state.cameraFrame = 0;
    }
  };
  state.cameraFrame = requestAnimationFrame(step);
}

function centerNode(node) {
  if (!node) return;
  animateCameraTo({
    panX: view.panX - (node.px - view.width / 2),
    panY: view.panY - (node.py - view.height / 2),
    scale: view.scale,
  }, 460);
}

function closeRegions() {
  if (!el.regionsPopover) return;
  el.regionsPopover.hidden = true;
  if (el.regionsToggle) el.regionsToggle.setAttribute("aria-expanded", "false");
}

function openDrawer(node) {
  if (!el.drawer) return;
  const already = el.drawer.classList.contains("open");
  closeRegions();
  el.drawer.classList.add("open");
  el.drawer.setAttribute("aria-hidden", "false");
  if (el.stage) el.stage.classList.add("drawer-open");
  if (!already) {
    view.saved = { panX: view.panX, panY: view.panY, scale: view.scale };
  }
  centerNode(node);
}

function closeDrawer(restore) {
  if (!el.drawer) return;
  el.drawer.classList.remove("open");
  el.drawer.setAttribute("aria-hidden", "true");
  if (el.stage) el.stage.classList.remove("drawer-open");
  if (restore && view.saved) {
    animateCameraTo(view.saved, 420);
    view.saved = null;
  }
}

function select(id) {
  const node = state.model && state.model.byId.get(id);
  if (!node) return;
  state.selectedId = id;
  state.hotEdges = state.model.edges
    .filter(function incident(edge) { return edge.a === id || edge.b === id; })
    .sort(function strongest(a, b) { return (num(b.weight) || 0) - (num(a.weight) || 0); })
    .slice(0, 8);
  state.neighbors = new Set();
  state.hotEdges.forEach(function neighbor(edge) {
    state.neighbors.add(edge.a === id ? edge.b : edge.a);
  });
  if (el.selected) el.selected.hidden = false;
  if (el.quote) {
    el.quote.textContent = '"' + node.title.slice(0, 420) + '"';
    el.quote.classList.remove("expanded");
    el.quote.title = "click to expand";
  }
  if (el.meta) el.meta.textContent = node.kind + " · " + node.state;
  if (el.region) el.region.textContent = node.region ? node.region.label : "—";
  if (el.strength) el.strength.textContent = fmtScore(node.strength);
  if (el.edges) el.edges.textContent = String(node.degree);
  draw();
  openDrawer(node);
}

function clearSelection() {
  state.selectedId = null;
  state.neighbors.clear();
  state.hotEdges = [];
  if (el.selected) el.selected.hidden = true;
  closeDrawer(true);
  draw();
}

function addMemoryNode(memory) {
  if (!state.model || !memory || !memory.id) return null;
  const id = String(memory.id);
  if (state.model.byId.has(id)) return state.model.byId.get(id);
  const cluster = String(memory.cluster || "other");
  const def = regionFor({ id: id, cluster: cluster });
  const region = state.model.regionByKey.get(def.key);
  const pool = state.slots[def.key] || [{ x: 0, y: 0, z: 0 }];
  const cursor = state.slotCursor[def.key] || 0;
  const slot = pool[cursor % pool.length];
  state.slotCursor[def.key] = cursor + 1;
  const node = {
    id: id,
    title: oneLine(memory.content || "") || ("new memory " + String(memory.id || "").slice(0, 8)),
    kind: String(memory.kind || "memory"),
    cluster: cluster,
    state: String(memory.state || "active"),
    strength: num(memory.strength != null ? memory.strength : memory.importance),
    degree: 0,
    region: region,
    x: slot.x, y: slot.y, z: slot.z,
    px: 0, py: 0, depth: 0.5,
  };
  state.model.nodes.push(node);
  state.model.byId.set(id, node);
  region.nodes.push(node);
  region.count += 1;
  state.model.stats.nodes = state.model.nodes.length;
  state.model.stats.memories = (num(state.model.stats.memories) || state.model.nodes.length - 1) + 1;
  renderRegions();
  return node;
}

function hydrateNode(id) {
  fetchJSON("/api/memory?id=" + encodeURIComponent(id), 3000).then(function got(memory) {
    const node = state.model && state.model.byId.get(id);
    if (!node || !memory) return;
    if (memory.content) node.title = oneLine(memory.content) || node.title;
    if (memory.kind) node.kind = String(memory.kind);
    if (memory.importance != null) node.strength = num(memory.importance);
    if (state.selectedId === id) select(id);
    else draw();
  });
}

function flyTo(node) {
  if (!node) return;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    view.scale = state.fitScale * 3.8;
    view.panX = 0;
    view.panY = 0;
    projectAll();
    view.panX = -(node.px - view.width / 2);
    view.panY = -(node.py - view.height / 2);
    updateZoom();
    select(node.id);
    return;
  }
  if (state.cameraFrame) cancelAnimationFrame(state.cameraFrame);
  if (state.inertiaFrame) cancelAnimationFrame(state.inertiaFrame);
  state.cameraFrame = 0;
  state.inertiaFrame = 0;
  view.vYaw = 0;
  view.vPitch = 0;
  const start = { scale: view.scale, panX: view.panX, panY: view.panY };
  const targetScale = clamp(state.fitScale * 2.2, view.scale, state.fitScale * 4);
  view.scale = targetScale;
  view.panX = 0;
  view.panY = 0;
  projectAll();
  const targetPanX = -(node.px - view.width / 2);
  const targetPanY = -(node.py - view.height / 2);
  view.scale = start.scale;
  view.panX = start.panX;
  view.panY = start.panY;
  projectAll();
  const started = performance.now();
  const duration = 780;
  const step = function step(now) {
    const t = clamp((now - started) / duration, 0, 1);
    const ease = 1 - Math.pow(1 - t, 3);
    view.scale = start.scale + (targetScale - start.scale) * ease;
    view.panX = start.panX + (targetPanX - start.panX) * ease;
    view.panY = start.panY + (targetPanY - start.panY) * ease;
    updateZoom();
    draw();
    if (t < 1) {
      state.cameraFrame = requestAnimationFrame(step);
    } else {
      state.cameraFrame = 0;
      select(node.id);
    }
  };
  state.cameraFrame = requestAnimationFrame(step);
}

function renderSearch() {
  if (!el.results) return;
  el.results.textContent = "";
  const rows = state.search.rows || [];
  if (!rows.length) {
    if (state.search.q.trim().length >= 2) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "no matching memories";
      el.results.appendChild(empty);
    }
    return;
  }
  rows.forEach(function add(row, index) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("role", "option");
    button.setAttribute("aria-selected", String(index === state.search.active));
    button.className = index === state.search.active ? "active" : "";
    button.dataset.id = row.id;
    const score = document.createElement("span");
    score.className = "score";
    score.textContent = fmtScore(num(row.importance));
    const text = document.createElement("span");
    text.textContent = oneLine(row.preview || row.id).slice(0, 72);
    const kind = document.createElement("span");
    kind.className = "kind";
    kind.textContent = String(row.kind || "");
    button.appendChild(score);
    button.appendChild(text);
    button.appendChild(kind);
    button.addEventListener("click", function pick() {
      focusMemory(row.id);
    });
    item.appendChild(button);
    el.results.appendChild(item);
  });
}

function searchMemories(query) {
  state.search.q = query;
  state.search.active = 0;
  if (state.search.timer) clearTimeout(state.search.timer);
  if (query.trim().length < 2) {
    state.search.rows = [];
    renderSearch();
    return;
  }
  state.search.timer = setTimeout(function fire() {
    fetchJSON("/api/memories?limit=8&q=" + encodeURIComponent(query.trim()), 3000).then(function got(payload) {
      state.search.rows = payload && Array.isArray(payload.memories) ? payload.memories : [];
      state.search.active = 0;
      renderSearch();
    });
  }, 140);
}

async function focusMemory(id) {
  let node = state.model && state.model.byId.get(id);
  if (!node) {
    const memory = await fetchJSON("/api/memory?id=" + encodeURIComponent(id), 3000);
    if (memory) node = addMemoryNode(memory);
  }
  if (!node) return;
  state.search.rows = [];
  state.search.q = "";
  if (el.search) el.search.value = "";
  renderSearch();
  flyTo(node);
}

function hasAnimations() {
  return state.anims.flashes.size > 0 || state.anims.flights.length > 0 || state.anims.waves.length > 0;
}

function ensureAnimations() {
  if (state.animFrame) return;
  const step = function step() {
    draw();
    if (hasAnimations()) {
      state.animFrame = requestAnimationFrame(step);
    } else {
      state.animFrame = 0;
    }
  };
  state.animFrame = requestAnimationFrame(step);
}

function flashNode(id, kind, duration) {
  if (!state.model || !state.model.byId.has(id)) return;
  if (state.anims.flashes.size > 180) state.anims.flashes.clear();
  const at = performance.now();
  state.anims.flashes.set(id, { start: at, until: at + (duration || 650), kind: kind || "candidate" });
  ensureAnimations();
}

function flightBetween(srcId, dstId, kind) {
  if (!state.model || !state.model.byId.has(srcId) || !state.model.byId.has(dstId)) return;
  const at = performance.now();
  state.anims.flights.push({ src: srcId, dst: dstId, start: at, until: at + 760, kind: kind || "hop" });
  ensureAnimations();
}

function wave(kind) {
  const at = performance.now();
  state.anims.waves.push({ start: at, until: at + 1200, kind: kind || "recall" });
  ensureAnimations();
}

function drawAnimations(ctx) {
  const at = performance.now();
  state.anims.flashes.forEach(function draw(anim, id) {
    if (at >= anim.until) { state.anims.flashes.delete(id); return; }
    const node = state.model.byId.get(id);
    if (!node) return;
    const progress = (at - anim.start) / (anim.until - anim.start);
    const radius = 5 + progress * 30;
    const hot = anim.kind === "select" || anim.kind === "birth" || anim.kind === "link";
    ctx.beginPath();
    ctx.globalAlpha = (1 - progress) * 0.95;
    ctx.strokeStyle = hot ? "#ffffff" : "#c4b5fd";
    ctx.lineWidth = hot ? 2 : 1.4;
    ctx.arc(node.px, node.py, radius, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.globalAlpha = (1 - progress) * 0.30;
    ctx.fillStyle = hot ? "#ffffff" : "#a78bfa";
    ctx.arc(node.px, node.py, radius * 0.55, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = (1 - progress) * 0.95;
    ctx.fillStyle = hot ? "#ffffff" : "#c4b5fd";
    ctx.fillRect(node.px - 2, node.py - 2, 4, 4);
  });

  state.anims.flights = state.anims.flights.filter(function active(flight) {
    return at < flight.until;
  });
  state.anims.flights.forEach(function draw(flight) {
    const a = state.model.byId.get(flight.src);
    const b = state.model.byId.get(flight.dst);
    if (!a || !b) return;
    const progress = (at - flight.start) / (flight.until - flight.start);
    const x = a.px + (b.px - a.px) * progress;
    const y = a.py + (b.py - a.py) * progress;
    ctx.beginPath();
    ctx.globalAlpha = 0.45;
    ctx.strokeStyle = "#a78bfa";
    ctx.lineWidth = 1.1;
    ctx.moveTo(a.px, a.py);
    ctx.lineTo(b.px, b.py);
    ctx.stroke();
    const tailX = a.px + (b.px - a.px) * Math.max(0, progress - 0.16);
    const tailY = a.py + (b.py - a.py) * Math.max(0, progress - 0.16);
    ctx.beginPath();
    ctx.globalAlpha = 0.55;
    ctx.strokeStyle = "#e9e4ff";
    ctx.lineWidth = 2;
    ctx.moveTo(tailX, tailY);
    ctx.lineTo(x, y);
    ctx.stroke();
    ctx.beginPath();
    ctx.globalAlpha = 1;
    ctx.fillStyle = "#ffffff";
    ctx.arc(x, y, 3.4, 0, Math.PI * 2);
    ctx.fill();
  });

  state.anims.waves = state.anims.waves.filter(function active(item) {
    return at < item.until;
  });
  state.anims.waves.forEach(function draw(item) {
    const progress = (at - item.start) / (item.until - item.start);
    const radius = 20 + progress * Math.min(view.width, view.height) * 0.52;
    ctx.beginPath();
    ctx.globalAlpha = (1 - progress) * 0.34;
    ctx.strokeStyle = item.kind === "sleep" ? "#a78bfa" : "#b8b4c8";
    ctx.lineWidth = 1.6;
    ctx.arc(view.width / 2, view.height / 2, radius, 0, Math.PI * 2);
    ctx.stroke();
  });
  ctx.globalAlpha = 1;
}

function clock(ms) {
  const date = new Date(ms || Date.now());
  return [date.getHours(), date.getMinutes(), date.getSeconds()]
    .map(function pad(value) { return String(value).padStart(2, "0"); })
    .join(":");
}

function setInfoState(label, tone) {
  if (el.infoState) el.infoState.textContent = label;
  if (el.infoDot) {
    el.infoDot.classList.toggle("offline", tone === "offline");
    el.infoDot.classList.toggle("stale", tone === "stale");
  }
}

function renderActivity() {
  if (!el.infoEvents) return;
  el.infoEvents.textContent = "";
  if (!state.activity.length) {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = "no events";
    el.infoEvents.appendChild(item);
    return;
  }
  state.activity.slice(0, 6).forEach(function add(entry) {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = entry.label + (entry.count ? " · " + entry.count : "");
    const time = document.createElement("span");
    time.className = "ev-time";
    time.textContent = entry.clock || clock(entry.at);
    item.appendChild(label);
    item.appendChild(time);
    el.infoEvents.appendChild(item);
  });
}

function scheduleInfo() {
  if (state.infoTimer) clearTimeout(state.infoTimer);
  state.infoTimer = setTimeout(function refresh() {
    state.infoTimer = 0;
    refreshInfo();
  }, 300);
}

async function refreshInfo() {
  const payloads = await Promise.all([
    fetchJSON("/api/summary", 3000),
    fetchJSON("/api/health", 3000),
  ]);
  const summary = payloads[0];
  const health = payloads[1];
  if (summary) {
    if (el.infoTotal) el.infoTotal.textContent = fmtInt(summary.memories_total);
    if (el.infoRecallable) {
      el.infoRecallable.textContent = fmtInt((num(summary.memories_active) || 0) + (num(summary.memories_cold) || 0));
    }
    if (el.infoEdges) el.infoEdges.textContent = fmtInt(summary.edges);
    if (el.infoArchived) el.infoArchived.textContent = fmtInt(summary.memories_archived);
  }
  if (el.infoCollector) {
    if (!health) {
      el.infoCollector.textContent = "offline";
    } else {
      const collector = health.collector || {};
      const status = collector.status || "unknown";
      const stateText = collector.running ? "running" : "idle";
      const staged = num(collector.staged_total);
      el.infoCollector.textContent = status + " · " + stateText + (staged !== null ? " · " + fmtInt(staged) + " staged" : "");
    }
  }
}

function loadActivity() {
  fetchJSON("/api/events/replay", 3000).then(function got(payload) {
    const events = payload && Array.isArray(payload.events) ? payload.events : [];
    state.activity = events
      .filter(function real(event) { return event && event.event && event.event !== "render.ready"; })
      .slice(-6)
      .reverse()
      .map(function entry(event) {
        const ids = Array.isArray(event.memory_ids) ? event.memory_ids.length : 0;
        return { label: eventLabel(event.event), count: ids, at: event.ts, clock: clock(event.ts) };
      });
    renderActivity();
  });
}

function eventLabel(name) {
  if (name === "recall.start" || name === "recall.end" || name === "recall.candidates" || name === "recall.candidate") return "recall";
  if (name === "recall.hop") return "hop";
  if (name === "recall.select" || name === "recall.inject") return "select";
  if (name === "write.propose" || name === "write.commit") return "write";
  if (name === "link.create") return "link";
  if (name === "prune.apply" || name === "prune.archive" || name === "archive") return "prune";
  if (name === "sleep.start" || name === "sleep.end") return "sleep";
  return "live";
}

function handleLiveEvent(event) {
  if (!event || typeof event.event !== "string") return;
  state.live = "live";
  setInfoState("live", "live");
  if (event.event !== "render.ready") {
    const count = Array.isArray(event.memory_ids) ? event.memory_ids.length : 0;
    const label = eventLabel(event.event);
    const now = Date.now();
    const last = state.activity[0];
    if (last && last.label === label && now - last.at < 1500) {
      last.count += count;
      last.at = now;
      last.clock = clock(now);
    } else {
      state.activity.unshift({ label: label, count: count, at: now, clock: clock(now) });
    }
    state.activity = state.activity.slice(0, 6);
    renderActivity();
    scheduleInfo();
  }
  if (el.liveLine) {
    const count = Array.isArray(event.memory_ids) ? event.memory_ids.length : 0;
    el.liveLine.textContent = eventLabel(event.event) + (count ? " · " + count : "");
  }
  const ids = Array.isArray(event.memory_ids) ? event.memory_ids.map(String) : [];
  const name = event.event;
  if (name === "recall.start") {
    wave("recall");
  } else if (name === "recall.candidate" || name === "recall.candidates") {
    ids.slice(0, 80).forEach(function candidate(id) { flashNode(id, "candidate", 420); });
  } else if (name === "recall.hop") {
    const edge = event.edge || {};
    const src = String(edge.src_id || ids[0] || "");
    const dst = String(edge.dst_id || ids[1] || "");
    flightBetween(src, dst, "hop");
    flashNode(src, "hop", 500);
    flashNode(dst, "hop", 500);
  } else if (name === "recall.select" || name === "recall.inject") {
    ids.slice(0, 24).forEach(function selected(id) { flashNode(id, "select", 900); });
  } else if (name === "recall.end") {
    wave("recall");
  } else if (name === "write.commit" || name === "write.propose") {
    ids.slice(0, 12).forEach(function written(id) {
      if (!state.model.byId.has(id)) {
        addMemoryNode({ id: id, kind: event.kind || "semantic", cluster: event.cluster || "other", content: "", state: "active", importance: event.score });
        hydrateNode(id);
      }
      flashNode(id, "birth", 1100);
    });
  } else if (name === "link.create") {
    const edge = event.edge || {};
    const src = String(edge.src_id || ids[0] || "");
    const dst = String(edge.dst_id || ids[1] || "");
    flightBetween(src, dst, "link");
    flashNode(src, "link", 700);
    flashNode(dst, "link", 700);
  } else if (name === "prune.apply" || name === "prune.archive" || name === "archive") {
    ids.forEach(function pruned(id) {
      state.archived.add(id);
      flashNode(id, "prune", 900);
    });
  } else if (name === "sleep.start" || name === "sleep.end") {
    wave("sleep");
  }
  draw();
}

function reportRender() {
  const shell = window.CortexShell && window.CortexShell.state;
  let renderer = "";
  try {
    const gl = shell && shell.gl;
    if (gl) {
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      renderer = ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) || "") : "";
    }
  } catch (error) {
    renderer = "";
  }
  fetch("/api/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      schema_version: 1,
      event: "render.ready",
      trace_id: "boot",
      seq: 1,
      memory_ids: [],
      shell_ready: Boolean(shell && shell.ready),
      triangles: shell ? shell.count : 0,
      renderer: renderer.slice(0, 120),
    }),
  }).catch(function ignore() {});
}

function connectLive() {
  if (!window.EventSource) {
    state.live = "offline";
    setInfoState("offline", "offline");
    return;
  }
  const source = new EventSource("/api/events/stream");
  state.liveSource = source;
  source.onopen = function open() {
    state.live = "live";
    setInfoState("live", "live");
    scheduleInfo();
  };
  source.onerror = function error() {
    state.live = "reconnecting";
    setInfoState("reconnecting", "stale");
  };
  source.onmessage = function message(payload) {
    try {
      handleLiveEvent(JSON.parse(payload.data));
    } catch (error) {
      /* a malformed event must not kill the view */
    }
  };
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
      closeRegions();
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

function startInertia() {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    view.vYaw = 0;
    view.vPitch = 0;
    return;
  }
  if (state.inertiaFrame) return;
  const step = function step() {
    view.yaw += view.vYaw;
    view.pitch = clamp(view.pitch + view.vPitch, -1.45, 1.45);
    view.vYaw *= 0.93;
    view.vPitch *= 0.93;
    draw();
    if (Math.abs(view.vYaw) > 0.0008 || Math.abs(view.vPitch) > 0.0008) {
      state.inertiaFrame = requestAnimationFrame(step);
    } else {
      state.inertiaFrame = 0;
      view.vYaw = 0;
      view.vPitch = 0;
    }
  };
  state.inertiaFrame = requestAnimationFrame(step);
}

function bind() {
  const canvas = el.canvas;
  let drag = null;
  canvas.addEventListener("pointerdown", function down(event) {
    if (event.button !== 0) return;
    if (state.cameraFrame) cancelAnimationFrame(state.cameraFrame);
    if (state.inertiaFrame) cancelAnimationFrame(state.inertiaFrame);
    state.cameraFrame = 0;
    state.inertiaFrame = 0;
    drag = {
      x: event.clientX, y: event.clientY, moved: false,
      pan: event.shiftKey, vx: 0, vy: 0,
    };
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
      if (drag.pan) {
        view.panX += dx;
        view.panY += dy;
      } else {
        const dYaw = -dx * 0.004;
        const dPitch = -dy * 0.003;
        view.yaw += dYaw;
        view.pitch = clamp(view.pitch + dPitch, -1.45, 1.45);
        drag.vx = dYaw;
        drag.vy = dPitch;
      }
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
    const pan = drag.pan;
    const vx = drag.vx;
    const vy = drag.vy;
    drag = null;
    view.dragging = false;
    canvas.classList.remove("dragging");
    if (moved) {
      if (!pan) {
        view.vYaw = vx;
        view.vPitch = vy;
        startInertia();
      }
      return;
    }
    const point = canvasPoint(event);
    const hit = hitTest(point.x, point.y);
    if (hit) select(hit.id);
    else clearSelection();
  }
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("dblclick", function reset() { fit(); });
  canvas.addEventListener("wheel", function wheel(event) {
    event.preventDefault();
    const point = canvasPoint(event);
    setRatio(ratio() * Math.exp(-event.deltaY * 0.0012), point.x, point.y);
  }, { passive: false });
  let gesture = null;
  canvas.addEventListener("gesturestart", function gestureStart(event) {
    event.preventDefault();
    const point = canvasPoint(event);
    gesture = { ratio: ratio(), x: point.x, y: point.y };
  });
  canvas.addEventListener("gesturechange", function gestureChange(event) {
    if (!gesture) return;
    event.preventDefault();
    const point = canvasPoint(event);
    gesture.x = point.x;
    gesture.y = point.y;
    setRatio(gesture.ratio * (event.scale || 1), point.x, point.y);
  });
  canvas.addEventListener("gestureend", function gestureEnd(event) {
    event.preventDefault();
    gesture = null;
  });
  canvas.addEventListener("keydown", function keys(event) {
    let handled = true;
    if (event.key === "ArrowLeft") view.yaw -= 0.04;
    else if (event.key === "ArrowRight") view.yaw += 0.04;
    else if (event.key === "ArrowUp") view.pitch = clamp(view.pitch - 0.03, -1.45, 1.45);
    else if (event.key === "ArrowDown") view.pitch = clamp(view.pitch + 0.03, -1.45, 1.45);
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
  if (el.quote) {
    el.quote.addEventListener("click", function toggleQuote() {
      el.quote.classList.toggle("expanded");
    });
  }
  if (el.drawerClose) {
    el.drawerClose.addEventListener("click", function close() {
      clearSelection();
    });
  }
  if (el.regionsToggle) {
    el.regionsToggle.addEventListener("click", function toggleRegions(event) {
      event.stopPropagation();
      if (!el.regionsPopover) return;
      const open = el.regionsPopover.hidden;
      el.regionsPopover.hidden = !open;
      el.regionsToggle.setAttribute("aria-expanded", String(open));
    });
  }
  document.addEventListener("click", function outside(event) {
    if (!el.regionsPopover || el.regionsPopover.hidden) return;
    if (el.regionsPopover.contains(event.target) || (el.regionsToggle && el.regionsToggle.contains(event.target))) return;
    closeRegions();
  });
  document.addEventListener("keydown", function escape(event) {
    if (event.key !== "Escape") return;
    closeRegions();
    if (el.drawer && el.drawer.classList.contains("open")) clearSelection();
  });
  if (el.search) {
    el.search.addEventListener("input", function input() {
      searchMemories(el.search.value);
    });
    el.search.addEventListener("keydown", function key(event) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        if (!state.search.rows.length) return;
        event.preventDefault();
        const delta = event.key === "ArrowDown" ? 1 : -1;
        state.search.active = (state.search.active + delta + state.search.rows.length) % state.search.rows.length;
        renderSearch();
        return;
      }
      if (event.key === "Enter") {
        const row = state.search.rows[state.search.active];
        if (row) {
          event.preventDefault();
          focusMemory(row.id);
        }
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        state.search.rows = [];
        el.search.value = "";
        renderSearch();
        el.search.blur();
      }
    });
  }
  if (el.constellation) {
    el.constellation.addEventListener("click", function constellation() {
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.cortex) {
        window.webkit.messageHandlers.cortex.postMessage("constellation");
        return;
      }
      window.location.href = "/";
    });
  }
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
    if (el.stat) el.stat.textContent = "cortex server not answering";
    return;
  }
  state.slots = buildSlots();
  if (el.shell && window.CortexShell) window.CortexShell.init(el.shell);
  state.wire = buildWireFromAsset();
  state.model = buildModel(raw);
  if (el.source) {
    el.source.textContent = "◉";
    el.source.classList.add("live");
    el.source.title = "live snapshot";
    el.source.setAttribute("aria-label", "live data");
  }
  renderRegions();
  fit();
  connectLive();
  reportRender();
  refreshInfo();
  loadActivity();
  document.body.dataset.ready = "true";
  window.__brain = {
    state: state,
    view: view,
    fit: fit,
    draw: draw,
    select: select,
    flyTo: flyTo,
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
