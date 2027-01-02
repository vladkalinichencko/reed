"""Generic unified living-system Code-Flow & Commit-Diff renderer (4 semantic zoom levels).

One infinite dark canvas of any Swift (+ optional Python) app — zero file trees,
zero module cards, zero class/function-definition lists:
  1 · System  (Orbit)      — sculptural silhouettes, value-chip triggers, orthogonal data buses
  2 · Flows   (Structure)  — C-brackets, terse ops, connected multi-process flow
  3 · Logic   (Drawing #4) — direct vertical bar-to-bar wires, inline wire capsules, port-only dots
  4 · Source  (Microscope) — inline exact Swift/Python source lines & port variable names

In commit-diff mode (--diff), unchanged code dims quietly for context, added and
replaced code shines in normal semantic highlight, and purely deleted code appears
in red right where it was removed.
"""

from __future__ import annotations

import json
from typing import Any

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en" data-theme="dark" data-lod="1">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Living System Flow</title>
<style>
  :root, [data-theme="dark"] {
    --bg: #08090d;
    --bg-dot: #151822;
    --surface: #0f1219;
    --surface-2: #151924;
    --proc-bg: rgba(17, 21, 31, 0.72);
    --proc-hover: rgba(23, 29, 43, 0.92);
    --border: #1e2433;
    --border-strong: #2d364c;
    --ink: #e8ecf5;
    --ink-2: #9ba5bc;
    --ink-3: #5f6a84;
    --halo: #08090d;
    --bar-pure: #171c28;
    --bar-call: #192132;
    --bar-state: #11241f;
    --bar-async: #261b12;
    --bar-exit: #291418;
    --c-switch: #4c2d8a;
    --c-loop: #2e384b;
    --c-if: #1e4b8a;
    --c-do: #8f4215;
    --p-action: #a78bfa;
    --p-jobs: #34d399;
    --p-phase: #2dd4bf;
    --p-id: #60a5fa;
    --p-task: #fbbf24;
    --p-io: #fb923c;
    --p-error: #f87171;
    --p-scalar: #94a3b8;
    --mono: ui-monospace, "SF Mono", Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", system-ui, sans-serif;
  }

  [data-theme="light"] {
    --bg: #f6f7fa;
    --bg-dot: #e2e6ef;
    --surface: #ffffff;
    --surface-2: #eef1f6;
    --proc-bg: rgba(255, 255, 255, 0.86);
    --proc-hover: rgba(255, 255, 255, 0.98);
    --border: #dce1ec;
    --border-strong: #c2cadb;
    --ink: #111521;
    --ink-2: #4b556b;
    --ink-3: #7d879d;
    --halo: #f6f7fa;
    --bar-pure: #e9edf5;
    --bar-call: #e2e8f6;
    --bar-state: #dcf3eb;
    --bar-async: #faeadd;
    --bar-exit: #fae3e6;
    --c-switch: #6d48c7;
    --c-loop: #4c5870;
    --c-if: #2563c2;
    --c-do: #c2571a;
    --p-action: #7c3aed;
    --p-jobs: #059669;
    --p-phase: #0d9488;
    --p-id: #2563eb;
    --p-task: #d97706;
    --p-io: #ea580c;
    --p-error: #dc2626;
    --p-scalar: #64748b;
  }

  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    height: 100%;
    overflow: hidden;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--sans);
    -webkit-font-smoothing: antialiased;
  }

  .app {
    display: flex;
    flex-direction: column;
    height: 100vh;
    width: 100vw;
  }

  .topbar {
    flex: 0 0 auto;
    height: 46px;
    padding: 0 14px;
    display: flex;
    align-items: center;
    gap: 12px;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    z-index: 40;
  }

  .brand {
    font-family: var(--mono);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.08em;
    color: var(--ink);
    display: flex;
    align-items: center;
    gap: 7px;
    user-select: none;
  }
  .brand-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--p-jobs);
    box-shadow: 0 0 0 3px rgba(52, 211, 153, 0.22);
  }

  .seg {
    display: inline-flex;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 2px;
    gap: 2px;
  }
  .seg button {
    border: 0;
    background: transparent;
    color: var(--ink-2);
    font-family: var(--sans);
    font-size: 11.5px;
    font-weight: 500;
    padding: 4px 10px;
    border-radius: 6px;
    cursor: pointer;
    white-space: nowrap;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: background 140ms ease, color 140ms ease;
  }
  .seg button .k {
    font-family: var(--mono);
    font-size: 10px;
    color: var(--ink-3);
  }
  .seg button:hover { color: var(--ink); }
  .seg button.active {
    background: var(--surface-2);
    color: var(--ink);
    font-weight: 600;
  }
  .seg button.active .k { color: var(--p-phase); }

  .search-wrap {
    position: relative;
    flex: 1 1 200px;
    max-width: 280px;
    margin-left: auto;
  }
  .search-input {
    width: 100%;
    height: 28px;
    padding: 0 10px;
    border-radius: 7px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--ink);
    font-family: var(--mono);
    font-size: 11px;
    outline: none;
  }
  .search-input:focus { border-color: var(--p-id); }
  .search-input::placeholder { color: var(--ink-3); }
  .search-pop {
    position: absolute;
    top: 33px;
    left: 0;
    right: 0;
    max-height: 320px;
    overflow-y: auto;
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: 8px;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55);
    display: none;
    z-index: 90;
  }
  .search-pop.open { display: block; }
  .search-item {
    padding: 6px 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-family: var(--mono);
    font-size: 11px;
    color: var(--ink);
    cursor: pointer;
    border-bottom: 1px solid var(--border);
  }
  .search-item:last-child { border-bottom: 0; }
  .search-item:hover { background: var(--surface-2); }
  .search-tag { font-size: 9.5px; color: var(--ink-3); }

  .controls {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .icon-btn {
    height: 28px;
    padding: 0 9px;
    border-radius: 7px;
    border: 1px solid var(--border);
    background: var(--bg);
    color: var(--ink-2);
    font-family: var(--sans);
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
  }
  .icon-btn:hover { color: var(--ink); border-color: var(--border-strong); }
  .icon-btn.accent { color: var(--p-phase); border-color: rgba(45, 212, 191, 0.35); }
  .zoom-readout {
    font-family: var(--mono);
    font-size: 10.5px;
    color: var(--ink-3);
    min-width: 38px;
    text-align: right;
  }

  .canvas-stage {
    position: relative;
    flex: 1 1 auto;
    overflow: hidden;
    cursor: grab;
    background-color: var(--bg);
    background-image: radial-gradient(var(--bg-dot) 1px, transparent 1px);
    background-size: 22px 22px;
  }
  .canvas-stage.panning { cursor: grabbing; }

  .canvas-world {
    position: absolute;
    left: 0;
    top: 0;
    transform-origin: 0 0;
    will-change: transform;
  }
  .canvas-world.gliding {
    transition: transform 300ms cubic-bezier(0.22, 1, 0.36, 1);
  }

  .legend-hud {
    position: fixed;
    left: 14px;
    bottom: 12px;
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 5px 10px;
    border-radius: 8px;
    background: rgba(15, 18, 25, 0.86);
    border: 1px solid var(--border);
    backdrop-filter: blur(8px);
    z-index: 35;
  }
  [data-theme="light"] .legend-hud { background: rgba(255, 255, 255, 0.9); }
  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 10.5px;
    color: var(--ink-2);
    cursor: pointer;
    user-select: none;
  }
  .legend-item:hover { color: var(--ink); }
  .legend-item.active { color: var(--ink); font-weight: 600; }
  .legend-item .dot { width: 7px; height: 7px; border-radius: 50%; }

  /* SEMANTIC DISCRETE ZOOM LOD RULES — ONE CANVAS, FOUR RESOLUTIONS */
  .orbit-chrome { transition: opacity 180ms ease; pointer-events: none; }
  .flow-eyebrow { transition: opacity 180ms ease; }
  .bar-op { transition: opacity 160ms ease, transform 180ms ease; }
  .bar-src { opacity: 0; transition: opacity 180ms ease; pointer-events: none; }
  .port-lbl { opacity: 0; transition: opacity 180ms ease; pointer-events: none; }
  .case-txt, .rail-key, .expand-glyph, .guard-chute { transition: opacity 160ms ease; }
  .sys-bus { transition: opacity 180ms ease; }
  .sys-bus-badge { transition: opacity 180ms ease; }
  .proc-aura { transition: fill 160ms ease, opacity 180ms ease; }
  .proc-group { transition: opacity 160ms ease; }
  .trigger-orbit { transition: opacity 160ms ease; }

  /* LEVEL 1 · SYSTEM (ORBIT): sculptural silhouettes, bold orbit titles, vivid buses, zero ant-text */
  [data-lod="1"] .orbit-chrome { opacity: 1; }
  [data-lod="1"] .flow-eyebrow { opacity: 0; pointer-events: none; }
  [data-lod="1"] .bar-op,
  [data-lod="1"] .case-txt,
  [data-lod="1"] .rail-key,
  [data-lod="1"] .expand-glyph { opacity: 0; }
  [data-lod="1"] .proc-aura { opacity: 1; cursor: pointer; }
  [data-lod="1"] .sys-bus { opacity: 0.92; }
  [data-lod="1"] .sys-bus-badge { opacity: 1; }
  [data-lod="1"] .trigger-orbit { opacity: 1; }

  /* LEVEL 2 · FLOWS (STRUCTURE): C-brackets + terse ops + clear buses across neighboring flows */
  [data-lod="2"] .orbit-chrome { opacity: 0; }
  [data-lod="2"] .flow-eyebrow { opacity: 1; }
  [data-lod="2"] .bar-op,
  [data-lod="2"] .case-txt,
  [data-lod="2"] .rail-key,
  [data-lod="2"] .expand-glyph { opacity: 1; }
  [data-lod="2"] .proc-aura { opacity: 0; pointer-events: none; }
  [data-lod="2"] .sys-bus { opacity: 0.52; }
  [data-lod="2"] .sys-bus-badge { opacity: 0.78; }
  [data-lod="2"] .trigger-orbit { opacity: 0.92; }

  /* LEVEL 3 · LOGIC (DRAWING #4): razor-sharp bars, direct vertical wires, port dots, expandable callees */
  [data-lod="3"] .orbit-chrome { opacity: 0; }
  [data-lod="3"] .flow-eyebrow { opacity: 1; }
  [data-lod="3"] .bar-op,
  [data-lod="3"] .case-txt,
  [data-lod="3"] .rail-key,
  [data-lod="3"] .expand-glyph { opacity: 1; }
  [data-lod="3"] .proc-aura { opacity: 0; pointer-events: none; }
  [data-lod="3"] .sys-bus { opacity: 0.34; }
  [data-lod="3"] .sys-bus-badge { opacity: 0.55; }
  [data-lod="3"] .trigger-orbit { opacity: 0.95; }

  /* LEVEL 4 · SOURCE (MICROSCOPE): inline exact Swift/Python source lines & port variable names */
  [data-lod="4"] .orbit-chrome { opacity: 0; }
  [data-lod="4"] .flow-eyebrow { opacity: 1; }
  [data-lod="4"] .bar-op { opacity: 1; transform: translateY(-5.2px); }
  [data-lod="4"] .bar-src { opacity: 0.92; }
  [data-lod="4"] .port-lbl { opacity: 0.95; }
  [data-lod="4"] .case-txt,
  [data-lod="4"] .rail-key,
  [data-lod="4"] .expand-glyph { opacity: 1; }
  [data-lod="4"] .proc-aura { opacity: 0; pointer-events: none; }
  [data-lod="4"] .sys-bus { opacity: 0.28; }
  [data-lod="4"] .sys-bus-badge { opacity: 0.48; }
  [data-lod="4"] .trigger-orbit { opacity: 0.95; }

  .row-hit { cursor: pointer; }
  .row-hit:hover rect { filter: brightness(1.22); }
  .proc-group.sys-dim { opacity: 0.18; }
  .sys-bus.sys-dim { opacity: 0.08 !important; }
  .sys-bus.sys-lit { opacity: 1 !important; }

  .wire-group { transition: opacity 110ms ease; cursor: pointer; }
  .wire-group.dimmed { opacity: 0.12; }
  .wire-group.focused .wire-main { stroke-width: 2.8 !important; }

  /* COMMIT DIFF CONTRAST MODE: unchanged dims quietly; added/replaced = normal vivid highlight; purely deleted = red */
  .diff-pill {
    display: none;
    align-items: center;
    gap: 8px;
    padding: 3px 9px;
    border-radius: 7px;
    background: var(--bg);
    border: 1px solid var(--border-strong);
    font-family: var(--mono);
    font-size: 10.5px;
    color: var(--ink);
    max-width: 340px;
    overflow: hidden;
  }
  .diff-pill.visible { display: inline-flex; }
  .diff-pill .diff-lbl {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    color: var(--ink-2);
  }
  .diff-pill .d-add { color: var(--p-jobs); font-weight: 600; }
  .diff-pill .d-del { color: var(--p-error); font-weight: 600; }

  [data-diff="dim"] .diff-unchanged { opacity: 0.22; filter: saturate(0.28); }
  [data-diff="dim"] .proc-group.diff-proc-unchanged { opacity: 0.2; filter: saturate(0.28); }
  [data-diff="dim"] .sys-bus.diff-bus-unchanged { opacity: 0.12 !important; }
  .diff-deleted rect {
    fill: rgba(248, 113, 113, 0.16) !important;
    stroke: var(--p-error) !important;
    stroke-width: 1.35 !important;
    stroke-dasharray: 4 2.5;
  }
  .diff-deleted .bar-op {
    fill: var(--p-error) !important;
    text-decoration: line-through;
  }
  .diff-deleted .bar-src {
    fill: rgba(248, 113, 113, 0.78) !important;
  }
  .diff-deleted-bracket {
    fill: rgba(248, 113, 113, 0.26) !important;
    stroke: var(--p-error);
    stroke-width: 1.1;
    stroke-dasharray: 4 2.5;
  }

  .tooltip {
    position: fixed;
    pointer-events: none;
    z-index: 120;
    max-width: 520px;
    background: var(--surface);
    color: var(--ink);
    border: 1px solid var(--border-strong);
    border-radius: 7px;
    padding: 5px 9px;
    font-family: var(--mono);
    font-size: 11px;
    line-height: 1.35;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.5);
    display: none;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
