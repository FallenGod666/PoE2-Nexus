/* ==========================================================================
   PoE2 Nexus Lab — Pilar 1: Multi-Slot Budget Optimizer View
   Pure Vanilla ES6 · Zero CDN · 60 FPS
   ========================================================================== */
(function () {
  'use strict';

  const ALL_SLOTS = [
    'Helmet',
    'Body Armour',
    'Gloves',
    'Boots',
    'Amulet',
    'Ring 1',
    'Ring 2',
    'Belt',
    'Weapon 1',
    'Weapon 2',
  ];

  const state = {
    profile: '',
    builds: [],
    selectedBuildPath: '',
    currentAudit: null,
    goal: 'balanced',
    useLiveTrade: true,
    slotsAuto: true,
    selectedSlots: new Set(),
    activeJobId: null,
    pollTimer: null,
    lastResult: null,
    activeCartIndex: 0, // 0 = best_cart, 1..N = alternative_carts[idx - 1]
  };

  function lab() {
    return window.PoE2Lab;
  }

  function esc(val) {
    return lab().escapeHtml(val);
  }

  function fmtNum(val, decimals = 0) {
    return lab().formatNumber(val, decimals);
  }

  function fmtCompact(val) {
    const n = Number(val) || 0;
    if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
    if (Math.abs(n) >= 10_000) return `${(n / 1_000).toFixed(1)}k`;
    return fmtNum(n, 0);
  }

  function fmtSigned(val, suffix = '', decimals = 0) {
    const n = Number(val) || 0;
    const sign = n > 0 ? '+' : '';
    const formatted = decimals > 0 ? n.toFixed(decimals) : Math.round(n).toString();
    return `${sign}${formatted}${suffix}`;
  }

  /* ------------------------------------------------------------------------
     DOM Wiring
     ------------------------------------------------------------------------ */
  function init() {
    try {
      const params = new URLSearchParams(window.location.search);
      state.profile = (params.get('profile') || '').trim();
    } catch {
      state.profile = '';
    }
    renderSlotChips();
    wireEvents();
    loadBuilds();
  }

  function renderSlotChips() {
    const wrap = document.getElementById('opt-slot-chips');
    if (!wrap) return;
    wrap.innerHTML = ALL_SLOTS.map(
      (slot) =>
        `<button type="button" class="slot-chip" data-slot="${esc(slot)}">${esc(slot)}</button>`
    ).join('');
  }

  function wireEvents() {
    const buildSelect = document.getElementById('opt-build-select');
    const refreshBtn = document.getElementById('opt-refresh-builds');
    const budgetInput = document.getElementById('opt-budget');
    const form = document.getElementById('opt-form');
    const autoSlotsBtn = document.getElementById('opt-slots-auto-btn');
    const slotChipsWrap = document.getElementById('opt-slot-chips');

    if (buildSelect) {
      buildSelect.addEventListener('change', () => {
        state.selectedBuildPath = buildSelect.value;
        auditSelectedBuild();
      });
    }

    if (refreshBtn) {
      refreshBtn.addEventListener('click', () => loadBuilds(true));
    }

    // Open Trade2 links in the user's real default browser (resolving live Trade2 search for simulated items)
    document.addEventListener('click', (e) => {
      const switchBtn = e.target.closest('[data-switch-live]');
      if (switchBtn) {
        state.useLiveTrade = true;
        document.querySelectorAll('#opt-mode-group .mode-btn').forEach((b) => {
          b.classList.toggle('active', b.dataset.live === 'true');
        });
        const ind = document.getElementById('opt-mode-indicator');
        if (ind) ind.textContent = '🌐 Modo Busca Real Trade2 + PoB2 LuaJIT';
        if (lab() && typeof lab().toast === 'function') {
          lab().toast('🌐 Modo Busca Real Trade2 ativado! Clique em Montar Carrinho para anúncios ao vivo.', 'info');
        }
        return;
      }

      const link = e.target.closest('a.btn-trade-link');
      if (!link) return;
      const href = link.getAttribute('href');
      if (!href || !/^https:\/\//i.test(href)) return;
      e.preventDefault();
      const payload = {
        url: href,
        live_item_key: link.dataset.liveKey || '',
        slot: link.dataset.slot || '',
        base_type: link.dataset.base || '',
        price_div: link.dataset.priceDiv ? Number(link.dataset.priceDiv) : null,
        rarity: link.dataset.rarity || 'RARE',
        is_simulated: link.dataset.simulated === 'true',
      };
      if (lab() && typeof lab().toast === 'function') {
        lab().toast(
          payload.live_item_key
            ? '🎯 Resolvendo anúncio exato deste item no Trade2...'
            : (payload.is_simulated
              ? '🔍 Abrindo busca equivalente no Trade2 no seu navegador...'
              : '🌐 Abrindo Trade2 no seu navegador padrão...'),
          'info'
        );
      }
      fetch('/api/open-external', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
        .then((res) => {
          if (!res.ok) throw new Error('HTTP ' + res.status);
        })
        .catch(() => {
          window.open(href, '_blank', 'noopener,noreferrer');
        });
    });

    // Budget quick chips
    document.querySelectorAll('.quick-chips .chip-btn[data-budget]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const v = Number(btn.dataset.budget);
        if (budgetInput && Number.isFinite(v)) {
          budgetInput.value = v.toFixed(1);
        }
        document.querySelectorAll('.quick-chips .chip-btn[data-budget]').forEach((b) => {
          b.classList.toggle('active', b === btn);
        });
      });
    });

    if (budgetInput) {
      budgetInput.addEventListener('input', () => {
        const cur = Number(budgetInput.value);
        document.querySelectorAll('.quick-chips .chip-btn[data-budget]').forEach((b) => {
          b.classList.toggle('active', Number(b.dataset.budget) === cur);
        });
      });
    }

    // Goal segmented toggle
    document.querySelectorAll('#opt-goal-group .seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.goal = btn.dataset.goal || 'balanced';
        document.querySelectorAll('#opt-goal-group .seg-btn').forEach((b) => {
          b.classList.toggle('active', b === btn);
        });
      });
    });

    // Mode toggle (Demo vs Live Trade2)
    document.querySelectorAll('#opt-mode-group .mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.useLiveTrade = btn.dataset.live === 'true';
        document.querySelectorAll('#opt-mode-group .mode-btn').forEach((b) => {
          b.classList.toggle('active', b === btn);
        });
        const ind = document.getElementById('opt-mode-indicator');
        if (ind) {
          ind.textContent = state.useLiveTrade
            ? '🌐 Modo Busca Real Trade2 + PoB2 LuaJIT'
            : '⚡ Modo Simulação Instantânea (<0.2s)';
        }
      });
    });

    // Auto vs manual slots
    if (autoSlotsBtn) {
      autoSlotsBtn.addEventListener('click', () => {
        state.slotsAuto = true;
        state.selectedSlots.clear();
        autoSlotsBtn.classList.add('active');
        document.querySelectorAll('#opt-slot-chips .slot-chip').forEach((c) => {
          c.classList.remove('selected');
        });
      });
    }

    if (slotChipsWrap) {
      slotChipsWrap.addEventListener('click', (ev) => {
        const btn = ev.target.closest('.slot-chip');
        if (!btn) return;
        const slot = btn.dataset.slot;
        if (!slot) return;
        if (state.selectedSlots.has(slot)) {
          state.selectedSlots.delete(slot);
          btn.classList.remove('selected');
        } else {
          state.selectedSlots.add(slot);
          btn.classList.add('selected');
        }
        state.slotsAuto = state.selectedSlots.size === 0;
        if (autoSlotsBtn) autoSlotsBtn.classList.toggle('active', state.slotsAuto);
      });
    }

    if (form) {
      form.addEventListener('submit', (ev) => {
        ev.preventDefault();
        runOptimization();
      });
    }

    // Delegated clicks inside Results (Copy Whisper, Switch Alternative Cart)
    const resultsWrap = document.getElementById('opt-results-container');
    if (resultsWrap) {
      resultsWrap.addEventListener('click', (ev) => {
        const copyBtn = ev.target.closest('[data-copy-whisper]');
        if (copyBtn) {
          const whisper = copyBtn.getAttribute('data-copy-whisper') || '';
          if (whisper) {
            lab().copyText(whisper).then((ok) => {
              lab().toast(
                ok ? '📋 Whisper copiado! Cole no chat do PoE 2.' : 'Não foi possível copiar o whisper.',
                ok ? 'success' : 'warn'
              );
            });
          }
          return;
        }

        const cartSwitchBtn = ev.target.closest('[data-cart-index]');
        if (cartSwitchBtn) {
          const idx = Number(cartSwitchBtn.getAttribute('data-cart-index'));
          if (Number.isFinite(idx)) {
            state.activeCartIndex = idx;
            renderOptimizationResult(state.lastResult);
          }
        }
      });
    }
  }

  /* ------------------------------------------------------------------------
     API Calls: Builds & Audit
     ------------------------------------------------------------------------ */
  async function loadBuilds(showToast = false) {
    const select = document.getElementById('opt-build-select');
    try {
      const qs = state.profile ? `?profile=${encodeURIComponent(state.profile)}` : '';
      const data = await lab().apiFetch(`/api/optimizer/builds${qs}`);
      const allBuilds = Array.isArray(data.builds) ? data.builds : [];
      const realBuilds = allBuilds.filter((b) => !b.is_demo);
      // Hide synthetic Demo build whenever the user has real PoB2 XML builds!
      const builds = realBuilds.length ? realBuilds : allBuilds;
      state.builds = builds;

      if (select) {
        if (!builds.length) {
          select.innerHTML = '<option value="">Nenhuma build PoB2 encontrada</option>';
        } else {
          select.innerHTML = builds
            .map((b) => `<option value="${esc(b.path)}">${esc('📄 ' + b.label)}</option>`)
            .join('');
        }
      }

      if (builds.length) {
        const preferred = String(data.preferred_build_path || '').trim();
        const prevExists = builds.some((b) => b.path === state.selectedBuildPath);
        if (!prevExists) {
          if (preferred && builds.some((b) => b.path === preferred)) {
            state.selectedBuildPath = preferred;
          } else {
            state.selectedBuildPath = builds[0].path;
          }
        }
        if (select) select.value = state.selectedBuildPath;
        await auditSelectedBuild();
      }

      if (showToast) {
        lab().toast(`✅ ${builds.length} build(s) PoB2 carregadas.`, 'info');
      }
    } catch (err) {
      if (select) {
        select.innerHTML = '<option value="">Erro ao carregar builds</option>';
      }
      renderAuditError(err.message);
    }
  }

  async function auditSelectedBuild() {
    const container = document.getElementById('opt-audit-container');
    if (!container || !state.selectedBuildPath) return;

    container.innerHTML = '<div class="loading-placeholder">🔍 Auditando stats, resistências e fraquezas por slot...</div>';
    try {
      const data = await lab().apiFetch('/api/optimizer/audit', {
        method: 'POST',
        body: JSON.stringify({
          build_path: state.selectedBuildPath,
          profile: state.profile,
        }),
      });
      state.currentAudit = data.audit;
      renderAudit(data.audit);
    } catch (err) {
      renderAuditError(err.message);
    }
  }

  function renderAuditError(msg) {
    const container = document.getElementById('opt-audit-container');
    if (!container) return;
    container.innerHTML = `<div class="empty-intel">❌ Falha na auditoria: ${esc(msg)}</div>`;
  }

  function renderAudit(audit) {
    const container = document.getElementById('opt-audit-container');
    if (!container || !audit) return;

    const res = audit.resistances || { fire: 0, cold: 0, lightning: 0, chaos: 0 };
    const attr = audit.attributes || { str: 0, dex: 0, int: 0 };
    const mh = audit.max_hits || { phys: 0, fire: 0, cold: 0, lightning: 0, chaos: 0 };
    const bottlenecks = Array.isArray(audit.bottlenecks_pt) ? audit.bottlenecks_pt : [];
    const slots = Array.isArray(audit.slots)
      ? [...audit.slots].sort((a, b) => (b.weakness_score || 0) - (a.weakness_score || 0))
      : [];

    const resTile = (key, label, val, cap) => {
      const uncapped = Number(val) < cap;
      const deficit = cap - Number(val);
      return `
        <div class="res-pill ${key} ${uncapped ? 'uncapped' : ''}">
          <span class="res-pill-name">${label}</span>
          <span class="res-pill-val tabular">${Math.round(val)}%</span>
          ${uncapped ? `<span class="res-cap-flag">⚠️ -${deficit}% cap</span>` : '<span class="res-cap-flag text-emerald">✓ Cap OK</span>'}
        </div>
      `;
    };

    const weaknessHtml = slots
      .map((s) => {
        const score = Math.max(0, Math.min(100, Math.round(Number(s.weakness_score) || 0)));
        const tier = score >= 70 ? 'high' : score >= 45 ? 'mid' : 'low';
        const scoreColor = score >= 70 ? 'text-crimson' : score >= 45 ? 'text-gold' : 'text-emerald';
        const tags = Array.isArray(s.bottleneck_tags) ? s.bottleneck_tags : [];
        return `
          <div class="weakness-row">
            <div class="weakness-row-top">
              <div>
                <span class="weakness-slot-name">${esc(s.slot)}</span>
                <span class="weakness-item-name" title="${esc(s.item_name || '')} (${esc(s.base_type || '')})">· ${esc(s.item_name || s.base_type || 'Vazio')}</span>
              </div>
              <span class="weakness-score-num tabular ${scoreColor}">${score}/100</span>
            </div>
            <div class="weakness-bar-track">
              <div class="weakness-bar-fill ${tier}" style="width: ${score}%"></div>
            </div>
            ${
              tags.length
                ? `<div class="weakness-tags">${tags.map((t) => `<span class="w-tag">${esc(t)}</span>`).join('')}</div>`
                : ''
            }
          </div>
        `;
      })
      .join('');

    container.innerHTML = `
      <div class="audit-header">
        <div class="audit-title-group">
          <h2 class="audit-name">🛡️ Auditoria da Build: ${esc(audit.name || 'Build')}</h2>
          <span class="badge badge-gold">${esc(audit.class_name || 'Exile')} · Lvl ${esc(audit.level || '?')}</span>
          ${audit.main_skill ? `<span class="badge badge-cyan">⚔️ ${esc(audit.main_skill)}</span>` : ''}
          <span class="badge ${audit.is_demo ? 'badge-violet' : 'badge-emerald'}">${audit.is_demo ? 'Demo Integrada' : 'PoB2 XML Real'}</span>
        </div>
      </div>

      <div class="audit-stats-grid">
        <div class="stat-tile">
          <span class="stat-tile-label">Full DPS Atual</span>
          <strong class="stat-tile-value tabular text-gold">${fmtCompact(audit.full_dps)}</strong>
          <span class="stat-tile-sub tabular">${fmtNum(audit.full_dps)} dps</span>
        </div>
        <div class="stat-tile">
          <span class="stat-tile-label">Total EHP</span>
          <strong class="stat-tile-value tabular text-cyan">${fmtCompact(audit.ehp)}</strong>
          <span class="stat-tile-sub tabular">${fmtNum(audit.ehp)} ehp</span>
        </div>
        <div class="stat-tile">
          <span class="stat-tile-label">Life / Energy Shield</span>
          <strong class="stat-tile-value tabular">${fmtNum(audit.life)} <span class="text-muted">/</span> <span class="text-cyan">${fmtNum(audit.es)}</span></strong>
          <span class="stat-tile-sub">Pool Efetivo</span>
        </div>
        <div class="stat-tile">
          <span class="stat-tile-label">Spirit Disponível</span>
          <strong class="stat-tile-value tabular text-violet">${fmtNum(audit.spirit)}</strong>
          <span class="stat-tile-sub">Trava de Auras/Buffs</span>
        </div>
      </div>

      <div class="audit-res-attr-row">
        <div class="mini-box">
          <div class="mini-box-title">Resistências (Vermelho = Sem Cap!)</div>
          <div class="res-pills-grid">
            ${resTile('fire', '🔥 Fire', res.fire, 75)}
            ${resTile('cold', '❄️ Cold', res.cold, 75)}
            ${resTile('lightning', '⚡ Light', res.lightning, 75)}
            ${resTile('chaos', '🟣 Chaos', res.chaos, 0)}
          </div>
        </div>
        <div class="mini-box">
          <div class="mini-box-title">Atributos das Gemas &amp; Max Hits</div>
          <div class="attr-row">
            <div class="attr-pill"><span>💪 Str</span><strong class="tabular">${fmtNum(attr.str)}</strong></div>
            <div class="attr-pill"><span>🏹 Dex</span><strong class="tabular text-emerald">${fmtNum(attr.dex)}</strong></div>
            <div class="attr-pill"><span>🔮 Int</span><strong class="tabular text-cyan">${fmtNum(attr.int)}</strong></div>
          </div>
          <div class="maxhits-line tabular">
            <span class="maxhit-chip">Phys: <strong>${fmtCompact(mh.phys)}</strong></span>
            <span class="maxhit-chip">Fire: <strong>${fmtCompact(mh.fire)}</strong></span>
            <span class="maxhit-chip">Cold: <strong>${fmtCompact(mh.cold)}</strong></span>
            <span class="maxhit-chip">Light: <strong>${fmtCompact(mh.lightning)}</strong></span>
            <span class="maxhit-chip">Chaos: <strong>${fmtCompact(mh.chaos)}</strong></span>
          </div>
        </div>
      </div>

      ${
        bottlenecks.length
          ? `<div class="bottlenecks-strip">${bottlenecks
              .map((b) => `<span class="bottleneck-alert">⚠️ ${esc(b)}</span>`)
              .join('')}</div>`
          : ''
      }

      <div class="weakness-section-title">📉 Gargalos por Slot (Weakness Score — Maior = Prioridade de Upgrade)</div>
      <div class="weakness-list">${weaknessHtml}</div>
    `;
  }

  /* ------------------------------------------------------------------------
     API Calls: Run Async Multi-Slot Optimization Job & Poll
     ------------------------------------------------------------------------ */
  async function runOptimization() {
    clearPollTimer();

    const budgetEl = document.getElementById('opt-budget');
    const minEleEl = document.getElementById('opt-min-ele');
    const minChaosEl = document.getElementById('opt-min-chaos');
    const keepAttrsEl = document.getElementById('opt-keep-attrs');
    const keepSpiritEl = document.getElementById('opt-keep-spirit');
    const runBtn = document.getElementById('opt-run-btn');

    const payload = {
      build_path: state.selectedBuildPath,
      budget_div: Math.max(0.5, Number(budgetEl ? budgetEl.value : 8.0) || 8.0),
      goal: state.goal,
      slots: state.slotsAuto ? 'auto' : Array.from(state.selectedSlots),
      min_ele_res: Number(minEleEl ? minEleEl.value : 75),
      min_chaos_res: Number(minChaosEl ? minChaosEl.value : 0),
      keep_attributes: keepAttrsEl ? keepAttrsEl.checked : true,
      keep_spirit: keepSpiritEl ? keepSpiritEl.checked : true,
      use_live_trade: state.useLiveTrade,
    };

    if (runBtn) runBtn.disabled = true;
    showProgress(8, 'Enviando restrições ao Solver Multi-Slot...');

    try {
      const data = await lab().apiFetch('/api/optimizer/run', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      state.activeJobId = data.job_id;
      pollJob(data.job_id);
    } catch (err) {
      hideProgress();
      if (runBtn) runBtn.disabled = false;
      lab().toast(`❌ Erro ao iniciar otimização: ${err.message}`, 'danger');
    }
  }

  function clearPollTimer() {
    if (state.pollTimer) {
      clearTimeout(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function pollJob(jobId) {
    const runBtn = document.getElementById('opt-run-btn');
    try {
      const data = await lab().apiFetch(`/api/optimizer/job/${encodeURIComponent(jobId)}`);
      const job = data.job || {};
      const pct = Math.max(0, Math.min(100, Number(job.progress_pct) || 0));
      const elapsedTxt = job.elapsed_ms ? ` · ${job.elapsed_ms}ms` : '';
      showProgress(pct, job.stage_text || 'Calculando combinações ótimas...', `${pct}%${elapsedTxt}`);

      if (job.status === 'done' && job.result) {
        clearPollTimer();
        if (runBtn) runBtn.disabled = false;
        state.lastResult = job.result;
        state.activeCartIndex = 0;
        if (job.result.audit) {
          state.currentAudit = job.result.audit;
          renderAudit(job.result.audit);
        }
        renderOptimizationResult(job.result, job);
        lab().toast(
          `🧠 Carrinho otimizado pronto em ${job.elapsed_ms || '<200'}ms!`,
          'success'
        );
        setTimeout(() => hideProgress(), 1400);
        return;
      }

      if (job.status === 'error') {
        clearPollTimer();
        if (runBtn) runBtn.disabled = false;
        hideProgress();
        lab().toast(`❌ Solver falhou: ${job.error || 'Erro desconhecido'}`, 'danger');
        return;
      }

      state.pollTimer = setTimeout(() => pollJob(jobId), 180);
    } catch (err) {
      clearPollTimer();
      if (runBtn) runBtn.disabled = false;
      hideProgress();
      lab().toast(`❌ Erro ao consultar progresso: ${err.message}`, 'danger');
    }
  }

  function showProgress(pct, stageText, metaText) {
    const panel = document.getElementById('opt-progress-panel');
    const stageEl = document.getElementById('opt-progress-stage');
    const metaEl = document.getElementById('opt-progress-meta');
    const fillEl = document.getElementById('opt-progress-fill');
    if (panel) panel.classList.remove('hidden');
    if (stageEl) stageEl.textContent = stageText;
    if (metaEl) metaEl.textContent = metaText || `${pct}%`;
    if (fillEl) fillEl.style.width = `${pct}%`;
  }

  function hideProgress() {
    const panel = document.getElementById('opt-progress-panel');
    if (panel) panel.classList.add('hidden');
  }

  /* ------------------------------------------------------------------------
     Render Optimal Multi-Slot Cart, Before->After Bars, Item Cards & Alts
     ------------------------------------------------------------------------ */
  function renderOptimizationResult(result, jobMeta) {
    const wrap = document.getElementById('opt-results-container');
    if (!wrap || !result || !result.best_cart) return;

    const allCarts = [result.best_cart, ...(Array.isArray(result.alternative_carts) ? result.alternative_carts : [])];
    const safeIdx = Math.max(0, Math.min(allCarts.length - 1, state.activeCartIndex));
    const cart = allCarts[safeIdx];
    const budgetTotal = Number(result.params && result.params.budget_div) || (Number(cart.total_cost_div) + Number(cart.budget_remaining_div));
    const items = Array.isArray(cart.items) ? cart.items : [];
    const savings = Number(cart.buy_vs_craft_savings_div) || 0;

    const guaranteeHtml = cart.constraints_ok
      ? `<span class="guarantee-badge ok">✅ 0 Resistências/Gemas Quebradas</span>`
      : `<span class="guarantee-badge warn">⚠️ Restrição Parcial — Veja Resumo</span>`;

    const savingsHtml =
      savings > 0.05
        ? `<span class="savings-badge">⚒️ Economia Buy vs. Craft: ${savings.toFixed(2)} Div</span>`
        : `<span class="savings-badge">💎 Melhor Custo-Benefício: Comprar Pronto</span>`;

    const modeBadge =
      jobMeta && jobMeta.mode === 'live'
        ? '<span class="badge badge-cyan">🌐 Trade2 Live</span>'
        : '<span class="badge badge-gold">⚡ Solver Rápido</span>';

    const viewingAltBanner =
      safeIdx > 0
        ? `<button type="button" class="btn-ghost btn-sm" data-cart-index="0">← Voltar ao #1 Melhor Carrinho</button>`
        : '';

    wrap.classList.remove('hidden');
    wrap.innerHTML = `
      <!-- Impact Hero Banner -->
      <div class="cart-hero-banner">
        <div class="cart-hero-top">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;">
              <h2 class="cart-hero-title">🛒 ${esc(cart.label || 'Carrinho Multi-Slot Otimizado')}</h2>
              ${modeBadge}
              ${viewingAltBanner}
            </div>
            <p class="cart-hero-sub">${esc(cart.constraint_summary_pt || 'Combinação otimizada respeitando todas as travas da build.')}</p>
          </div>
          <div class="cart-hero-badges">
            ${guaranteeHtml}
            ${savingsHtml}
          </div>
        </div>

        <div class="cart-hero-kpis">
          <div class="hero-kpi">
            <span class="hero-kpi-label">Custo Total do Carrinho</span>
            <strong class="hero-kpi-val tabular text-gold">${Number(cart.total_cost_div || 0).toFixed(2)} <span style="font-size:0.85rem;color:var(--text-secondary)">/ ${budgetTotal.toFixed(1)} Div</span></strong>
            <span class="hero-kpi-sub tabular">Sobra: ${Number(cart.budget_remaining_div || 0).toFixed(2)} Div · ${items.length} peça(s)</span>
          </div>
          <div class="hero-kpi">
            <span class="hero-kpi-label">Ganho Líquido Full DPS</span>
            <strong class="hero-kpi-val tabular ${Number(cart.net_dps_pct) >= 0 ? 'text-emerald' : 'text-crimson'}">${fmtSigned(cart.net_dps_pct, '%', 1)}</strong>
            <span class="hero-kpi-sub tabular">${fmtCompact(cart.before_stats?.full_dps)} → ${fmtCompact(cart.after_stats?.full_dps)}</span>
          </div>
          <div class="hero-kpi">
            <span class="hero-kpi-label">Ganho Líquido EHP</span>
            <strong class="hero-kpi-val tabular ${Number(cart.net_ehp_pct) >= 0 ? 'text-cyan' : 'text-crimson'}">${fmtSigned(cart.net_ehp_pct, '%', 1)}</strong>
            <span class="hero-kpi-sub tabular">${fmtCompact(cart.before_stats?.ehp)} → ${fmtCompact(cart.after_stats?.ehp)}</span>
          </div>
          <div class="hero-kpi">
            <span class="hero-kpi-label">Life &amp; Spirit Depois</span>
            <strong class="hero-kpi-val tabular">${fmtNum(cart.after_stats?.life)} <span class="text-violet" style="font-size:0.95rem">· ${fmtNum(cart.after_stats?.spirit)} Sp</span></strong>
            <span class="hero-kpi-sub tabular">ES: ${fmtNum(cart.before_stats?.es)} → ${fmtNum(cart.after_stats?.es)}</span>
          </div>
        </div>
      </div>

      <!-- Before -> After Comparison Bars -->
      <div class="card">
        <div class="card-header-row" style="margin-bottom:12px;">
          <div>
            <h3 class="card-title">📊 Antes → Depois (Equipando o Carrinho Completo Junto)</h3>
            <p class="card-sub">Visualize como perdas em um slot são compensadas matematicamente pelos outros itens do combo.</p>
          </div>
        </div>
        <div class="comparison-grid">
          ${renderBeforeAfterBars(cart.before_stats, cart.after_stats, result.params)}
        </div>
      </div>

      <!-- Synergistic Item Cards -->
      <div class="card">
        <div class="card-header-row" style="margin-bottom:12px;">
          <div>
            <h3 class="card-title">🧩 Peças Sinérgicas no Carrinho (${items.length})</h3>
            <p class="card-sub">Cada peça foi escolhida em conjunto com as demais. Clique em Ir para Hideout (Trade2) ou copie o Whisper em 1 clique.</p>
          </div>
        </div>
        ${
          items.length
            ? `<div class="cart-items-grid">${items.map(renderCartItemCard).join('')}</div>`
            : '<div class="empty-intel">Nenhum upgrade coube neste orçamento mantendo todas as travas. Tente aumentar o orçamento ou relaxar a trava de Chaos Res.</div>'
        }
      </div>

      <!-- Alternative Carts Comparison -->
      ${renderAlternativeCarts(allCarts, safeIdx)}
    `;
  }

  function renderBeforeAfterBars(before, after, params) {
    if (!before || !after) return '';
    const minEle = Number(params && params.min_ele_res != null ? params.min_ele_res : 75);
    const minChaos = Number(params && params.min_chaos_res != null ? params.min_chaos_res : 0);

    const bRes = before.resistances || {};
    const aRes = after.resistances || {};
    const bAttr = before.attributes || {};
    const aAttr = after.attributes || {};

    const rows = [
      { label: '⚔️ Full DPS', b: before.full_dps, a: after.full_dps, max: Math.max(before.full_dps, after.full_dps, 1) * 1.1, fmt: fmtCompact, kind: 'gold' },
      { label: '🛡️ Total EHP', b: before.ehp, a: after.ehp, max: Math.max(before.ehp, after.ehp, 1) * 1.1, fmt: fmtCompact, kind: 'ok' },
      { label: '❤️ Life', b: before.life, a: after.life, max: Math.max(before.life, after.life, 1) * 1.15, fmt: (v) => fmtNum(v), kind: 'ok' },
      { label: '✨ Spirit', b: before.spirit, a: after.spirit, max: Math.max(before.spirit, after.spirit, 100) * 1.15, fmt: (v) => fmtNum(v), kind: 'ok' },
      { label: '🔥 Fire Res', b: bRes.fire, a: aRes.fire, max: 90, suffix: '%', cap: minEle, isRes: true },
      { label: '❄️ Cold Res', b: bRes.cold, a: aRes.cold, max: 90, suffix: '%', cap: minEle, isRes: true },
      { label: '⚡ Lightning Res', b: bRes.lightning, a: aRes.lightning, max: 90, suffix: '%', cap: minEle, isRes: true },
      { label: '🟣 Chaos Res', b: bRes.chaos, a: aRes.chaos, max: 75, suffix: '%', cap: minChaos, isRes: true, minBase: -60 },
      { label: '💪 Strength', b: bAttr.str, a: aAttr.str, max: Math.max(bAttr.str, aAttr.str, 100) * 1.15, fmt: (v) => fmtNum(v), kind: 'ok' },
      { label: '🏹 Dexterity', b: bAttr.dex, a: aAttr.dex, max: Math.max(bAttr.dex, aAttr.dex, 100) * 1.15, fmt: (v) => fmtNum(v), kind: 'ok' },
      { label: '🔮 Intelligence', b: bAttr.int, a: aAttr.int, max: Math.max(bAttr.int, aAttr.int, 100) * 1.15, fmt: (v) => fmtNum(v), kind: 'ok' },
    ];

    return rows
      .map((r) => {
        const bVal = Number(r.b) || 0;
        const aVal = Number(r.a) || 0;
        const diff = aVal - bVal;
        const suffix = r.suffix || '';
        const formatVal = r.fmt || ((v) => `${Math.round(v)}${suffix}`);

        const floor = r.minBase != null ? r.minBase : 0;
        const span = Math.max(1, r.max - floor);
        const bPct = Math.max(3, Math.min(100, ((bVal - floor) / span) * 100));
        const aPct = Math.max(3, Math.min(100, ((aVal - floor) / span) * 100));

        let deltaClass = 'zero';
        if (diff > 0.01) deltaClass = 'pos';
        else if (diff < -0.01) deltaClass = 'neg';

        let barClass = r.kind || 'ok';
        if (r.isRes && aVal < r.cap) {
          barClass = 'danger';
        }

        const deltaTxt = r.fmt
          ? (diff >= 0 ? `+${r.fmt(diff)}` : `-${r.fmt(Math.abs(diff))}`)
          : fmtSigned(diff, suffix);

        return `
          <div class="cmp-row">
            <div class="cmp-head">
              <span class="cmp-label">${r.label}</span>
              <div class="cmp-nums tabular">
                <span class="cmp-before">${esc(formatVal(bVal))}</span>
                <span class="cmp-arrow">→</span>
                <span class="cmp-after ${barClass === 'danger' ? 'text-crimson' : ''}">${esc(formatVal(aVal))}</span>
                <span class="cmp-delta ${deltaClass}">${esc(deltaTxt)}</span>
              </div>
            </div>
            <div class="cmp-bars">
              <div class="cmp-track"><div class="cmp-bar-before" style="width:${bPct.toFixed(1)}%"></div></div>
              <div class="cmp-track"><div class="cmp-bar-after ${barClass}" style="width:${aPct.toFixed(1)}%"></div></div>
            </div>
          </div>
        `;
      })
      .join('');
  }

  function renderCartItemCard(item) {
    const resD = item.res_deltas || {};
    const attrD = item.attr_deltas || {};
    const spiritD = Number(item.spirit_delta) || 0;
    const mods = Array.isArray(item.mods) ? item.mods : [];
    const bvc = item.buy_vs_craft || {};
    const isCraft = String(bvc.verdict || '').toUpperCase() === 'CRAFTAR';

    const deltaChips = [];
    const pushDelta = (val, label, suffix = '') => {
      const n = Number(val) || 0;
      if (n === 0) return;
      deltaChips.push(
        `<span class="delta-chip tabular ${n > 0 ? 'pos' : 'neg'}">${fmtSigned(n, suffix)} ${label}</span>`
      );
    };

    pushDelta(resD.fire, 'Fire', '%');
    pushDelta(resD.cold, 'Cold', '%');
    pushDelta(resD.lightning, 'Light', '%');
    pushDelta(resD.chaos, 'Chaos', '%');
    pushDelta(attrD.str, 'Str');
    pushDelta(attrD.dex, 'Dex');
    pushDelta(attrD.int, 'Int');
    pushDelta(spiritD, 'Spirit');

    const safeUrl =
      item.trade_url && /^https?:\/\//i.test(item.trade_url)
        ? item.trade_url
        : 'https://www.pathofexile.com/trade2/search/poe2';
    const isSimulated = Boolean(item.is_simulated);
    const liveKey = String(item.live_item_key || '');
    const sellerLine = item.seller
      ? `<div class="item-base">Vendedor: <strong>${esc(item.seller)}</strong></div>`
      : (isSimulated ? `<div class="item-base" style="color:#fbbf24;">⚡ Simulação offline (item hipotético)</div>` : '');
    const tradeBtnLabel = isSimulated ? '🔍 Buscar Equivalente no Trade2' : '🛒 Ir para Hideout (Trade2)';
    const secondBtnHtml = isSimulated
      ? `<button type="button" class="btn-ghost btn-sm" data-switch-live="true" title="Ativar Busca Real Trade2 para anúncios reais">🌐 Usar Busca Real</button>`
      : (String(item.whisper || '').trim()
        ? `<button type="button" class="btn-ghost btn-sm" data-copy-whisper="${esc(item.whisper || '')}">📋 Copiar Whisper</button>`
        : `<span class="badge badge-emerald" style="font-size:11px;padding:6px 10px;">⚡ Instant Buyout</span>`);

    return `
      <article class="item-card">
        <div class="item-card-top">
          <div>
            <span class="item-slot-pill">${esc(item.slot)}</span>
            <h4 class="item-name">${esc(item.item_name)}</h4>
            <div class="item-base">${esc(item.base_type)}</div>
            ${sellerLine}
          </div>
          <div class="item-price-badge tabular">${esc(item.price_text || `${Number(item.price_div || 0).toFixed(2)} Div`)}</div>
        </div>

        <div class="item-impact-row tabular">
          <span class="impact-chip dps">⚔️ ${fmtSigned(item.dps_delta_pct, '% DPS', 1)}</span>
          <span class="impact-chip ehp">🛡️ ${fmtSigned(item.ehp_delta_pct, '% EHP', 1)}</span>
        </div>

        ${
          deltaChips.length
            ? `<div class="item-deltas-wrap">${deltaChips.join('')}</div>`
            : ''
        }

        ${
          mods.length
            ? `<div class="item-mods-box">${mods.map((m) => `<div class="item-mod-line">${esc(m)}</div>`).join('')}</div>`
            : ''
        }

        <div class="bvc-box ${isCraft ? 'craft' : 'buy'}">
          <div class="bvc-head">
            <span class="${isCraft ? 'text-violet' : 'text-emerald'}">
              ${isCraft ? '⚒️ Veredito: CRAFTAR' : '🛒 Veredito: COMPRAR'}
            </span>
            <span class="tabular text-muted">Craft est.: ${Number(bvc.craft_est_div || 0).toFixed(2)} Div</span>
          </div>
          <div class="bvc-reason">${esc(bvc.reason_pt || '')}</div>
        </div>

        <div class="item-actions">
          <a class="btn-trade-link"
             href="${esc(safeUrl)}"
             data-live-key="${esc(liveKey)}"
             data-slot="${esc(item.slot || '')}"
             data-base="${esc(item.base_type || '')}"
             data-price-div="${esc(String(item.price_div || ''))}"
             data-rarity="${esc(item.rarity || 'RARE')}"
             data-simulated="${isSimulated ? 'true' : 'false'}"
             target="_blank"
             rel="noopener noreferrer">
            ${tradeBtnLabel}
          </a>
          ${secondBtnHtml}
        </div>
      </article>
    `;
  }

  function renderAlternativeCarts(allCarts, activeIdx) {
    if (!allCarts || allCarts.length <= 1) return '';
    const cardsHtml = allCarts
      .map((c, idx) => {
        const isCurrent = idx === activeIdx;
        const items = Array.isArray(c.items) ? c.items : [];
        return `
          <div class="alt-cart-card ${isCurrent ? 'active-view' : ''}">
            <div class="alt-cart-head">
              <div>
                <div class="alt-cart-title">${idx === 0 ? '🏆 ' : `#${idx + 1} `}${esc(c.label || 'Alternativa')}</div>
                <div style="font-size:0.76rem;color:var(--text-secondary);margin-top:2px;">
                  ${c.constraints_ok ? '✅ Caps &amp; Gemas OK' : '⚠️ Parcial'} · ${items.length} peça(s)
                </div>
              </div>
              <span class="badge badge-gold tabular">${Number(c.total_cost_div || 0).toFixed(2)} Div</span>
            </div>
            <div class="alt-cart-metrics tabular">
              <span class="text-emerald">⚔️ ${fmtSigned(c.net_dps_pct, '% DPS', 1)}</span>
              <span class="text-cyan">🛡️ ${fmtSigned(c.net_ehp_pct, '% EHP', 1)}</span>
            </div>
            <div class="alt-cart-items-mini">
              ${items.map((it) => `<span class="alt-item-pill">${esc(it.slot)}: ${esc(it.price_text || `${it.price_div}d`)}</span>`).join('')}
            </div>
            <button type="button" class="btn-ghost btn-sm btn-full" data-cart-index="${idx}" ${isCurrent ? 'disabled' : ''}>
              ${isCurrent ? '👁️ Visualizando Este Carrinho' : '👁️ Comparar Este Carrinho'}
            </button>
          </div>
        `;
      })
      .join('');

    return `
      <div class="card">
        <div class="card-header-row" style="margin-bottom:12px;">
          <div>
            <h3 class="card-title">🔀 Carrinhos Alternativos (Compare Combinações)</h3>
            <p class="card-sub">Alternativas de foco máximo DPS ou maior economia para comparar antes de comprar.</p>
          </div>
        </div>
        <div class="alt-carts-grid">${cardsHtml}</div>
      </div>
    `;
  }

  window.OptimizerView = {
    init,
    reloadBuilds: () => loadBuilds(false),
  };
})();
