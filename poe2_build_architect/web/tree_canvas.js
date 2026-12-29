/* ==========================================================================
   PoE 2 Build Architect — 60 FPS Official Passive Skill Tree Canvas Engine
   Renders 5,000+ official PoE 2 nodes + straight/curved arc edges at 60 FPS
   Zero external libraries | Spatial hash O(1) hover | Frustum culling
   ========================================================================== */

(function (global) {
  'use strict';

  const TYPE_SMALL = 0;
  const TYPE_NOTABLE = 1;
  const TYPE_KEYSTONE = 2;
  const TYPE_JEWEL = 3;
  const TYPE_CLASS_START = 4;
  const TYPE_ASC_START = 5;

  const NODE_RADIUS_WORLD = {
    [TYPE_SMALL]: 34,
    [TYPE_NOTABLE]: 62,
    [TYPE_KEYSTONE]: 90,
    [TYPE_JEWEL]: 64,
    [TYPE_CLASS_START]: 108,
    [TYPE_ASC_START]: 80,
  };

  const TYPE_LABEL_PT = {
    [TYPE_SMALL]: 'Passiva Menor',
    [TYPE_NOTABLE]: 'Notable',
    [TYPE_KEYSTONE]: 'Keystone',
    [TYPE_JEWEL]: 'Jewel Socket',
    [TYPE_CLASS_START]: 'Início da Classe',
    [TYPE_ASC_START]: 'Início de Ascendência',
  };

  const COLORS = {
    edgeBg: 'rgba(100, 116, 139, 0.17)',
    edgeAscBg: 'rgba(168, 85, 247, 0.18)',
    edgeFuture: 'rgba(56, 189, 248, 0.34)',
    edgeEarlier: 'rgba(16, 185, 129, 0.90)',
    edgeNew: 'rgba(245, 158, 11, 0.98)',
    edgeExtra: 'rgba(168, 85, 247, 0.85)',

    nodeBgFill: '#111A2E',
    nodeBgStroke: '#3B4B66',
    nodeNotableBgFill: '#18243E',
    nodeNotableBgStroke: '#64748B',
    nodeKeystoneBgFill: '#1E2538',
    nodeKeystoneBgStroke: '#94A3B8',
    nodeAscBgFill: '#1D1734',
    nodeAscBgStroke: '#6D4C9E',

    emerald: '#10B981',
    emeraldBright: '#34D399',
    emeraldFill: '#064E3B',

    gold: '#F59E0B',
    goldBright: '#FDE047',
    goldFill: '#78350F',

    future: '#38BDF8',
    futureFill: '#0C3554',

    violet: '#A855F7',
    violetBright: '#D8B4FE',
    violetFill: '#4C1D95',

    cyan: '#22D3EE',
  };

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  class PassiveTreeCanvas {
    constructor(canvasEl, tooltipEl, options) {
      this.canvas = canvasEl;
      this.ctx = canvasEl.getContext('2d', { alpha: false });
      this.tooltip = tooltipEl || null;
      this.opts = options || {};

      // Graph state
      this.nodes = [];
      this.nodeMap = new Map();
      this.edges = [];
      this.bounds = { min_x: -14000, max_x: 14000, min_y: -14000, max_y: 14000 };
      this.classStarts = {};
      this.ascStarts = {};
      this.ascCenters = {};
      this.ascNodesByName = new Map();

      // Spatial hash for O(1) hover hit-test
      this.gridCellSize = 280;
      this.spatialGrid = new Map();

      // Build / Compare state
      this.mode = 'milestone'; // 'milestone' | 'compare'
      this.earlierSet = new Set();
      this.newSet = new Set();
      this.futureSet = new Set();
      this.extraSet = new Set();
      this.milestoneByNodeId = new Map();
      this.activeClassStartId = null;
      this.activeAscStartId = null;
      this.activeAscName = '';

      // Search state
      this.searchQuery = '';
      this.searchMatches = [];
      this.searchMatchSet = new Set();
      this.focusedHighlightId = null;
      this.focusedHighlightUntil = 0;

      // Camera state (world coords at viewport center + scale)
      this.cam = { x: 0, y: 0, scale: 0.045 };
      this.minScale = 0.014;
      this.maxScale = 0.62;
      this.tween = null;

      // Pointer & hover state
      this.isDragging = false;
      this.dragMoved = false;
      this.dragStartX = 0;
      this.dragStartY = 0;
      this.dragCamX = 0;
      this.dragCamY = 0;
      this.hoverNode = null;
      this.mouseX = 0;
      this.mouseY = 0;

      // Viewport & rAF scheduler
      this.width = 0;
      this.height = 0;
      this.dpr = 1;
      this._rafId = null;
      this._needsDraw = false;
      this._destroyed = false;

      this._bindEvents();
      this.resize();
    }

    /* ----------------------------------------------------------------------
       GRAPH LOADING & SPATIAL INDEXING
       ---------------------------------------------------------------------- */
    setGraph(payload) {
      if (!payload || !Array.isArray(payload.nodes)) {
        return;
      }

      this.nodes = [];
      this.nodeMap.clear();
      this.spatialGrid.clear();
      this.ascNodesByName.clear();

      this.bounds = payload.bounds || { min_x: -14000, max_x: 14000, min_y: -14000, max_y: 14000 };
      this.classStarts = payload.class_starts || {};
      this.ascStarts = payload.asc_starts || {};
      this.ascCenters = payload.asc_centers || {};

      const rawNodes = payload.nodes;
      for (let i = 0; i < rawNodes.length; i++) {
        const row = rawNodes[i];
        let node;
        if (Array.isArray(row)) {
          node = {
            id: Number(row[0]),
            x: Number(row[1]) || 0,
            y: Number(row[2]) || 0,
            name: String(row[3] || ''),
            type: Number(row[4]) || 0,
            asc: String(row[5] || ''),
            stats: Array.isArray(row[6]) ? row[6] : [],
          };
        } else {
          node = {
            id: Number(row.id),
            x: Number(row.x) || 0,
            y: Number(row.y) || 0,
            name: String(row.name || ''),
            type: this._typeCodeFromString(row.type),
            asc: String(row.asc || row.ascendancyName || ''),
            stats: Array.isArray(row.stats) ? row.stats : [],
          };
        }

        if (!Number.isFinite(node.x) || !Number.isFinite(node.y)) {
          continue;
        }
        node.radius = NODE_RADIUS_WORLD[node.type] || 34;
        node._searchText = (node.name + ' ' + node.asc + ' ' + node.stats.join(' ')).toLowerCase();

        this.nodes.push(node);
        this.nodeMap.set(node.id, node);

        if (node.asc) {
          let list = this.ascNodesByName.get(node.asc);
          if (!list) {
            list = [];
            this.ascNodesByName.set(node.asc, list);
          }
          list.push(node);
        }

        // Spatial grid insert
        const gx = Math.floor(node.x / this.gridCellSize);
        const gy = Math.floor(node.y / this.gridCellSize);
        const key = gx + ',' + gy;
        let bucket = this.spatialGrid.get(key);
        if (!bucket) {
          bucket = [];
          this.spatialGrid.set(key, bucket);
        }
        bucket.push(node);
      }

      // Resolve edges with direct node references for 60 FPS zero-lookup draw loop
      this.edges = [];
      const rawEdges = Array.isArray(payload.edges) ? payload.edges : [];
      for (let i = 0; i < rawEdges.length; i++) {
        const e = rawEdges[i];
        let aId;
        let bId;
        let arc = null;

        if (Array.isArray(e)) {
          aId = Number(e[0]);
          bId = Number(e[1]);
          // Support optional curved arc tuple: [a, b, cx, cy, r, startAngle, endAngle, ccw]
          if (e.length >= 7 && Number.isFinite(Number(e[2])) && Number.isFinite(Number(e[4])) && Number(e[4]) > 0) {
            arc = {
              cx: Number(e[2]),
              cy: Number(e[3]),
              r: Number(e[4]),
              a1: Number(e[5]),
              a2: Number(e[6]),
              ccw: Boolean(e[7]),
            };
          }
        } else if (e && typeof e === 'object') {
          aId = Number(e.a != null ? e.a : e.from);
          bId = Number(e.b != null ? e.b : e.to);
          if (e.arc && Number.isFinite(Number(e.arc.r)) && Number(e.arc.r) > 0) {
            arc = {
              cx: Number(e.arc.cx),
              cy: Number(e.arc.cy),
              r: Number(e.arc.r),
              a1: Number(e.arc.a1 != null ? e.arc.a1 : e.arc.start),
              a2: Number(e.arc.a2 != null ? e.arc.a2 : e.arc.end),
              ccw: Boolean(e.arc.ccw),
            };
          } else if (Number.isFinite(Number(e.r)) && Number(e.r) > 0) {
            arc = {
              cx: Number(e.cx),
              cy: Number(e.cy),
              r: Number(e.r),
              a1: Number(e.a1),
              a2: Number(e.a2),
              ccw: Boolean(e.ccw),
            };
          }
        }

        const nA = this.nodeMap.get(aId);
        const nB = this.nodeMap.get(bId);
        if (!nA || !nB) {
          continue;
        }
        this.edges.push({
          a: nA,
          b: nB,
          isAsc: Boolean(nA.asc || nB.asc),
          arc: arc,
          minX: Math.min(nA.x, nB.x) - (arc ? arc.r : 0),
          maxX: Math.max(nA.x, nB.x) + (arc ? arc.r : 0),
          minY: Math.min(nA.y, nB.y) - (arc ? arc.r : 0),
          maxY: Math.max(nA.y, nB.y) + (arc ? arc.r : 0),
        });
      }

      // Optional separate arcs array if provided by backend
      if (Array.isArray(payload.arcs)) {
        for (let i = 0; i < payload.arcs.length; i++) {
          const a = payload.arcs[i];
          const nA = this.nodeMap.get(Number(a.a != null ? a.a : a[0]));
          const nB = this.nodeMap.get(Number(a.b != null ? a.b : a[1]));
          if (!nA || !nB) continue;
          const cx = Number(a.cx != null ? a.cx : a[2]);
          const cy = Number(a.cy != null ? a.cy : a[3]);
          const r = Number(a.r != null ? a.r : a[4]);
          const a1 = Number(a.a1 != null ? a.a1 : a[5]);
          const a2 = Number(a.a2 != null ? a.a2 : a[6]);
          const ccw = Boolean(a.ccw != null ? a.ccw : a[7]);
          if (Number.isFinite(r) && r > 0) {
            this.edges.push({
              a: nA,
              b: nB,
              isAsc: Boolean(nA.asc || nB.asc),
              arc: { cx, cy, r, a1, a2, ccw },
              minX: cx - r,
              maxX: cx + r,
              minY: cy - r,
              maxY: cy + r,
            });
          }
        }
      }

      if (this.searchQuery) {
        this.setSearchQuery(this.searchQuery);
      }

      this.requestRender();
    }

    _typeCodeFromString(typeVal) {
      if (typeof typeVal === 'number') return typeVal;
      const t = String(typeVal || '').toLowerCase();
      if (t === 'notable') return TYPE_NOTABLE;
      if (t === 'keystone') return TYPE_KEYSTONE;
      if (t === 'jewel') return TYPE_JEWEL;
      if (t === 'start' || t === 'class_start') return TYPE_CLASS_START;
      if (t === 'asc_start') return TYPE_ASC_START;
      return TYPE_SMALL;
    }

    /* ----------------------------------------------------------------------
       BUILD PROGRESSION & COMPARE STATES
       ---------------------------------------------------------------------- */
    setMilestoneState(cfg) {
      const c = cfg || {};
      this.mode = 'milestone';
      this.earlierSet = new Set((c.earlierIds || []).map(Number));
      this.newSet = new Set((c.newIds || []).map(Number));
      this.futureSet = new Set((c.futureIds || []).map(Number));
      this.extraSet = new Set();
      this.milestoneByNodeId = c.milestoneByNodeId instanceof Map ? c.milestoneByNodeId : new Map();
      this.activeClassStartId = c.classStartId != null ? Number(c.classStartId) : null;
      this.activeAscStartId = c.ascStartId != null ? Number(c.ascStartId) : null;
      this.activeAscName = String(c.ascName || '');
      this._refreshTooltipIfVisible();
      this.requestRender();
    }

    setCompareState(cfg) {
      const c = cfg || {};
      this.mode = 'compare';
      this.earlierSet = new Set((c.matchedIds || []).map(Number));
      this.newSet = new Set((c.nextIds || []).map(Number));
      this.futureSet = new Set((c.futureIds || []).map(Number));
      this.extraSet = new Set((c.extraIds || []).map(Number));
      this.milestoneByNodeId = c.milestoneByNodeId instanceof Map ? c.milestoneByNodeId : new Map();
      this.activeClassStartId = c.classStartId != null ? Number(c.classStartId) : null;
      this.activeAscStartId = c.ascStartId != null ? Number(c.ascStartId) : null;
      this.activeAscName = String(c.ascName || '');
      this._refreshTooltipIfVisible();
      this.requestRender();
    }

    setSearchQuery(query) {
      const q = String(query || '').trim().toLowerCase();
      this.searchQuery = q;
      this.searchMatches = [];
      this.searchMatchSet.clear();

      if (q.length >= 2) {
        const tokens = q.split(/\s+/).filter(Boolean);
        for (let i = 0; i < this.nodes.length; i++) {
          const n = this.nodes[i];
          let ok = true;
          for (let t = 0; t < tokens.length; t++) {
            if (n._searchText.indexOf(tokens[t]) === -1) {
              ok = false;
              break;
            }
          }
          if (ok) {
            this.searchMatches.push(n);
            this.searchMatchSet.add(n.id);
          }
        }
        // Sort notables/keystones first for better navigation UX
        this.searchMatches.sort((a, b) => {
          const prio = (tp) => (tp === TYPE_KEYSTONE ? 3 : tp === TYPE_NOTABLE ? 2 : tp === TYPE_JEWEL ? 1 : 0);
          return prio(b.type) - prio(a.type);
        });
      }

      this.requestRender();
      return { count: this.searchMatches.length, matches: this.searchMatches };
    }

    /* ----------------------------------------------------------------------
       CAMERA CONTROLS & SMOOTH FOCUS ANIMATIONS
       ---------------------------------------------------------------------- */
    focusBuild(animate) {
      const pts = [];
      const addIds = (setRef) => {
        setRef.forEach((id) => {
          const n = this.nodeMap.get(id);
          if (n && !n.asc) pts.push(n);
        });
      };
      addIds(this.earlierSet);
      addIds(this.newSet);
      addIds(this.futureSet);
      if (this.mode === 'compare') {
        addIds(this.extraSet);
      }

      if (pts.length === 0 && this.activeClassStartId != null) {
        const root = this.nodeMap.get(this.activeClassStartId);
        if (root) pts.push(root);
      }

      if (pts.length === 0) {
        this.focusFullTree(animate);
        return;
      }

      this._fitNodes(pts, 750, animate !== false);
    }

    focusAscendancy(ascName, animate) {
      const name = ascName || this.activeAscName;
      const ascNodes = name ? this.ascNodesByName.get(name) : null;
      if (ascNodes && ascNodes.length > 0) {
        this._fitNodes(ascNodes, 420, animate !== false, 0.24);
        return;
      }
      if (name && this.ascCenters && this.ascCenters[name]) {
        const c = this.ascCenters[name];
        this._setCameraTarget(Number(c.x), Number(c.y), 0.16, animate !== false);
        return;
      }
      if (this.activeAscStartId != null) {
        const n = this.nodeMap.get(this.activeAscStartId);
        if (n) {
          this._setCameraTarget(n.x, n.y, 0.16, animate !== false);
          return;
        }
      }
      this.focusBuild(animate);
    }

    focusFullTree(animate) {
      const b = this.bounds;
      const cx = (b.min_x + b.max_x) * 0.5;
      const cy = (b.min_y + b.max_y) * 0.5;
      const spanX = Math.max(2000, b.max_x - b.min_x + 1200);
      const spanY = Math.max(2000, b.max_y - b.min_y + 1200);
      const w = Math.max(320, this.width);
      const h = Math.max(240, this.height);
      const scale = clamp(Math.min(w / spanX, h / spanY) * 0.94, this.minScale, this.maxScale);
      this._setCameraTarget(cx, cy, scale, animate !== false);
    }

    focusNode(nodeId, animate) {
      const n = this.nodeMap.get(Number(nodeId));
      if (!n) return false;
      this.focusedHighlightId = n.id;
      this.focusedHighlightUntil = performance.now() + 2600;
      const targetScale = clamp(Math.max(this.cam.scale, 0.17), this.minScale, 0.26);
      this._setCameraTarget(n.x, n.y, targetScale, animate !== false);
      return true;
    }

    zoomBy(factor) {
      const targetScale = clamp(this.cam.scale * factor, this.minScale, this.maxScale);
      this._setCameraTarget(this.cam.x, this.cam.y, targetScale, true);
    }

    _fitNodes(nodeList, padWorld, animate, maxAutoScale) {
      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;
      for (let i = 0; i < nodeList.length; i++) {
        const n = nodeList[i];
        if (n.x < minX) minX = n.x;
        if (n.x > maxX) maxX = n.x;
        if (n.y < minY) minY = n.y;
        if (n.y > maxY) maxY = n.y;
      }
      const cx = (minX + maxX) * 0.5;
      const cy = (minY + maxY) * 0.5;
      const spanX = Math.max(1600, maxX - minX + padWorld * 2);
      const spanY = Math.max(1200, maxY - minY + padWorld * 2);
      const w = Math.max(320, this.width);
      const h = Math.max(240, this.height);
      const hi = maxAutoScale || 0.22;
      const scale = clamp(Math.min(w / spanX, h / spanY) * 0.92, this.minScale, hi);
      this._setCameraTarget(cx, cy, scale, animate);
    }

    _setCameraTarget(tx, ty, tscale, animate) {
      if (!animate) {
        this.tween = null;
        this.cam.x = tx;
        this.cam.y = ty;
        this.cam.scale = tscale;
        this.requestRender();
        return;
      }
      this.tween = {
        sx: this.cam.x,
        sy: this.cam.y,
        ss: this.cam.scale,
        tx,
        ty,
        ts: tscale,
        start: performance.now(),
        dur: 260,
      };
      this.requestRender();
    }

    /* ----------------------------------------------------------------------
       COORDINATE CONVERSION & O(1) HIT TESTING
       ---------------------------------------------------------------------- */
    screenToWorld(sx, sy) {
      return {
        x: (sx - this.width * 0.5) / this.cam.scale + this.cam.x,
        y: (sy - this.height * 0.5) / this.cam.scale + this.cam.y,
      };
    }

    worldToScreen(wx, wy) {
      return {
        x: (wx - this.cam.x) * this.cam.scale + this.width * 0.5,
        y: (wy - this.cam.y) * this.cam.scale + this.height * 0.5,
      };
    }

    _hitTest(sx, sy) {
      if (!this.nodes.length) return null;
      const w = this.screenToWorld(sx, sy);
      const minHitWorld = 13 / Math.max(this.cam.scale, 0.01);
      const searchRadius = Math.max(115, minHitWorld);
      const cellSpan = Math.ceil(searchRadius / this.gridCellSize);
      const gx0 = Math.floor(w.x / this.gridCellSize);
      const gy0 = Math.floor(w.y / this.gridCellSize);

      let best = null;
      let bestScore = Infinity;

      for (let dx = -cellSpan; dx <= cellSpan; dx++) {
        for (let dy = -cellSpan; dy <= cellSpan; dy++) {
          const bucket = this.spatialGrid.get((gx0 + dx) + ',' + (gy0 + dy));
          if (!bucket) continue;
          for (let i = 0; i < bucket.length; i++) {
            const n = bucket[i];
            const dist = Math.hypot(n.x - w.x, n.y - w.y);
            const hitR = Math.max(n.radius * 1.25, minHitWorld);
            if (dist <= hitR) {
              // Slightly prefer allocated / notable / keystone nodes when overlapping at low zoom
              let weight = dist;
              if (this.newSet.has(n.id) || this.earlierSet.has(n.id)) weight *= 0.72;
              if (n.type === TYPE_KEYSTONE || n.type === TYPE_NOTABLE) weight *= 0.85;
              if (weight < bestScore) {
                bestScore = weight;
                best = n;
              }
            }
          }
        }
      }
      return best;
    }

    /* ----------------------------------------------------------------------
       EVENTS & RESIZE
       ---------------------------------------------------------------------- */
    _bindEvents() {
      const c = this.canvas;

      this._onWheel = (e) => {
        e.preventDefault();
        this.tween = null;
        const rect = c.getBoundingClientRect();
        const sx = e.clientX - rect.left;
        const sy = e.clientY - rect.top;
        const before = this.screenToWorld(sx, sy);
        const zoomFactor = Math.pow(1.00145, -e.deltaY);
        const nextScale = clamp(this.cam.scale * zoomFactor, this.minScale, this.maxScale);
        this.cam.scale = nextScale;
        this.cam.x = before.x - (sx - this.width * 0.5) / nextScale;
        this.cam.y = before.y - (sy - this.height * 0.5) / nextScale;
        this.requestRender();
      };

      this._onPointerDown = (e) => {
        if (e.button !== 0) return;
        this.tween = null;
        this.isDragging = true;
        this.dragMoved = false;
        this.dragStartX = e.clientX;
        this.dragStartY = e.clientY;
        this.dragCamX = this.cam.x;
        this.dragCamY = this.cam.y;
        c.classList.add('dragging');
        if (c.setPointerCapture) {
          try { c.setPointerCapture(e.pointerId); } catch (_) {}
        }
      };

      this._onPointerMove = (e) => {
        const rect = c.getBoundingClientRect();
        this.mouseX = e.clientX - rect.left;
        this.mouseY = e.clientY - rect.top;

        if (this.isDragging) {
          const dx = e.clientX - this.dragStartX;
          const dy = e.clientY - this.dragStartY;
          if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
            this.dragMoved = true;
          }
          this.cam.x = this.dragCamX - dx / this.cam.scale;
          this.cam.y = this.dragCamY - dy / this.cam.scale;
          this._hideTooltip();
          this.requestRender();
          return;
        }

        const hit = this._hitTest(this.mouseX, this.mouseY);
        if (hit !== this.hoverNode) {
          this.hoverNode = hit;
          c.style.cursor = hit ? 'pointer' : 'grab';
          this.requestRender();
        }
        if (hit) {
          this._showTooltip(hit, this.mouseX, this.mouseY);
        } else {
          this._hideTooltip();
        }
      };

      this._onPointerUp = (e) => {
        if (!this.isDragging) return;
        this.isDragging = false;
        c.classList.remove('dragging');
        if (c.releasePointerCapture) {
          try { c.releasePointerCapture(e.pointerId); } catch (_) {}
        }
        if (!this.dragMoved && this.hoverNode && typeof this.opts.onNodeClick === 'function') {
          this.opts.onNodeClick(this.hoverNode);
        }
      };

      this._onPointerLeave = () => {
        if (!this.isDragging) {
          this.hoverNode = null;
          this._hideTooltip();
          this.requestRender();
        }
      };

      this._onDblClick = (e) => {
        const rect = c.getBoundingClientRect();
        const sx = e.clientX - rect.left;
        const sy = e.clientY - rect.top;
        const w = this.screenToWorld(sx, sy);
        const nextScale = this.cam.scale < 0.16 ? 0.20 : 0.055;
        this._setCameraTarget(w.x, w.y, nextScale, true);
      };

      this._onResize = () => this.resize();

      c.addEventListener('wheel', this._onWheel, { passive: false });
      c.addEventListener('pointerdown', this._onPointerDown);
      c.addEventListener('pointermove', this._onPointerMove);
      c.addEventListener('pointerup', this._onPointerUp);
      c.addEventListener('pointercancel', this._onPointerUp);
      c.addEventListener('pointerleave', this._onPointerLeave);
      c.addEventListener('dblclick', this._onDblClick);
      window.addEventListener('resize', this._onResize);

      if (typeof ResizeObserver !== 'undefined' && c.parentElement) {
        this._ro = new ResizeObserver(() => this.resize());
        this._ro.observe(c.parentElement);
      }
    }

    resize() {
      const parent = this.canvas.parentElement;
      if (!parent) return;
      const rect = parent.getBoundingClientRect();
      const w = Math.floor(rect.width);
      const h = Math.floor(rect.height);
      if (w <= 0 || h <= 0) return;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (w === this.width && h === this.height && dpr === this.dpr) return;

      this.width = w;
      this.height = h;
      this.dpr = dpr;
      this.canvas.width = Math.floor(w * dpr);
      this.canvas.height = Math.floor(h * dpr);
      this.requestRender();
    }

    /* ----------------------------------------------------------------------
       FLOATING TOOLTIP
       ---------------------------------------------------------------------- */
    _refreshTooltipIfVisible() {
      if (this.hoverNode && this.tooltip && !this.tooltip.classList.contains('hidden')) {
        this._showTooltip(this.hoverNode, this.mouseX, this.mouseY);
      }
    }

    _showTooltip(node, sx, sy) {
      if (!this.tooltip) return;
      const typeLbl = node.asc
        ? (node.type === TYPE_ASC_START ? 'Início ' + node.asc : node.asc)
        : (TYPE_LABEL_PT[node.type] || 'Passiva');

      let typeCls = 'tt-type';
      if (node.type === TYPE_KEYSTONE) typeCls += ' tt-type-keystone';
      else if (node.asc) typeCls += ' tt-type-asc';
      else if (node.type === TYPE_NOTABLE) typeCls += ' tt-type-notable';

      let statusHtml = '';
      if (this.mode === 'compare') {
        if (this.earlierSet.has(node.id)) {
          statusHtml = '<span class="tt-milestone tt-ms-emerald">✓ Já alocado no seu PoB2</span>';
        } else if (this.newSet.has(node.id)) {
          statusHtml = '<span class="tt-milestone tt-ms-gold">★ Falta alocar (Próximo passo)</span>';
        } else if (this.extraSet.has(node.id)) {
          statusHtml = '<span class="tt-milestone tt-ms-violet">⚠ Nó extra no seu PoB2 (fora do guia)</span>';
        } else if (this.futureSet.has(node.id)) {
          const lvl = this.milestoneByNodeId.get(node.id);
          statusHtml = '<span class="tt-milestone tt-ms-sky">⏳ Planejado' + (lvl ? ' (Lvl ' + lvl + ')' : ' no guia') + '</span>';
        }
      } else {
        const lvl = this.milestoneByNodeId.get(node.id);
        if (this.newSet.has(node.id)) {
          statusHtml = '<span class="tt-milestone tt-ms-gold">★ Alocar neste marco' + (lvl ? ' (Lvl ' + lvl + ')' : '') + '</span>';
        } else if (this.earlierSet.has(node.id)) {
          statusHtml = '<span class="tt-milestone tt-ms-emerald">✓ Alocado' + (lvl ? ' no Lvl ' + lvl : '') + '</span>';
        } else if (this.futureSet.has(node.id)) {
          statusHtml = '<span class="tt-milestone tt-ms-sky">⏳ Planejado' + (lvl ? ' para o Lvl ' + lvl : ' até Lvl 100') + '</span>';
        }
      }

      const statsHtml = node.stats && node.stats.length > 0
        ? '<ul class="tt-stats">' + node.stats.map((s) => '<li>' + escapeHtml(s) + '</li>').join('') + '</ul>'
        : '<div class="muted-xs" style="margin-top:4px;">Nó estrutural / de conexão</div>';

      this.tooltip.innerHTML =
        '<div class="tt-hdr">' +
          '<div class="tt-name">' + escapeHtml(node.name || ('Nó #' + node.id)) + '</div>' +
          '<span class="' + typeCls + '">' + escapeHtml(typeLbl) + '</span>' +
        '</div>' +
        statusHtml +
        statsHtml;

      this.tooltip.classList.remove('hidden');

      // Flip automatically so tooltip never clips off right/bottom edges
      const ttW = this.tooltip.offsetWidth || 260;
      const ttH = this.tooltip.offsetHeight || 120;
      let left = sx + 16;
      let top = sy + 16;
      if (left + ttW > this.width - 10) {
        left = Math.max(10, sx - ttW - 16);
      }
      if (top + ttH > this.height - 10) {
        top = Math.max(10, sy - ttH - 16);
      }
      this.tooltip.style.left = left + 'px';
      this.tooltip.style.top = top + 'px';
    }

    _hideTooltip() {
      if (this.tooltip) {
        this.tooltip.classList.add('hidden');
      }
    }

    /* ----------------------------------------------------------------------
       60 FPS SMART RENDER LOOP
       ---------------------------------------------------------------------- */
    requestRender() {
      this._needsDraw = true;
      if (this._rafId == null && !this._destroyed) {
        this._rafId = window.requestAnimationFrame((ts) => this._frame(ts));
      }
    }

    _shouldKeepAnimating(now) {
      if (this.width <= 0 || this.height <= 0) return false;
      if (this.tween) return true;
      if (this.focusedHighlightId != null && now < this.focusedHighlightUntil) return true;
      if (this.newSet.size > 0 || this.searchMatchSet.size > 0) {
        // Only pulse when canvas is actually visible in the DOM
        return this.canvas.offsetWidth > 0 && this.canvas.offsetHeight > 0;
      }
      return false;
    }

    _frame(now) {
      this._rafId = null;
      if (this._destroyed) return;

      if (this.tween) {
        const t = clamp((now - this.tween.start) / this.tween.dur, 0, 1);
        const ease = 1 - Math.pow(1 - t, 3);
        this.cam.x = this.tween.sx + (this.tween.tx - this.tween.sx) * ease;
        this.cam.y = this.tween.sy + (this.tween.ty - this.tween.sy) * ease;
        this.cam.scale = this.tween.ss + (this.tween.ts - this.tween.ss) * ease;
        if (t >= 1) {
          this.tween = null;
        }
        this._needsDraw = true;
      }

      if (this._needsDraw) {
        this._needsDraw = false;
        this._render(now);
      }

      if (this._shouldKeepAnimating(now)) {
        this._needsDraw = true;
        this._rafId = window.requestAnimationFrame((ts) => this._frame(ts));
      }
    }

    _render(now) {
      const ctx = this.ctx;
      const w = this.width;
      const h = this.height;
      if (!ctx || w <= 0 || h <= 0) return;

      const scale = this.cam.scale;
      const pulse = 0.5 + 0.5 * Math.sin(now * 0.0055);

      ctx.save();
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);

      // Deep obsidian backdrop
      ctx.fillStyle = '#070B14';
      ctx.fillRect(0, 0, w, h);

      // Subtle concentric cosmic rings in screen center for ARPG atmosphere
      const grad = ctx.createRadialGradient(w * 0.5, h * 0.5, 20, w * 0.5, h * 0.5, Math.max(w, h) * 0.65);
      grad.addColorStop(0, 'rgba(20, 32, 58, 0.38)');
      grad.addColorStop(1, 'rgba(7, 11, 20, 0)');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);

      // Camera transform: world -> screen
      ctx.translate(w * 0.5, h * 0.5);
      ctx.scale(scale, scale);
      ctx.translate(-this.cam.x, -this.cam.y);

      // Visible world frustum for fast culling
      const margin = 350 / Math.max(scale, 0.01);
      const visMinX = this.cam.x - (w * 0.5) / scale - margin;
      const visMaxX = this.cam.x + (w * 0.5) / scale + margin;
      const visMinY = this.cam.y - (h * 0.5) / scale - margin;
      const visMaxY = this.cam.y + (h * 0.5) / scale + margin;

      const invScale = 1 / scale;

      // 1. EDGES (batched by color tier for peak 60 FPS throughput!)
      const bgEdges = [];
      const ascBgEdges = [];
      const futureEdges = [];
      const earlierEdges = [];
      const newEdges = [];
      const extraEdges = [];

      const edges = this.edges;
      for (let i = 0; i < edges.length; i++) {
        const e = edges[i];
        if (e.maxX < visMinX || e.minX > visMaxX || e.maxY < visMinY || e.minY > visMaxY) {
          continue;
        }
        const idA = e.a.id;
        const idB = e.b.id;

        const aNew = this.newSet.has(idA);
        const bNew = this.newSet.has(idB);
        const aEar = this.earlierSet.has(idA);
        const bEar = this.earlierSet.has(idB);
        const aExt = this.extraSet.has(idA);
        const bExt = this.extraSet.has(idB);
        const aFut = this.futureSet.has(idA);
        const bFut = this.futureSet.has(idB);

        if ((aNew && (bNew || bEar)) || (bNew && (aNew || aEar))) {
          newEdges.push(e);
        } else if (aEar && bEar) {
          earlierEdges.push(e);
        } else if ((aExt && (bExt || bEar)) || (bExt && (aExt || aEar))) {
          extraEdges.push(e);
        } else if ((aFut || aNew || aEar) && (bFut || bNew || bEar)) {
          futureEdges.push(e);
        } else if (e.isAsc) {
          ascBgEdges.push(e);
        } else {
          bgEdges.push(e);
        }
      }

      this._strokeEdgeBatch(ctx, bgEdges, COLORS.edgeBg, Math.max(14, 1.0 * invScale));
      this._strokeEdgeBatch(ctx, ascBgEdges, COLORS.edgeAscBg, Math.max(14, 1.0 * invScale));
      this._strokeEdgeBatch(ctx, futureEdges, COLORS.edgeFuture, Math.max(22, 1.8 * invScale));
      this._strokeEdgeBatch(ctx, extraEdges, COLORS.edgeExtra, Math.max(26, 2.2 * invScale));
      this._strokeEdgeBatch(ctx, earlierEdges, COLORS.edgeEarlier, Math.max(30, 2.6 * invScale));
      this._strokeEdgeBatch(ctx, newEdges, COLORS.edgeNew, Math.max(36, 3.2 * invScale));

      // 2. NODES (Layer 1: Unallocated background, Layer 2: Future, Layer 3: Active/Compare/Search)
      const activeNodes = [];
      const searchNodes = [];
      const nodes = this.nodes;
      const strokeBase = Math.max(8, 1.15 * invScale);

      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        if (n.x < visMinX || n.x > visMaxX || n.y < visMinY || n.y > visMaxY) {
          continue;
        }
        const isMatch = this.searchMatchSet.has(n.id);
        if (isMatch) searchNodes.push(n);

        if (
          this.newSet.has(n.id) ||
          this.earlierSet.has(n.id) ||
          this.futureSet.has(n.id) ||
          this.extraSet.has(n.id) ||
          n === this.hoverNode
        ) {
          activeNodes.push(n);
          continue;
        }

        // Fast background node draw
        const r = Math.max(n.radius, 1.6 * invScale);
        ctx.fillStyle = n.asc
          ? COLORS.nodeAscBgFill
          : (n.type === TYPE_KEYSTONE ? COLORS.nodeKeystoneBgFill : (n.type === TYPE_NOTABLE ? COLORS.nodeNotableBgFill : COLORS.nodeBgFill));
        ctx.strokeStyle = n.asc
          ? COLORS.nodeAscBgStroke
          : (n.type === TYPE_KEYSTONE ? COLORS.nodeKeystoneBgStroke : (n.type === TYPE_NOTABLE ? COLORS.nodeNotableBgStroke : COLORS.nodeBgStroke));
        ctx.lineWidth = strokeBase;
        this._drawNodeShape(ctx, n.x, n.y, r, n.type);
        ctx.fill();
        if (scale >= 0.028 || n.type !== TYPE_SMALL) {
          ctx.stroke();
        }
      }

      // Layer 2 & 3: Highlighted Build / Compare Nodes
      for (let i = 0; i < activeNodes.length; i++) {
        const n = activeNodes[i];
        const isNew = this.newSet.has(n.id);
        const isEar = this.earlierSet.has(n.id);
        const isExt = this.extraSet.has(n.id);
        const isFut = this.futureSet.has(n.id);
        const isHover = n === this.hoverNode;

        const minScreenR = isNew ? 4.8 : (isEar || isExt ? 3.8 : 2.8);
        const r = Math.max(n.radius * (isHover ? 1.18 : 1.0), minScreenR * invScale);

        // Pulsing outer halo for NEW milestone nodes / Compare next points
        if (isNew) {
          const haloR = r * (1.42 + 0.34 * pulse);
          ctx.beginPath();
          ctx.arc(n.x, n.y, haloR, 0, Math.PI * 2);
          ctx.fillStyle = 'rgba(245, 158, 11, ' + (0.14 + 0.16 * pulse).toFixed(3) + ')';
          ctx.fill();
          ctx.strokeStyle = 'rgba(253, 224, 71, ' + (0.45 + 0.45 * pulse).toFixed(3) + ')';
          ctx.lineWidth = Math.max(12, 1.8 * invScale);
          ctx.stroke();
        }

        if (isNew) {
          ctx.fillStyle = COLORS.goldFill;
          ctx.strokeStyle = COLORS.goldBright;
          ctx.lineWidth = Math.max(16, 2.3 * invScale);
        } else if (isEar) {
          ctx.fillStyle = COLORS.emeraldFill;
          ctx.strokeStyle = COLORS.emeraldBright;
          ctx.lineWidth = Math.max(14, 2.0 * invScale);
        } else if (isExt) {
          ctx.fillStyle = COLORS.violetFill;
          ctx.strokeStyle = COLORS.violetBright;
          ctx.lineWidth = Math.max(14, 2.0 * invScale);
        } else if (isFut) {
          ctx.fillStyle = COLORS.futureFill;
          ctx.strokeStyle = COLORS.future;
          ctx.lineWidth = Math.max(11, 1.4 * invScale);
        } else {
          ctx.fillStyle = COLORS.nodeNotableBgFill;
          ctx.strokeStyle = '#F8FAFC';
          ctx.lineWidth = Math.max(14, 2.0 * invScale);
        }

        this._drawNodeShape(ctx, n.x, n.y, r, n.type);
        ctx.fill();
        ctx.stroke();

        // Inner bright core dot for allocated nodes
        if (isNew || isEar || isExt) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, r * 0.42, 0, Math.PI * 2);
          ctx.fillStyle = isNew ? COLORS.goldBright : (isEar ? COLORS.emerald : COLORS.violetBright);
          ctx.fill();
        }
      }

      // Layer 4: Cyan Search Match Reticles (always clearly visible at any zoom!)
      for (let i = 0; i < searchNodes.length; i++) {
        const n = searchNodes[i];
        const ringR = Math.max(n.radius * 1.45, (8.5 + 2.5 * pulse) * invScale);
        ctx.beginPath();
        ctx.arc(n.x, n.y, ringR, 0, Math.PI * 2);
        ctx.strokeStyle = COLORS.cyan;
        ctx.lineWidth = Math.max(16, 2.4 * invScale);
        ctx.stroke();
      }

      // Temporary focus-node beacon (when user clicks a notable in the side panel)
      if (this.focusedHighlightId != null && now < this.focusedHighlightUntil) {
        const fn = this.nodeMap.get(this.focusedHighlightId);
        if (fn) {
          const ringR = Math.max(fn.radius * (1.7 + 0.55 * pulse), 14 * invScale);
          ctx.beginPath();
          ctx.arc(fn.x, fn.y, ringR, 0, Math.PI * 2);
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = Math.max(18, 2.8 * invScale);
          ctx.stroke();
        }
      }

      // Layer 5: Crisp Labels on Zoomed-In Keystones / Notables in Build
      if (scale >= 0.088) {
        const fontPx = Math.round(clamp(11.5 * invScale, 56, 150));
        ctx.font = '700 ' + fontPx + 'px Inter, Segoe UI, system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';

        for (let i = 0; i < activeNodes.length; i++) {
          const n = activeNodes[i];
          if (n.type !== TYPE_KEYSTONE && n.type !== TYPE_NOTABLE && n.type !== TYPE_CLASS_START) {
            continue;
          }
          if (!n.name) continue;
          const ly = n.y + n.radius + 26;
          ctx.fillStyle = 'rgba(7, 11, 20, 0.85)';
          const tw = ctx.measureText(n.name).width;
          ctx.fillRect(n.x - tw * 0.5 - 24, ly - 8, tw + 48, fontPx + 18);
          ctx.fillStyle = this.newSet.has(n.id) ? '#FDE047' : (this.earlierSet.has(n.id) ? '#A7F3D0' : '#BAE6FD');
          ctx.fillText(n.name, n.x, ly);
        }
      }

      ctx.restore();
    }

    _strokeEdgeBatch(ctx, edgeList, color, lineWidth) {
      if (!edgeList.length) return;
      ctx.beginPath();
      for (let i = 0; i < edgeList.length; i++) {
        const e = edgeList[i];
        if (e.arc) {
          const a = e.arc;
          const sx = a.cx + Math.cos(a.a1) * a.r;
          const sy = a.cy + Math.sin(a.a1) * a.r;
          ctx.moveTo(sx, sy);
          ctx.arc(a.cx, a.cy, a.r, a.a1, a.a2, a.ccw);
        } else {
          ctx.moveTo(e.a.x, e.a.y);
          ctx.lineTo(e.b.x, e.b.y);
        }
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = lineWidth;
      ctx.lineCap = 'round';
      ctx.stroke();
    }

    _drawNodeShape(ctx, x, y, r, type) {
      ctx.beginPath();
      if (type === TYPE_JEWEL || type === TYPE_ASC_START) {
        // Diamond socket / ascendancy crest
        ctx.moveTo(x, y - r * 1.15);
        ctx.lineTo(x + r * 1.15, y);
        ctx.lineTo(x, y + r * 1.15);
        ctx.lineTo(x - r * 1.15, y);
        ctx.closePath();
      } else if (type === TYPE_KEYSTONE) {
        // Octagon keystone crest
        const sides = 8;
        for (let i = 0; i < sides; i++) {
          const ang = (Math.PI * 2 * i) / sides + Math.PI / 8;
          const px = x + Math.cos(ang) * r * 1.08;
          const py = y + Math.sin(ang) * r * 1.08;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.closePath();
      } else if (type === TYPE_CLASS_START) {
        // Hexagon class origin
        const sides = 6;
        for (let i = 0; i < sides; i++) {
          const ang = (Math.PI * 2 * i) / sides - Math.PI / 6;
          const px = x + Math.cos(ang) * r * 1.08;
          const py = y + Math.sin(ang) * r * 1.08;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.closePath();
      } else {
        ctx.arc(x, y, r, 0, Math.PI * 2);
      }
    }

    destroy() {
      this._destroyed = true;
      if (this._rafId != null) {
        window.cancelAnimationFrame(this._rafId);
        this._rafId = null;
      }
      if (this._ro) {
        this._ro.disconnect();
      }
      const c = this.canvas;
      c.removeEventListener('wheel', this._onWheel);
      c.removeEventListener('pointerdown', this._onPointerDown);
      c.removeEventListener('pointermove', this._onPointerMove);
      c.removeEventListener('pointerup', this._onPointerUp);
      c.removeEventListener('pointercancel', this._onPointerUp);
      c.removeEventListener('pointerleave', this._onPointerLeave);
      c.removeEventListener('dblclick', this._onDblClick);
      window.removeEventListener('resize', this._onResize);
    }
  }

  global.PassiveTreeCanvas = PassiveTreeCanvas;
})(window);