</style>
</head>
<body>
<div class="app">
  <div class="topbar">
    <div class="brand"><span class="brand-dot"></span><span id="brandName">APP</span></div>

    <div class="seg" id="lodSeg" title="Discrete semantic zoom (keys 1–4)">
      <button data-lod="1" class="active"><span class="k">1</span>System</button>
      <button data-lod="2"><span class="k">2</span>Flows</button>
      <button data-lod="3"><span class="k">3</span>Logic</button>
      <button data-lod="4"><span class="k">4</span>Source</button>
    </div>

    <div class="diff-pill" id="diffPill">
      <span class="diff-lbl" id="diffLabel"></span>
      <span class="d-add" id="diffAdd"></span>
      <span class="d-del" id="diffDel"></span>
    </div>
    <button class="icon-btn accent" id="nextChangeBtn" style="display:none;" title="Jump to next changed flow (key n)">Next change</button>
    <button class="icon-btn" id="dimToggleBtn" style="display:none;">Dim unchanged</button>

    <button class="icon-btn accent" id="backSysBtn" style="display:none;">← System</button>

    <div class="search-wrap">
      <input class="search-input" id="searchInput" type="text" placeholder="Jump anywhere… (⌘K)" autocomplete="off" />
      <div class="search-pop" id="searchPop"></div>
    </div>

    <div class="controls">
      <button class="icon-btn" id="fitBtn" title="Fit whole system (key 0)">Fit</button>
      <span class="zoom-readout" id="zoomReadout">100%</span>
      <button class="icon-btn" id="themeBtn">Light</button>
    </div>
  </div>

  <div class="canvas-stage" id="canvasStage">
    <div class="canvas-world" id="canvasWorld">
      <svg id="scene" xmlns="http://www.w3.org/2000/svg"></svg>
    </div>
  </div>
</div>

<div class="legend-hud" id="legend"></div>
<div class="tooltip" id="tooltip"></div>

<script>
const MODEL = __PAYLOAD__;
const FNS = MODEL.functions;
const ALL_FN_IDS = Object.keys(FNS).sort();
const PALETTE = MODEL.palette;

const ROW_H = 44;
const BAR_H = 30;
const INDENT_W = 16;
const LANE_STEP = 14;
const COL_GAP = 56;
const RIBBON_STEP = 9;
const PROC_PAD_X = 24;
const PROC_HEAD_H = 58;
const PROC_GAP_Y = 88;
const HIGHWAY_W = 176;
const WORLD_PAD = 76;

const LOD_ZOOM = { 1: 0.36, 2: 0.66, 3: 1.05, 4: 1.72 };

const STATE = {
  theme: "dark",
  lod: 1,
  zoom: 0.34,
  panX: 24,
  panY: 24,
  worldW: 1600,
  worldH: 1000,
  soloFnId: null,
  focusCat: null,
  hoverWireKey: null,
  hoverProcId: null,
  dimUnchanged: Boolean(MODEL.diff),
  changeCursor: 0,
  expandedByLevel: new Map(),
  procBoxes: new Map(),
  procPorts: new Map(),
  busEls: [],
  procEls: new Map(),
};

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
function colorOf(cat) {
  return cssVar("--p-" + (cat || "scalar")) || cssVar("--p-scalar");
}
function snap(v) { return Math.round(v) + 0.5; }
function trunc(s, n) { return s && s.length > n ? s.slice(0, n - 1) + "…" : (s || ""); }

function el(tag, attrs = {}, text = null) {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== null && v !== undefined) n.setAttribute(k, String(v));
  }
  if (text !== null) n.textContent = text;
  return n;
}

function lodForZoom(z) {
  if (z < 0.46) return 1;
  if (z < 0.84) return 2;
  if (z < 1.44) return 3;
  return 4;
}

function syncLodUI() {
  const nextLod = lodForZoom(STATE.zoom);
  if (STATE.lod !== nextLod) {
    STATE.lod = nextLod;
    document.documentElement.setAttribute("data-lod", String(nextLod));
    for (const b of document.querySelectorAll("#lodSeg button")) {
      b.classList.toggle("active", Number(b.dataset.lod) === nextLod);
    }
  }
  document.getElementById("zoomReadout").textContent = Math.round(STATE.zoom * 100) + "%";
}

function applyTransform(glide = false) {
  const world = document.getElementById("canvasWorld");
  world.classList.toggle("gliding", glide);
  world.style.transform = `translate(${STATE.panX}px, ${STATE.panY}px) scale(${STATE.zoom})`;
  syncLodUI();
  if (glide) {
    setTimeout(() => world.classList.remove("gliding"), 320);
  }
}

function fitToViewport(pad = 36, glide = false) {
  const stage = document.getElementById("canvasStage");
  const sw = stage.clientWidth || 1400;
  const sh = stage.clientHeight || 860;
  const zx = (sw - pad * 2) / Math.max(1, STATE.worldW);
  const zy = (sh - pad * 2) / Math.max(1, STATE.worldH);
  const maxZ = STATE.soloFnId ? 1.05 : 0.43;
  const z = Math.min(maxZ, Math.max(0.18, Math.min(zx, zy)));
  STATE.zoom = z;
  STATE.panX = Math.round((sw - STATE.worldW * z) / 2);
  STATE.panY = Math.max(pad * 0.5, Math.round((sh - STATE.worldH * z) / 2));
  applyTransform(glide);
}

function zoomToDiscreteLevel(level, targetBox = null) {
  const stage = document.getElementById("canvasStage");
  const sw = stage.clientWidth || 1400;
  const sh = stage.clientHeight || 860;
  if (level === 1 && !STATE.soloFnId) {
    fitToViewport(32, true);
    return;
  }
  const targetZ = LOD_ZOOM[level] || 1.05;
  let cx, cy;
  if (targetBox) {
    cx = targetBox.x + targetBox.w * 0.48;
    cy = targetBox.y + Math.min(targetBox.h * 0.49, 390);
  } else {
    cx = (sw / 2 - STATE.panX) / STATE.zoom;
    cy = (sh / 2 - STATE.panY) / STATE.zoom;
    if (STATE.lod === 1 && !STATE.soloFnId && STATE.procBoxes.size > 0) {
      const firstTouched = MODEL.diff
        ? (MODEL.systemProcesses || []).find(p => {
            const ds = FNS[p.fnId]?.diffSummary;
            return ds && ds.status !== "unchanged";
          })
        : null;
      const box = (firstTouched && STATE.procBoxes.get(firstTouched.id)) || Array.from(STATE.procBoxes.values())[0];
      cx = box.x + box.w * 0.48;
      cy = box.y + Math.min(box.h * 0.49, 390);
    }
  }
  STATE.zoom = targetZ;
  STATE.panX = Math.round(sw / 2 - cx * targetZ);
  STATE.panY = Math.round((sh - 34) / 2 - cy * targetZ);
  applyTransform(true);
}

function shouldExpandStmt(procId, st, colDepth) {
  if (!st.calls || !st.calls.length) return false;
  const primary = st.calls.find(c => FNS[c.id]);
  if (!primary) return false;
  const levelKey = `${procId}:${colDepth}`;
  if (STATE.expandedByLevel.has(levelKey)) {
    return STATE.expandedByLevel.get(levelKey) === st.id;
  }
  // Default clean expansion only for HTTP boundary calls at depth 0
  if (colDepth === 0 && primary.http) return true;
  return false;
}

function toggleStmtExpansion(procId, st, colDepth, isCurrentlyExpanded) {
  const levelKey = `${procId}:${colDepth}`;
  if (isCurrentlyExpanded) {
    STATE.expandedByLevel.set(levelKey, null);
  } else {
    // One active callee per level (Prompt 28): cleanly swaps sibling at this depth
    STATE.expandedByLevel.set(levelKey, st.id);
  }
  render();
}

function buildColumnTree(procId, fnId, colDepth, startRow, visited, callInfoFromParent) {
  const fn = FNS[fnId];
  if (!fn) return null;
  const nextVisited = new Set(visited);
  nextVisited.add(fnId);

  const rows = [];
  const brackets = [];
  const childBlocks = [];
  let cursor = startRow;

  function emitList(stmts, depth) {
    for (const st of stmts) {
      const kind = st.kind;
      const isBracket = (kind === "for" || kind === "while" || kind === "if" || kind === "switch" || kind === "do");

      if (!isBracket) {
        const rowNum = cursor++;
        const rowObj = { row: rowNum, depth, stmt: st, kind: "stmt", childBlock: null };
        rows.push(rowObj);
        if (shouldExpandStmt(procId, st, colDepth)) {
          const primaryCall = st.calls.find(c => FNS[c.id] && !nextVisited.has(c.id));
          if (primaryCall) {
            const cb = buildColumnTree(procId, primaryCall.id, colDepth + 1, rowNum, nextVisited, primaryCall);
            if (cb) {
              rowObj.childBlock = cb;
              childBlocks.push({ fromRow: rowNum, fromStmt: st, call: primaryCall, block: cb });
              if (cb.endRow >= cursor) cursor = cb.endRow + 1;
            }
          }
        }
        continue;
      }

      const bStart = cursor++;
      rows.push({ row: bStart, depth, stmt: st, kind: "bracket_head", childBlock: null });

      if (kind === "for" || kind === "while") {
        emitList(st.body || [], depth + 1);
      } else if (kind === "if") {
        emitList(st.thenBody || [], depth + 1);
        if (st.elseBody && st.elseBody.length) {
          rows.push({ row: cursor++, depth: depth + 1, stmt: st, kind: "else_head", childBlock: null });
          emitList(st.elseBody, depth + 1);
        }
      } else if (kind === "switch") {
        for (const c of (st.cases || [])) {
          if (!c.body || !c.body.length) continue;
          if (c.body.length === 1 && c.body[0].kind === "flow_end") continue;
          rows.push({ row: cursor++, depth: depth + 1, stmt: st, kind: "case_head", caseInfo: c, childBlock: null });
          emitList(c.body, depth + 1);
        }
      } else if (kind === "do") {
        emitList(st.body || [], depth + 1);
        if (st.catchBody && st.catchBody.length) {
          rows.push({ row: cursor++, depth: depth + 1, stmt: st, kind: "catch_head", childBlock: null });
          emitList(st.catchBody, depth + 1);
        }
      }
      brackets.push({ kind, depth, startRow: bStart, endRow: Math.max(bStart, cursor - 1), stmt: st });
    }
  }

  emitList(fn.body || [], 0);
  const wires = buildWiresForBlock(fn, rows, startRow);
  return {
    procId,
    fnId,
    fn,
    colDepth,
    startRow,
    endRow: Math.max(startRow, cursor - 1),
    rowSpan: Math.max(1, cursor - startRow),
    rows,
    brackets,
    childBlocks,
    wires,
    callInfo: callInfoFromParent,
  };
}

