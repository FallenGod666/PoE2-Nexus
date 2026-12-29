/* ==========================================================================
   PoE 2 Farm Hub — Main SPA Router, Home Hub, Deep-Dive Tabs & Calculator
   Zero external dependencies, 60fps smooth scrolling, strict schema alignment
   ========================================================================== */

(function () {
  'use strict';

  const state = {
    hub: null,
    mechanics: [],
    checklists: {},
    profile: 'default',
    profileViews: {},
    restoredInitialProfile: false,
    divineToChaos: 100,
    league: 'PoE 2',
    economySource: 'baseline',
    economyUpdatedAt: '',
    budgetFilter: 'all',
    searchQuery: '',
    currentView: 'hub', // 'hub' | 'detail'
    activeMechanicId: null,
    activeMechanic: null,
    activeTab: 'resumo',
    calcOverrides: {} // per mechanic_id
  };

  const dom = {};

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtNum(val, decimals) {
    const n = Number(val);
    if (!Number.isFinite(n)) return '0';
    return n.toFixed(decimals == null ? 1 : decimals);
  }

  function formatUpdatedTime(iso) {
    if (!iso) return '--';
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return String(iso).slice(11, 16) || '--';
      const hh = String(d.getHours()).padStart(2, '0');
      const mm = String(d.getMinutes()).padStart(2, '0');
      return `${hh}:${mm}`;
    } catch (_) {
      return '--';
    }
  }

  function budgetBadgeHtml(tier, label) {
    const t = tier === 'low' ? 'low' : (tier === 'high' ? 'high' : 'mid');
    const dot = t === 'low' ? '🟢' : (t === 'high' ? '🔴' : '🟡');
    const text = label || (t === 'low' ? 'Baixo Investimento' : (t === 'high' ? 'Endgame Juiced' : 'Médio Investimento'));
    return `<span class="budget-pill budget-${t}">${dot} ${esc(text)}</span>`;
  }

  function pipsHtml(rating, fillClass) {
    const r = Math.max(0, Math.min(5, parseInt(rating, 10) || 0));
    let out = '<div class="pips-row">';
    for (let i = 1; i <= 5; i++) {
      out += `<span class="pip${i <= r ? ' ' + fillClass : ''}"></span>`;
    }
    out += '</div>';
    return out;
  }

  function formatDropPrice(drop) {
    if (!drop) return '--';
    if (drop.live_divine != null && Number.isFinite(Number(drop.live_divine))) {
      const d = Number(drop.live_divine);
      if (d >= 0.5) return `${d.toFixed(d >= 10 ? 1 : 2)} Div`;
      if (drop.live_chaos != null && Number.isFinite(Number(drop.live_chaos))) {
        return `${Math.round(Number(drop.live_chaos))}c`;
      }
    }
    if (drop.live_chaos != null && Number.isFinite(Number(drop.live_chaos))) {
      return `${Math.round(Number(drop.live_chaos))}c`;
    }
    return drop.estimated_price_text || '--';
  }

  function showToast(message, variant) {
    if (!dom.toastRoot) return;
    const el = document.createElement('div');
    el.className = `toast${variant === 'ok' ? ' toast-ok' : (variant === 'err' ? ' toast-err' : '')}`;
    el.textContent = message;
    dom.toastRoot.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transition = 'opacity 0.2s ease';
      setTimeout(() => el.remove(), 220);
    }, 2800);
  }

  function setStatusBanner(message, isError) {
    if (!dom.globalStatus) return;
    if (!message) {
      dom.globalStatus.classList.add('hidden');
      dom.globalStatus.innerHTML = '';
      return;
    }
    dom.globalStatus.className = `status-banner${isError ? ' error' : ''}`;
    dom.globalStatus.innerHTML = `
      <span>${esc(message)}</span>
      <button type="button" class="btn btn-sm btn-ghost" id="btn-retry-load">Tentar Novamente</button>
    `;
    const retryBtn = dom.globalStatus.querySelector('#btn-retry-load');
    if (retryBtn) {
      retryBtn.addEventListener('click', () => loadHub(true));
    }
  }

  /* ========================================================================
     BOOTSTRAP & POP-OUT MODE
     ======================================================================== */
  function cacheDom() {
    dom.topBar = document.getElementById('top-bar');
    dom.btnLogoHome = document.getElementById('btn-logo-home');
    dom.leagueName = document.getElementById('league-name');
    dom.divineRate = document.getElementById('divine-rate');
    dom.badgeUpdated = document.getElementById('badge-updated');
    dom.globalSearch = document.getElementById('global-search');
    dom.btnClearSearch = document.getElementById('btn-clear-search');
    dom.btnRefreshEcon = document.getElementById('btn-refresh-econ');
    dom.globalStatus = document.getElementById('global-status');

    dom.viewHub = document.getElementById('view-hub');
    dom.heroSpotlight = document.getElementById('hero-spotlight');
    dom.budgetFilters = document.getElementById('budget-filters');
    dom.mechanicsGrid = document.getElementById('mechanics-grid');
    dom.emptySearchState = document.getElementById('empty-search-state');
    dom.btnResetFilters = document.getElementById('btn-reset-filters');

    dom.viewDetail = document.getElementById('view-detail');
    dom.btnBackHub = document.getElementById('btn-back-hub');
    dom.detailIcon = document.getElementById('detail-icon');
    dom.detailName = document.getElementById('detail-name');
    dom.detailSubtitle = document.getElementById('detail-subtitle');
    dom.detailDivPill = document.getElementById('detail-div-pill');
    dom.detailBudgetPill = document.getElementById('detail-budget-pill');
    dom.mechanicSwitcher = document.getElementById('mechanic-switcher');
    dom.detailTabs = document.getElementById('detail-tabs');
    dom.detailContent = document.getElementById('detail-content');

    dom.viewPopout = document.getElementById('view-popout');
    dom.popoutTempleHost = document.getElementById('popout-temple-host');
    dom.toastRoot = document.getElementById('toast-root');
  }

  function initPopoutMode() {
    document.body.classList.add('popout-mode');
    document.title = 'Vaal Temple 9x9 — Mini-Guia Pop-Out';
    dom.viewHub.classList.add('hidden');
    dom.viewDetail.classList.add('hidden');
    dom.viewPopout.classList.remove('hidden');

    if (window.TempleWidget && typeof window.TempleWidget.mount === 'function') {
      window.TempleWidget.mount(dom.popoutTempleHost, {
        compact: true,
        onToast: showToast
      });
    } else {
      dom.popoutTempleHost.innerHTML = '<div class="panel-card">Erro ao inicializar Vaal Temple Widget.</div>';
    }
  }

  function bindGlobalEvents() {
    dom.btnLogoHome.addEventListener('click', () => navigateToHub(true, true));
    dom.btnBackHub.addEventListener('click', () => navigateToHub(true, true));

    dom.btnRefreshEcon.addEventListener('click', () => refreshEconomy());

    dom.globalSearch.addEventListener('input', (e) => {
      state.searchQuery = (e.target.value || '').trim();
      dom.btnClearSearch.classList.toggle('hidden', !state.searchQuery);
      if (state.currentView !== 'hub' && state.searchQuery) {
        navigateToHub(false);
      }
      renderMechanicsGrid();
    });

    dom.btnClearSearch.addEventListener('click', () => {
      state.searchQuery = '';
      dom.globalSearch.value = '';
      dom.btnClearSearch.classList.add('hidden');
      renderMechanicsGrid();
      dom.globalSearch.focus();
    });

    dom.btnResetFilters.addEventListener('click', () => {
      state.searchQuery = '';
      state.budgetFilter = 'all';
      dom.globalSearch.value = '';
      dom.btnClearSearch.classList.add('hidden');
      syncFilterButtons();
      renderMechanicsGrid();
    });

    dom.budgetFilters.addEventListener('click', (e) => {
      const btn = e.target.closest('.filter-pill');
      if (!btn) return;
      state.budgetFilter = btn.dataset.budget || 'all';
      syncFilterButtons();
      renderMechanicsGrid();
      persistProfileView({ budget_filter: state.budgetFilter });
    });

    dom.mechanicSwitcher.addEventListener('change', (e) => {
      const id = e.target.value;
      if (id) openMechanic(id, 'resumo');
    });

    window.addEventListener('hashchange', () => applyRouteFromHash());
  }

  /* ========================================================================
     API DATA LAYER
     ======================================================================== */
  async function loadHub(silentToast) {
    try {
      const res = await fetch('/api/hub', { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.hub = data;
      state.mechanics = Array.isArray(data.mechanics) ? data.mechanics : [];
      state.divineToChaos = Number(data.divine_to_chaos) || 100;
      state.league = data.league || 'PoE 2';
      state.economySource = data.economy_source || 'baseline';
      state.economyUpdatedAt = data.economy_updated_at || '';
      state.checklists = (data.user_progress && data.user_progress.checklists) || {};
      state.profileViews = (data.user_progress && data.user_progress.profile_views) || {};

      setStatusBanner('');
      renderTopBar();
      renderFilterCounts();
      populateMechanicSwitcher();
      renderHeroSpotlight();

      // Auto-restore this profile's last selected farm & tab on first load
      if (!state.restoredInitialProfile) {
        state.restoredInitialProfile = true;
        const savedView = state.profileViews[state.profile];
        if (savedView && savedView.budget_filter) {
          state.budgetFilter = savedView.budget_filter;
          syncFilterButtons();
        }
        const curHash = window.location.hash || '';
        const hasExplicitHash = /^#\/mechanic\//.test(curHash);
        if (!hasExplicitHash && savedView && savedView.mechanic_id) {
          const exists = state.mechanics.some((m) => m.id === savedView.mechanic_id);
          if (exists) {
            renderMechanicsGrid();
            openMechanic(savedView.mechanic_id, savedView.tab || 'resumo', true, false);
            return;
          }
        }
      }

      renderMechanicsGrid();
      applyRouteFromHash();
      if (silentToast === false) {
        showToast('Dados atualizados!', 'ok');
      }
    } catch (err) {
      setStatusBanner(`Não foi possível conectar ao servidor local (${err.message}).`, true);
    }
  }

  async function refreshEconomy() {
    const btn = dom.btnRefreshEcon;
    btn.disabled = true;
    btn.classList.add('is-loading');
    try {
      const res = await fetch('/api/economy/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}'
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);

      // Reload hub so every mechanic Div/h and drop table gets fresh live pricing
      await loadHub(true);
      if (state.currentView === 'detail' && state.activeMechanicId) {
        await fetchMechanicDetail(state.activeMechanicId, true);
      }

      const src = data.economy_source || state.economySource;
      showToast(`Preços atualizados (${src}) — 1 Div = ${fmtNum(data.divine_to_chaos, 1)}c`, 'ok');
    } catch (err) {
      showToast(`Falha ao atualizar preços: ${err.message}`, 'err');
    } finally {
      btn.disabled = false;
      btn.classList.remove('is-loading');
    }
  }

  async function fetchMechanicDetail(id, preserveTab) {
    const cached = state.mechanics.find((m) => m.id === id);
    if (cached) {
      state.activeMechanic = cached;
      renderDetailHeader();
      renderDetailTabs();
      renderActiveTabContent();
    }

    try {
      const res = await fetch(`/api/mechanic/${encodeURIComponent(id)}`, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const fresh = await res.json();
      state.activeMechanic = fresh;
      if (fresh.checklist_state) {
        state.checklists[id] = fresh.checklist_state;
      }
      if (fresh.divine_to_chaos) {
        state.divineToChaos = Number(fresh.divine_to_chaos);
      }
      if (!preserveTab && state.activeTab === 'temple' && !fresh.has_temple_widget) {
        state.activeTab = 'resumo';
      }
      renderDetailHeader();
      renderDetailTabs();
      renderActiveTabContent();
    } catch (err) {
      if (!cached) {
        showToast(`Mecânica não encontrada: ${id}`, 'err');
        navigateToHub();
      }
    }
  }

  async function toggleChecklistItem(mechanicId, itemId, checked) {
    if (!state.checklists[mechanicId]) state.checklists[mechanicId] = {};
    state.checklists[mechanicId][itemId] = checked;
    updateChecklistProgressUi(mechanicId);

    try {
      const res = await fetch('/api/progress/checklist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mechanic_id: mechanicId, item_id: itemId, checked })
      });
      const data = await res.json();
      if (res.ok && data.checklist_state) {
        state.checklists[mechanicId] = data.checklist_state;
        updateChecklistProgressUi(mechanicId);
      }
    } catch (_) {
      showToast('Aviso: não foi possível salvar o checklist agora.', 'err');
    }
  }

  function persistProfileView(patch) {
    const payload = Object.assign({ profile: state.profile || 'default' }, patch || {});
    if (!state.profileViews[payload.profile]) {
      state.profileViews[payload.profile] = { mechanic_id: '', tab: 'resumo', budget_filter: state.budgetFilter };
    }
    if ('last_mechanic' in payload) state.profileViews[payload.profile].mechanic_id = payload.last_mechanic;
    if ('last_tab' in payload) state.profileViews[payload.profile].tab = payload.last_tab;
    if ('budget_filter' in payload) state.profileViews[payload.profile].budget_filter = payload.budget_filter;

    fetch('/api/progress/prefs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).catch(() => {});
  }

  /* ========================================================================
     ROUTING
     ======================================================================== */
  function navigateToHub(updateHash, persistClear) {
    unmountTempleIfNeeded();
    state.currentView = 'hub';
    state.activeMechanicId = null;
    dom.viewDetail.classList.add('hidden');
    dom.viewHub.classList.remove('hidden');
    if (updateHash !== false && window.location.hash !== '#/' && window.location.hash !== '') {
      window.location.hash = '#/';
    }
    if (persistClear) {
      persistProfileView({ last_mechanic: '', last_tab: 'resumo' });
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function openMechanic(id, tab, updateHash, shouldPersist) {
    const mech = state.mechanics.find((m) => m.id === id);
    const validTab = tab || 'resumo';
    if (state.activeTab === 'temple' && validTab !== 'temple') {
      unmountTempleIfNeeded();
    }

    state.currentView = 'detail';
    state.activeMechanicId = id;
    state.activeTab = (validTab === 'temple' && mech && !mech.has_temple_widget) ? 'resumo' : validTab;

    dom.viewHub.classList.add('hidden');
    dom.viewDetail.classList.remove('hidden');

    if (updateHash !== false) {
      const targetHash = `#/mechanic/${encodeURIComponent(id)}/${encodeURIComponent(state.activeTab)}`;
      if (window.location.hash !== targetHash) {
        window.location.hash = targetHash;
      }
    }

    if (shouldPersist !== false) {
      persistProfileView({ last_mechanic: id, last_tab: state.activeTab });
    }

    fetchMechanicDetail(id, true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function applyRouteFromHash() {
    const hash = window.location.hash || '#/';
    const match = hash.match(/^#\/mechanic\/([^/]+)(?:\/([^/]+))?$/);
    if (match) {
      const id = decodeURIComponent(match[1]);
      const tab = match[2] ? decodeURIComponent(match[2]) : 'resumo';
      const exists = state.mechanics.some((m) => m.id === id);
      if (exists) {
        if (state.currentView !== 'detail' || state.activeMechanicId !== id || state.activeTab !== tab) {
          openMechanic(id, tab, false);
        }
        return;
      }
    }
    if (state.currentView !== 'hub') {
      navigateToHub(false);
    }
  }

  function unmountTempleIfNeeded() {
    if (window.TempleWidget && typeof window.TempleWidget.unmount === 'function') {
      window.TempleWidget.unmount();
    }
  }

  /* ========================================================================
     HOME HUB RENDERERS
     ======================================================================== */
  function renderTopBar() {
    const profTag = state.profile && state.profile.toLowerCase() !== 'default'
      ? ` • Perfil: ${state.profile}`
      : '';
    dom.leagueName.textContent = `${state.league}${profTag}`;
    dom.divineRate.textContent = `1 Div = ${fmtNum(state.divineToChaos, 1)}c`;
    const timeStr = formatUpdatedTime(state.economyUpdatedAt);
    dom.badgeUpdated.textContent = `Atualizado: ${timeStr} (${state.economySource})`;
  }

  function renderFilterCounts() {
    const counts = { all: state.mechanics.length, low: 0, mid: 0, high: 0 };
    state.mechanics.forEach((m) => {
      if (m.budget_tier === 'low') counts.low++;
      else if (m.budget_tier === 'high') counts.high++;
      else counts.mid++;
    });
    const elAll = document.getElementById('count-all');
    const elLow = document.getElementById('count-low');
    const elMid = document.getElementById('count-mid');
    const elHigh = document.getElementById('count-high');
    if (elAll) elAll.textContent = String(counts.all);
    if (elLow) elLow.textContent = String(counts.low);
    if (elMid) elMid.textContent = String(counts.mid);
    if (elHigh) elHigh.textContent = String(counts.high);
  }

  function syncFilterButtons() {
    const pills = dom.budgetFilters.querySelectorAll('.filter-pill');
    pills.forEach((p) => {
      const active = p.dataset.budget === state.budgetFilter;
      p.classList.toggle('active', active);
      p.setAttribute('aria-selected', active ? 'true' : 'false');
    });
  }

  function populateMechanicSwitcher() {
    dom.mechanicSwitcher.innerHTML = state.mechanics.map((m, idx) => `
      <option value="${esc(m.id)}">#${idx + 1} ${esc(m.icon)} ${esc(m.name)} (${fmtNum(m.live_div_per_hour, 1)} Div/h)</option>
    `).join('');
  }

  function renderHeroSpotlight() {
    const top = state.mechanics[0];
    if (!top) {
      dom.heroSpotlight.innerHTML = '';
      return;
    }
    const topDrops = (top.valuable_drops || []).slice(0, 3);
    const dropsHtml = topDrops.map((d) => `
      <span class="hero-drop-chip">
        <span class="hero-drop-name">${esc(d.item_name)}</span>
        <span class="hero-drop-price">${esc(formatDropPrice(d))}</span>
      </span>
    `).join('');

    dom.heroSpotlight.innerHTML = `
      <div class="hero-top-row">
        <span class="hero-kicker">🔥 #1 MECÂNICA MAIS LUCRATIVA AGORA</span>
        <span class="pill pill-muted">Baseado em preços ao vivo (${esc(state.economySource)})</span>
      </div>
      <div class="hero-grid">
        <div>
          <div class="hero-title-row">
            <span class="hero-icon">${esc(top.icon)}</span>
            <div>
              <h2 class="hero-title">${esc(top.name)}</h2>
              <div class="hero-subtitle">${esc(top.subtitle)}</div>
            </div>
          </div>
          <p class="hero-why">${esc(top.why_profitable_pt)}</p>
          <div class="hero-drops-row">${dropsHtml}</div>
        </div>
        <div class="hero-cta-box">
          <div class="hero-div-display">
            <span class="hero-div-big">${fmtNum(top.live_div_per_hour, 1)} Div/h</span>
            <span class="hero-div-range">Faixa: ${fmtNum(top.div_per_hour_min, 1)}–${fmtNum(top.div_per_hour_max, 1)} Div/h</span>
          </div>
          <div class="hero-meta-pills">
            ${budgetBadgeHtml(top.budget_tier, top.budget_label)}
            <span class="category-tag">${esc(top.category_tag)}</span>
            <span class="category-tag">Invest. 10 mapas: ${fmtNum(top.investment_per_10_maps_div, 1)} Div</span>
          </div>
          <button type="button" class="btn btn-gold hero-cta-btn" data-open-mech="${esc(top.id)}">
            🚀 Abrir Guia Completo
          </button>
        </div>
      </div>
    `;

    const ctaBtn = dom.heroSpotlight.querySelector('[data-open-mech]');
    if (ctaBtn) {
      ctaBtn.addEventListener('click', () => openMechanic(top.id, 'resumo'));
    }
  }

  function matchesSearch(mech, query) {
    if (!query) return true;
    const q = query.toLowerCase();
    const parts = [
      mech.name,
      mech.subtitle,
      mech.category_tag,
      mech.why_profitable_pt,
      mech.budget_label,
      mech.build_profile && mech.build_profile.ideal_builds_pt
    ];
    (mech.unlock_bosses || []).forEach((b) => parts.push(b.boss_name, b.how_to_find));
    (mech.valuable_drops || []).forEach((d) => parts.push(d.item_name, d.category, d.drop_source_pt));
    (mech.atlas_main_tree || []).forEach((n) => parts.push(n.node_name));
    (mech.atlas_mechanic_tree || []).forEach((n) => parts.push(n.node_name));
    return parts.some((p) => p && String(p).toLowerCase().includes(q));
  }

  function renderMechanicsGrid() {
    const filtered = state.mechanics
      .map((mech, idx) => ({ mech, globalRank: idx + 1 }))
      .filter(({ mech }) => {
        if (state.budgetFilter !== 'all' && mech.budget_tier !== state.budgetFilter) return false;
        return matchesSearch(mech, state.searchQuery);
      });

    if (!filtered.length) {
      dom.mechanicsGrid.innerHTML = '';
      dom.emptySearchState.classList.remove('hidden');
      return;
    }
    dom.emptySearchState.classList.add('hidden');

    dom.mechanicsGrid.innerHTML = filtered.map(({ mech, globalRank }) => {
      const medalCls = globalRank === 1 ? 'r1' : (globalRank === 2 ? 'r2' : (globalRank === 3 ? 'r3' : ''));
      const bp = mech.build_profile || {};
      const topDrops = (mech.valuable_drops || []).slice(0, 2);
      const templeBadge = mech.has_temple_widget
        ? '<span class="temple-badge">🏛️ Planejador 9×9 Incluso</span>'
        : '';

      const dropsHtml = topDrops.map((d) => `
        <div class="card-drop-row">
          <span class="card-drop-name">💎 ${esc(d.item_name)}</span>
          <span class="card-drop-price">${esc(formatDropPrice(d))}</span>
        </div>
      `).join('');

      return `
        <article class="mech-card${globalRank === 1 ? ' rank-1' : ''}" data-card-mech="${esc(mech.id)}" tabindex="0" role="button" aria-label="Abrir guia ${esc(mech.name)}">
          <div class="mech-card-header">
            <div class="mech-title-block">
              <span class="rank-medal ${medalCls}">#${globalRank}</span>
              <span class="mech-icon">${esc(mech.icon)}</span>
              <div style="min-width:0">
                <h3 class="mech-name">${esc(mech.name)}</h3>
                <div class="mech-subtitle">${esc(mech.subtitle)}</div>
              </div>
            </div>
            <div class="div-box">
              <div class="div-pill">${fmtNum(mech.live_div_per_hour, 1)} Div/h</div>
              <div class="div-range">${fmtNum(mech.div_per_hour_min, 1)}–${fmtNum(mech.div_per_hour_max, 1)} Div/h</div>
            </div>
          </div>

          <div class="mech-tags-row">
            ${budgetBadgeHtml(mech.budget_tier, mech.budget_label)}
            <span class="category-tag">${esc(mech.category_tag)}</span>
            ${templeBadge}
          </div>

          <div class="build-bars" aria-label="Perfil de build recomendado">
            <div class="build-bar-item">
              <div class="build-bar-label"><span>Clear</span><span>${bp.clear_rating || 3}/5</span></div>
              ${pipsHtml(bp.clear_rating, 'filled-clear')}
            </div>
            <div class="build-bar-item">
              <div class="build-bar-label"><span>Boss</span><span>${bp.boss_rating || 3}/5</span></div>
              ${pipsHtml(bp.boss_rating, 'filled-boss')}
            </div>
            <div class="build-bar-item">
              <div class="build-bar-label"><span>Tank</span><span>${bp.tank_rating || 3}/5</span></div>
              ${pipsHtml(bp.tank_rating, 'filled-tank')}
            </div>
          </div>

          <div class="card-drops">${dropsHtml}</div>

          <div class="mech-card-footer">
            <span class="invest-mini">10 mapas: <strong>${fmtNum(mech.investment_per_10_maps_div, 1)} Div</strong></span>
            <button type="button" class="btn btn-sm ${globalRank === 1 ? 'btn-gold' : ''}" data-open-guide="${esc(mech.id)}">
              Abrir Guia Mastigado →
            </button>
          </div>
        </article>
      `;
    }).join('');

    dom.mechanicsGrid.querySelectorAll('.mech-card').forEach((card) => {
      const mechId = card.dataset.cardMech;
      card.addEventListener('click', () => openMechanic(mechId, 'resumo'));
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          openMechanic(mechId, 'resumo');
        }
      });
    });
  }

  /* ========================================================================
     MECHANIC DEEP-DIVE VIEW
     ======================================================================== */
  function getTabsForMechanic(mech) {
    const tabs = [
      { id: 'resumo', label: '📌 Resumo & Checklist' },
      { id: 'atlas', label: '🌳 Atlas 1.0 & Bosses' },
      { id: 'tablets', label: '🗿 Tablets & Map Device' },
      { id: 'mapas', label: '🗺️ Mapas T15 / T16' },
      { id: 'drops', label: '💰 Drops & Preços Live' },
      { id: 'estrategia', label: '⚡ Estratégia Passo-a-Passo' },
      { id: 'calculadora', label: '🧮 Calculadora de Lucro' }
    ];
    if (mech && mech.has_temple_widget) {
      tabs.push({ id: 'temple', label: '🏛️ Planejador 9×9', isTemple: true });
    }
    return tabs;
  }

  function renderDetailHeader() {
    const m = state.activeMechanic;
    if (!m) return;
    dom.detailIcon.textContent = m.icon || '⚡';
    dom.detailName.textContent = m.name || '';
    dom.detailSubtitle.textContent = m.subtitle || '';
    dom.detailDivPill.textContent = `${fmtNum(m.live_div_per_hour, 1)} Div/h`;

    const t = m.budget_tier === 'low' ? 'low' : (m.budget_tier === 'high' ? 'high' : 'mid');
    const dot = t === 'low' ? '🟢' : (t === 'high' ? '🔴' : '🟡');
    dom.detailBudgetPill.className = `budget-pill budget-${t}`;
    dom.detailBudgetPill.textContent = `${dot} ${m.budget_label || t}`;

    dom.mechanicSwitcher.value = m.id;
  }

  function renderDetailTabs() {
    const m = state.activeMechanic;
    if (!m) return;
    const tabs = getTabsForMechanic(m);
    dom.detailTabs.innerHTML = tabs.map((tab) => {
      const isActive = state.activeTab === tab.id;
      return `
        <button
          type="button"
          class="tab-pill${tab.isTemple ? ' tab-temple' : ''}${isActive ? ' active' : ''}"
          data-tab-id="${esc(tab.id)}"
          role="tab"
          aria-selected="${isActive ? 'true' : 'false'}"
        >${esc(tab.label)}</button>
      `;
    }).join('');

    dom.detailTabs.querySelectorAll('.tab-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextTab = btn.dataset.tabId;
        if (nextTab === state.activeTab) return;
        if (state.activeTab === 'temple') unmountTempleIfNeeded();
        state.activeTab = nextTab;
        const targetHash = `#/mechanic/${encodeURIComponent(m.id)}/${encodeURIComponent(nextTab)}`;
        if (window.location.hash !== targetHash) {
          window.location.hash = targetHash;
        }
        persistProfileView({ last_mechanic: m.id, last_tab: nextTab });
        renderDetailTabs();
        renderActiveTabContent();
      });
    });
  }

  function renderActiveTabContent() {
    const m = state.activeMechanic;
    if (!m) return;

    if (state.activeTab !== 'temple') {
      unmountTempleIfNeeded();
    }

    switch (state.activeTab) {
      case 'resumo':
        renderTabResumo(m);
        break;
      case 'atlas':
        renderTabAtlas(m);
        break;
      case 'tablets':
        renderTabTablets(m);
        break;
      case 'mapas':
        renderTabMapas(m);
        break;
      case 'drops':
        renderTabDrops(m);
        break;
      case 'estrategia':
        renderTabEstrategia(m);
        break;
      case 'calculadora':
        renderTabCalculadora(m);
        break;
      case 'temple':
        renderTabTemple(m);
        break;
      default:
        renderTabResumo(m);
    }
  }

  /* --- TAB 1: Resumo & Checklist --- */
  function renderTabResumo(m) {
    const bp = m.build_profile || {};
    const checklist = m.quick_checklist || [];
    const saved = state.checklists[m.id] || {};
    const calc = m.calc_defaults || {};
    const estCost = Number(m.investment_per_10_maps_div) || ((Number(calc.tablet_cost_div) || 0) + (Number(calc.waystone_cost_div) || 0));
    const estGross = Number(calc.expected_gross_div) || 0;
    const estNet = Math.max(0, estGross - estCost);

    const templePromo = m.has_temple_widget
      ? `
        <div class="panel-card accent-violet" style="display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;">
          <div>
            <div style="font-weight:800;font-size:1rem;color:#E9D5FF;">🏛️ Planejador Interativo do Vaal Temple 9×9 Incluso!</div>
            <div style="font-size:0.84rem;color:var(--text-secondary);margin-top:2px;">
              Simule sua Cobra T3 sem loops, veja recomendações #1/#2/#3 ao vivo e abra o Mini-Guia Pop-Out no 2º monitor.
            </div>
          </div>
          <button type="button" class="btn btn-violet" id="btn-jump-temple">🏛️ Abrir Planejador 9×9 →</button>
        </div>
      `
      : '';

    const checkRows = checklist.map((item) => {
      const isChecked = Boolean(saved[item.id]);
      return `
        <label class="check-item${isChecked ? ' checked' : ''}" data-check-row="${esc(item.id)}">
          <input type="checkbox" data-check-id="${esc(item.id)}" ${isChecked ? 'checked' : ''} />
          <span class="check-label">${esc(item.label_pt)}</span>
        </label>
      `;
    }).join('');

    dom.detailContent.innerHTML = `
      ${templePromo}

      <div class="panel-card accent-gold">
        <h2 class="panel-title">
          <span>🔥 Por que ${esc(m.name)} imprime Divines agora</span>
          <span class="div-pill">${fmtNum(m.live_div_per_hour, 1)} Div/h (${fmtNum(m.div_per_hour_min, 1)}–${fmtNum(m.div_per_hour_max, 1)})</span>
        </h2>
        <div class="why-callout">${esc(m.why_profitable_pt)}</div>

        <div class="kpi-strip">
          <div class="kpi-box">
            <div class="kpi-label">Lucro Live Estimado</div>
            <div class="kpi-value gold">${fmtNum(m.live_div_per_hour, 1)} Div/h</div>
            <div class="kpi-sub">≈ ${Math.round((Number(m.live_div_per_hour) || 0) * state.divineToChaos)} Chaos/h</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-label">Investimento / 10 Mapas</div>
            <div class="kpi-value">${fmtNum(estCost, 2)} Div</div>
            <div class="kpi-sub">${esc(m.budget_label)}</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-label">Retorno Bruto (10 Mapas)</div>
            <div class="kpi-value cyan">${fmtNum(estGross, 2)} Div</div>
            <div class="kpi-sub">Média ${fmtNum(calc.avg_minutes_per_map || 4.5, 1)} min/mapa</div>
          </div>
          <div class="kpi-box">
            <div class="kpi-label">Lucro Líquido (10 Mapas)</div>
            <div class="kpi-value emerald">+${fmtNum(estNet, 2)} Div</div>
            <div class="kpi-sub">Após pagar Tablets + Mapas</div>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <!-- Build Profile -->
        <div class="panel-card">
          <h2 class="panel-title"><span>⚔️ Perfil de Build Ideal</span></h2>
          <div class="build-bars" style="margin-bottom:10px;">
            <div class="build-bar-item">
              <div class="build-bar-label"><span>Clear Speed</span><span>${bp.clear_rating || 3}/5</span></div>
              ${pipsHtml(bp.clear_rating, 'filled-clear')}
            </div>
            <div class="build-bar-item">
              <div class="build-bar-label"><span>Single Target / Boss</span><span>${bp.boss_rating || 3}/5</span></div>
              ${pipsHtml(bp.boss_rating, 'filled-boss')}
            </div>
            <div class="build-bar-item">
              <div class="build-bar-label"><span>Sobrevivência / Tank</span><span>${bp.tank_rating || 3}/5</span></div>
              ${pipsHtml(bp.tank_rating, 'filled-tank')}
            </div>
          </div>
          <div class="ideal-builds-box">
            <strong>Builds que brilham aqui:</strong><br />
            ${esc(bp.ideal_builds_pt || 'Qualquer build T15 bem equipada.')}
          </div>
        </div>

        <!-- Interactive Pre-Map Checklist -->
        <div class="panel-card accent-emerald">
          <h2 class="panel-title">
            <span>✅ Checklist Pré-Mapa (Salvo Automaticamente)</span>
            <span class="pill pill-league" id="checklist-counter">0/${checklist.length} pronto!</span>
          </h2>
          <div class="checklist-progress-wrap">
            <div class="checklist-progress-head">
              <span style="color:var(--text-muted)">Prontidão do Setup</span>
              <span class="mono" id="checklist-pct" style="color:#6EE7B7">0%</span>
            </div>
            <div class="checklist-progress-bar">
              <div class="checklist-progress-fill" id="checklist-fill" style="width:0%"></div>
            </div>
          </div>
          <div class="checklist-items">${checkRows}</div>
        </div>
      </div>
    `;

    updateChecklistProgressUi(m.id);

    dom.detailContent.querySelectorAll('input[data-check-id]').forEach((cb) => {
      cb.addEventListener('change', (e) => {
        const itemId = e.target.dataset.checkId;
        const checked = e.target.checked;
        const row = e.target.closest('.check-item');
        if (row) row.classList.toggle('checked', checked);
        toggleChecklistItem(m.id, itemId, checked);
      });
    });

    const jumpTemple = dom.detailContent.querySelector('#btn-jump-temple');
    if (jumpTemple) {
      jumpTemple.addEventListener('click', () => openMechanic(m.id, 'temple'));
    }
  }

  function updateChecklistProgressUi(mechId) {
    const m = state.activeMechanic;
    if (!m || m.id !== mechId) return;
    const items = m.quick_checklist || [];
    const saved = state.checklists[mechId] || {};
    const total = items.length;
    const done = items.filter((it) => Boolean(saved[it.id])).length;
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;

    const counterEl = document.getElementById('checklist-counter');
    const pctEl = document.getElementById('checklist-pct');
    const fillEl = document.getElementById('checklist-fill');
    if (counterEl) counterEl.textContent = `${done}/${total} pronto!`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (fillEl) fillEl.style.width = `${pct}%`;
  }

  /* --- TAB 2: Atlas 1.0 & Bosses --- */
  function renderTabAtlas(m) {
    const bosses = m.unlock_bosses || [];
    const mainTree = m.atlas_main_tree || [];
    const mechTree = m.atlas_mechanic_tree || [];

    const stageLabels = bosses.length >= 4
      ? bosses.slice(0, 4).map((b) => String(b.stage || '').slice(0, 22))
      : ['Fase 1', 'Fase 2', 'Fase 3', 'Fase 4'];
    const svgTrack = `
      <svg viewBox="0 0 880 94" width="100%" height="94" role="img" aria-label="Trilha de progressão do Atlas 1.0" style="min-width:560px;display:block;">
        <defs>
          <linearGradient id="atlasLineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stop-color="#38BDF8" />
            <stop offset="50%" stop-color="#F59E0B" />
            <stop offset="100%" stop-color="#A855F7" />
          </linearGradient>
        </defs>
        <line x1="90" y1="36" x2="790" y2="36" stroke="#1E293B" stroke-width="8" stroke-linecap="round" />
        <line x1="90" y1="36" x2="790" y2="36" stroke="url(#atlasLineGrad)" stroke-width="4" stroke-linecap="round" />
        ${stageLabels.map((lbl, idx) => {
          const cx = 90 + idx * 233;
          const fill = idx === 3 ? '#A855F7' : (idx >= 2 ? '#F59E0B' : '#10B981');
          return `
            <circle cx="${cx}" cy="36" r="20" fill="#090D16" stroke="${fill}" stroke-width="3.5" />
            <text x="${cx}" y="41" text-anchor="middle" fill="#FFFFFF" font-family="Consolas, monospace" font-size="13" font-weight="800">F${idx + 1}</text>
            <text x="${cx}" y="76" text-anchor="middle" fill="#94A3B8" font-family="Segoe UI, sans-serif" font-size="12" font-weight="700">${esc(lbl)}</text>
          `;
        }).join('')}
      </svg>
    `;

    const bossCards = bosses.map((b) => `
      <div class="boss-card">
        <span class="boss-stage-pill">${esc(b.stage)}</span>
        <h3 class="boss-name">💀 ${esc(b.boss_name)}</h3>
        <p class="boss-how"><strong>Como desbloquear / encontrar:</strong> ${esc(b.how_to_find)}</p>
        <div class="boss-tip">💡 <strong>Dica Tática:</strong> ${esc(b.tip_pt)}</div>
      </div>
    `).join('');

    const mainNodesHtml = mainTree.map((n) => {
      const isObrig = String(n.priority || '').toLowerCase().includes('obrig');
      return `
        <div class="node-card">
          <div class="node-head">
            <span class="node-name">🌟 ${esc(n.node_name)}</span>
            <span class="${isObrig ? 'badge-prio-obrig' : 'badge-prio-rec'}">${esc(n.priority)}</span>
          </div>
          <p class="node-effect">${esc(n.effect_pt)}</p>
        </div>
      `;
    }).join('');

    const mechNodesHtml = mechTree.map((n) => `
      <div class="node-card">
        <div class="node-head">
          <span class="node-name">⚡ ${esc(n.node_name)}</span>
          <span class="badge-pts">${esc(n.points_tier)}</span>
        </div>
        <p class="node-effect">${esc(n.effect_pt)}</p>
      </div>
    `).join('');

    dom.detailContent.innerHTML = `
      <div class="panel-card accent-gold">
        <h2 class="panel-title">
          <span>🏆 Trilha de Progressão — Atlas 1.0 (${esc(m.name)})</span>
          <span class="pill pill-muted">PoE 2 1.0: Hub Regional + Pinnacle Boss (+3 pts/kill)</span>
        </h2>
        <div class="atlas-track-svg-wrap">${svgTrack}</div>
        <div class="boss-steps-grid">${bossCards}</div>
      </div>

      <div class="grid-2">
        <div class="panel-card">
          <h2 class="panel-title"><span>🧭 Core Atlas (75 pts) &amp; Masters of the Atlas</span></h2>
          <div class="node-list">${mainNodesHtml}</div>
        </div>
        <div class="panel-card accent-violet">
          <h2 class="panel-title"><span>🌳 Árvore da Mecânica (PoE 2 1.0)</span></h2>
          <div class="node-list">${mechNodesHtml}</div>
        </div>
      </div>
    `;
  }

  /* --- TAB 3: Tablets & Towers --- */
  function renderTabTablets(m) {
    const tab = m.tablets_guide || {};
    const tw = m.tower_setup || {};

    const prefixes = (tab.prefix_mods || []).map((x) => `<li class="mod-pill mod-prefix">🟢 ${esc(x)}</li>`).join('');
    const suffixes = (tab.suffix_mods || []).map((x) => `<li class="mod-pill mod-suffix">🔵 ${esc(x)}</li>`).join('');
    const avoids = (tab.avoid_mods || []).map((x) => `<li class="mod-pill mod-avoid">🔴 ${esc(x)}</li>`).join('');

    const biomes = (tw.ideal_biomes || []).map((b) => `<span class="biome-chip">🗺️ ${esc(b)}</span>`).join('');
    const posSteps = (tw.positioning_steps_pt || []).map((s) => `<li>${esc(s)}</li>`).join('');

    const towerSvg = `
      <svg viewBox="0 0 420 220" width="100%" height="210" role="img" aria-label="Diagrama PoE 2 1.0: Map Device com 3 Tablets e Waystone 6-Mods" style="max-width:420px;display:block;">
        <!-- Map Device Frame -->
        <rect x="18" y="16" width="384" height="122" rx="14" fill="rgba(15,23,42,0.85)" stroke="#334155" stroke-width="2" />
        <text x="210" y="38" text-anchor="middle" fill="#FDE68A" font-family="Segoe UI, sans-serif" font-size="11.5" font-weight="800">MAP DEVICE (PoE 2 1.0 — TABLETS DIRETOS NO MAPA)</text>

        <!-- Waystone Slot -->
        <rect x="34" y="52" width="102" height="70" rx="10" fill="rgba(245,158,11,0.16)" stroke="#F59E0B" stroke-width="2" />
        <text x="85" y="79" text-anchor="middle" fill="#FEF3C7" font-family="Segoe UI, sans-serif" font-size="11" font-weight="900">WAYSTONE</text>
        <text x="85" y="96" text-anchor="middle" fill="#FBBF24" font-family="Consolas, monospace" font-size="10.5" font-weight="700">T15/T16 • 6 MODS</text>
        <text x="85" y="112" text-anchor="middle" fill="#94A3B8" font-family="Segoe UI, sans-serif" font-size="9">Libera 3 Slots</text>

        <!-- Arrow -->
        <text x="150" y="92" text-anchor="middle" fill="#38BDF8" font-family="Segoe UI, sans-serif" font-size="16" font-weight="900">+</text>

        <!-- Tablet Slot 1 -->
        <rect x="166" y="54" width="68" height="66" rx="10" fill="rgba(56,189,248,0.14)" stroke="#38BDF8" stroke-width="2" />
        <text x="200" y="80" text-anchor="middle" fill="#BAE6FD" font-family="Consolas, monospace" font-size="11" font-weight="900">TAB 1</text>
        <text x="200" y="97" text-anchor="middle" fill="#94A3B8" font-family="Segoe UI, sans-serif" font-size="9.5">Raro 4-Mod</text>

        <!-- Tablet Slot 2 -->
        <rect x="244" y="54" width="68" height="66" rx="10" fill="rgba(168,85,247,0.14)" stroke="#A855F7" stroke-width="2" />
        <text x="278" y="80" text-anchor="middle" fill="#E9D5FF" font-family="Consolas, monospace" font-size="11" font-weight="900">TAB 2</text>
        <text x="278" y="97" text-anchor="middle" fill="#94A3B8" font-family="Segoe UI, sans-serif" font-size="9.5">Raro 4-Mod</text>

        <!-- Tablet Slot 3 -->
        <rect x="322" y="54" width="68" height="66" rx="10" fill="rgba(16,185,129,0.14)" stroke="#10B981" stroke-width="2" />
        <text x="356" y="80" text-anchor="middle" fill="#A7F3D0" font-family="Consolas, monospace" font-size="11" font-weight="900">TAB 3</text>
        <text x="356" y="97" text-anchor="middle" fill="#94A3B8" font-family="Segoe UI, sans-serif" font-size="9.5">Raro 4-Mod</text>

        <!-- Precursor Tower & Masters Strip -->
        <rect x="18" y="150" width="186" height="54" rx="10" fill="rgba(30,41,59,0.7)" stroke="#475569" stroke-width="1.5" />
        <text x="111" y="172" text-anchor="middle" fill="#38BDF8" font-family="Segoe UI, sans-serif" font-size="10.5" font-weight="800">🗼 PRECURSOR TOWERS</text>
        <text x="111" y="191" text-anchor="middle" fill="#CBD5E1" font-family="Segoe UI, sans-serif" font-size="9.5">Fog + Tablet + 3 Ancient Mods</text>

        <rect x="216" y="150" width="186" height="54" rx="10" fill="rgba(30,41,59,0.7)" stroke="#475569" stroke-width="1.5" />
        <text x="309" y="172" text-anchor="middle" fill="#FBBF24" font-family="Segoe UI, sans-serif" font-size="10.5" font-weight="800">🏛️ MASTERS OF THE ATLAS</text>
        <text x="309" y="191" text-anchor="middle" fill="#CBD5E1" font-family="Segoe UI, sans-serif" font-size="9.5">Doryani / Hilda / Jado (4 Nós)</text>
      </svg>
    `;

    dom.detailContent.innerHTML = `
      <div class="grid-2">
        <!-- Precursor Tablets Guide -->
        <div class="panel-card accent-gold">
          <h2 class="panel-title">
            <span>🗿 ${esc(tab.tablet_type || 'Precursor Tablet')}</span>
            <span class="pill pill-divine">${esc(tab.quantity_needed || '3 Tablets')}</span>
          </h2>

          <div style="margin-bottom:12px;">
            <div class="kpi-label" style="margin-bottom:6px;color:#6EE7B7;">Prefix Mods (Prioridade)</div>
            <ul class="mod-list">${prefixes}</ul>
          </div>

          <div style="margin-bottom:12px;">
            <div class="kpi-label" style="margin-bottom:6px;color:#67E8F9;">Suffix Mods (Multiplicadores)</div>
            <ul class="mod-list">${suffixes}</ul>
          </div>

          <div>
            <div class="kpi-label" style="margin-bottom:6px;color:#FCA5A5;">Evitar nos Tablets</div>
            <ul class="mod-list">${avoids}</ul>
          </div>

          <div class="tip-callout">
            💸 <strong>Dica de Craft / Compra:</strong> ${esc(tab.buying_tip_pt)}
          </div>
        </div>

        <!-- Map Device & Atlas Positioning -->
        <div class="panel-card">
          <h2 class="panel-title">
            <span>🗺️ Setup de Map Device, Biomas &amp; Towers (1.0)</span>
            <span class="pill pill-league">${esc(tw.overlap_target || '3 Tablets no Map Device')}</span>
          </h2>

          <div class="tower-svg-box">
            ${towerSvg}
            <div style="font-size:0.76rem;color:var(--text-muted);text-align:center;">
              Tablets e Towers são desacoplados: insira até 3 Tablets Raros (via Divine Power) direto no Map Device com Waystone 6+ mods.
            </div>
          </div>

          <div class="kpi-label">Biomas / Layouts Ideais</div>
          <div class="biome-chips">${biomes}</div>

          <div class="kpi-label" style="margin-bottom:6px;">Passo a Passo do Setup</div>
          <ul class="steps-clean">${posSteps}</ul>

          <div class="tip-callout">
            🧠 <strong>Dica de Ouro:</strong> ${esc(tw.pro_tip_pt)}
          </div>
        </div>
      </div>
    `;
  }

  /* --- TAB 4: Waystones T15 / T16 --- */
  function renderTabMapas(m) {
    const ws = m.waystone_t15_t16 || {};
    const craftSteps = (ws.craft_steps_pt || []).map((step, idx) => `
      <div class="craft-step-box">
        <div class="craft-step-num">PASSO ${idx + 1}</div>
        <div class="craft-step-text">${esc(step)}</div>
      </div>
    `).join('');

    const goodMods = (ws.good_mods || []).map((g) => `<li class="mod-pill mod-prefix">✅ ${esc(g)}</li>`).join('');
    const deadlyMods = (ws.deadly_mods || []).map((d) => `<li class="mod-pill mod-avoid">❌ ${esc(d)}</li>`).join('');

    dom.detailContent.innerHTML = `
      <div class="panel-card accent-gold">
        <h2 class="panel-title">
          <span>🗺️ Receita de Craft — Waystones T15 / T16</span>
          <span class="pill pill-divine">${esc(ws.recommended_tier || 'T15 / T16')}</span>
        </h2>

        <div class="craft-pipeline">${craftSteps}</div>

        <div class="anoint-highlight">
          <span class="anoint-icon" aria-hidden="true">🧪</span>
          <div>
            <div class="anoint-title">Liquid Emotion Anoint (Instill no Mapa — PoE 2 1.0)</div>
            <div class="anoint-val">${esc(ws.distilled_anoint || 'Liquid Emotions (Pack Size / Rare Monsters)')}</div>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="panel-card accent-emerald">
          <h2 class="panel-title"><span>✅ Mods Obrigatórios (Procurar)</span></h2>
          <ul class="mod-list">${goodMods}</ul>
        </div>
        <div class="panel-card accent-crimson">
          <h2 class="panel-title"><span>❌ Mods Mortais (Evitar / Pular)</span></h2>
          <ul class="mod-list">${deadlyMods}</ul>
        </div>
      </div>
    `;
  }

  /* --- TAB 5: Drops & Preços Live --- */
  function renderTabDrops(m) {
    const drops = m.valuable_drops || [];

    const rowsHtml = drops.map((d) => {
      const isLive = d.live_chaos != null || d.live_divine != null;
      const primaryPrice = formatDropPrice(d);
      let subPrice = '';
      if (d.live_chaos != null && d.live_divine != null) {
        subPrice = `${Math.round(Number(d.live_chaos))}c · ${Number(d.live_divine).toFixed(2)} Div`;
      } else if (d.estimated_price_text && d.estimated_price_text !== primaryPrice) {
        subPrice = d.estimated_price_text;
      }

      const act = String(d.action_pt || '');
      let actCls = 'action-sell';
      let actIcon = '💸';
      if (act.toLowerCase().includes('guardar') || act.toLowerCase().includes('craft')) {
        actCls = 'action-keep';
        actIcon = '🔨';
      } else if (act.toLowerCase().includes('usar')) {
        actCls = 'action-use';
        actIcon = '⚡';
      }

      return `
        <tr>
          <td>
            <span class="item-en-name">${esc(d.item_name)}</span>
          </td>
          <td><span class="category-tag">${esc(d.category)}</span></td>
          <td>
            <span class="price-live-main">${esc(primaryPrice)}</span>
            <span class="${isLive ? 'price-tag-live' : 'price-tag-est'}">${isLive ? 'LIVE' : 'EST'}</span>
            ${subPrice ? `<span class="price-live-sub">${esc(subPrice)}</span>` : ''}
          </td>
          <td>
            <span class="action-badge ${actCls}">${actIcon} ${esc(d.action_pt)}</span>
          </td>
          <td style="color:var(--text-secondary)">${esc(d.drop_source_pt)}</td>
        </tr>
      `;
    }).join('');

    dom.detailContent.innerHTML = `
      <div class="panel-card">
        <h2 class="panel-title">
          <span>💰 Drops de Alto Valor &amp; Cotação Live (${esc(m.name)})</span>
          <span class="pill pill-divine">1 Div = ${fmtNum(state.divineToChaos, 1)}c • ${esc(state.economySource)}</span>
        </h2>

        <div class="table-scroll">
          <table class="drops-table">
            <thead>
              <tr>
                <th>Item (Nome Oficial EN)</th>
                <th>Categoria</th>
                <th>Preço Live (Chaos / Div)</th>
                <th>O que Fazer</th>
                <th>Onde Dropa / Dica</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      </div>
    `;
  }

  /* --- TAB 6: Estratégia Passo-a-Passo --- */
  function renderTabEstrategia(m) {
    const steps = m.step_by_step_strategy || [];
    const html = steps.map((s) => `
      <div class="timeline-step">
        <div class="timeline-num">${esc(s.step)}</div>
        <div class="timeline-body">
          <h4>Passo ${esc(s.step)} — ${esc(s.title_pt)}</h4>
          <p>${esc(s.detail_pt)}</p>
        </div>
      </div>
    `).join('');

    dom.detailContent.innerHTML = `
      <div class="panel-card">
        <h2 class="panel-title">
          <span>⚡ Execução Passo-a-Passo Dentro do Mapa</span>
          <span class="pill pill-league">${steps.length} passos diretos</span>
        </h2>
        <div class="timeline">${html}</div>
      </div>
    `;
  }

  /* --- TAB 7: Calculadora de Lucro --- */
  function renderTabCalculadora(m) {
    const defs = m.calc_defaults || {
      maps_count: 10,
      tablet_cost_div: 1.5,
      waystone_cost_div: 0.5,
      expected_gross_div: 8.0,
      avg_minutes_per_map: 4.5
    };
    const vals = Object.assign({}, defs, state.calcOverrides[m.id] || {});

    dom.detailContent.innerHTML = `
      <div class="panel-card accent-gold">
        <h2 class="panel-title">
          <span>🧮 Calculadora Real de Lucro — ${esc(m.name)}</span>
          <button type="button" class="btn btn-sm btn-ghost" id="btn-calc-reset">↺ Resetar Padrão</button>
        </h2>

        <div class="calc-grid">
          <div class="calc-form">
            <div class="form-field">
              <label for="calc-maps">Qtd de Mapas</label>
              <input id="calc-maps" class="form-input" type="number" min="1" step="1" value="${esc(vals.maps_count)}" />
            </div>
            <div class="form-field">
              <label for="calc-tablets">Custo Tablets (Div)</label>
              <input id="calc-tablets" class="form-input" type="number" min="0" step="0.1" value="${esc(vals.tablet_cost_div)}" />
            </div>
            <div class="form-field">
              <label for="calc-waystones">Custo Waystones + Anoint (Div)</label>
              <input id="calc-waystones" class="form-input" type="number" min="0" step="0.1" value="${esc(vals.waystone_cost_div)}" />
            </div>
            <div class="form-field">
              <label for="calc-mins">Minutos por Mapa</label>
              <input id="calc-mins" class="form-input" type="number" min="0.5" step="0.5" value="${esc(vals.avg_minutes_per_map)}" />
            </div>
            <div class="form-field" style="grid-column:1 / -1;">
              <label for="calc-gross">Retorno Bruto Total na Sessão (Div)</label>
              <input id="calc-gross" class="form-input" type="number" min="0" step="0.2" value="${esc(vals.expected_gross_div)}" />
            </div>
          </div>

          <div class="calc-results-grid">
            <div class="calc-hero-kpi">
              <div>
                <div class="kpi-label">Lucro Real por Hora</div>
                <div class="kpi-value gold" id="out-div-h">-- Div/h</div>
              </div>
              <div style="text-align:right">
                <div class="kpi-label">Equivalente em Chaos/h</div>
                <div class="kpi-value cyan" id="out-chaos-h" style="font-size:1.15rem">-- c/h</div>
              </div>
            </div>

            <div class="kpi-box">
              <div class="kpi-label">Investimento Total</div>
              <div class="kpi-value" id="out-invest">-- Div</div>
              <div class="kpi-sub" id="out-invest-c">--</div>
            </div>

            <div class="kpi-box">
              <div class="kpi-label">Lucro Líquido</div>
              <div class="kpi-value emerald" id="out-net">-- Div</div>
              <div class="kpi-sub" id="out-net-c">--</div>
            </div>

            <div class="kpi-box">
              <div class="kpi-label">ROI (%)</div>
              <div class="kpi-value gold" id="out-roi">--%</div>
              <div class="kpi-sub">Retorno sobre capital</div>
            </div>

            <div class="kpi-box">
              <div class="kpi-label">Tempo Total Estimado</div>
              <div class="kpi-value" id="out-time">-- min</div>
              <div class="kpi-sub" id="out-per-map">-- Div/mapa</div>
            </div>
          </div>
        </div>
      </div>
    `;

    const inMaps = document.getElementById('calc-maps');
    const inTablets = document.getElementById('calc-tablets');
    const inWaystones = document.getElementById('calc-waystones');
    const inMins = document.getElementById('calc-mins');
    const inGross = document.getElementById('calc-gross');
    const btnReset = document.getElementById('btn-calc-reset');

    function recompute() {
      const maps = Math.max(1, parseFloat(inMaps.value) || 1);
      const tablets = Math.max(0, parseFloat(inTablets.value) || 0);
      const waystones = Math.max(0, parseFloat(inWaystones.value) || 0);
      const minsPerMap = Math.max(0.5, parseFloat(inMins.value) || 0.5);
      const gross = Math.max(0, parseFloat(inGross.value) || 0);

      state.calcOverrides[m.id] = {
        maps_count: maps,
        tablet_cost_div: tablets,
        waystone_cost_div: waystones,
        avg_minutes_per_map: minsPerMap,
        expected_gross_div: gross
      };

      const totalInvest = tablets + waystones;
      const net = gross - totalInvest;
      const totalMins = maps * minsPerMap;
      const hours = totalMins / 60;
      const divPerHour = hours > 0 ? (net / hours) : 0;
      const roi = totalInvest > 0 ? ((net / totalInvest) * 100) : (net > 0 ? 999 : 0);
      const netPerMap = net / maps;
      const rate = state.divineToChaos || 100;

      const outDivH = document.getElementById('out-div-h');
      const outChaosH = document.getElementById('out-chaos-h');
      const outInvest = document.getElementById('out-invest');
      const outInvestC = document.getElementById('out-invest-c');
      const outNet = document.getElementById('out-net');
      const outNetC = document.getElementById('out-net-c');
      const outRoi = document.getElementById('out-roi');
      const outTime = document.getElementById('out-time');
      const outPerMap = document.getElementById('out-per-map');

      outDivH.textContent = `${divPerHour >= 0 ? '' : ''}${divPerHour.toFixed(2)} Div/h`;
      outDivH.className = `kpi-value ${divPerHour >= 0 ? 'gold' : 'crimson'}`;
      outChaosH.textContent = `${Math.round(divPerHour * rate)} c/h`;

      outInvest.textContent = `${totalInvest.toFixed(2)} Div`;
      outInvestC.textContent = `≈ ${Math.round(totalInvest * rate)} Chaos`;

      outNet.textContent = `${net >= 0 ? '+' : ''}${net.toFixed(2)} Div`;
      outNet.className = `kpi-value ${net >= 0 ? 'emerald' : 'crimson'}`;
      outNetC.textContent = `≈ ${Math.round(net * rate)} Chaos`;

      outRoi.textContent = `${Math.round(roi)}%`;
      outRoi.className = `kpi-value ${roi >= 0 ? 'gold' : 'crimson'}`;

      outTime.textContent = `${Math.round(totalMins)} min`;
      outPerMap.textContent = `${netPerMap >= 0 ? '+' : ''}${netPerMap.toFixed(2)} Div/mapa`;
    }

    [inMaps, inTablets, inWaystones, inMins, inGross].forEach((input) => {
      input.addEventListener('input', recompute);
    });

    btnReset.addEventListener('click', () => {
      delete state.calcOverrides[m.id];
      inMaps.value = defs.maps_count;
      inTablets.value = defs.tablet_cost_div;
      inWaystones.value = defs.waystone_cost_div;
      inMins.value = defs.avg_minutes_per_map;
      inGross.value = defs.expected_gross_div;
      recompute();
    });

    recompute();
  }

  /* --- TAB 8: Embedded Vaal Temple 9x9 Planner (ONLY when has_temple_widget === true) --- */
  function renderTabTemple(m) {
    if (!m.has_temple_widget) {
      state.activeTab = 'resumo';
      renderTabResumo(m);
      return;
    }

    dom.detailContent.innerHTML = `<div id="embedded-temple-host"></div>`;
    const host = document.getElementById('embedded-temple-host');
    if (window.TempleWidget && typeof window.TempleWidget.mount === 'function') {
      window.TempleWidget.mount(host, { compact: false, onToast: showToast });
    } else {
      host.innerHTML = '<div class="panel-card">Erro: temple_widget.js não foi carregado.</div>';
    }
  }

  /* ========================================================================
     INIT
     ======================================================================== */
  document.addEventListener('DOMContentLoaded', () => {
    cacheDom();
    const params = new URLSearchParams(window.location.search);
    const prof = (params.get('profile') || '').trim();
    state.profile = prof || 'default';
    if (params.get('popout') === 'temple') {
      initPopoutMode();
      return;
    }
    bindGlobalEvents();
    loadHub(true);
  });
})();
