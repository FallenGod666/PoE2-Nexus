/* ==========================================================================
   PoE 2 Farm Hub — Ultra-Fast 9x9 Vaal Temple Interactive Widget (60FPS)
   Exposes: window.TempleWidget = { mount(containerEl, options), unmount() }
   ========================================================================== */

(function () {
  'use strict';

  const GRID_SIZE = 9;

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  let activeInstance = null;

  class TempleWidgetController {
    constructor(containerEl, options) {
      this.container = containerEl;
      this.compact = Boolean(options && options.compact);
      this.onToast = (options && typeof options.onToast === 'function') ? options.onToast : null;

      this.state = null;
      this.catalogMap = new Map();
      this.cellEls = new Array(GRID_SIZE * GRID_SIZE);

      this.tool = 'interact'; // 'interact' | 'architect' | 'lock' | 'erase' | 'paint'
      this.paintRoomId = 'spymaster';
      this.showBlueprint = true;
      this.busy = false;
      this.destroyed = false;

      this._buildSkeleton();
      this._fetchState();
    }

    notify(msg, type) {
      if (this.onToast) {
        this.onToast(msg, type);
      }
    }

    _buildSkeleton() {
      const compactClass = this.compact ? ' is-compact' : '';
      const popoutBtnHtml = this.compact
        ? `<button type="button" class="btn btn-sm btn-ghost" data-vt-action="reload" title="Sincronizar estado atual">🔄 Sync</button>`
        : `<button type="button" class="btn btn-sm btn-violet" data-vt-action="popout" title="Abrir janela compacta flutuante para 2º monitor">📌 Abrir Mini-Guia Pop-Out</button>`;

      this.container.innerHTML = `
        <div class="vt-root${compactClass}">
          <!-- Toolbar: Mode Toggle, Presets, Blueprint, Pop-Out -->
          <div class="vt-toolbar">
            <div class="vt-mode-group" role="group" aria-label="Modo de estratégia do Templo">
              <button type="button" class="vt-mode-btn" data-vt-mode="fast_route">🎯 Rota Rápida (Architect → Atziri)</button>
              <button type="button" class="vt-mode-btn" data-vt-mode="endgame_snake">💰 Farm Endgame (Snake T3)</button>
            </div>
            <div class="vt-preset-group">
              <button type="button" class="btn btn-sm btn-ghost" data-vt-action="toggle_bp">👁️ Blueprint: ON</button>
              <button type="button" class="btn btn-sm btn-ghost" data-vt-action="reset">🗑️ Limpo</button>
              <button type="button" class="btn btn-sm btn-ghost" data-vt-action="example_fast">⚡ Ex. Rota Rápida</button>
              <button type="button" class="btn btn-sm btn-ghost" data-vt-action="example_snake">🐍 Ex. Cobra T3</button>
              ${popoutBtnHtml}
            </div>
          </div>

          <!-- Status Metrics Strip -->
          <div class="vt-status-strip" data-vt-ref="status"></div>

          <!-- Warnings Banner -->
          <div class="vt-warnings hidden" data-vt-ref="warnings"></div>

          <!-- Main Responsive 2-Column Layout -->
          <div class="vt-layout">
            <!-- Left: Tools + 9x9 Grid -->
            <div class="vt-board-panel">
              <div class="vt-tools-bar" role="group" aria-label="Ferramentas do tabuleiro">
                <button type="button" class="vt-tool-btn active" data-vt-tool="interact">✨ Interagir/Aplicar</button>
                <button type="button" class="vt-tool-btn" data-vt-tool="architect">🏛️ Mover Architect</button>
                <button type="button" class="vt-tool-btn" data-vt-tool="lock">🔒 Travar</button>
                <button type="button" class="vt-tool-btn" data-vt-tool="erase">🧹 Apagar</button>
                <button type="button" class="vt-tool-btn" data-vt-tool="paint">🎨 Pintar Sala</button>
              </div>

              <div class="vt-grid-shell">
                <div class="vt-grid-10x10" data-vt-ref="grid" role="grid" aria-label="Tabuleiro 9 por 9 do Vaal Temple"></div>
              </div>

              <div class="vt-cell-info-bar" data-vt-ref="cellInfo">
                <span>Passe o mouse ou clique em uma célula. <strong>Botão direito</strong> = Travar 🔒 | <strong>Shift+Clique</strong> = Apagar.</span>
              </div>

              <div class="vt-legend">
                <span>★ #1/#2/#3 = Melhor jogada</span>
                <span>⚡ = Energizada</span>
                <span>🔒 = Travada (Medallion)</span>
                <span>⚠️ Borda vermelha = Loop / Caixa 2×2</span>
              </div>
            </div>

            <!-- Right: Top 3 Recs, Hand Picker / Paint Catalog, Lock Medallions -->
            <div class="vt-side-col">
              <!-- Top 3 Recommendations -->
              <div class="vt-card">
                <div class="vt-card-title">
                  <span>⭐ Top 3 Recomendações do Solver</span>
                  <span class="pill pill-muted" data-vt-ref="recCount">0 jogadas</span>
                </div>
                <div class="vt-recs-list" data-vt-ref="recs"></div>
              </div>

              <!-- 16-Room Hand Picker & Paint Selector -->
              <div class="vt-card">
                <div class="vt-card-title">
                  <span data-vt-ref="handTitle">🃏 Salas na Mão (Console)</span>
                  <button type="button" class="btn btn-sm btn-ghost" data-vt-action="clear_hand">Limpar Mão</button>
                </div>
                <div class="vt-hand-slots" data-vt-ref="handSlots"></div>
                <div style="font-size:0.74rem;color:var(--text-muted);margin-bottom:6px;" data-vt-ref="catalogHint">
                  Clique em uma sala abaixo para adicionar à Mão (máx. 6). No modo <strong>🎨 Pintar Sala</strong>, escolhe o pincel.
                </div>
                <div class="vt-catalog-grid" data-vt-ref="catalog"></div>
              </div>

              <!-- Lock Medallion Targets -->
              <div class="vt-card">
                <div class="vt-card-title">
                  <span>🔒 Alvos para Lock Medallion</span>
                  <span class="pill pill-muted" data-vt-ref="lockCount">0</span>
                </div>
                <div class="vt-locks-list" data-vt-ref="locks"></div>
              </div>
            </div>
          </div>
        </div>
      `;

      this.refs = {
        root: this.container.querySelector('.vt-root'),
        status: this.container.querySelector('[data-vt-ref="status"]'),
        warnings: this.container.querySelector('[data-vt-ref="warnings"]'),
        grid: this.container.querySelector('[data-vt-ref="grid"]'),
        cellInfo: this.container.querySelector('[data-vt-ref="cellInfo"]'),
        recs: this.container.querySelector('[data-vt-ref="recs"]'),
        recCount: this.container.querySelector('[data-vt-ref="recCount"]'),
        handTitle: this.container.querySelector('[data-vt-ref="handTitle"]'),
        handSlots: this.container.querySelector('[data-vt-ref="handSlots"]'),
        catalogHint: this.container.querySelector('[data-vt-ref="catalogHint"]'),
        catalog: this.container.querySelector('[data-vt-ref="catalog"]'),
        locks: this.container.querySelector('[data-vt-ref="locks"]'),
        lockCount: this.container.querySelector('[data-vt-ref="lockCount"]'),
        bpBtn: this.container.querySelector('[data-vt-action="toggle_bp"]')
      };

      this._buildGridDomOnce();
      this._bindEvents();
    }

    _buildGridDomOnce() {
      const frag = document.createDocumentFragment();

      const corner = document.createElement('div');
      corner.className = 'vt-axis-corner';
      corner.textContent = 'L\\C';
      frag.appendChild(corner);

      for (let c = 0; c < GRID_SIZE; c++) {
        const colHead = document.createElement('div');
        colHead.className = 'vt-axis-col';
        colHead.textContent = `C${c + 1}`;
        frag.appendChild(colHead);
      }

      for (let r = 0; r < GRID_SIZE; r++) {
        const rowHead = document.createElement('div');
        rowHead.className = 'vt-axis-row';
        rowHead.textContent = `L${r + 1}`;
        frag.appendChild(rowHead);

        for (let c = 0; c < GRID_SIZE; c++) {
          const cell = document.createElement('button');
          cell.type = 'button';
          cell.className = 'vt-cell is-empty';
          cell.dataset.r = String(r);
          cell.dataset.c = String(c);
          cell.setAttribute('aria-label', `L${r + 1}C${c + 1}`);
          frag.appendChild(cell);
          this.cellEls[r * GRID_SIZE + c] = cell;
        }
      }

      this.refs.grid.innerHTML = '';
      this.refs.grid.appendChild(frag);
    }

    _bindEvents() {
      this._onClick = (e) => {
        const modeBtn = e.target.closest('[data-vt-mode]');
        if (modeBtn) {
          this._sendAction({ action: 'set_mode', mode: modeBtn.dataset.vtMode });
          return;
        }

        const toolBtn = e.target.closest('[data-vt-tool]');
        if (toolBtn) {
          this._setTool(toolBtn.dataset.vtTool);
          return;
        }

        const actBtn = e.target.closest('[data-vt-action]');
        if (actBtn) {
          const act = actBtn.dataset.vtAction;
          if (act === 'toggle_bp') {
            this.showBlueprint = !this.showBlueprint;
            this.refs.bpBtn.textContent = `👁️ Blueprint: ${this.showBlueprint ? 'ON' : 'OFF'}`;
            this._renderGridFast();
          } else if (act === 'reset') {
            this._sendAction({ action: 'reset' });
          } else if (act === 'example_fast') {
            this._sendAction({ action: 'example_fast' });
          } else if (act === 'example_snake') {
            this._sendAction({ action: 'example_snake' });
          } else if (act === 'clear_hand') {
            this._sendAction({ action: 'set_hand', hand: [] });
          } else if (act === 'reload') {
            this._fetchState();
          } else if (act === 'popout') {
            window.open(
              '/?popout=temple',
              'VaalMiniGuide',
              'width=430,height=560,resizable=yes,scrollbars=yes'
            );
          }
          return;
        }

        const applyRecBtn = e.target.closest('[data-vt-apply-rec]');
        if (applyRecBtn) {
          const rank = parseInt(applyRecBtn.dataset.vtApplyRec, 10);
          if (!Number.isNaN(rank)) {
            this._sendAction({ action: 'apply_rec', rank });
          }
          return;
        }

        const lockTargetBtn = e.target.closest('[data-vt-lock-rc]');
        if (lockTargetBtn) {
          const parts = lockTargetBtn.dataset.vtLockRc.split(',');
          const r = parseInt(parts[0], 10);
          const c = parseInt(parts[1], 10);
          if (!Number.isNaN(r) && !Number.isNaN(c)) {
            this._sendAction({ action: 'toggle_lock', r, c });
          }
          return;
        }

        const handRemoveBtn = e.target.closest('[data-vt-hand-idx]');
        if (handRemoveBtn && this.state) {
          const idx = parseInt(handRemoveBtn.dataset.vtHandIdx, 10);
          const nextHand = (this.state.hand || []).slice();
          if (idx >= 0 && idx < nextHand.length) {
            nextHand.splice(idx, 1);
            this._sendAction({ action: 'set_hand', hand: nextHand });
          }
          return;
        }

        const catalogBtn = e.target.closest('[data-vt-room-id]');
        if (catalogBtn && this.state) {
          const rid = catalogBtn.dataset.vtRoomId;
          if (this.tool === 'paint') {
            this.paintRoomId = rid;
            this._renderCatalog();
            this._updateInfoBar(`Pincel selecionado: ${this._roomName(rid)}. Clique no tabuleiro para pintar.`);
          } else {
            const currentHand = (this.state.hand || []).slice();
            if (currentHand.length >= 6) {
              this.notify('Mão cheia (máx. 6 salas). Clique em uma sala na mão para remover.', 'err');
              return;
            }
            currentHand.push(rid);
            this._sendAction({ action: 'set_hand', hand: currentHand });
          }
          return;
        }

        const cellEl = e.target.closest('.vt-cell');
        if (cellEl) {
          const r = parseInt(cellEl.dataset.r, 10);
          const c = parseInt(cellEl.dataset.c, 10);
          this._handleCellClick(r, c, e);
        }
      };

      this._onContextMenu = (e) => {
        const cellEl = e.target.closest('.vt-cell');
        if (!cellEl) return;
        e.preventDefault();
        const r = parseInt(cellEl.dataset.r, 10);
        const c = parseInt(cellEl.dataset.c, 10);
        this._sendAction({ action: 'toggle_lock', r, c });
      };

      this._onMouseOver = (e) => {
        const cellEl = e.target.closest('.vt-cell');
        if (!cellEl || !this.state) return;
        const r = parseInt(cellEl.dataset.r, 10);
        const c = parseInt(cellEl.dataset.c, 10);
        this._showCellInspection(r, c);
      };

      this.container.addEventListener('click', this._onClick);
      this.container.addEventListener('contextmenu', this._onContextMenu);
      this.container.addEventListener('mouseover', this._onMouseOver);
    }

    _setTool(nextTool) {
      this.tool = nextTool;
      const buttons = this.container.querySelectorAll('[data-vt-tool]');
      buttons.forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.vtTool === nextTool);
      });
      if (this.refs.catalogHint) {
        if (nextTool === 'paint') {
          this.refs.catalogHint.innerHTML =
            `Modo <strong>🎨 Pintar Sala</strong> ativo — clique em uma sala abaixo para escolher o pincel (atual: <strong>${esc(this._roomName(this.paintRoomId))}</strong>).`;
        } else {
          this.refs.catalogHint.innerHTML =
            'Clique em uma sala abaixo para adicionar à Mão (máx. 6). No modo <strong>🎨 Pintar Sala</strong>, escolhe o pincel.';
        }
      }
      this._renderCatalog();
    }

    _handleCellClick(r, c, event) {
      if (!this.state) return;
      if (event.shiftKey) {
        this._sendAction({ action: 'remove_tile', r, c });
        return;
      }

      if (this.tool === 'erase') {
        this._sendAction({ action: 'remove_tile', r, c });
        return;
      }
      if (this.tool === 'lock') {
        this._sendAction({ action: 'toggle_lock', r, c });
        return;
      }
      if (this.tool === 'architect') {
        this._sendAction({ action: 'set_tile', r, c, room_id: 'architect' });
        return;
      }
      if (this.tool === 'paint') {
        this._sendAction({ action: 'set_tile', r, c, room_id: this.paintRoomId });
        return;
      }

      // 'interact' mode: if cell matches a Top 3 recommendation, apply it directly!
      const recs = this.state.recommendations || [];
      const matchingRec = recs.find((rec) => rec.r === r && rec.c === c);
      if (matchingRec) {
        this._sendAction({ action: 'apply_rec', rank: matchingRec.rank });
        return;
      }

      // If cell is empty and hand has at least 1 room, place the first room in hand cleanly
      const cells = (this.state.analysis && this.state.analysis.cells) || {};
      const key = `${r},${c}`;
      if (!cells[key]) {
        const hand = this.state.hand || [];
        const roomToPlace = hand.length > 0 ? hand[0] : this.paintRoomId;
        this._sendAction({ action: 'set_tile', r, c, room_id: roomToPlace });
      } else {
        this._showCellInspection(r, c);
      }
    }

    async _fetchState() {
      try {
        const res = await fetch('/api/temple/state', { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (this.destroyed) return;
        this._applyState(data);
      } catch (err) {
        if (this.destroyed) return;
        this._updateInfoBar(`Erro ao carregar Vaal Temple: ${err.message}`);
      }
    }

    async _sendAction(payload) {
      if (this.busy) return;
      this.busy = true;
      try {
        const res = await fetch('/api/temple/action', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok || data.ok === false) {
          this.notify(`Ação bloqueada: ${data.error || res.status}`, 'err');
          return;
        }
        if (this.destroyed) return;
        this._applyState(data);
      } catch (err) {
        this.notify(`Erro de rede no Templo: ${err.message}`, 'err');
      } finally {
        this.busy = false;
      }
    }

    _applyState(data) {
      this.state = data;
      this.catalogMap.clear();
      (data.rooms_catalog || []).forEach((room) => {
        this.catalogMap.set(room.id, room);
      });

      this._renderModeButtons();
      this._renderStatusStrip();
      this._renderWarnings();
      this._renderGridFast();
      this._renderRecommendations();
      this._renderHand();
      this._renderCatalog();
      this._renderLocks();
    }

    _roomSpec(roomId) {
      return this.catalogMap.get(roomId) || {
        id: roomId,
        name: roomId,
        short_name: String(roomId || '').toUpperCase().slice(0, 9),
        icon: '⬜',
        color: '#1E293B',
        border_color: '#64748B',
        is_placeable_in_hand: true
      };
    }

    _roomName(roomId) {
      return this._roomSpec(roomId).name;
    }

    _renderModeButtons() {
      const mode = this.state.mode || 'endgame_snake';
      const btns = this.container.querySelectorAll('[data-vt-mode]');
      btns.forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.vtMode === mode);
      });
    }

    _renderStatusStrip() {
      const a = this.state.analysis || {};
      const archCls = a.architect_connected ? 'ok' : '';
      const archText = a.architect_connected
        ? '🏛️ Architect: Conectado'
        : `🏛️ Architect: dist ${a.architect_distance != null ? a.architect_distance : '?'}`;

      const atzCls = a.atziri_unlocked ? 'ok' : '';
      const atzText = a.atziri_unlocked
        ? '👑 Atziri: LIBERADA'
        : `👑 Atziri: dist ${a.atziri_distance != null ? a.atziri_distance : '?'}`;

      const loopWarn = (a.loop_count || 0) > 0 || (a.box_2x2_count || 0) > 0;

      this.refs.status.innerHTML = `
        <span class="vt-stat-pill ${archCls}">${esc(archText)}</span>
        <span class="vt-stat-pill ${atzCls}">${esc(atzText)}</span>
        <span class="vt-stat-pill gold">⭐ Salas T3: <strong class="mono">${a.t3_count || 0}</strong></span>
        <span class="vt-stat-pill">🧩 Salas: <strong class="mono">${a.total_rooms || 0}</strong></span>
        <span class="vt-stat-pill">🏆 Score: <strong class="mono">${a.total_score || 0}</strong></span>
        <span class="vt-stat-pill ${loopWarn ? 'warn' : 'ok'}">
          ${loopWarn ? '⚠️' : '✅'} Loops: ${a.loop_count || 0} | 2×2: ${a.box_2x2_count || 0}
        </span>
      `;
    }

    _renderWarnings() {
      const warnings = (this.state.analysis && this.state.analysis.warnings) || [];
      if (!warnings.length) {
        this.refs.warnings.classList.add('hidden');
        this.refs.warnings.innerHTML = '';
        return;
      }
      this.refs.warnings.classList.remove('hidden');
      this.refs.warnings.innerHTML = warnings
        .map((w) => `<div class="vt-warning-item">⚠️ ${esc(w)}</div>`)
        .join('');
    }

    _renderGridFast() {
      if (!this.state) return;
      const cells = (this.state.analysis && this.state.analysis.cells) || {};

      // O(1) lookup maps for recommendations & blueprint ghosts
      const recMap = new Map();
      (this.state.recommendations || []).forEach((rec) => {
        const key = `${rec.r},${rec.c}`;
        if (!recMap.has(key)) recMap.set(key, rec);
      });

      const bpMap = new Map();
      if (this.showBlueprint) {
        (this.state.blueprint || []).forEach((step) => {
          bpMap.set(`${step.r},${step.c}`, step);
        });
      }

      for (let r = 0; r < GRID_SIZE; r++) {
        for (let c = 0; c < GRID_SIZE; c++) {
          const el = this.cellEls[r * GRID_SIZE + c];
          const key = `${r},${c}`;
          const cell = cells[key];
          const rec = recMap.get(key);
          const bp = bpMap.get(key);

          // Reset inline style
          el.style.backgroundColor = '';
          el.style.borderColor = '';

          if (cell) {
            const spec = this._roomSpec(cell.room_id);
            const classes = ['vt-cell', 'has-room'];
            if (!cell.connected) classes.push('is-disconnected');
            if (cell.in_loop || cell.in_box_2x2) classes.push('is-danger');
            el.className = classes.join(' ');
            el.style.backgroundColor = spec.color || '#1E293B';
            el.style.borderColor = (cell.in_loop || cell.in_box_2x2) ? '#EF4444' : (spec.border_color || '#64748B');

            const tier = cell.tier || 1;
            const showTier = !spec.is_special && cell.room_id !== 'path';
            const tierHtml = showTier
              ? `<span class="vt-cell-tier t${tier}">T${tier}</span>`
              : '';

            let badges = '';
            if (cell.powered) badges += '<span title="Energizada">⚡</span>';
            if (cell.locked) badges += '<span title="Travada com Medallion">🔒</span>';
            if (cell.in_loop || cell.in_box_2x2) badges += '<span title="Loop ou Caixa 2x2!">⚠️</span>';
            const badgesHtml = badges ? `<span class="vt-cell-badges">${badges}</span>` : '';

            el.innerHTML = `
              ${tierHtml}
              ${badgesHtml}
              <span class="vt-cell-icon">${esc(spec.icon)}</span>
              <span class="vt-cell-name">${esc(spec.short_name)}</span>
            `;
            el.title = `${cell.coord_label || `L${r + 1}C${c + 1}`} — ${cell.display_name || spec.name} (T${tier})`;
          } else if (rec) {
            const spec = this._roomSpec(rec.room_id);
            const rankCls = rec.rank === 1 ? 'is-rec-1' : (rec.rank === 2 ? 'is-rec-2' : 'is-rec-3');
            el.className = `vt-cell ${rankCls}`;
            el.innerHTML = `
              <span class="vt-cell-icon">${esc(spec.icon)}</span>
              <span class="vt-cell-name">${esc(spec.short_name)}</span>
              <span class="vt-cell-rec-tag">★ #${rec.rank}</span>
            `;
            el.title = `Recomendação #${rec.rank}: ${spec.name} em ${rec.coord_label} (Score ${rec.score})`;
          } else if (bp) {
            const spec = this._roomSpec(bp.room_id);
            el.className = 'vt-cell is-blueprint';
            el.innerHTML = `
              <span class="vt-bp-step">#${bp.step_num}</span>
              <span class="vt-cell-icon" style="opacity:0.55">${esc(spec.icon)}</span>
              <span class="vt-cell-name" style="opacity:0.65">${esc(spec.short_name)}</span>
            `;
            el.title = `Blueprint Passo ${bp.step_num}: ${spec.name} (${bp.note || ''})`;
          } else {
            el.className = 'vt-cell is-empty';
            el.innerHTML = '';
            el.title = `L${r + 1}C${c + 1} (Vazio)`;
          }
        }
      }
    }

    _showCellInspection(r, c) {
      if (!this.state) return;
      const cells = (this.state.analysis && this.state.analysis.cells) || {};
      const key = `${r},${c}`;
      const cell = cells[key];
      const coord = `L${r + 1}C${c + 1}`;

      if (cell) {
        const spec = this._roomSpec(cell.room_id);
        const conv = cell.conversion_name ? ` • ✨ Converte: <strong>${esc(cell.conversion_name)}</strong>` : '';
        const risk = cell.destab_risk && cell.destab_risk !== 'safe'
          ? ` • Risco: <strong>${esc(cell.destab_risk)}</strong>`
          : '';
        const flags = [
          cell.powered ? '⚡ Energizada' : '',
          cell.locked ? '🔒 Travada' : '',
          cell.in_loop ? '⚠️ EM LOOP' : '',
          cell.in_box_2x2 ? '⚠️ CAIXA 2×2' : ''
        ].filter(Boolean).join(' · ');

        this.refs.cellInfo.innerHTML = `
          <span>
            <strong class="mono" style="color:var(--gold-bright)">${esc(cell.coord_label || coord)}</strong>
            ${esc(spec.icon)} <strong>${esc(cell.display_name || spec.name)}</strong> (T${cell.tier || 1})${conv}${risk}
          </span>
          <span style="color:var(--text-muted)">${esc(flags || 'Conectada')}</span>
        `;
        return;
      }

      const rec = (this.state.recommendations || []).find((x) => x.r === r && x.c === c);
      if (rec) {
        const spec = this._roomSpec(rec.room_id);
        this.refs.cellInfo.innerHTML = `
          <span>
            <strong style="color:var(--gold-bright)">★ #${rec.rank} (${esc(rec.coord_label)})</strong>:
            ${esc(spec.icon)} <strong>${esc(spec.name)}</strong> → T${rec.resulting_tier || 1} (Score ${rec.score})
          </span>
          <span style="color:#6EE7B7">Clique para aplicar agora!</span>
        `;
        return;
      }

      const bp = (this.state.blueprint || []).find((x) => x.r === r && x.c === c);
      if (bp && this.showBlueprint) {
        const spec = this._roomSpec(bp.room_id);
        this.refs.cellInfo.innerHTML = `
          <span>
            <strong class="mono">${esc(bp.coord_label || coord)}</strong> —
            Blueprint #${bp.step_num}: ${esc(spec.icon)} <strong>${esc(spec.name)}</strong>
          </span>
          <span style="color:var(--text-muted)">${esc(bp.note || '')}</span>
        `;
        return;
      }

      this._updateInfoBar(`${coord} (Vazio) — Clique para posicionar ou Botão Direito em sala existente para Travar 🔒.`);
    }

    _updateInfoBar(text) {
      if (this.refs.cellInfo) {
        this.refs.cellInfo.innerHTML = `<span>${esc(text)}</span>`;
      }
    }

    _renderRecommendations() {
      const recs = this.state.recommendations || [];
      this.refs.recCount.textContent = `${recs.length} jogada${recs.length === 1 ? '' : 's'}`;

      if (!recs.length) {
        this.refs.recs.innerHTML = `
          <div style="font-size:0.8rem;color:var(--text-muted);padding:8px 4px;">
            Adicione salas na <strong>Mão (Console)</strong> abaixo para o Solver calcular as 3 melhores posições sem loops.
          </div>
        `;
        return;
      }

      this.refs.recs.innerHTML = recs.slice(0, 3).map((rec) => {
        const spec = this._roomSpec(rec.room_id);
        const reasonsHtml = (rec.reasons || []).slice(0, 3).map((r) => `<li>${esc(r)}</li>`).join('');
        const warnParts = [];
        if (rec.creates_loop) warnParts.push('⚠️ Cria Loop');
        if (rec.creates_box) warnParts.push('⚠️ Cria Caixa 2×2');
        (rec.warnings || []).forEach((w) => warnParts.push(w));
        const warnHtml = warnParts.length
          ? `<div class="vt-rec-warn">${esc(warnParts.join(' • '))}</div>`
          : '';
        const convBadge = rec.conversion_name
          ? `<span class="temple-badge">✨ ${esc(rec.conversion_name)}</span>`
          : '';

        return `
          <div class="vt-rec-card rec-${rec.rank}">
            <div style="min-width:0;flex:1">
              <div class="vt-rec-head">
                <span>#${rec.rank}</span>
                <span>${esc(spec.icon)} ${esc(spec.name)}</span>
                <span class="vt-rec-coord">${esc(rec.coord_label)}</span>
                <span class="pill pill-muted">T${rec.resulting_tier || 1} • ${rec.score} pts</span>
                ${convBadge}
              </div>
              ${reasonsHtml ? `<ul class="vt-rec-reasons">${reasonsHtml}</ul>` : ''}
              ${warnHtml}
            </div>
            <button type="button" class="btn btn-sm btn-emerald" data-vt-apply-rec="${rec.rank}">✓ Aplicar</button>
          </div>
        `;
      }).join('');
    }

    _renderHand() {
      const hand = this.state.hand || [];
      this.refs.handTitle.textContent = `🃏 Salas na Mão (${hand.length}/6)`;

      if (!hand.length) {
        this.refs.handSlots.innerHTML = `<span style="font-size:0.76rem;color:var(--text-muted);padding:2px 4px;">Mão vazia — clique nas salas abaixo para montar sua mão do console.</span>`;
        return;
      }

      this.refs.handSlots.innerHTML = hand.map((rid, idx) => {
        const spec = this._roomSpec(rid);
        return `
          <button type="button" class="vt-hand-chip" data-vt-hand-idx="${idx}" title="Clique para remover da mão">
            <span>${esc(spec.icon)}</span>
            <span>${esc(spec.name)}</span>
            <span style="opacity:0.65">✕</span>
          </button>
        `;
      }).join('');
    }

    _renderCatalog() {
      const catalog = (this.state.rooms_catalog || []).filter((r) => r.is_placeable_in_hand);
      this.refs.catalog.innerHTML = catalog.map((room) => {
        const isPaintSelected = this.tool === 'paint' && this.paintRoomId === room.id;
        return `
          <button
            type="button"
            class="vt-room-btn${isPaintSelected ? ' paint-selected' : ''}"
            data-vt-room-id="${esc(room.id)}"
            title="${esc(room.name)} — ${esc(room.description || '')}"
          >
            <span>${esc(room.icon)}</span>
            <span>${esc(room.name)}</span>
          </button>
        `;
      }).join('');
    }

    _renderLocks() {
      const locks = (this.state.analysis && this.state.analysis.recommended_locks) || [];
      this.refs.lockCount.textContent = String(locks.length);

      if (!locks.length) {
        this.refs.locks.innerHTML = `<div style="font-size:0.78rem;color:var(--text-muted);">Nenhum alvo urgente de Lock Medallion no momento.</div>`;
        return;
      }

      this.refs.locks.innerHTML = locks.slice(0, 6).map((item) => `
        <div class="vt-lock-row">
          <div>
            <strong class="mono" style="color:var(--gold-bright)">${esc(item.coord_label || `L${item.r + 1}C${item.c + 1}`)}</strong>
            <span style="color:var(--text-secondary)"> — ${esc(item.reason || 'Sala crítica')}</span>
          </div>
          <button type="button" class="btn btn-sm btn-gold" data-vt-lock-rc="${item.r},${item.c}">🔒 Travar</button>
        </div>
      `).join('');
    }

    destroy() {
      this.destroyed = true;
      if (this._onClick) this.container.removeEventListener('click', this._onClick);
      if (this._onContextMenu) this.container.removeEventListener('contextmenu', this._onContextMenu);
      if (this._onMouseOver) this.container.removeEventListener('mouseover', this._onMouseOver);
      this.container.innerHTML = '';
    }
  }

  window.TempleWidget = {
    mount(containerEl, options) {
      if (activeInstance) {
        activeInstance.destroy();
        activeInstance = null;
      }
      if (!containerEl) return null;
      activeInstance = new TempleWidgetController(containerEl, options || {});
      return activeInstance;
    },
    unmount() {
      if (activeInstance) {
        activeInstance.destroy();
        activeInstance = null;
      }
    }
  };
})();