function buildWiresForBlock(fn, rows, startRow) {
  const stateSet = new Set(fn.stateFields || []);
  const paramList = fn.params || [];
  const paramOrder = new Map(paramList.map((p, i) => [p.name, i]));
  const paramMap = new Map(paramList.map(p => [p.name, p]));
  const rowIndexByRow = new Map(rows.map((r, i) => [r.row, i]));

  const vars = new Map();
  function ensureVar(name, cat, type, isState) {
    if (!name || name === "_") return null;
    if (!vars.has(name)) {
      const p = paramMap.get(name);
      vars.set(name, {
        name,
        cat: p ? p.cat : (cat || "scalar"),
        type: p ? p.type : (type || "Unknown"),
        isState: isState || stateSet.has(name),
        isParam: Boolean(p),
        paramIdx: paramOrder.has(name) ? paramOrder.get(name) : 999,
        events: [],
      });
    }
    return vars.get(name);
  }

  for (const p of paramList) {
    const v = ensureVar(p.name, p.cat, p.type, false);
    if (v) v.events.push({ row: startRow, kind: "entry", rowObj: null });
  }

  for (const r of rows) {
    const st = r.stmt;
    if (!st) continue;
    if (r.kind === "case_head" && r.caseInfo) {
      for (const d of (r.caseInfo.defs || [])) {
        const v = ensureVar(d.name, d.cat, d.type, false);
        if (v) v.events.push({ row: r.row, kind: "def", rowObj: r });
      }
      continue;
    }
    if (r.kind === "catch_head") {
      const v = ensureVar("error", "error", "Error", false);
      if (v) v.events.push({ row: r.row, kind: "def", rowObj: r });
      continue;
    }
    if (r.kind === "else_head") continue;

    for (const u of (st.uses || [])) {
      const v = ensureVar(u.name, u.cat, u.type, u.isState);
      if (v) v.events.push({ row: r.row, kind: "read", rowObj: r });
    }
    for (const m of (st.mutates || [])) {
      const v = ensureVar(m.name, m.cat, m.type, m.isState);
      if (v) v.events.push({ row: r.row, kind: "mutate", rowObj: r });
    }
    for (const d of (st.defs || [])) {
      const v = ensureVar(d.name, d.cat, d.type, false);
      if (v) v.events.push({ row: r.row, kind: "def", rowObj: r });
    }
  }

  const railVars = [];
  const directLinks = [];
  const deadDefs = [];

  for (const v of vars.values()) {
    const nonEntry = v.events.filter(e => e.kind !== "entry");
    if (nonEntry.length === 0) continue;
    if (!v.isState && !v.isParam) {
      if (nonEntry.length < 2) {
        if (nonEntry.length === 1 && nonEntry[0].kind === "def" && nonEntry[0].rowObj && nonEntry[0].rowObj.kind === "stmt") {
          deadDefs.push({ varName: v.name, cat: v.cat, rowObj: nonEntry[0].rowObj });
        }
        continue;
      }
      if (!nonEntry.some(e => e.kind === "def")) continue;
    }
    if (v.isState && !v.events.some(e => e.kind === "entry")) {
      v.events.unshift({ row: startRow, kind: "entry", rowObj: null });
    }
    const prio = { entry: 0, mutate: 3, def: 2, read: 1 };
    const byRow = new Map();
    for (const ev of v.events) {
      const key = ev.kind === "entry" ? "entry" : String(ev.row);
      const prev = byRow.get(key);
      if (!prev || prio[ev.kind] > prio[prev.kind]) byRow.set(key, ev);
    }
    v.events = Array.from(byRow.values()).sort((a, b) => {
      if (a.kind === "entry") return -1;
      if (b.kind === "entry") return 1;
      return a.row - b.row;
    });
    v.hasEntry = v.events[0].kind === "entry";
    v.isPersisted = v.isState && v.events.some(e => e.kind === "mutate");
    const realEvents = v.events.filter(e => e.kind !== "entry");
    if (!v.isState && !v.isParam && realEvents.length < 2) continue;

    let isPureDirect = !v.isState && !v.isParam && v.events.length >= 2 && v.events[0].kind === "def";
    if (isPureDirect) {
      for (let i = 0; i < v.events.length - 1; i++) {
        const a = v.events[i].rowObj;
        const b = v.events[i + 1].rowObj;
        if (!a || !b) { isPureDirect = false; break; }
        const idxA = rowIndexByRow.get(a.row);
        const idxB = rowIndexByRow.get(b.row);
        if (idxB !== idxA + 1) {
          isPureDirect = false;
          break;
        }
      }
    }

    if (isPureDirect) {
      for (let i = 0; i < v.events.length - 1; i++) {
        directLinks.push({
          varName: v.name,
          cat: v.cat,
          type: v.type,
          fromRowObj: v.events[i].rowObj,
          toRowObj: v.events[i + 1].rowObj,
          toKind: v.events[i + 1].kind,
        });
      }
    } else {
      v.firstRow = v.hasEntry ? startRow - 0.5 : v.events[0].row;
      v.lastRow = v.events[v.events.length - 1].row;
      railVars.push(v);
    }
  }

  const stateWires = railVars.filter(v => v.isState).sort((a, b) => a.name.localeCompare(b.name));
  const paramWires = railVars.filter(v => !v.isState && v.isParam).sort((a, b) => a.paramIdx - b.paramIdx);
  const localWires = railVars.filter(v => !v.isState && !v.isParam).sort((a, b) => (a.firstRow - b.firstRow) || (b.lastRow - a.lastRow));

  let nextLane = 0;
  for (const sw of stateWires) sw.lane = nextLane++;
  for (const pw of paramWires) pw.lane = nextLane++;
  const localLaneOffset = nextLane;
  const localEnds = [];
  for (const lw of localWires) {
    let assigned = -1;
    for (let i = 0; i < localEnds.length; i++) {
      if (localEnds[i] + 0.5 < lw.firstRow) { assigned = i; break; }
    }
    if (assigned === -1) {
      assigned = localEnds.length;
      localEnds.push(lw.lastRow);
    } else {
      localEnds[assigned] = lw.lastRow;
    }
    lw.lane = localLaneOffset + assigned;
  }

  const list = [...stateWires, ...paramWires, ...localWires];
  const byName = new Map(list.map(w => [w.name, w]));
  return {
    list,
    byName,
    paramWires,
    directLinks,
    deadDefs,
    totalLanes: localLaneOffset + localEnds.length,
  };
}

function matchCallArgsToParams(passedVars, childParams) {
  const pairs = [];
  const usedArgs = new Set();
  for (const param of childParams) {
    if (passedVars.includes(param.name)) {
      pairs.push({ argVar: param.name, param });
      usedArgs.add(param.name);
    }
  }
  const remainingArgs = passedVars.filter(v => !usedArgs.has(v));
  let rIdx = 0;
  for (const param of childParams) {
    if (pairs.some(p => p.param.name === param.name)) continue;
    if (rIdx < remainingArgs.length) {
      pairs.push({ argVar: remainingArgs[rIdx++], param });
    }
  }
  pairs.sort((a, b) => a.param.lane - b.param.lane);
  return pairs;
}

function measureProcessLayout(proc) {
  const rootBlock = buildColumnTree(proc.id, proc.fnId, 0, 0, new Set(), null);
  if (!rootBlock) return null;

  const colBlocks = [];
  function collectCols(blk) {
    while (colBlocks.length <= blk.colDepth) colBlocks.push([]);
    colBlocks[blk.colDepth].push(blk);
    for (const cb of blk.childBlocks) collectCols(cb.block);
  }
  collectCols(rootBlock);

  const colMeta = [];
  let xCursor = PROC_PAD_X;
  for (let c = 0; c < colBlocks.length; c++) {
    const blks = colBlocks[c];
    let maxLanes = 0;
    let maxBarW = 192;
    for (const b of blks) {
      if (b.wires.totalLanes > maxLanes) maxLanes = b.wires.totalLanes;
      for (const r of b.rows) {
        const opTxt = r.kind === "case_head" ? (r.caseInfo.label || "") : (r.stmt?.op || "");
        const w = r.depth * INDENT_W + opTxt.length * 7.2 + (r.stmt?.kind === "guard" ? 54 : 0) + 64;
        if (w > maxBarW) maxBarW = w;
      }
    }
    const barColW = Math.min(300, Math.max(204, Math.ceil(maxBarW)));
    const wireGutter = maxLanes > 0 ? (maxLanes * LANE_STEP + 16) : 10;
    const totalW = wireGutter + barColW;
    colMeta.push({
      col: c,
      relX: xCursor,
      relWireX0: xCursor + 8,
      relBarX0: xCursor + wireGutter,
      barW: barColW,
      totalW,
    });
    xCursor += totalW + COL_GAP;
  }

  const width = Math.max(260, xCursor - COL_GAP + PROC_PAD_X);
  const height = PROC_HEAD_H + rootBlock.rowSpan * ROW_H + 28;
  return { proc, rootBlock, colBlocks, colMeta, width, height };
}

function render() {
  document.getElementById("backSysBtn").style.display = STATE.soloFnId ? "" : "none";
  const svg = document.getElementById("scene");
  svg.innerHTML = "";
  STATE.procBoxes.clear();
  STATE.procPorts.clear();
  STATE.procEls.clear();
  STATE.busEls = [];

  const processes = STATE.soloFnId
    ? [{ id: "solo", fnId: STATE.soloFnId, title: STATE.soloFnId, cat: FNS[STATE.soloFnId]?.lang === "python" ? "io" : "action", col: 0, triggers: [] }]
    : (MODEL.systemProcesses || []);

  const measured = processes.map(measureProcessLayout).filter(Boolean);
  const byCol = new Map();
  for (const m of measured) {
    const c = m.proc.col || 0;
    if (!byCol.has(c)) byCol.set(c, []);
    byCol.get(c).push(m);
  }
  const colKeys = Array.from(byCol.keys()).sort((a, b) => a - b);

  const colX = new Map();
  const colW = new Map();
  let curX = WORLD_PAD + (STATE.soloFnId ? 0 : 120);
  for (const c of colKeys) {
    const items = byCol.get(c);
    const maxW = Math.max(...items.map(i => i.width));
    colX.set(c, curX);
    colW.set(c, maxW);
    curX += maxW + HIGHWAY_W;
  }

  const placements = [];
  let maxY = 480;
  for (const c of colKeys) {
    const items = byCol.get(c);
    let curY = WORLD_PAD + 20;
    for (const m of items) {
      const box = { x: colX.get(c), y: curY, w: m.width, h: m.height, col: c };
      STATE.procBoxes.set(m.proc.id, box);
      placements.push({ m, box });
      curY += m.height + PROC_GAP_Y;
    }
    if (curY > maxY) maxY = curY;
  }

  const worldW = Math.max(900, curX - HIGHWAY_W + WORLD_PAD + 40);
  const worldH = maxY + WORLD_PAD + 60;
  STATE.worldW = worldW;
  STATE.worldH = worldH;
  svg.setAttribute("width", String(worldW));
  svg.setAttribute("height", String(worldH));
  svg.setAttribute("viewBox", `0 0 ${worldW} ${worldH}`);

  const layerBuses = el("g", { id: "layer-buses" });
  const layerProcs = el("g", { id: "layer-procs" });
  svg.append(layerBuses, layerProcs);

  // Render every living runtime process on the ONE canvas
  for (const { m, box } of placements) {
    renderProcessOnCanvas(m, box, layerProcs);
  }

  // Render orthogonal zero-crossing System Data Buses between processes
  if (!STATE.soloFnId) {
    renderSystemBuses(MODEL.systemBuses || [], colX, colW, maxY, layerBuses);
  }

  applyFocusHighlight();
  syncLodUI();
}

function renderProcessOnCanvas(m, box, parentG) {
  const { proc, rootBlock, colBlocks, colMeta } = m;
  const domainCol = colorOf(proc.cat);
  const halo = cssVar("--halo");

  const procDiff = rootBlock.fn.diffSummary || null;
  const isProcUntouched = Boolean(MODEL.diff && (!procDiff || procDiff.status === "unchanged"));
  const isProcDeleted = Boolean(MODEL.diff && procDiff && procDiff.status === "deleted");
  const pg = el("g", {
    class: "proc-group" + (isProcUntouched ? " diff-proc-unchanged" : ""),
    "data-proc": proc.id,
  });
  STATE.procEls.set(proc.id, pg);
  parentG.appendChild(pg);

  // Subtle matte aura surface (NO heavy card borders!) — clickable at Level 1 Orbit to dive straight in!
  const aura = el("rect", {
    x: box.x,
    y: box.y,
    width: box.w,
    height: box.h,
    rx: 14,
    fill: cssVar("--proc-bg"),
    stroke: proc.cat === "io" ? domainCol : cssVar("--border"),
    "stroke-opacity": proc.cat === "io" ? 0.35 : 0.7,
    "stroke-width": 1.2,
    class: "proc-aura",
  });
  aura.addEventListener("click", () => {
    if (STATE.lod <= 2) {
      zoomToDiscreteLevel(3, box);
    }
  });
  pg.addEventListener("mouseenter", () => {
    if (STATE.lod <= 2) {
      STATE.hoverProcId = proc.id;
      applySystemHover();
    }
  });
  pg.addEventListener("mouseleave", () => {
    if (STATE.hoverProcId === proc.id) {
      STATE.hoverProcId = null;
      applySystemHover();
    }
  });
  pg.appendChild(aura);

  // Absolute column coordinates for this process
  const absCols = colMeta.map(cm => ({
    ...cm,
    x: box.x + cm.relX,
    wireX0: box.x + cm.relWireX0,
    barX0: box.x + cm.relBarX0,
  }));

  const layerBrackets = el("g");
  const layerBars = el("g");
  const layerWireHalos = el("g");
  const layerBridges = el("g");
  const layerWires = el("g");
  const layerHeaders = el("g");
  pg.append(layerBrackets, layerBars, layerWireHalos, layerBridges, layerWires, layerHeaders);

  const rowY = r => box.y + PROC_HEAD_H + r * ROW_H;

  // Quiet top-left eyebrow for Levels 2, 3, 4
  const eyebrow = el("g", { class: "flow-eyebrow" });
  eyebrow.appendChild(el("circle", { cx: absCols[0].barX0 + 4, cy: box.y + 22, r: 4, fill: domainCol }));
  eyebrow.appendChild(el("text", {
    x: absCols[0].barX0 + 15,
    y: box.y + 26,
    "font-family": "var(--sans)",
    "font-size": 13,
    "font-weight": 600,
    fill: cssVar("--ink"),
  }, proc.title));
  pg.appendChild(eyebrow);

  // Trigger VALUE CHIPS wired directly INTO the real action/param entry terminal (never stopping at a box edge!)
  if (proc.triggers && proc.triggers.length) {
    const trigG = el("g", { class: "trigger-orbit" });
    const entryWire = rootBlock.wires.paramWires[0] || rootBlock.wires.list.find(w => w.hasEntry) || null;
    const targetX = entryWire ? snap(absCols[0].wireX0 + entryWire.lane * LANE_STEP) : snap(absCols[0].barX0);
    const targetY = entryWire ? snap(rowY(0) - 12) : snap(rowY(0) + BAR_H / 2);
    const startY = box.y + PROC_HEAD_H + 6;
    const gapY = 26;
    const chipRightX = snap(box.x - 16);

    proc.triggers.forEach((tr, idx) => {
      const ty = snap(startY + idx * gapY);
      const tc = colorOf(tr.cat);
      const chipW = Math.max(54, tr.label.length * 6.8 + 18);
      const chipX = chipRightX - chipW;

      // Smooth organic bezier curve flowing directly from the value chip into the real entry terminal!
      const c1x = chipRightX + (targetX - chipRightX) * 0.45;
      const c2x = chipRightX + (targetX - chipRightX) * 0.55;
      const curveD = `M ${chipRightX} ${ty} C ${c1x} ${ty}, ${c2x} ${targetY}, ${targetX} ${targetY}`;
      layerWireHalos.appendChild(el("path", { d: curveD, fill: "none", stroke: halo, "stroke-width": 3.6 }));
      trigG.appendChild(el("path", {
        d: curveD,
        fill: "none",
        stroke: tc,
        "stroke-width": 1.45,
        "stroke-opacity": 0.72,
      }));

      // Value chip pill (visually distinct from circular variable ports!)
      trigG.appendChild(el("rect", {
        x: chipX,
        y: ty - 10,
        width: chipW,
        height: 20,
        rx: 10,
        fill: cssVar("--surface"),
        stroke: tc,
        "stroke-opacity": 0.55,
        "stroke-width": 1.2,
      }));
      trigG.appendChild(el("text", {
        x: chipX + chipW / 2,
        y: ty + 3.6,
        "text-anchor": "middle",
        "font-family": "var(--mono)",
        "font-size": 10.5,
        "font-weight": 500,
        fill: tc,
      }, tr.label));
    });
    pg.appendChild(trigG);
  }

  // Compute every block's exact per-row tap Y coordinates FIRST so cross-column ribbons NEVER jog!
  const tapYByBlock = new Map();
  function computeTapYs(blk) {
    const tapsByRow = new Map();
    for (const w of blk.wires.list) {
      for (const ev of w.events) {
        if (ev.kind === "entry" || !ev.rowObj) continue;
        if (!tapsByRow.has(ev.row)) tapsByRow.set(ev.row, []);
        tapsByRow.get(ev.row).push({ w, ev });
      }
    }
    const tapYMap = new Map();
    for (const [rowNum, items] of tapsByRow.entries()) {
      items.sort((a, b) => b.w.lane - a.w.lane);
      const baseCenter = rowY(rowNum) + BAR_H / 2;
      const step = items.length > 2 ? 7 : 9;
      const startOff = -((items.length - 1) * step) / 2;
      items.forEach((item, idx) => {
        tapYMap.set(`${item.w.name}@${rowNum}`, snap(baseCenter + startOff + idx * step));
      });
    }
    tapYByBlock.set(blk, tapYMap);
    for (const cb of blk.childBlocks) computeTapYs(cb.block);
  }
  computeTapYs(rootBlock);

  // Align every incoming cross-column ribbon directly to its parameter's exact tapY on startRow!
  const paramEntryYByBlock = new Map();
  function assignRibbonAnchors(blk) {
    for (const cb of blk.childBlocks) {
      const childTapYs = tapYByBlock.get(cb.block) || new Map();
      const yFrom = rowY(cb.fromRow) + BAR_H / 2;
      const args = (cb.call.args || []).filter(a => a.vars && a.vars.length);
      const passedVars = [];
      for (const a of args) {
        for (const v of a.vars) {
          if (!passedVars.includes(v)) passedVars.push(v);
        }
      }
      const pairs = matchCallArgsToParams(passedVars, cb.block.wires.paramWires || []);
      const map = new Map();
      if (pairs.length > 0) {
        const startOff = -((pairs.length - 1) * 9) / 2;
        for (let i = 0; i < pairs.length; i++) {
          const pair = pairs[pairs.length - 1 - i];
          const exactRow0Y = childTapYs.get(`${pair.param.name}@${cb.block.startRow}`);
          const yy = exactRow0Y !== undefined ? exactRow0Y : snap(yFrom + startOff + i * 9);
          map.set(pair.param.name, yy);
        }
      }
      paramEntryYByBlock.set(cb.block, map);
      assignRibbonAnchors(cb.block);
    }
  }
  assignRibbonAnchors(rootBlock);

  // Record exact real entry-wire terminal & per-row exit ports for ZERO-DISCONNECT System Buses!
  const entryWire = rootBlock.wires.paramWires[0] || rootBlock.wires.list.find(w => w.hasEntry) || null;
  const realEntryX = entryWire ? snap(absCols[0].wireX0 + entryWire.lane * LANE_STEP) : snap(absCols[0].barX0);
  const realEntryY = entryWire ? snap(rowY(0) - 12) : snap(rowY(0) + BAR_H / 2);
  const callPorts = [];

  for (let c = 0; c < colBlocks.length; c++) {
    const cm = absCols[c];
    for (const blk of colBlocks[c]) {
      const blockRightMap = renderBlock(blk, cm, absCols, rowY, tapYByBlock.get(blk) || new Map(), paramEntryYByBlock, halo, {
        layerBrackets,
        layerBars,
        layerWireHalos,
        layerBridges,
        layerWires,
        layerHeaders,
      });
      if (c === 0) {
        for (const r of blk.rows) {
          if (!r.stmt) continue;
          const rxEnd = blockRightMap.get(r.row);
          if (rxEnd !== undefined) {
            callPorts.push({
              x: rxEnd,
              y: snap(rowY(r.row) + BAR_H / 2),
              op: (r.stmt.op || "").toLowerCase(),
              src: (r.stmt.src || "").toLowerCase(),
              calls: (r.stmt.calls || []).map(x => x.id),
            });
          }
        }
      }
    }
  }

  STATE.procPorts.set(proc.id, {
    entryX: realEntryX,
    entryY: realEntryY,
    firstBarX: absCols[0].barX0,
    firstBarY: snap(rowY(0) + BAR_H / 2),
    callPorts,
  });

  // LEVEL 1 ORBIT TITLE — bold, scale-friendly architectural headline clamped cleanly inside process width!
  const orbitG = el("g", { class: "orbit-chrome" });
  const diffBadgeTxt = procDiff && procDiff.status !== "unchanged"
    ? (isProcDeleted ? "DEL" : `+${procDiff.changed}${procDiff.deleted ? ` -${procDiff.deleted}` : ""}`)
    : "";
  const maxPillW = Math.max(250, box.w + 36);
  const badgeReserve = diffBadgeTxt ? (diffBadgeTxt.length * 14 + 26) : 0;
  const maxChars = Math.max(12, Math.floor((maxPillW - 68 - badgeReserve) / 16.5));
  const orbitTitle = trunc(proc.title, maxChars);
  const titlePillW = Math.min(maxPillW, Math.max(210, orbitTitle.length * 16.5 + 64 + badgeReserve));
  orbitG.appendChild(el("rect", {
    x: box.x + 10,
    y: box.y - 28,
    width: titlePillW,
    height: 52,
    rx: 12,
    fill: cssVar("--surface"),
    stroke: isProcDeleted ? colorOf("error") : domainCol,
    "stroke-opacity": isProcDeleted ? 0.9 : 0.65,
    "stroke-width": 2.4,
  }));
  orbitG.appendChild(el("circle", {
    cx: box.x + 32,
    cy: box.y - 2,
    r: 7.5,
    fill: isProcDeleted ? colorOf("error") : domainCol,
  }));
  orbitG.appendChild(el("text", {
    x: box.x + 50,
    y: box.y + 8,
    "font-family": "var(--sans)",
    "font-size": 26,
    "font-weight": 700,
    fill: isProcDeleted ? colorOf("error") : cssVar("--ink"),
    "text-decoration": isProcDeleted ? "line-through" : null,
  }, orbitTitle));
  if (diffBadgeTxt) {
    orbitG.appendChild(el("text", {
      x: box.x + 10 + titlePillW - 14,
      y: box.y + 7,
      "text-anchor": "end",
      "font-family": "var(--mono)",
      "font-size": 20,
      "font-weight": 700,
      fill: isProcDeleted ? colorOf("error") : colorOf("jobs"),
    }, diffBadgeTxt));
  }
  pg.appendChild(orbitG);
}

function renderSinkGlyph(sink, cx, cy) {
  const g = el("g", { class: "expand-glyph" });
  if (sink === "network") {
    const c = colorOf("io");
    g.appendChild(el("path", {
      d: `M ${cx - 4} ${cy + 3.5} L ${cx + 3.5} ${cy - 4} M ${cx - 1} ${cy - 4} L ${cx + 3.5} ${cy - 4} L ${cx + 3.5} ${cy + 0.5}`,
      fill: "none",
      stroke: c,
      "stroke-width": 1.5,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    }));
    attachTooltip(g, "Network I/O sink");
  } else if (sink === "disk") {
    const c = colorOf("phase");
    g.appendChild(el("ellipse", { cx, cy: cy - 2.6, rx: 4.2, ry: 1.7, fill: "none", stroke: c, "stroke-width": 1.25 }));
    g.appendChild(el("path", {
      d: `M ${cx - 4.2} ${cy - 2.6} L ${cx - 4.2} ${cy + 2.6} A 4.2 1.7 0 0 0 ${cx + 4.2} ${cy + 2.6} L ${cx + 4.2} ${cy - 2.6}`,
      fill: "none",
      stroke: c,
      "stroke-width": 1.25,
    }));
    attachTooltip(g, "Disk / storage sink");
  } else if (sink === "cancel") {
    const c = colorOf("error");
    g.appendChild(el("circle", { cx, cy, r: 4.5, fill: "none", stroke: c, "stroke-width": 1.25 }));
    g.appendChild(el("rect", { x: cx - 2, y: cy - 2, width: 4, height: 4, rx: 0.7, fill: c }));
    attachTooltip(g, "Cancel / halt sink");
  } else if (sink === "spawn") {
    const c = colorOf("task");
    g.appendChild(el("path", {
      d: `M ${cx - 4} ${cy} L ${cx - 0.5} ${cy} L ${cx + 3.5} ${cy - 3} M ${cx - 0.5} ${cy} L ${cx + 3.5} ${cy + 3}`,
      fill: "none",
      stroke: c,
      "stroke-width": 1.4,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    }));
    g.appendChild(el("circle", { cx: cx + 3.5, cy: cy - 3, r: 1.3, fill: c }));
    g.appendChild(el("circle", { cx: cx + 3.5, cy: cy + 3, r: 1.3, fill: c }));
    attachTooltip(g, "Async task spawn");
  } else if (sink === "ui") {
    const c = colorOf("action");
    g.appendChild(el("rect", { x: cx - 4.5, y: cy - 3.5, width: 9, height: 7, rx: 1.6, fill: "none", stroke: c, "stroke-width": 1.25 }));
    g.appendChild(el("circle", { cx, cy, r: 1.4, fill: c }));
    attachTooltip(g, "UI presentation effect");
  } else if (sink === "throw") {
    const c = colorOf("error");
    g.appendChild(el("path", {
      d: `M ${cx} ${cy - 3.8} L ${cx} ${cy + 0.8}`,
      stroke: c,
      "stroke-width": 1.6,
      "stroke-linecap": "round",
    }));
    g.appendChild(el("circle", { cx, cy: cy + 3.2, r: 1.1, fill: c }));
    attachTooltip(g, "Error exit");
  } else if (sink === "return") {
    const c = colorOf("error");
    g.appendChild(el("path", {
      d: `M ${cx - 4} ${cy} L ${cx + 3.2} ${cy} M ${cx + 0.5} ${cy - 2.8} L ${cx + 3.5} ${cy} L ${cx + 0.5} ${cy + 2.8}`,
      fill: "none",
      stroke: c,
      "stroke-width": 1.4,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    }));
    attachTooltip(g, "Return output");
  } else {
    return null;
  }
  return g;
}

function renderBlock(blk, cm, colMeta, rowY, tapYMap, paramEntryYByBlock, halo, layers) {
  const fn = blk.fn;
  const yStart = rowY(blk.startRow);

  if (blk.colDepth > 0) {
    const labelText = fn.http ? `${fn.http} · ${fn.name}` : `${fn.owner}.${fn.name}`;
    const hdr = el("text", {
      x: cm.barX0 + 2,
      y: yStart - 10,
      "font-family": "var(--mono)",
      "font-size": 10,
      "font-weight": 600,
      fill: fn.http || fn.lang === "python" ? colorOf("io") : cssVar("--ink-3"),
      class: "rail-key",
    }, labelText);
    attachTooltip(hdr, `${fn.file}:${fn.line}`);
    layers.layerHeaders.appendChild(hdr);
  }

  // Sleek open-sided sculptural C-tracks (compact header pill + slim 4.5px rounded spine!)
  for (const b of blk.brackets) {
    const bx = cm.barX0 + b.depth * INDENT_W;
    const by = rowY(b.startRow);
    const bh = (b.endRow - b.startRow) * ROW_H + BAR_H + 6;
    const maxBw = Math.max(110, cm.barW - b.depth * INDENT_W);
    const headOp = trunc((b.stmt && b.stmt.op) || b.kind, 28);
    const bw = Math.min(maxBw, Math.max(92, Math.ceil(headOp.length * 7.6 + 34)));
    const cFill =
      b.kind === "for" || b.kind === "while" ? cssVar("--c-loop") :
      b.kind === "switch" ? cssVar("--c-switch") :
      b.kind === "do" ? cssVar("--c-do") :
      cssVar("--c-if");

    const spineW = 4.5;
    const footH = 4.5;
    const footW = Math.min(44, bw * 0.34);
    const r = 7;
    const pathD = [
      `M ${bx + r} ${by}`,
      `L ${bx + bw - r} ${by}`,
      `Q ${bx + bw} ${by} ${bx + bw} ${by + r}`,
      `L ${bx + bw} ${by + BAR_H - r}`,
      `Q ${bx + bw} ${by + BAR_H} ${bx + bw - r} ${by + BAR_H}`,
      `L ${bx + spineW + 4} ${by + BAR_H}`,
      `Q ${bx + spineW} ${by + BAR_H} ${bx + spineW} ${by + BAR_H + 4}`,
      `L ${bx + spineW} ${by + bh - footH - 4}`,
      `Q ${bx + spineW} ${by + bh - footH} ${bx + spineW + 4} ${by + bh - footH}`,
      `L ${bx + footW} ${by + bh - footH}`,
      `Q ${bx + footW + 2.5} ${by + bh - footH} ${bx + footW + 2.5} ${by + bh - footH / 2}`,
      `Q ${bx + footW + 2.5} ${by + bh} ${bx + footW} ${by + bh}`,
      `L ${bx + r} ${by + bh}`,
      `Q ${bx} ${by + bh} ${bx} ${by + bh - r}`,
      `L ${bx} ${by + r}`,
      `Q ${bx} ${by} ${bx + r} ${by}`,
      "Z",
    ].join(" ");
    const bDiff = b.stmt && b.stmt.diff;
    const bCls = bDiff === "deleted"
      ? "diff-deleted-bracket"
      : (MODEL.diff && bDiff === "unchanged" ? "diff-unchanged" : "");
    layers.layerBrackets.appendChild(el("path", { d: pathD, fill: cFill, class: bCls || null }));
  }

  // COMPACT WIRE-FIRST STATIONS + INLINE WIRE CAPSULES + EXPLICIT WORLD SINKS!
  const capsuleRows = new Set();
  const rowRightX = new Map();
  for (const r of blk.rows) {
    const st = r.stmt;
    const rx = cm.barX0 + r.depth * INDENT_W;
    const ry = rowY(r.row);
    const rw = Math.max(100, cm.barW - r.depth * INDENT_W);
    const hasExpandableCall = Boolean(st && st.calls && st.calls.some(c => FNS[c.id]));

    if (r.kind === "case_head" || r.kind === "else_head" || r.kind === "catch_head") {
      const lbl = r.kind === "case_head"
        ? ((r.caseInfo.label || "").startsWith("(") || (r.caseInfo.label || "").startsWith(".") || r.caseInfo.label === "default" ? r.caseInfo.label : "." + r.caseInfo.label)
        : (r.kind === "catch_head" ? "catch error" : "else");
      const accent = r.kind === "case_head" ? colorOf("action") : (r.kind === "catch_head" ? colorOf("error") : cssVar("--ink-3"));
      const ly = snap(ry + BAR_H / 2);
      const tEl = el("text", {
        x: rx + 2,
        y: ry + BAR_H / 2 + 3.5,
        "font-family": "var(--mono)",
        "font-size": 10.5,
        "font-weight": 600,
        fill: accent,
        class: "case-txt",
      }, trunc(lbl, 34));
      layers.layerBars.appendChild(tEl);
      const tw = tEl.getComputedTextLength() || (trunc(lbl, 34).length * 6.4);
      layers.layerBars.appendChild(el("line", {
        x1: rx + tw + 10,
        y1: ly,
        x2: rx + Math.min(rw, tw + 74),
        y2: ly,
        stroke: accent,
        "stroke-opacity": 0.24,
        "stroke-width": 1,
      }));
      continue;
    }

    const stDiff = st && st.diff;
    const diffCls = stDiff === "deleted"
      ? " diff-deleted"
      : (MODEL.diff && stDiff === "unchanged" ? " diff-unchanged" : "");
    const barG = el("g", { class: (hasExpandableCall ? "row-hit" : "") + diffCls });
    const isHead = r.kind === "bracket_head";
    const isGuard = st && st.kind === "guard";
    const isExit = st && st.effect === "exit" && !isGuard;
    const isAsync = st && (st.effect === "async" || st.effect === "io");
    const isState = st && st.effect === "state";
    const isWireOp = Boolean(!isHead && st && st.isWireOp && st.mutates && st.mutates.length === 1);
    const guardChuteW = isGuard ? 44 : 0;
    const maxMainW = rw - guardChuteW;

    if (isWireOp) {
      capsuleRows.add(r.row);
      const mutCol = colorOf(st.mutates[0].cat);
      const opText = trunc(st.op || "set", 26);
      const capW = Math.min(maxMainW, Math.max(66, Math.ceil(opText.length * 7.4 + 26)));
      rowRightX.set(r.row, rx + capW);
      barG.appendChild(el("rect", {
        x: rx,
        y: ry + 2,
        width: capW,
        height: BAR_H - 4,
        rx: (BAR_H - 4) / 2,
        fill: cssVar("--surface-2"),
        stroke: mutCol,
        "stroke-opacity": 0.72,
        "stroke-width": 1.45,
      }));
      barG.appendChild(el("text", {
        x: rx + 13,
        y: ry + BAR_H / 2 + 3.6,
        "font-family": "var(--mono)",
        "font-size": 11,
        "font-weight": 600,
        fill: mutCol,
        class: "bar-op",
      }, opText));
      if (st.src) {
        barG.appendChild(el("text", {
          x: rx + 13,
          y: ry + BAR_H - 5.2,
          "font-family": "var(--mono)",
          "font-size": 7.1,
          fill: cssVar("--ink-2"),
          class: "bar-src",
        }, trunc(st.src, Math.max(16, Math.floor((capW - 20) / 4.4)))));
        attachTooltip(barG, `L${st.line} · ${st.src}`);
      }
      layers.layerBars.appendChild(barG);
      continue;
    }

    const opText = trunc((st && st.op) || "", 28);
    const hasSinkIcon = Boolean(!isHead && st && st.sink && !(r.childBlock && st.sink === "network"));
    const iconPad = (hasSinkIcon ? 20 : 0) + (hasExpandableCall ? 18 : 0);
    const minStationW = isGuard ? 56 : (isHead ? 92 : 76);
    const stationW = Math.min(maxMainW, Math.max(minStationW, Math.ceil(opText.length * 7.5 + 26 + iconPad)));
    rowRightX.set(r.row, rx + stationW + guardChuteW);

    if (!isHead) {
      const fill = isGuard || isExit
        ? cssVar("--bar-exit")
        : (isAsync ? cssVar("--bar-async") : (isState ? cssVar("--bar-state") : (hasExpandableCall ? cssVar("--bar-call") : cssVar("--bar-pure"))));
      barG.appendChild(el("rect", {
        x: rx,
        y: ry,
        width: stationW,
        height: BAR_H,
        rx: 8,
        fill,
      }));
    }

    const textFill = isHead ? "#f8fafc" : (isGuard || isExit ? colorOf("error") : (isAsync ? colorOf("io") : cssVar("--ink")));
    barG.appendChild(el("text", {
      x: rx + 12,
      y: ry + BAR_H / 2 + 3.8,
      "font-family": "var(--mono)",
      "font-size": 11.5,
      "font-weight": isHead ? 600 : 500,
      fill: textFill,
      class: "bar-op",
    }, opText));

    if (st && st.src) {
      barG.appendChild(el("text", {
        x: rx + 12,
        y: ry + BAR_H - 4.5,
        "font-family": "var(--mono)",
        "font-size": 7.4,
        fill: isHead ? "rgba(248,250,252,0.72)" : cssVar("--ink-2"),
        class: "bar-src",
      }, trunc(st.src, Math.max(16, Math.floor((stationW - 22 - iconPad) / 4.5)))));
      attachTooltip(barG, `L${st.line} · ${st.src}`);
    }

    // Explicit world-exit sink icon neatly tucked on right edge of compact station
    if (hasSinkIcon) {
      const sinkX = rx + stationW - (hasExpandableCall ? 24 : 13);
      const sg = renderSinkGlyph(st.sink, sinkX, ry + BAR_H / 2);
      if (sg) barG.appendChild(sg);
    }

    if (isGuard) {
      const cg = el("g", { class: "guard-chute" });
      const cx0 = rx + stationW;
      const cy = snap(ry + BAR_H / 2);
      const errCol = colorOf("error");
      cg.appendChild(el("line", { x1: cx0, y1: cy, x2: cx0 + 10, y2: cy, stroke: errCol, "stroke-width": 1.8 }));
      cg.appendChild(el("rect", { x: cx0 + 10, y: ry + 4, width: guardChuteW - 10, height: BAR_H - 8, rx: 11, fill: cssVar("--bar-exit"), stroke: errCol, "stroke-width": 1.15 }));
      cg.appendChild(el("text", {
        x: cx0 + 10 + (guardChuteW - 10) / 2,
        y: ry + BAR_H / 2 + 3.4,
        "text-anchor": "middle",
        "font-family": "var(--mono)",
        "font-size": 9.5,
        "font-weight": 700,
        fill: errCol,
      }, "✕"));
      barG.appendChild(cg);
    }

    if (hasExpandableCall) {
      barG.appendChild(el("text", {
        x: rx + stationW - 10,
        y: ry + BAR_H / 2 + 3.8,
        "text-anchor": "middle",
        "font-family": "var(--sans)",
        "font-size": 11,
        "font-weight": 700,
        fill: r.childBlock ? colorOf("jobs") : cssVar("--ink-3"),
        class: "expand-glyph",
      }, r.childBlock ? "▸" : "+"));
      barG.addEventListener("click", e => {
        if (STATE.lod <= 1) return;
        e.stopPropagation();
        toggleStmtExpansion(blk.procId, st, blk.colDepth, Boolean(r.childBlock));
      });
    }

    layers.layerBars.appendChild(barG);
  }

  // Identify direct links that are FORWARDED through an expanded child callee (so we draw ONE continuous forward pipe, never a duplicate ghost line!)
  const wireKeyPrefix = `${blk.procId}:${blk.colDepth}:${blk.fnId}:${blk.startRow}:`;
  const forwardedLinks = new Map(); // childBlock -> { dl, targetWx, targetY }
  const forwardedDlSet = new Set();

  const pairBuckets = new Map();
  for (const dl of blk.wires.directLinks) {
    const key = `${dl.fromRowObj.row}->${dl.toRowObj.row}`;
    if (!pairBuckets.has(key)) pairBuckets.set(key, []);
    pairBuckets.get(key).push(dl);
  }

  const directConnectedPairs = new Set();
  for (const [pairKey, links] of pairBuckets.entries()) {
    directConnectedPairs.add(pairKey);
    links.forEach((dl, idx) => {
      const fromLeft = cm.barX0 + dl.fromRowObj.depth * INDENT_W;
      const toLeft = cm.barX0 + dl.toRowObj.depth * INDENT_W;
      const minX = Math.max(fromLeft, toLeft) + (links.length > 1 ? 26 : 20);
      const wx = snap(minX + idx * 22);
      const y2 = rowY(dl.toRowObj.row) + (capsuleRows.has(dl.toRowObj.row) ? 2 : 0);

      // Check if an expanded childBlock on fromRowObj produces this exact variable
      const matchingCb = blk.childBlocks.find(cb =>
        cb.fromRow === dl.fromRowObj.row &&
        cb.fromStmt.defs &&
        cb.fromStmt.defs.some(d => d.name === dl.varName)
      );
      if (matchingCb) {
        forwardedLinks.set(matchingCb, { dl, targetWx: wx, targetY: y2 });
        forwardedDlSet.add(dl);
      }
    });
  }

  // 0. QUIET ORDERED SIDE-EFFECT SEQUENCE THREADS (distinguishes pure execution order from data flow!)
  for (let i = 0; i < blk.rows.length - 1; i++) {
    const rA = blk.rows[i];
    const rB = blk.rows[i + 1];
    if (rA.depth !== rB.depth) continue;
    if (rA.kind === "case_head" || rA.kind === "else_head" || rA.kind === "catch_head") continue;
    if (rB.kind === "case_head" || rB.kind === "else_head" || rB.kind === "catch_head") continue;
    if (rA.kind === "bracket_head") continue;
    if (rA.stmt && (rA.stmt.kind === "return" || rA.stmt.kind === "throw" || rA.stmt.kind === "flow_end")) continue;
    if (directConnectedPairs.has(`${rA.row}->${rB.row}`)) continue;

    const sx = snap(cm.barX0 + rA.depth * INDENT_W + 10);
    const sy1 = rowY(rA.row) + BAR_H - (capsuleRows.has(rA.row) ? 2 : 0);
    const sy2 = rowY(rB.row) + (capsuleRows.has(rB.row) ? 2 : 0);
    if (sy2 <= sy1 + 2) continue;
    const midY = (sy1 + sy2) / 2;
    const ordG = el("g", { class: "rail-key", opacity: 0.55 });
    ordG.appendChild(el("line", {
      x1: sx,
      y1: sy1 + 1,
      x2: sx,
      y2: sy2 - 1,
      stroke: cssVar("--border-strong"),
      "stroke-width": 1.25,
      "stroke-dasharray": "2 2",
    }));
    ordG.appendChild(el("path", {
      d: `M ${sx - 2.6} ${midY - 1.5} L ${sx} ${midY + 1.8} L ${sx + 2.6} ${midY - 1.5}`,
      fill: "none",
      stroke: cssVar("--ink-3"),
      "stroke-width": 1.2,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    }));
    attachTooltip(ordG, "Execution order (no shared data)");
    layers.layerWireHalos.appendChild(ordG);
  }

  // 1. DIRECT VERTICAL BAR-TO-BAR WIRES (Drawing #4 — dots ONLY on output/input seams!)
  for (const links of pairBuckets.values()) {
    links.forEach((dl, idx) => {
      if (forwardedDlSet.has(dl)) return; // Drawn as unbroken forward pipe out of expanded callee!
      const col = colorOf(dl.cat);
      const wKey = wireKeyPrefix + dl.varName;
      const fromLeft = cm.barX0 + dl.fromRowObj.depth * INDENT_W;
      const toLeft = cm.barX0 + dl.toRowObj.depth * INDENT_W;
      const minX = Math.max(fromLeft, toLeft) + (links.length > 1 ? 26 : 20);
      const wx = snap(minX + idx * 22);
      const y1 = rowY(dl.fromRowObj.row) + BAR_H - (capsuleRows.has(dl.fromRowObj.row) ? 2 : 0);
      const y2 = rowY(dl.toRowObj.row) + (capsuleRows.has(dl.toRowObj.row) ? 2 : 0);

      const wg = el("g", { class: "wire-group", "data-wire": wKey, "data-cat": dl.cat });
      wg.appendChild(el("path", {
        d: `M ${wx} ${y1} L ${wx} ${y2}`,
        fill: "none",
        stroke: col,
        "stroke-width": 2,
        class: "wire-main",
      }));
      wg.appendChild(el("circle", { cx: wx, cy: y1, r: 3.2, fill: col, stroke: halo, "stroke-width": 1.2 }));
      wg.appendChild(el("circle", { cx: wx, cy: y2, r: 3.2, fill: dl.toKind === "mutate" ? col : halo, stroke: col, "stroke-width": 1.8 }));

      const placeLeft = links.length > 1 && idx === 0;
      wg.appendChild(el("text", {
        x: placeLeft ? wx - 5 : wx + 5,
        y: (y1 + y2) / 2 + 2.6,
        "text-anchor": placeLeft ? "end" : "start",
        "font-family": "var(--mono)",
        "font-size": 7,
        "font-weight": 600,
        fill: col,
        class: "port-lbl",
      }, dl.varName));

      attachTooltip(wg, dl.type && dl.type !== "Unknown" ? `${dl.varName} : ${dl.type}` : dl.varName);
      wg.addEventListener("mouseenter", () => { STATE.hoverWireKey = wKey; applyFocusHighlight(); });
      wg.addEventListener("mouseleave", () => { STATE.hoverWireKey = null; applyFocusHighlight(); });
      layers.layerWires.appendChild(wg);
    });
  }

  // Subtle dead-end caps for unconsumed local definitions so nothing disappears silently!
  for (const dd of (blk.wires.deadDefs || [])) {
    const col = colorOf(dd.cat);
    const dx = snap(cm.barX0 + dd.rowObj.depth * INDENT_W + 24);
    const dy = rowY(dd.rowObj.row) + BAR_H;
    const dg = el("g", { class: "rail-key", opacity: 0.55 });
    dg.appendChild(el("line", { x1: dx, y1: dy, x2: dx, y2: dy + 6, stroke: col, "stroke-width": 1.4 }));
    dg.appendChild(el("line", { x1: dx - 4, y1: dy + 6, x2: dx + 4, y2: dy + 6, stroke: col, "stroke-width": 1.4, "stroke-linecap": "round" }));
    attachTooltip(dg, `Unused output: ${dd.varName}`);
    layers.layerWires.appendChild(dg);
  }

  // 2. LONG-RANGE & STATE LEFT RAILS — SSA SPLIT ON TOP-LEVEL MUTATIONS + ORGANIC ROUNDED Q-CORNERS!
  const incomingParamY = paramEntryYByBlock.get(blk) || new Map();

  for (const w of blk.wires.list) {
    const wx = snap(cm.wireX0 + w.lane * LANE_STEP);
    const col = colorOf(w.cat);
    const wKey = wireKeyPrefix + w.name;
    const wg = el("g", { class: "wire-group", "data-wire": wKey, "data-cat": w.cat });
    const sw = w.isState ? 2.4 : 2.05;

    const nonEntryEvents = w.events.filter(e => e.kind !== "entry" && e.rowObj);
    const tapYs = nonEntryEvents.map(e => tapYMap.get(`${w.name}@${e.row}`)).filter(v => v !== undefined);
    if (!tapYs.length) continue;

    const customStartY = incomingParamY.get(w.name);
    const yEntry = customStartY !== undefined ? customStartY : (w.hasEntry ? snap(yStart - 12) : tapYs[0]);

    if (w.hasEntry && customStartY === undefined) {
      if (w.isState) {
        wg.appendChild(el("rect", { x: wx - 3.5, y: yEntry - 3.5, width: 7, height: 7, rx: 1.5, fill: col }));
      } else {
        wg.appendChild(el("circle", { cx: wx, cy: yEntry, r: 3.4, fill: halo, stroke: col, "stroke-width": 1.8 }));
      }
    }

    // Split top-level state mutations into clean SSA stretches (old wire ends INTO mutate; new wire exits OUT BELOW mutate!)
    const segments = [];
    let segStart = yEntry;
    let segFromMutate = false;
    let segEvs = [];

    for (let i = 0; i < nonEntryEvents.length; i++) {
      const ev = nonEntryEvents[i];
      const ry = tapYMap.get(`${w.name}@${ev.row}`);
      const isTopMutate = ev.kind === "mutate" && ev.rowObj.depth === 0 && i < nonEntryEvents.length - 1;
      segEvs.push({ ev, ry, isSsaSplitIn: isTopMutate });
      if (isTopMutate) {
        segments.push({ yStart: segStart, fromMutate: segFromMutate, endsAtMutate: true, evs: segEvs, splitRowObj: ev.rowObj, splitRy: ry });
        // Next SSA generation exits cleanly out of the bottom-left of the mutation bar/capsule!
        const exitY = snap(rowY(ev.row) + BAR_H - (capsuleRows.has(ev.row) ? 2 : 0));
        segStart = exitY;
        segFromMutate = true;
        segEvs = [];
      }
    }
    if (segEvs.length) {
      segments.push({ yStart: segStart, fromMutate: segFromMutate, endsAtMutate: false, evs: segEvs, splitRowObj: null, splitRy: null });
    }

    for (let sIdx = 0; sIdx < segments.length; sIdx++) {
      const seg = segments[sIdx];
      const isFinalSeg = sIdx === segments.length - 1;
      const segYs = seg.evs.map(x => x.ry);
      const yMin = Math.min(seg.yStart, ...segYs);
      const yMax = Math.max(seg.yStart, ...segYs);
      const lastItem = seg.evs[seg.evs.length - 1];
      const lastBarLeft = cm.barX0 + lastItem.ev.rowObj.depth * INDENT_W;

      // If this SSA generation emerged from a top-level mutation above, curve cleanly out of the bottom of that mutation bar into wx!
      if (seg.fromMutate) {
        const prevMut = segments[sIdx - 1];
        const srcX = snap(cm.barX0 + prevMut.splitRowObj.depth * INDENT_W + 12);
        const srcY = seg.yStart;
        const turnY = snap(srcY + 6);
        const outD = roundedOrthoPath([[srcX, srcY], [srcX, turnY], [wx, turnY], [wx, yMax]], 5);
        // Stop vertical descent early if we curve into lastItem below
        const hasBotTurn = (!w.isPersisted || !isFinalSeg) && lastItem.ry === yMax && yMax > turnY + 4;
        const rC = hasBotTurn ? Math.min(6, (lastBarLeft - wx) * 0.45, (yMax - turnY) * 0.45) : 0;
        const fullD = hasBotTurn
          ? roundedOrthoPath([[srcX, srcY], [srcX, turnY], [wx, turnY], [wx, yMax], [lastBarLeft, yMax]], Math.max(5, rC))
          : outD;
        layers.layerWireHalos.appendChild(el("path", { d: fullD, fill: "none", stroke: halo, "stroke-width": sw + 2.6, "stroke-linecap": "round" }));
        wg.appendChild(el("path", { d: fullD, fill: "none", stroke: col, "stroke-width": sw, "stroke-linecap": "round", class: "wire-main" }));
        wg.appendChild(el("circle", { cx: srcX, cy: srcY, r: 3.4, fill: col, stroke: halo, "stroke-width": 1.3 }));

        // Draw intermediate taps (skip lastItem if already folded into fullD)
        seg.evs.forEach((item, idx) => {
          const barLeft = cm.barX0 + item.ev.rowObj.depth * INDENT_W;
          const folded = hasBotTurn && idx === seg.evs.length - 1;
          if (!folded) {
            const rf = Math.min(5.5, (barLeft - wx) * 0.4, Math.max(0, (item.ry - turnY) * 0.45));
            const tapD = rf >= 3
              ? `M ${wx} ${item.ry - rf} Q ${wx} ${item.ry} ${wx + rf} ${item.ry} L ${barLeft} ${item.ry}`
              : `M ${wx} ${item.ry} L ${barLeft} ${item.ry}`;
            layers.layerWireHalos.appendChild(el("path", { d: tapD, fill: "none", stroke: halo, "stroke-width": sw + 2.4, "stroke-linecap": "round" }));
            wg.appendChild(el("path", { d: tapD, fill: "none", stroke: col, "stroke-width": sw, "stroke-linecap": "round", class: "wire-main" }));
          }
          wg.appendChild(el("circle", {
            cx: barLeft,
            cy: item.ry,
            r: item.ev.kind === "mutate" ? 3.8 : 3.2,
            fill: item.ev.kind === "read" ? halo : col,
            stroke: item.ev.kind === "read" ? col : halo,
            "stroke-width": item.ev.kind === "read" ? 1.8 : 1.3,
          }));
        });
        continue;
      }

      const hasBottomTurn = (!w.isPersisted || !isFinalSeg) && lastItem.ry === yMax && yMax > yMin + 1;
      const rCorner = hasBottomTurn ? Math.min(6.5, (lastBarLeft - wx) * 0.45, (yMax - yMin) * 0.45) : 0;

      if (yMax > yMin) {
        const spineD = hasBottomTurn
          ? `M ${wx} ${yMin} L ${wx} ${yMax - rCorner} Q ${wx} ${yMax} ${wx + rCorner} ${yMax} L ${lastBarLeft} ${yMax}`
          : `M ${wx} ${yMin} L ${wx} ${yMax}`;
        layers.layerWireHalos.appendChild(el("path", { d: spineD, fill: "none", stroke: halo, "stroke-width": sw + 2.6, "stroke-linecap": "round" }));
        wg.appendChild(el("path", { d: spineD, fill: "none", stroke: col, "stroke-width": sw, "stroke-linecap": "round", class: "wire-main" }));
      }

      seg.evs.forEach((item, idx) => {
        const barLeft = cm.barX0 + item.ev.rowObj.depth * INDENT_W;
        const isBottomCorner = hasBottomTurn && idx === seg.evs.length - 1;
        if (!isBottomCorner) {
          let tapD;
          const canFilletAbove = item.ry > yMin + 4 && (barLeft - wx) > 8;
          const canFilletBelow = item.ry === yMin && yMax > item.ry + 4 && customStartY === undefined && !w.hasEntry && (barLeft - wx) > 8;
          if (canFilletAbove) {
            const rf = Math.min(5.5, (barLeft - wx) * 0.4, (item.ry - yMin) * 0.45);
            tapD = `M ${wx} ${item.ry - rf} Q ${wx} ${item.ry} ${wx + rf} ${item.ry} L ${barLeft} ${item.ry}`;
          } else if (canFilletBelow) {
            const rf = Math.min(5.5, (barLeft - wx) * 0.4, (yMax - item.ry) * 0.45);
            tapD = `M ${barLeft} ${item.ry} L ${wx + rf} ${item.ry} Q ${wx} ${item.ry} ${wx} ${item.ry + rf}`;
          } else {
            tapD = `M ${wx} ${item.ry} L ${barLeft} ${item.ry}`;
          }
          layers.layerWireHalos.appendChild(el("path", { d: tapD, fill: "none", stroke: halo, "stroke-width": sw + 2.4, "stroke-linecap": "round" }));
          wg.appendChild(el("path", { d: tapD, fill: "none", stroke: col, "stroke-width": sw, "stroke-linecap": "round", class: "wire-main" }));
        }
        wg.appendChild(el("circle", {
          cx: barLeft,
          cy: item.ry,
          r: item.ev.kind === "mutate" ? 3.8 : 3.2,
          fill: item.ev.kind === "read" ? halo : col,
          stroke: item.ev.kind === "read" ? col : halo,
          "stroke-width": item.ev.kind === "read" ? 1.8 : 1.3,
        }));
      });
    }

    // Persisted state store-commit cap at final bottom
    if (w.isPersisted) {
      const yBot = Math.max(...tapYs);
      wg.appendChild(el("path", { d: `M ${wx} ${yBot} L ${wx} ${yBot + 9}`, fill: "none", stroke: col, "stroke-width": sw, "stroke-linecap": "round", class: "wire-main" }));
      wg.appendChild(el("rect", { x: wx - 4, y: yBot + 9, width: 8, height: 8, rx: 2, fill: col }));
    }

    attachTooltip(wg, w.type && w.type !== "Unknown" ? `${w.name} : ${w.type}` : w.name);
    wg.addEventListener("mouseenter", () => { STATE.hoverWireKey = wKey; applyFocusHighlight(); });
    wg.addEventListener("mouseleave", () => { STATE.hoverWireKey = null; applyFocusHighlight(); });
    layers.layerWires.appendChild(wg);
  }

  // Horizontal rail key above Col 0 of each process — clamped cleanly to barW so it NEVER overlaps Col 1!
  if (blk.colDepth === 0) {
    let lx = cm.barX0;
    const maxLx = cm.barX0 + cm.barW - 14;
    const entryWires = blk.wires.list.filter(x => x.hasEntry);
    for (let i = 0; i < entryWires.length; i++) {
      const w = entryWires[i];
      const estW = w.name.length * 6.0 + 18;
      if (lx + estW > maxLx && i > 0) {
        const rem = entryWires.length - i;
        layers.layerHeaders.appendChild(el("text", {
          x: lx + 2,
          y: yStart - 10,
          "font-family": "var(--mono)",
          "font-size": 9,
          "font-weight": 600,
          fill: cssVar("--ink-3"),
          class: "rail-key",
        }, `+${rem}`));
        break;
      }
      const col = colorOf(w.cat);
      const pg = el("g", { class: "wire-group rail-key", "data-wire": wireKeyPrefix + w.name, "data-cat": w.cat });
      const txt = el("text", { x: lx + 11, y: yStart - 10, "font-family": "var(--mono)", "font-size": 9.5, "font-weight": 600, fill: col }, w.name);
      layers.layerHeaders.appendChild(pg);
      pg.appendChild(txt);
      const tw = txt.getComputedTextLength() || (w.name.length * 6.0);
      const ic = w.isState
        ? el("rect", { x: lx + 2, y: yStart - 16.5, width: 5.5, height: 5.5, rx: 1.5, fill: col })
        : el("circle", { cx: lx + 5, cy: yStart - 13.5, r: 2.8, fill: halo, stroke: col, "stroke-width": 1.5 });
      pg.insertBefore(ic, txt);
      pg.addEventListener("mouseenter", () => { STATE.hoverWireKey = wireKeyPrefix + w.name; applyFocusHighlight(); });
      pg.addEventListener("mouseleave", () => { STATE.hoverWireKey = null; applyFocusHighlight(); });
      lx += tw + 16;
    }
  }

  // 3. ZERO-CROSSING FORWARD RIBBON CABLES & UNBROKEN FORWARD CALLEE FLOW-THROUGH!
  for (const cb of blk.childBlocks) {
    const nextCm = colMeta[blk.colDepth + 1];
    const childParamY = paramEntryYByBlock.get(cb.block) || new Map();
    const yFrom = rowY(cb.fromRow) + BAR_H / 2;
    const xFrom = rowRightX.get(cb.fromRow) ?? (cm.barX0 + cm.barW);
    const xBarNext = nextCm.barX0;

    const args = (cb.call.args || []).filter(a => a.vars && a.vars.length);
    const passedVars = [];
    for (const a of args) {
      for (const v of a.vars) {
        if (!passedVars.includes(v)) passedVars.push(v);
      }
    }
    const pairs = matchCallArgsToParams(passedVars, cb.block.wires.paramWires || []);
    const n = pairs.length;

    if (n > 0) {
      for (let i = 0; i < n; i++) {
        const pair = pairs[n - 1 - i];
        const col = colorOf(pair.param.cat);
        const yy = childParamY.get(pair.param.name) ?? snap(yFrom);
        const targetX = snap(nextCm.wireX0 + pair.param.lane * LANE_STEP);

        const bg = el("g", { class: "wire-group", "data-wire": wireKeyPrefix + pair.argVar, "data-cat": pair.param.cat });
        const segD = `M ${xFrom} ${yy} L ${targetX} ${yy}`;
        layers.layerWireHalos.appendChild(el("path", { d: segD, fill: "none", stroke: halo, "stroke-width": 4.4, "stroke-linecap": "round" }));
        bg.appendChild(el("path", { d: segD, fill: "none", stroke: col, "stroke-width": 1.85, "stroke-linecap": "round", class: "wire-main" }));
        bg.appendChild(el("circle", { cx: xFrom, cy: yy, r: 3, fill: col, stroke: halo, "stroke-width": 1.1 }));
        const isLower = n > 1 && i === n - 1;
        bg.appendChild(el("text", {
          x: (xFrom + targetX) / 2,
          y: isLower ? yy + 9.5 : yy - 3.8,
          "text-anchor": "middle",
          "font-family": "var(--mono)",
          "font-size": 7,
          "font-weight": 600,
          fill: col,
          class: "port-lbl",
        }, pair.param.name));
        attachTooltip(bg, `${pair.argVar} → ${pair.param.name}`);
        bg.addEventListener("mouseenter", () => { STATE.hoverWireKey = wireKeyPrefix + pair.argVar; applyFocusHighlight(); });
        bg.addEventListener("mouseleave", () => { STATE.hoverWireKey = null; applyFocusHighlight(); });
        layers.layerBridges.appendChild(bg);
      }
    } else {
      const col = cb.call.http ? colorOf("io") : cssVar("--ink-3");
      const yy = snap(yFrom);
      layers.layerBridges.appendChild(el("line", { x1: xFrom, y1: yy, x2: xBarNext - 6, y2: yy, stroke: col, "stroke-width": 1.6 }));
      layers.layerBridges.appendChild(el("circle", { cx: xFrom, cy: yy, r: 3, fill: col }));
      layers.layerBridges.appendChild(el("polygon", { points: `${xBarNext},${yy} ${xBarNext - 6},${yy - 3} ${xBarNext - 6},${yy + 3}`, fill: col }));
    }

    // FORWARD FLOW-THROUGH: callee's output wire sweeps forward and down directly into the next consumer (ZERO backwards dashed return!)
    const fwd = forwardedLinks.get(cb);
    if (fwd) {
      const { dl, targetWx, targetY } = fwd;
      const col = colorOf(dl.cat);
      const lastChildRow = cb.block.rows[cb.block.rows.length - 1];
      const outX = snap(nextCm.barX0 + (lastChildRow ? lastChildRow.depth * INDENT_W : 0) + 22);
      const outY = rowY(cb.block.endRow) + BAR_H;
      const sweepY = snap(Math.min(targetY - 6, outY + 7));
      const fwdPts = [[outX, outY], [outX, sweepY], [targetWx, sweepY], [targetWx, targetY]];
      const fwdD = roundedOrthoPath(fwdPts, 7);

      const fg = el("g", { class: "wire-group", "data-wire": wireKeyPrefix + dl.varName, "data-cat": dl.cat });
      layers.layerWireHalos.appendChild(el("path", { d: fwdD, fill: "none", stroke: halo, "stroke-width": 4.6, "stroke-linecap": "round" }));
      fg.appendChild(el("path", { d: fwdD, fill: "none", stroke: col, "stroke-width": 2, "stroke-linecap": "round", class: "wire-main" }));
      fg.appendChild(el("circle", { cx: outX, cy: outY, r: 3.3, fill: col, stroke: halo, "stroke-width": 1.2 }));
      fg.appendChild(el("circle", { cx: targetWx, cy: targetY, r: 3.3, fill: dl.toKind === "mutate" ? col : halo, stroke: col, "stroke-width": 1.8 }));
      fg.appendChild(el("text", {
        x: (outX + targetWx) / 2,
        y: sweepY - 3.5,
        "text-anchor": "middle",
        "font-family": "var(--mono)",
        "font-size": 7,
        "font-weight": 600,
        fill: col,
        class: "port-lbl",
      }, dl.varName));
      attachTooltip(fg, dl.type && dl.type !== "Unknown" ? `${dl.varName} : ${dl.type}` : dl.varName);
      fg.addEventListener("mouseenter", () => { STATE.hoverWireKey = wireKeyPrefix + dl.varName; applyFocusHighlight(); });
      fg.addEventListener("mouseleave", () => { STATE.hoverWireKey = null; applyFocusHighlight(); });
      layers.layerWires.appendChild(fg);
    }
  }
  return rowRightX;
}

function renderSystemBuses(buses, colX, colW, maxY, parentG) {
  const highwayCounters = new Map();
  const portOutCount = new Map();
  const portInCount = new Map();
  const halo = cssVar("--halo");

  function nextLane(key) {
    const n = highwayCounters.get(key) || 0;
    highwayCounters.set(key, n + 1);
    return n;
  }

  // Find the REAL calling bar inside process A that triggers bus b -> process B!
  function pickSourcePort(procAId, b, targetFnId) {
    const pA = STATE.procPorts.get(procAId);
    const boxA = STATE.procBoxes.get(procAId);
    if (!pA || !pA.callPorts.length) {
      return { x: boxA.x + boxA.w, y: snap(boxA.y + PROC_HEAD_H + 15) };
    }
    const lblLow = (b.label || "").toLowerCase();
    const direct = pA.callPorts.find(cp => cp.calls.includes(targetFnId));
    if (direct) return { x: direct.x, y: direct.y };
    const byOp = pA.callPorts.find(cp => lblLow && (cp.op.includes(lblLow) || cp.src.includes(lblLow)));
    if (byOp) return { x: byOp.x, y: byOp.y };
    const idx = portOutCount.get(procAId) || 0;
    portOutCount.set(procAId, idx + 1);
    const fallback = pA.callPorts[Math.min(idx, pA.callPorts.length - 1)];
    return { x: fallback.x, y: fallback.y };
  }

  for (const b of buses) {
    const A = STATE.procBoxes.get(b.from);
    const B = STATE.procBoxes.get(b.to);
    const pB = STATE.procPorts.get(b.to);
    if (!A || !B || !pB) continue;

    const col = colorOf(b.cat);
    const procA = (MODEL.systemProcesses || []).find(p => p.id === b.from);
    const procB = (MODEL.systemProcesses || []).find(p => p.id === b.to);
    const busTouched = Boolean(
      MODEL.diff && (
        (procA && FNS[procA.fnId]?.diffSummary?.status && FNS[procA.fnId].diffSummary.status !== "unchanged") ||
        (procB && FNS[procB.fnId]?.diffSummary?.status && FNS[procB.fnId].diffSummary.status !== "unchanged")
      )
    );
    const bg = el("g", {
      class: "sys-bus" + (MODEL.diff && !busTouched ? " diff-bus-unchanged" : ""),
      "data-from": b.from,
      "data-to": b.to,
      "data-cat": b.cat,
    });

    // Origin = REAL calling station inside A! Target = REAL top input wire terminal inside B!
    const src = pickSourcePort(b.from, b, procB ? procB.fnId : "");
    const dstX = pB.entryX;
    const dstY = pB.entryY;
    const inIdx = portInCount.get(b.to) || 0;
    portInCount.set(b.to, inIdx + 1);
    const approachX = snap(dstX - 28);
    const approachFanY = snap(dstY + inIdx * 11);

    let pts = [];
    let lblX = 0, lblY = 0;
    let fanCurve = false;

    if (A.col === B.col) {
      const lane = nextLane(`samecol:${A.col}`);
      const hwX = snap(colX.get(A.col) + colW.get(A.col) + 28 + lane * 26);
      const midY = (B.y > A.y && B.y - (A.y + A.h) < PROC_GAP_Y + 40)
        ? snap((A.y + A.h + dstY) / 2)
        : snap(dstY - 16 - lane * 10);
      pts = [[src.x, src.y], [hwX, src.y], [hwX, midY], [dstX, midY], [dstX, dstY]];
      lblX = (hwX + dstX) / 2;
      lblY = midY;
    } else if (Math.abs(B.col - A.col) === 1) {
      const goRight = B.col > A.col;
      const hwKey = goRight ? `hw:${A.col}->${B.col}` : `hw:${B.col}->${A.col}`;
      const lane = nextLane(hwKey);
      const hwStart = colX.get(Math.min(A.col, B.col)) + colW.get(Math.min(A.col, B.col));
      const hx = snap(hwStart + 32 + lane * 26);
      const x1 = goRight ? src.x : snap(A.x);
      if (goRight) {
        pts = [[x1, src.y], [hx, src.y], [hx, approachFanY], [approachX, approachFanY]];
        fanCurve = true;
      } else {
        const topY = snap(dstY - 16 - inIdx * 10);
        pts = [[x1, src.y], [hx, src.y], [hx, topY], [dstX, topY], [dstX, dstY]];
      }
      lblX = hx;
      lblY = (src.y + approachFanY) / 2 + (lane % 2 === 0 ? -22 : 22);
    } else {
      const lane = nextLane("trunk:bottom");
      const trunkY = snap(maxY + 14 + lane * 26);
      const startHwX = snap(colX.get(A.col) + colW.get(A.col) + HIGHWAY_W - 22 - lane * 18);
      const endHwX = snap(colX.get(B.col - 1) + colW.get(B.col - 1) + HIGHWAY_W - 26 - lane * 20);
      pts = [[src.x, src.y], [startHwX, src.y], [startHwX, trunkY], [endHwX, trunkY], [endHwX, approachFanY], [approachX, approachFanY]];
      fanCurve = true;
      lblX = (startHwX + endHwX) / 2;
      lblY = trunkY;
    }

    let d = roundedOrthoPath(pts, 11);
    if (fanCurve) {
      const c1x = approachX + (dstX - approachX) * 0.5;
      const c2x = approachX + (dstX - approachX) * 0.55;
      d += ` C ${c1x} ${approachFanY}, ${c2x} ${dstY}, ${dstX} ${dstY}`;
    }
    bg.appendChild(el("path", { d, fill: "none", stroke: halo, "stroke-width": 6, "stroke-linejoin": "round" }));
    bg.appendChild(el("path", {
      d,
      fill: "none",
      stroke: col,
      "stroke-width": 2.2,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
      "stroke-dasharray": b.cat === "io" ? "8 5" : null,
    }));

    // Real source port dot right on calling station's edge + glowing arrival ring on B's entry terminal!
    bg.appendChild(el("circle", { cx: pts[0][0], cy: pts[0][1], r: 3.6, fill: col, stroke: halo, "stroke-width": 1.5 }));
    bg.appendChild(el("circle", { cx: dstX, cy: dstY, r: 5.5, fill: "none", stroke: col, "stroke-width": 1.3, "stroke-opacity": 0.6 }));

    // Clean bus badge
    if (b.label) {
      const badgeG = el("g", { class: "sys-bus-badge" });
      const bw = Math.max(92, b.label.length * 10.2 + 26);
      badgeG.appendChild(el("rect", {
        x: lblX - bw / 2,
        y: lblY - 16,
        width: bw,
        height: 32,
        rx: 16,
        fill: cssVar("--surface"),
        stroke: col,
        "stroke-opacity": 0.72,
        "stroke-width": 1.6,
      }));
      badgeG.appendChild(el("text", {
        x: lblX,
        y: lblY + 5.5,
        "text-anchor": "middle",
        "font-family": "var(--mono)",
        "font-size": 15.5,
        "font-weight": 600,
        fill: col,
      }, b.label));
      bg.appendChild(badgeG);
    }

    parentG.appendChild(bg);
    STATE.busEls.push({ from: b.from, to: b.to, el: bg });
  }
}

function roundedOrthoPath(pts, radius) {
  if (pts.length < 2) return "";
  let d = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const p0 = pts[i - 1], p1 = pts[i], p2 = pts[i + 1];
    const dx1 = p1[0] - p0[0], dy1 = p1[1] - p0[1];
    const dx2 = p2[0] - p1[0], dy2 = p2[1] - p1[1];
    const len1 = Math.hypot(dx1, dy1);
    const len2 = Math.hypot(dx2, dy2);
    const r = Math.min(radius, len1 / 2, len2 / 2);
    const ax = p1[0] - (dx1 / (len1 || 1)) * r;
    const ay = p1[1] - (dy1 / (len1 || 1)) * r;
    const bx = p1[0] + (dx2 / (len2 || 1)) * r;
    const by = p1[1] + (dy2 / (len2 || 1)) * r;
    d += ` L ${ax} ${ay} Q ${p1[0]} ${p1[1]} ${bx} ${by}`;
  }
  const last = pts[pts.length - 1];
  d += ` L ${last[0]} ${last[1]}`;
  return d;
}

function applySystemHover() {
  const pid = STATE.hoverProcId;
  if (!pid) {
    for (const node of STATE.procEls.values()) node.classList.remove("sys-dim");
    for (const b of STATE.busEls) {
      b.el.classList.remove("sys-dim", "sys-lit");
    }
    return;
  }
  const related = new Set([pid]);
  for (const b of STATE.busEls) {
    const hit = b.from === pid || b.to === pid;
    if (hit) { related.add(b.from); related.add(b.to); }
    b.el.classList.toggle("sys-lit", hit);
    b.el.classList.toggle("sys-dim", !hit);
  }
  for (const [id, node] of STATE.procEls.entries()) {
    node.classList.toggle("sys-dim", !related.has(id));
  }
}

function applyFocusHighlight() {
  for (const wg of document.querySelectorAll(".wire-group")) {
    const wKey = wg.getAttribute("data-wire");
    const cat = wg.getAttribute("data-cat");
    let match = true;
    if (STATE.hoverWireKey) match = wKey === STATE.hoverWireKey;
    else if (STATE.focusCat) match = cat === STATE.focusCat;
    wg.classList.toggle("dimmed", !match);
    wg.classList.toggle("focused", Boolean(STATE.hoverWireKey && match));
  }
}

const tooltip = document.getElementById("tooltip");
function attachTooltip(node, text) {
  node.addEventListener("mouseenter", e => {
    if (STATE.lod <= 1) return;
    tooltip.textContent = text;
    tooltip.style.display = "block";
    positionTooltip(e);
  });
  node.addEventListener("mousemove", positionTooltip);
  node.addEventListener("mouseleave", () => { tooltip.style.display = "none"; });
}
function positionTooltip(e) {
  const pad = 12;
  let x = e.clientX + pad;
  let y = e.clientY + pad;
  const r = tooltip.getBoundingClientRect();
  if (x + r.width > window.innerWidth - 10) x = e.clientX - r.width - pad;
  if (y + r.height > window.innerHeight - 10) y = e.clientY - r.height - pad;
  tooltip.style.left = Math.max(8, x) + "px";
  tooltip.style.top = Math.max(8, y) + "px";
}

function jumpToFunction(fid) {
  if (!FNS[fid]) return;
  const matchProc = (MODEL.systemProcesses || []).find(p => p.fnId === fid);
  if (matchProc) {
    STATE.soloFnId = null;
    render();
    const box = STATE.procBoxes.get(matchProc.id);
    if (box) zoomToDiscreteLevel(3, box);
    return;
  }
  STATE.soloFnId = fid;
  STATE.expandedByLevel.clear();
  render();
  const box = STATE.procBoxes.get("solo");
  if (box) zoomToDiscreteLevel(3, box);
}

function renderLegend() {
  const legend = document.getElementById("legend");
  legend.innerHTML = "";
  for (const [cat, info] of Object.entries(PALETTE)) {
    const item = document.createElement("span");
    item.className = "legend-item" + (STATE.focusCat === cat ? " active" : "");
    const dot = document.createElement("span");
    dot.className = "dot";
    dot.style.background = colorOf(cat);
    const lbl = document.createElement("span");
    lbl.textContent = info.label;
    item.append(dot, lbl);
    item.addEventListener("click", () => {
      STATE.focusCat = STATE.focusCat === cat ? null : cat;
      renderLegend();
      applyFocusHighlight();
    });
    legend.appendChild(item);
  }
}

function initPanZoom() {
  const stage = document.getElementById("canvasStage");
  let dragging = false;
  let sx = 0, sy = 0, ox = 0, oy = 0;

  stage.addEventListener("mousedown", e => {
    if (e.target.closest(".row-hit") && STATE.lod >= 2) return;
    dragging = true;
    stage.classList.add("panning");
    sx = e.clientX; sy = e.clientY;
    ox = STATE.panX; oy = STATE.panY;
  });
  window.addEventListener("mousemove", e => {
    if (!dragging) return;
    STATE.panX = ox + (e.clientX - sx);
    STATE.panY = oy + (e.clientY - sy);
    applyTransform(false);
  });
  window.addEventListener("mouseup", () => {
    dragging = false;
    stage.classList.remove("panning");
  });
  stage.addEventListener("wheel", e => {
    e.preventDefault();
    const rect = stage.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    if (e.ctrlKey || e.metaKey || Math.abs(e.deltaX) === 0) {
      const factor = Math.exp(-e.deltaY * 0.0022);
      const nextZ = Math.min(2.6, Math.max(0.18, STATE.zoom * factor));
      const ratio = nextZ / STATE.zoom;
      STATE.panX = mx - (mx - STATE.panX) * ratio;
      STATE.panY = my - (my - STATE.panY) * ratio;
      STATE.zoom = nextZ;
    } else {
      STATE.panX -= e.deltaX;
      STATE.panY -= e.deltaY;
    }
    applyTransform(false);
  }, { passive: false });
}

function initChrome() {
  document.getElementById("brandName").textContent = (MODEL.repo || "APP").toUpperCase();
  document.title = `${MODEL.repo || "App"} · Living System Flow`;

  if (MODEL.diff) {
    const d = MODEL.diff;
    document.getElementById("diffPill").classList.add("visible");
    document.getElementById("diffLabel").textContent = d.label;
    document.getElementById("diffAdd").textContent = `+${d.changedCount}`;
    document.getElementById("diffDel").textContent = `-${d.deletedCount}`;
    const dimBtn = document.getElementById("dimToggleBtn");
    const nextBtn = document.getElementById("nextChangeBtn");
    dimBtn.style.display = "";
    const touchedFids = [...(d.changedFunctions || []), ...(d.deletedFunctions || [])];
    if (touchedFids.length > 0) {
      nextBtn.style.display = "";
      nextBtn.textContent = `Next change (${touchedFids.length})`;
      nextBtn.addEventListener("click", () => {
        const fid = touchedFids[STATE.changeCursor % touchedFids.length];
        STATE.changeCursor += 1;
        jumpToFunction(fid);
      });
    }
    const syncDim = () => {
      document.documentElement.setAttribute("data-diff", STATE.dimUnchanged ? "dim" : "all");
      dimBtn.classList.toggle("accent", STATE.dimUnchanged);
      dimBtn.textContent = STATE.dimUnchanged ? "Dim unchanged" : "Show all bright";
    };
    syncDim();
    dimBtn.addEventListener("click", () => {
      STATE.dimUnchanged = !STATE.dimUnchanged;
      syncDim();
    });
  }

  for (const b of document.querySelectorAll("#lodSeg button")) {
    b.addEventListener("click", () => zoomToDiscreteLevel(Number(b.dataset.lod)));
  }

  document.getElementById("backSysBtn").addEventListener("click", () => {
    STATE.soloFnId = null;
    render();
    fitToViewport(32, true);
  });

  document.getElementById("fitBtn").addEventListener("click", () => fitToViewport(32, true));

  const themeBtn = document.getElementById("themeBtn");
  themeBtn.addEventListener("click", () => {
    STATE.theme = STATE.theme === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", STATE.theme);
    themeBtn.textContent = STATE.theme === "dark" ? "Light" : "Dark";
    renderLegend();
    render();
  });

  const searchInput = document.getElementById("searchInput");
  const searchPop = document.getElementById("searchPop");
  const sortedSearchIds = MODEL.diff
    ? [...ALL_FN_IDS].sort((a, b) => {
        const sa = FNS[a].diffSummary?.status && FNS[a].diffSummary.status !== "unchanged" ? 0 : 1;
        const sb = FNS[b].diffSummary?.status && FNS[b].diffSummary.status !== "unchanged" ? 0 : 1;
        return sa - sb || a.localeCompare(b);
      })
    : ALL_FN_IDS;

  function updateSearch() {
    const q = searchInput.value.trim().toLowerCase();
    const matches = sortedSearchIds.filter(id => !q || id.toLowerCase().includes(q)).slice(0, 32);
    searchPop.innerHTML = "";
    for (const fid of matches) {
      const item = document.createElement("div");
      item.className = "search-item";
      const left = document.createElement("span");
      left.textContent = fid;
      const ds = FNS[fid].diffSummary;
      if (ds && ds.status === "deleted") left.style.color = colorOf("error");
      const right = document.createElement("span");
      right.className = "search-tag";
      if (ds && ds.status !== "unchanged") {
        right.textContent = ds.status === "deleted" ? "DEL" : `+${ds.changed}${ds.deleted ? ` -${ds.deleted}` : ""}`;
        right.style.color = ds.status === "deleted" ? colorOf("error") : colorOf("jobs");
      } else {
        right.textContent = FNS[fid].http || FNS[fid].role || FNS[fid].lang;
      }
      item.append(left, right);
      item.addEventListener("mousedown", () => {
        searchPop.classList.remove("open");
        searchInput.value = "";
        jumpToFunction(fid);
      });
      searchPop.appendChild(item);
    }
    searchPop.classList.toggle("open", matches.length > 0);
  }
  searchInput.addEventListener("focus", updateSearch);
  searchInput.addEventListener("input", updateSearch);
  searchInput.addEventListener("blur", () => setTimeout(() => searchPop.classList.remove("open"), 120));

  window.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      searchInput.focus();
      return;
    }
    if (document.activeElement === searchInput) return;
    if (e.key === "1") zoomToDiscreteLevel(1);
    else if (e.key === "2") zoomToDiscreteLevel(2);
    else if (e.key === "3") zoomToDiscreteLevel(3);
    else if (e.key === "4") zoomToDiscreteLevel(4);
    else if (e.key === "0") fitToViewport(32, true);
    else if (e.key.toLowerCase() === "n" && MODEL.diff) {
      document.getElementById("nextChangeBtn").click();
    }
  });
}

const params = new URLSearchParams(location.search);
if (params.get("theme") === "light") STATE.theme = "light";
document.documentElement.setAttribute("data-theme", STATE.theme);
document.getElementById("themeBtn").textContent = STATE.theme === "dark" ? "Light" : "Dark";

initChrome();
initPanZoom();
renderLegend();
render();

const focusParam = params.get("focus");
const lodParam = Number(params.get("lod") || 0);
if (focusParam) {
  const proc = (MODEL.systemProcesses || []).find(p => p.id === focusParam || p.fnId === focusParam);
  if (proc && STATE.procBoxes.has(proc.id)) {
    zoomToDiscreteLevel(lodParam || 3, STATE.procBoxes.get(proc.id));
  } else if (FNS[focusParam]) {
    jumpToFunction(focusParam);
    if (lodParam) zoomToDiscreteLevel(lodParam, STATE.procBoxes.get("solo"));
  } else {
    fitToViewport(32, false);
  }
} else if (lodParam >= 2 && lodParam <= 4) {
  zoomToDiscreteLevel(lodParam);
} else {
  fitToViewport(32, false);
}
</script>
</body>
</html>
"""


def render_flow_html(model: dict[str, Any]) -> str:
    payload = json.dumps(model, ensure_ascii=False).replace("</", "<\\/")
    return HTML_TEMPLATE.replace("__PAYLOAD__", payload)
