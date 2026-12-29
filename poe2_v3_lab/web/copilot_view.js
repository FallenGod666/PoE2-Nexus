/* ==========================================================================
   PoE2 Nexus Lab — Pilar 2: Live Co-Pilot, Black Box & Pop-Out HUD
   Real-time SSE (/api/copilot/stream) · Pure SVG Chart · Zero CDN · 60 FPS
   ========================================================================== */
(function () {
  'use strict';

  const copilot = {
    isPopout: false,
    onStateUpdate: null,
    state: null,
    lastPriceCheck: null,
    eventSource: null,
    reconnectDelay: 1000,
    reconnectTimer: null,
    sseStatus: 'connecting', // 'live' | 'connecting' | 'offline'
    lastStateReceivedAt: 0,
    tickerHandle: null,
    // Track seen alert IDs so we only toast genuinely new incoming SSE events
    hydratedOnce: false,
    seenDeathIds: new Set(),
    seenWhisperIds: new Set(),
    lastWaystoneKey: '',
    // Keep config form synced cleanly without overwriting while user is typing
    configDirty: false,
  };

  function lab() {
    return window.PoE2Lab;
  }

  function esc(val) {
    return lab().escapeHtml(val);
  }

  function fmtTime(sec) {
    return lab().formatTime(sec);
  }

  function fmtDiv(val) {
    return lab().formatDiv(val);
  }

  function fmtShortTime(iso) {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return '';
      return d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch {
      return '';
    }
  }

  /* ------------------------------------------------------------------------
     Init & Lifecycle
     ------------------------------------------------------------------------ */
  function init(options = {}) {
    copilot.isPopout = Boolean(options.isPopout);
    copilot.onStateUpdate = typeof options.onStateUpdate === 'function' ? options.onStateUpdate : null;

    if (!copilot.isPopout) {
      wireFullControls();
    } else {
      wirePopoutControls();
    }

    startTimerTicker();
    fetchInitialState();
    connectSSE();
  }

  async function fetchInitialState() {
    try {
      const data = await lab().apiFetch('/api/copilot/state');
      if (data && data.state) {
        applyState(data.state, false);
      }
    } catch (err) {
      updateSSEBadge('offline', '● Sem conexão');
    }
  }

  function connectSSE() {
    if (copilot.eventSource) {
      try {
        copilot.eventSource.close();
      } catch {
        // ignore
      }
      copilot.eventSource = null;
    }

    updateSSEBadge('connecting', '● Conectando SSE...');
    let es;
    try {
      es = new EventSource('/api/copilot/stream');
    } catch {
      scheduleReconnect();
      return;
    }

    copilot.eventSource = es;

    es.onopen = () => {
      copilot.reconnectDelay = 1000;
      updateSSEBadge('live', '● Ao Vivo (SSE)');
    };

    const handlePayload = (ev) => {
      if (!ev || !ev.data) return;
      try {
        const parsed = JSON.parse(ev.data);
        const stateObj = parsed && parsed.state ? parsed.state : parsed;
        if (stateObj && typeof stateObj === 'object') {
          updateSSEBadge('live', '● Ao Vivo (SSE)');
          applyState(stateObj, true);
        }
      } catch {
        // ignore malformed heartbeat
      }
    };

    es.addEventListener('state', handlePayload);
    es.onmessage = handlePayload;

    es.onerror = () => {
      updateSSEBadge('offline', '● Reconectando...');
      try {
        es.close();
      } catch {
        // ignore
      }
      copilot.eventSource = null;
      scheduleReconnect();
    };
  }

  function scheduleReconnect() {
    if (copilot.reconnectTimer) return;
    const delay = copilot.reconnectDelay;
    copilot.reconnectDelay = Math.min(5000, Math.round(copilot.reconnectDelay * 1.6));
    copilot.reconnectTimer = setTimeout(() => {
      copilot.reconnectTimer = null;
      connectSSE();
    }, delay);
  }

  function updateSSEBadge(status, label) {
    copilot.sseStatus = status;
    const elFull = document.getElementById('cp-sse-pill');
    const elPop = document.getElementById('popout-sse-badge');
    [elFull, elPop].forEach((el) => {
      if (!el) return;
      el.className = `sse-badge ${status}`;
      el.textContent = label;
    });
  }

  /* ------------------------------------------------------------------------
     1-Second Smooth Client Timer Ticker (Zero Full-DOM Thrashing)
     ------------------------------------------------------------------------ */
  function startTimerTicker() {
    if (copilot.tickerHandle) clearInterval(copilot.tickerHandle);
    copilot.tickerHandle = setInterval(() => {
      if (!copilot.state || !copilot.state.watcher) return;
      const w = copilot.state.watcher;
      const elapsedSec = Math.max(0, Math.floor((Date.now() - copilot.lastStateReceivedAt) / 1000));
      const liveMapSec = w.zone_type === 'MAP' ? (Number(w.in_map_seconds) || 0) + elapsedSec : (Number(w.in_map_seconds) || 0);
      const liveHoSec = w.zone_type === 'HIDEOUT' ? (Number(w.total_hideout_seconds) || 0) + elapsedSec : (Number(w.total_hideout_seconds) || 0);
      const targetSec = Number(copilot.state.session?.target_map_seconds) || 240;

      const mapEl = document.getElementById('cp-map-timer');
      if (mapEl) {
        mapEl.textContent = fmtTime(liveMapSec);
        mapEl.classList.toggle('over-pace', w.zone_type === 'MAP' && liveMapSec > targetSec);
      }
      const hoEl = document.getElementById('cp-hideout-timer');
      if (hoEl) {
        hoEl.textContent = fmtTime(liveHoSec);
      }
      const popTimer = document.getElementById('hud-live-timer');
      if (popTimer) {
        popTimer.textContent = fmtTime(w.zone_type === 'MAP' ? liveMapSec : liveHoSec);
        popTimer.classList.toggle('text-crimson', w.zone_type === 'MAP' && liveMapSec > targetSec);
      }
    }, 1000);
  }

  /* ------------------------------------------------------------------------
     Control Wiring — Full Dashboard Mode
     ------------------------------------------------------------------------ */
  function wireFullControls() {
    // Watcher Start / Stop
    const watchBtn = document.getElementById('cp-watch-toggle');
    if (watchBtn) {
      watchBtn.addEventListener('click', async () => {
        const isRunning = Boolean(copilot.state?.watcher?.active);
        const pathInput = document.getElementById('cp-client-path');
        const customPath = pathInput ? pathInput.value.trim() : '';
        await sendConfig({
          watch_action: isRunning ? 'stop' : 'start',
          ...(customPath ? { client_txt_path: customPath } : {}),
        });
      });
    }

    const applyPathBtn = document.getElementById('cp-apply-path');
    if (applyPathBtn) {
      applyPathBtn.addEventListener('click', async () => {
        const pathInput = document.getElementById('cp-client-path');
        const customPath = pathInput ? pathInput.value.trim() : '';
        if (!customPath) {
          lab().toast('Informe o caminho completo do Client.txt.', 'warn');
          return;
        }
        await sendConfig({ client_txt_path: customPath, watch_action: 'start' });
      });
    }

    // 1-Click Simulator Buttons
    document.querySelectorAll('.sim-btn[data-sim]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const eventType = btn.dataset.sim;
        if (!eventType) return;
        await triggerSimulation(eventType);
      });
    });

    // Quick Drop Form
    const dropForm = document.getElementById('cp-drop-form');
    if (dropForm) {
      dropForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const nameEl = document.getElementById('cp-drop-name');
        const qtyEl = document.getElementById('cp-drop-qty');
        const valEl = document.getElementById('cp-drop-val');
        const itemName = nameEl ? nameEl.value.trim() : '';
        const qty = Math.max(1, Number(qtyEl ? qtyEl.value : 1) || 1);
        const rawVal = valEl ? valEl.value.trim() : '';
        const valDiv = rawVal === '' ? null : Number(rawVal);
        if (!itemName) return;
        await logDrop(itemName, qty, Number.isFinite(valDiv) ? valDiv : null);
        if (nameEl) nameEl.value = '';
        if (qtyEl) qtyEl.value = '1';
        if (valEl) valEl.value = '';
      });
    }

    // 1-Click Popular Drop Chips
    document.querySelectorAll('.drop-chip[data-drop]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const name = btn.dataset.drop;
        if (name) logDrop(name, 1, null);
      });
    });

    // Session Config Form
    const cfgForm = document.getElementById('cp-config-form');
    if (cfgForm) {
      cfgForm.addEventListener('input', () => {
        copilot.configDirty = true;
      });
      cfgForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const mech = document.getElementById('cp-cfg-mechanic')?.value || 'ritual';
        const maps = Math.max(1, Number(document.getElementById('cp-cfg-maps')?.value) || 20);
        const invest = Math.max(0, Number(document.getElementById('cp-cfg-invest')?.value) || 0);
        const targetMin = Math.max(0.5, Number(document.getElementById('cp-cfg-target-min')?.value) || 4);
        copilot.configDirty = false;
        await sendConfig({
          mechanic_id: mech,
          target_maps: maps,
          investment_div: invest,
          target_map_seconds: Math.round(targetMin * 60),
        });
        lab().toast('⚙️ Configuração da sessão atualizada!', 'success');
      });
    }

    // Reset Session
    const resetBtn = document.getElementById('cp-reset-session');
    if (resetBtn) {
      resetBtn.addEventListener('click', async () => {
        try {
          const data = await lab().apiFetch('/api/copilot/reset', {
            method: 'POST',
            body: JSON.stringify({}),
          });
          copilot.lastPriceCheck = null;
          if (data && data.state) applyState(data.state, false);
          lab().toast('🔄 Sessão de farm zerada.', 'info');
        } catch (err) {
          lab().toast(`❌ Erro ao resetar: ${err.message}`, 'danger');
        }
      });
    }

    // Clipboard Triage (Auto-analyze on paste + manual click)
    const clipInput = document.getElementById('cp-clipboard-input');
    const clipAnalyze = document.getElementById('cp-clipboard-analyze');
    const clipClear = document.getElementById('cp-clipboard-clear');

    if (clipInput) {
      clipInput.addEventListener('paste', () => {
        setTimeout(() => {
          const text = clipInput.value.trim();
          if (text) analyzeClipboard(text);
        }, 30);
      });
    }
    if (clipAnalyze) {
      clipAnalyze.addEventListener('click', () => {
        const text = clipInput ? clipInput.value.trim() : '';
        if (!text) {
          lab().toast('Cole um Waystone ou nome de item primeiro.', 'warn');
          return;
        }
        analyzeClipboard(text);
      });
    }
    if (clipClear) {
      clipClear.addEventListener('click', () => {
        if (clipInput) clipInput.value = '';
        copilot.lastPriceCheck = null;
        renderTriagePanel(copilot.state);
      });
    }

    // Delegated click for 1-click "Registrar como Drop" inside Price Check box
    const triageEl = document.getElementById('cp-triage-result');
    if (triageEl) {
      triageEl.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-log-priced-drop]');
        if (!btn) return;
        const name = btn.getAttribute('data-log-priced-drop');
        const divAttr = btn.getAttribute('data-log-priced-div');
        const valDiv = divAttr && divAttr !== '' ? Number(divAttr) : null;
        if (name) logDrop(name, 1, Number.isFinite(valDiv) ? valDiv : null);
      });
    }
  }

  /* ------------------------------------------------------------------------
     Control Wiring — Compact Pop-Out HUD Mode
     ------------------------------------------------------------------------ */
  function wirePopoutControls() {
    const root = document.getElementById('copilot-popout-root');
    if (!root) return;
    root.addEventListener('click', (ev) => {
      const dropBtn = ev.target.closest('[data-hud-drop]');
      if (dropBtn) {
        const name = dropBtn.getAttribute('data-hud-drop');
        if (name) logDrop(name, 1, null);
        return;
      }
      const simBtn = ev.target.closest('[data-hud-sim]');
      if (simBtn) {
        const evType = simBtn.getAttribute('data-hud-sim');
        if (evType) triggerSimulation(evType);
      }
    });
  }

  /* ------------------------------------------------------------------------
     API Actions
     ------------------------------------------------------------------------ */
  async function sendConfig(body) {
    try {
      const data = await lab().apiFetch('/api/copilot/config', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      if (data && data.state) applyState(data.state, false);
    } catch (err) {
      lab().toast(`❌ Erro de configuração: ${err.message}`, 'danger');
    }
  }

  async function logDrop(itemName, quantity = 1, valueDiv = null) {
    try {
      const payload = { item_name: itemName, quantity };
      if (valueDiv !== null) payload.value_div = valueDiv;
      const data = await lab().apiFetch('/api/copilot/drop', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      if (data && data.state) applyState(data.state, false);
      const drop = data && data.drop;
      if (drop) {
        lab().toast(
          `💎 +${drop.quantity}× ${drop.item_name} (${fmtDiv(drop.total_div)} · ${drop.price_source})`,
          'success'
        );
      }
    } catch (err) {
      lab().toast(`❌ Falha ao registrar drop: ${err.message}`, 'danger');
    }
  }

  async function analyzeClipboard(text) {
    try {
      const data = await lab().apiFetch('/api/copilot/clipboard', {
        method: 'POST',
        body: JSON.stringify({ text }),
      });
      if (data.kind === 'price_check') {
        copilot.lastPriceCheck = data.price_check || null;
      } else {
        copilot.lastPriceCheck = null;
      }
      if (data && data.state) {
        applyState(data.state, false);
      } else {
        renderTriagePanel(copilot.state);
      }
    } catch (err) {
      lab().toast(`❌ Erro ao analisar clipboard: ${err.message}`, 'danger');
    }
  }

  async function triggerSimulation(eventType) {
    try {
      const data = await lab().apiFetch('/api/copilot/simulate', {
        method: 'POST',
        body: JSON.stringify({ event_type: eventType }),
      });
      if (eventType === 'waystone_deadly') {
        copilot.lastPriceCheck = null;
      }
      if (data && data.state) {
        applyState(data.state, true);
      }
    } catch (err) {
      lab().toast(`❌ Erro na simulação: ${err.message}`, 'danger');
    }
  }

  /* ------------------------------------------------------------------------
     State Application & Incoming Alert Detection
     ------------------------------------------------------------------------ */
  function applyState(newState, checkAlerts) {
    copilot.state = newState;
    copilot.lastStateReceivedAt = Date.now();

    detectNewAlerts(newState, checkAlerts);

    if (copilot.isPopout) {
      renderPopoutHud(newState);
    } else {
      renderFlightRecorder(newState);
      renderBreakEvenAndKpis(newState);
      renderTriagePanel(newState);
      renderDeathFeed(newState);
      renderWhisperFeed(newState);
      renderSvgChart(newState);
    }

    if (copilot.onStateUpdate) {
      copilot.onStateUpdate(newState, copilot.sseStatus);
    }
  }

  function detectNewAlerts(st, shouldToast) {
    const deaths = Array.isArray(st.death_autopsies) ? st.death_autopsies : [];
    const whispers = Array.isArray(st.whisper_alerts) ? st.whisper_alerts : [];
    const ws = st.last_waystone;
    const wsKey = ws ? `${ws.name}|${ws.verdict}|${ws.risk_score}` : '';

    if (!copilot.hydratedOnce) {
      deaths.forEach((d) => d.id && copilot.seenDeathIds.add(d.id));
      whispers.forEach((w) => w.id && copilot.seenWhisperIds.add(w.id));
      copilot.lastWaystoneKey = wsKey;
      copilot.hydratedOnce = true;
      return;
    }

    if (!shouldToast) {
      deaths.forEach((d) => d.id && copilot.seenDeathIds.add(d.id));
      whispers.forEach((w) => w.id && copilot.seenWhisperIds.add(w.id));
      copilot.lastWaystoneKey = wsKey;
      return;
    }

    for (const d of deaths) {
      if (d.id && !copilot.seenDeathIds.has(d.id)) {
        copilot.seenDeathIds.add(d.id);
        lab().toast(`💀 Autópsia gerada em ${d.zone_name}: ${d.likely_cause_pt}`, 'danger', 5000);
      }
    }

    for (const w of whispers) {
      if (w.id && !copilot.seenWhisperIds.has(w.id)) {
        copilot.seenWhisperIds.add(w.id);
        if (w.verdict === 'SCAM_ALERT') {
          lab().toast(`🚨 SCAM ALERT de ${w.player}: ${w.item_name} (${Math.round(w.ratio_pct)}% do valor!)`, 'danger', 6000);
        } else if (w.verdict === 'LOWBALL') {
          lab().toast(`⚠️ Lowball de ${w.player}: ${w.offer_text}`, 'warn', 4500);
        } else {
          lab().toast(`✅ Whisper Justo de ${w.player}: ${w.item_name} (${w.offer_text})`, 'success', 3800);
        }
      }
    }

    if (ws && wsKey && wsKey !== copilot.lastWaystoneKey) {
      copilot.lastWaystoneKey = wsKey;
      if (ws.verdict === 'REROLL') {
        lab().toast(`❌ REROLLAR WAYSTONE! ${ws.name} (Risco ${ws.risk_score}/100)`, 'danger', 5000);
      } else {
        lab().toast(`✅ Waystone seguro para rodar: ${ws.name}`, 'success', 3500);
      }
    }
  }

  /* ------------------------------------------------------------------------
     Zone Helper (Shared across Full & Pop-Out)
     ------------------------------------------------------------------------ */
  function describeZone(watcher) {
    const zt = (watcher && watcher.zone_type) || 'UNKNOWN';
    const zn = (watcher && watcher.zone_name) || '';
    if (zt === 'MAP') {
      return {
        cls: 'zone-map',
        headline: '🗺️ EM MAPA ATIVO',
        sub: zn
          ? `${zn}${!watcher.bot_should_pause ? ' · Mapa Ativo · Rastreando Tempo & Lucro' : ''}`
          : 'Rastreando tempo de mapa...',
        short: `🗺️ ${zn || 'EM MAPA'}`,
      };
    }
    if (zt === 'HIDEOUT') {
      return {
        cls: 'zone-hideout',
        headline: '🏠 HIDEOUT — Zona Segura (Timer em Pausa)',
        sub: zn || 'Aguardando próximo portal',
        short: '🏠 HIDEOUT — Zona Segura',
      };
    }
    if (zt === 'TOWN') {
      return {
        cls: 'zone-town',
        headline: '🏛️ CIDADE — Auto-Pausado',
        sub: zn || 'Zona segura',
        short: '🏛️ CIDADE — Pausado',
      };
    }
    return {
      cls: 'zone-unknown',
      headline: '⏸️ Aguardando Zona',
      sub: 'Inicie o Client.txt Watcher ou clique em Entrar Mapa no Simulador',
      short: '⏸️ Aguardando',
    };
  }

  function breakEvenColorClass(pct) {
    if (pct >= 100) return 'emerald';
    if (pct >= 50) return 'gold';
    return 'crimson';
  }

  /* ------------------------------------------------------------------------
     Render: Flight Recorder Strip
     ------------------------------------------------------------------------ */
  function renderFlightRecorder(st) {
    const w = st.watcher || {};
    const s = st.session || {};
    const z = describeZone(w);

    const badge = document.getElementById('cp-zone-badge');
    const head = document.getElementById('cp-zone-headline');
    const sub = document.getElementById('cp-zone-sub');
    if (badge) badge.className = `zone-hero-badge ${z.cls}`;
    if (head) head.textContent = z.headline;
    if (sub) sub.textContent = z.sub;

    const mapTimer = document.getElementById('cp-map-timer');
    const mapPace = document.getElementById('cp-map-pace');
    const hoTimer = document.getElementById('cp-hideout-timer');
    const avgTimer = document.getElementById('cp-avg-map-timer');
    const targetSec = Number(s.target_map_seconds) || 240;

    if (mapTimer) {
      mapTimer.textContent = fmtTime(w.in_map_seconds || 0);
      mapTimer.classList.toggle('over-pace', w.zone_type === 'MAP' && (w.in_map_seconds || 0) > targetSec);
    }
    if (mapPace) mapPace.textContent = `Alvo ${fmtTime(targetSec)}`;
    if (hoTimer) hoTimer.textContent = fmtTime(w.total_hideout_seconds || 0);
    if (avgTimer) avgTimer.textContent = fmtTime(s.avg_map_seconds || 0);

    const watchBtn = document.getElementById('cp-watch-toggle');
    if (watchBtn) {
      if (w.active) {
        watchBtn.textContent = '⏹️ Parar Client.txt Watcher';
        watchBtn.classList.add('active-stop');
      } else {
        watchBtn.textContent = '▶️ Iniciar Client.txt Watcher';
        watchBtn.classList.remove('active-stop');
      }
    }

    const pathStatus = document.getElementById('cp-path-status');
    if (pathStatus) {
      if (w.path_exists) {
        pathStatus.innerHTML = `<span class="text-emerald">✅ Client.txt detectado</span>${w.active ? ' · Monitorando EOF' : ' · Pronto'}`;
      } else {
        pathStatus.innerHTML = `<span class="text-gold">⚠️ Client.txt não detectado</span> · Use o Simulador 1-Clique ou informe o caminho`;
      }
    }

    const pathInput = document.getElementById('cp-client-path');
    if (pathInput && document.activeElement !== pathInput && w.client_txt_path) {
      pathInput.value = w.client_txt_path;
    }
  }

  /* ------------------------------------------------------------------------
     Render: Break-Even, KPIs, Drops Log & Config Sync
     ------------------------------------------------------------------------ */
  function renderBreakEvenAndKpis(st) {
    const s = st.session || {};
    const pct = Math.max(0, Number(s.break_even_pct) || 0);
    const barCls = breakEvenColorClass(pct);
    const fillWidth = Math.min(100, pct);

    const mechSub = document.getElementById('cp-session-mechanic-sub');
    if (mechSub) {
      mechSub.textContent = `Mecânica ativa: ${s.mechanic_name || s.mechanic_id || 'Ritual'} · Meta: ${s.target_maps || 20} mapas`;
    }

    const beBadge = document.getElementById('cp-breakeven-badge');
    if (beBadge) {
      beBadge.className = `breakeven-status-pill tabular ${barCls}`;
      beBadge.textContent =
        pct >= 100
          ? `✅ ${pct.toFixed(1)}% — LUCRO LÍQUIDO!`
          : pct >= 50
            ? `⚡ ${pct.toFixed(1)}% — Quase no Break-Even`
            : `🔥 ${pct.toFixed(1)}% Recuperado`;
    }

    const beFill = document.getElementById('cp-breakeven-fill');
    if (beFill) {
      beFill.className = `breakeven-fill ${barCls}`;
      beFill.style.width = `${fillWidth.toFixed(1)}%`;
    }

    const kMaps = document.getElementById('cp-kpi-maps');
    const kInv = document.getElementById('cp-kpi-invest');
    const kGross = document.getElementById('cp-kpi-gross');
    const kNet = document.getElementById('cp-kpi-net');
    const kDivH = document.getElementById('cp-kpi-divh');

    if (kMaps) kMaps.textContent = `${s.maps_run || 0} / ${s.target_maps || 20}`;
    if (kInv) kInv.textContent = fmtDiv(s.investment_div || 0);
    if (kGross) kGross.textContent = fmtDiv(s.gross_div || 0);
    if (kNet) {
      const net = Number(s.net_div) || 0;
      kNet.textContent = `${net >= 0 ? '+' : ''}${fmtDiv(net)}`;
      kNet.className = `kpi-value tabular ${net >= 0 ? 'text-emerald' : 'text-crimson'}`;
    }
    if (kDivH) {
      kDivH.textContent = `${Number(s.realized_div_per_hour || 0).toFixed(2)} Div/h`;
    }

    // Recent Drops Log
    const logEl = document.getElementById('cp-drops-log');
    if (logEl) {
      const drops = Array.isArray(s.drops_log) ? s.drops_log : [];
      if (!drops.length) {
        logEl.innerHTML = '<div style="font-size:0.78rem;color:var(--text-muted);text-align:center;padding:6px;">Nenhum drop registrado ainda. Clique num atalho 1-clique acima!</div>';
      } else {
        logEl.innerHTML = drops
          .slice(0, 12)
          .map(
            (d) => `
              <div class="drop-log-item">
                <span class="drop-log-name">${esc(d.quantity)}× ${esc(d.item_name)}</span>
                <div class="drop-log-meta tabular">
                  <span class="badge badge-slate">${esc(d.price_source || 'auto')}</span>
                  <strong class="text-gold">+${fmtDiv(d.total_div)}</strong>
                  <span style="font-size:0.72rem;color:var(--text-muted)">${esc(fmtShortTime(d.timestamp))}</span>
                </div>
              </div>
            `
          )
          .join('');
      }
    }

    // Sync config inputs if user isn't actively editing them
    if (!copilot.configDirty) {
      const mEl = document.getElementById('cp-cfg-mechanic');
      const tmEl = document.getElementById('cp-cfg-maps');
      const invEl = document.getElementById('cp-cfg-invest');
      const tminEl = document.getElementById('cp-cfg-target-min');
      if (mEl && s.mechanic_id) mEl.value = s.mechanic_id;
      if (tmEl && s.target_maps != null) tmEl.value = s.target_maps;
      if (invEl && s.investment_div != null) invEl.value = s.investment_div;
      if (tminEl && s.target_map_seconds != null) {
        tminEl.value = (Number(s.target_map_seconds) / 60).toFixed(1);
      }
    }
  }

  /* ------------------------------------------------------------------------
     Render: Intelligence Card 1 — Clipboard Waystone / Price Check Triage
     ------------------------------------------------------------------------ */
  function renderTriagePanel(st) {
    const resEl = document.getElementById('cp-triage-result');
    const defEl = document.getElementById('cp-defenses-strip');
    if (!resEl) return;

    const pc = copilot.lastPriceCheck;
    const ws = st && st.last_waystone;

    if (pc) {
      const hasDiv = pc.divine != null && Number.isFinite(Number(pc.divine));
      const hasChaos = pc.chaos != null && Number.isFinite(Number(pc.chaos));
      resEl.innerHTML = `
        <div class="pricecheck-box">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <strong style="font-size:0.95rem;color:#FEF3C7;">💎 ${esc(pc.item_name || 'Item')}</strong>
            <span class="badge ${pc.found ? 'badge-emerald' : 'badge-amber'}">${esc(pc.source || 'poe.ninja')}</span>
          </div>
          <div class="tabular" style="font-size:1.15rem;font-weight:900;color:var(--gold-bright);">
            ${esc(pc.formatted || (hasDiv ? `${Number(pc.divine).toFixed(2)} Div` : 'Sem cotação'))}
            ${hasChaos ? `<span style="font-size:0.82rem;color:var(--text-secondary);margin-left:6px;">(${Math.round(Number(pc.chaos))}c)</span>` : ''}
          </div>
          <button
            type="button"
            class="btn-emerald btn-sm"
            data-log-priced-drop="${esc(pc.item_name || '')}"
            data-log-priced-div="${hasDiv ? Number(pc.divine) : ''}"
          >
            + Registrar como Drop na Sessão
          </button>
        </div>
      `;
    } else if (ws) {
      const isReroll = String(ws.verdict).toUpperCase() === 'REROLL';
      const deadly = Array.isArray(ws.deadly_mods) ? ws.deadly_mods : [];
      const safeMods = Array.isArray(ws.safe_mods) ? ws.safe_mods : [];

      resEl.innerHTML = `
        <div class="verdict-banner ${isReroll ? 'reroll' : 'run'}">
          <div class="verdict-banner-head">
            <span class="verdict-banner-title">
              ${isReroll ? '❌ REROLLAR (MODS MORTAIS!)' : '✅ RODAR MAPA'}
            </span>
            <span class="badge ${isReroll ? 'badge-crimson' : 'badge-emerald'} tabular">
              Risco ${ws.risk_score || 0}/100${ws.tier ? ` · T${ws.tier}` : ''}
            </span>
          </div>
          <div style="font-size:0.82rem;font-weight:700;color:var(--text-primary);margin-bottom:3px;">
            ${esc(ws.name || 'Waystone')}
          </div>
          <div style="font-size:0.79rem;color:var(--text-secondary);">
            ${esc(ws.summary_pt || '')}
          </div>
          ${deadly
            .map(
              (m) => `
                <div class="deadly-mod-item ${esc(m.severity || 'fatal')}">
                  <div class="deadly-mod-name">⚠️ [${esc(String(m.severity || 'fatal').toUpperCase())}] ${esc(m.mod)}</div>
                  <div class="deadly-mod-reason">${esc(m.reason_pt)}</div>
                </div>
              `
            )
            .join('')}
          ${
            safeMods.length
              ? `<div style="margin-top:7px;display:flex;flex-wrap:wrap;gap:4px;">${safeMods
                  .slice(0, 4)
                  .map((sm) => `<span class="w-tag">✓ ${esc(sm)}</span>`)
                  .join('')}</div>`
              : ''
          }
        </div>
      `;
    } else {
      resEl.innerHTML =
        '<div class="empty-intel">Aguardando Waystone ou Item... Cole com <strong>Ctrl+V</strong> acima ou clique em <strong>⚠️ Waystone Mortal</strong>!</div>';
    }

    if (defEl && st && st.active_build_defenses) {
      const d = st.active_build_defenses;
      const r = d.resistances || {};
      defEl.innerHTML = `
        <span>🛡️ Build: <strong>${esc(d.build_name || 'Demo')}</strong></span>
        <span class="tabular">❤️ ${lab().formatNumber(d.life)} / ES ${lab().formatNumber(d.es)}</span>
        <span class="tabular">🔥${r.fire ?? 0}% ❄️${r.cold ?? 0}% ⚡${r.lightning ?? 0}% 🟣${r.chaos ?? 0}%</span>
      `;
    }
  }

  /* ------------------------------------------------------------------------
     Render: Intelligence Card 2 — Death Autopsy Timeline
     ------------------------------------------------------------------------ */
  function renderDeathFeed(st) {
    const feed = document.getElementById('cp-death-feed');
    const countEl = document.getElementById('cp-death-count');
    const deaths = Array.isArray(st.death_autopsies) ? st.death_autopsies : [];

    if (countEl) countEl.textContent = `${deaths.length} morte${deaths.length === 1 ? '' : 's'}`;
    if (!feed) return;

    if (!deaths.length) {
      feed.innerHTML =
        '<div class="empty-intel">✅ Nenhuma morte registrada nesta sessão. Clique em <strong>💀 Simular Morte</strong> para ver a autópsia inteligente!</div>';
      return;
    }

    feed.innerHTML = deaths
      .map((d) => {
        const mods = Array.isArray(d.waystone_mods_involved) ? d.waystone_mods_involved : [];
        return `
          <article class="death-entry">
            <div class="death-entry-head">
              <strong style="color:var(--text-primary);">💀 ${esc(d.zone_name || 'Mapa')}</strong>
              <span class="badge badge-crimson">${esc(d.weakest_defense || 'Defesa')}</span>
            </div>
            <div class="death-cause">${esc(d.likely_cause_pt || '')}</div>
            ${
              mods.length
                ? `<div style="display:flex;flex-wrap:wrap;gap:4px;">${mods
                    .map((m) => `<span class="w-tag" style="color:#FCA5A5;">${esc(m)}</span>`)
                    .join('')}</div>`
                : ''
            }
            <div class="death-rec">💡 ${esc(d.recommendation_pt || '')}</div>
            <div style="font-size:0.7rem;color:var(--text-muted);text-align:right;" class="tabular">${esc(fmtShortTime(d.timestamp))}</div>
          </article>
        `;
      })
      .join('');
  }

  /* ------------------------------------------------------------------------
     Render: Intelligence Card 3 — Anti-Scam Whisper Shield
     ------------------------------------------------------------------------ */
  function renderWhisperFeed(st) {
    const feed = document.getElementById('cp-whisper-feed');
    const countEl = document.getElementById('cp-whisper-count');
    const list = Array.isArray(st.whisper_alerts) ? st.whisper_alerts : [];

    if (countEl) countEl.textContent = `${list.length} whisper${list.length === 1 ? '' : 's'}`;
    if (!feed) return;

    if (!list.length) {
      feed.innerHTML =
        '<div class="empty-intel">🛡️ Escudo Anti-Scam ativo. Teste com <strong>🚨 Simular Whisper Scam</strong> ou <strong>✅ Whisper Justo</strong>!</div>';
      return;
    }

    const badgeFor = (verdict) => {
      switch (verdict) {
        case 'SCAM_ALERT':
          return '<span class="badge badge-crimson">🚨 SCAM ALERT</span>';
        case 'LOWBALL':
          return '<span class="badge badge-amber">⚠️ LOWBALL</span>';
        case 'OVERPAY':
          return '<span class="badge badge-cyan">💎 OVERPAY</span>';
        default:
          return '<span class="badge badge-emerald">✅ JUSTO</span>';
      }
    };

    feed.innerHTML = list
      .map(
        (w) => `
          <article class="whisper-entry ${esc(w.verdict || 'FAIR')}">
            <div class="whisper-head">
              <span class="whisper-player">@From ${esc(w.player || 'Exile')}</span>
              ${badgeFor(w.verdict)}
            </div>
            <div class="whisper-item">${esc(w.item_name || 'Item')}</div>
            <div class="whisper-compare tabular">
              <span>Oferta: <strong style="color:var(--text-primary)">${esc(w.offer_text || fmtDiv(w.offer_div))}</strong></span>
              <span>Mercado: <strong class="text-gold">${fmtDiv(w.market_div)}</strong></span>
              <span>Ratio: <strong>${Math.round(Number(w.ratio_pct) || 0)}%</strong></span>
            </div>
            <div class="whisper-msg">${esc(w.message_pt || '')}</div>
          </article>
        `
      )
      .join('');
  }

  /* ------------------------------------------------------------------------
     Render: Pure-SVG Realized Div/h vs. League Meta Bar Chart
     ------------------------------------------------------------------------ */
  function renderSvgChart(st) {
    const wrap = document.getElementById('cp-svg-chart-wrap');
    if (!wrap) return;

    const rows = Array.isArray(st.realized_vs_meta) ? st.realized_vs_meta : [];
    if (!rows.length) {
      wrap.innerHTML = '<div class="empty-intel">Sem dados de mecânicas ainda.</div>';
      return;
    }

    const width = 820;
    const height = 250;
    const padL = 48;
    const padR = 18;
    const padT = 22;
    const padB = 46;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    const maxVal = Math.max(
      4,
      ...rows.map((r) => Math.max(Number(r.realized_div_h) || 0, Number(r.meta_div_h) || 0))
    );
    const yCeiling = Math.ceil((maxVal * 1.18) / 2) * 2;
    const ticks = 4;

    const groupW = plotW / rows.length;
    const barW = Math.min(28, Math.max(12, groupW * 0.28));
    const gap = 5;

    let gridLines = '';
    for (let i = 0; i <= ticks; i++) {
      const v = (yCeiling / ticks) * i;
      const y = padT + plotH - (v / yCeiling) * plotH;
      gridLines += `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${width - padR}" y2="${y.toFixed(1)}" stroke="rgba(148,163,184,0.13)" stroke-dasharray="${i === 0 ? '' : '4 4'}" />
        <text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#94A3B8" font-size="11" font-weight="600">${v.toFixed(0)}d</text>
      `;
    }

    const barsSvg = rows
      .map((r, idx) => {
        const real = Math.max(0, Number(r.realized_div_h) || 0);
        const meta = Math.max(0, Number(r.meta_div_h) || 0);
        const cx = padL + groupW * idx + groupW / 2;
        const realH = (real / yCeiling) * plotH;
        const metaH = (meta / yCeiling) * plotH;
        const realY = padT + plotH - realH;
        const metaY = padT + plotH - metaH;
        const realColor = real >= meta && real > 0 ? '#10B981' : '#F59E0B';
        const shortName = String(r.name || r.mechanic_id || '').length > 13
          ? `${String(r.name || r.mechanic_id).slice(0, 12)}…`
          : String(r.name || r.mechanic_id || '');

        return `
          <g class="chart-bar-group"
             data-name="${esc(r.name || r.mechanic_id)}"
             data-real="${real.toFixed(2)}"
             data-meta="${meta.toFixed(2)}"
             data-maps="${Number(r.maps_count) || 0}">
            <rect class="bar-real" x="${(cx - barW - gap / 2).toFixed(1)}" y="${realY.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(2, realH).toFixed(1)}" rx="4" fill="${realColor}" />
            <rect class="bar-meta" x="${(cx + gap / 2).toFixed(1)}" y="${metaY.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(2, metaH).toFixed(1)}" rx="4" fill="#06B6D4" fill-opacity="0.72" />
            ${
              real > 0
                ? `<text x="${(cx - barW / 2 - gap / 2).toFixed(1)}" y="${Math.max(12, realY - 5).toFixed(1)}" text-anchor="middle" fill="${realColor}" font-size="10.5" font-weight="800">${real.toFixed(1)}</text>`
                : ''
            }
            <text x="${(cx + barW / 2 + gap / 2).toFixed(1)}" y="${Math.max(12, metaY - 5).toFixed(1)}" text-anchor="middle" fill="#67E8F9" font-size="10" font-weight="700">${meta.toFixed(1)}</text>
            <text x="${cx.toFixed(1)}" y="${height - 22}" text-anchor="middle" fill="#CBD5E1" font-size="11" font-weight="700">${esc(shortName)}</text>
            <text x="${cx.toFixed(1)}" y="${height - 8}" text-anchor="middle" fill="#64748B" font-size="9.5">${Number(r.maps_count) || 0} mapas</text>
          </g>
        `;
      })
      .join('');

    wrap.innerHTML = `
      <svg class="svg-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Seu Div/h Real vs Meta da Liga">
        ${gridLines}
        ${barsSvg}
      </svg>
    `;

    // Interactive SVG Tooltip
    const tooltip = document.getElementById('cp-chart-tooltip');
    if (tooltip) {
      wrap.querySelectorAll('.chart-bar-group').forEach((g) => {
        g.addEventListener('mouseenter', (ev) => {
          const name = g.getAttribute('data-name') || '';
          const real = Number(g.getAttribute('data-real')) || 0;
          const meta = Number(g.getAttribute('data-meta')) || 0;
          const maps = Number(g.getAttribute('data-maps')) || 0;
          const diff = real - meta;
          tooltip.innerHTML = `
            <div style="font-weight:800;color:#FEF3C7;margin-bottom:3px;">${esc(name)}</div>
            <div class="tabular">Seu Real: <strong class="text-gold">${real.toFixed(2)} Div/h</strong> (${maps} mapas)</div>
            <div class="tabular">Meta da Liga: <strong class="text-cyan">${meta.toFixed(2)} Div/h</strong></div>
            <div class="tabular" style="margin-top:2px;color:${diff >= 0 ? 'var(--emerald-bright)' : 'var(--crimson-bright)'};">
              ${diff >= 0 ? '+' : ''}${diff.toFixed(2)} Div/h vs Meta
            </div>
          `;
          tooltip.classList.remove('hidden');
          positionTooltip(tooltip, ev);
        });
        g.addEventListener('mousemove', (ev) => positionTooltip(tooltip, ev));
        g.addEventListener('mouseleave', () => tooltip.classList.add('hidden'));
      });
    }
  }

  function positionTooltip(tooltip, ev) {
    const x = Math.min(window.innerWidth - 220, ev.clientX + 14);
    const y = Math.max(12, ev.clientY - 76);
    tooltip.style.left = `${x}px`;
    tooltip.style.top = `${y}px`;
  }

  /* ------------------------------------------------------------------------
     Render: Compact Pop-Out Mini-HUD (?popout=copilot)
     ------------------------------------------------------------------------ */
  function renderPopoutHud(st) {
    const root = document.getElementById('copilot-popout-root');
    if (!root || !st) return;

    const w = st.watcher || {};
    const s = st.session || {};
    const econ = st.economy || {};
    const z = describeZone(w);

    const econEl = document.getElementById('popout-econ-text');
    if (econEl) {
      econEl.textContent = `1 Div = ${Math.round(Number(econ.divine_to_chaos) || 0)}c`;
    }

    const pct = Math.max(0, Number(s.break_even_pct) || 0);
    const barCls = breakEvenColorClass(pct);
    const targetSec = Number(s.target_map_seconds) || 240;
    const displaySec = w.zone_type === 'MAP' ? (w.in_map_seconds || 0) : (w.total_hideout_seconds || 0);
    const net = Number(s.net_div) || 0;

    // Pick newest alert across Whispers, Deaths, and Waystone
    let alertHtml = '<div class="hud-alert-card ok">🛡️ Sem alertas críticos. Farm tranquilo!</div>';
    const latestWhisper = Array.isArray(st.whisper_alerts) && st.whisper_alerts[0];
    const latestDeath = Array.isArray(st.death_autopsies) && st.death_autopsies[0];
    const ws = st.last_waystone;

    if (latestWhisper && latestWhisper.verdict === 'SCAM_ALERT') {
      alertHtml = `
        <div class="hud-alert-card danger">
          <strong>🚨 SCAM ALERT · @${esc(latestWhisper.player)}</strong>
          <div>${esc(latestWhisper.item_name)} — Oferta ${esc(latestWhisper.offer_text)} vs ${fmtDiv(latestWhisper.market_div)} (${Math.round(latestWhisper.ratio_pct)}%)</div>
        </div>
      `;
    } else if (ws && ws.verdict === 'REROLL') {
      alertHtml = `
        <div class="hud-alert-card danger">
          <strong>❌ REROLLAR WAYSTONE · ${esc(ws.name)}</strong>
          <div>Risco ${ws.risk_score}/100 — ${esc(ws.summary_pt || 'Mods mortais detectados')}</div>
        </div>
      `;
    } else if (latestDeath) {
      alertHtml = `
        <div class="hud-alert-card warn">
          <strong>💀 Última Autópsia (${esc(latestDeath.zone_name)})</strong>
          <div>${esc(latestDeath.likely_cause_pt)}</div>
        </div>
      `;
    } else if (latestWhisper) {
      alertHtml = `
        <div class="hud-alert-card ok">
          <strong>✅ Whisper ${esc(latestWhisper.verdict)} · @${esc(latestWhisper.player)}</strong>
          <div>${esc(latestWhisper.item_name)} (${esc(latestWhisper.offer_text)})</div>
        </div>
      `;
    }

    root.innerHTML = `
      <div class="hud-card">
        <div class="hud-zone-row">
          <div class="zone-hero-badge ${z.cls}" style="padding:7px 10px;flex:1;">
            <span class="zone-pulse-dot"></span>
            <div class="zone-hero-copy">
              <strong style="font-size:0.84rem;">${esc(z.headline)}</strong>
              <span style="font-size:0.72rem;">${esc(w.zone_name || 'Aguardando')}</span>
            </div>
          </div>
          <div style="text-align:right;">
            <div id="hud-live-timer" class="hud-timer-big tabular ${w.zone_type === 'MAP' && displaySec > targetSec ? 'text-crimson' : ''}">${fmtTime(displaySec)}</div>
            <div style="font-size:0.68rem;color:var(--text-muted);" class="tabular">Alvo ${fmtTime(targetSec)}</div>
          </div>
        </div>
      </div>

      <div class="hud-card">
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.78rem;font-weight:800;">
          <span>💰 Break-Even (${esc(s.mechanic_name || s.mechanic_id || 'Farm')})</span>
          <span class="tabular ${barCls === 'emerald' ? 'text-emerald' : barCls === 'gold' ? 'text-gold' : 'text-crimson'}">${pct.toFixed(1)}%</span>
        </div>
        <div class="breakeven-track" style="height:15px;">
          <div class="breakeven-fill ${barCls}" style="width:${Math.min(100, pct).toFixed(1)}%"></div>
        </div>
        <div class="hud-kpi-pair tabular">
          <div class="hud-kpi">
            <span>Div/h Real</span>
            <strong class="text-gold">${Number(s.realized_div_per_hour || 0).toFixed(2)}</strong>
          </div>
          <div class="hud-kpi">
            <span>Líquido</span>
            <strong class="${net >= 0 ? 'text-emerald' : 'text-crimson'}">${net >= 0 ? '+' : ''}${net.toFixed(2)}d</strong>
          </div>
          <div class="hud-kpi">
            <span>Mapas</span>
            <strong>${s.maps_run || 0}/${s.target_maps || 20}</strong>
          </div>
        </div>
      </div>

      <div class="hud-card">
        <div style="font-size:0.74rem;font-weight:800;color:var(--text-secondary);text-transform:uppercase;">⚡ +Drop Rápido (1-Clique)</div>
        <div class="hud-drop-grid">
          <button type="button" class="drop-chip" data-hud-drop="Divine Orb">💎 +1 Divine</button>
          <button type="button" class="drop-chip" data-hud-drop="An Audience with the King">👑 +Audience</button>
          <button type="button" class="drop-chip" data-hud-drop="Omen of Whittling">🔮 +Omen</button>
          <button type="button" class="drop-chip" data-hud-drop="Breachstone">🟣 +Breachstone</button>
        </div>
      </div>

      ${alertHtml}

      <div class="hud-card">
        <div style="font-size:0.72rem;font-weight:800;color:var(--violet-bright);text-transform:uppercase;">🧪 Simulador Rápido</div>
        <div class="hud-drop-grid">
          <button type="button" class="sim-btn sim-emerald btn-xs" data-hud-sim="enter_map">🗺️ Mapa</button>
          <button type="button" class="sim-btn sim-cyan btn-xs" data-hud-sim="enter_hideout">🏠 Hideout</button>
          <button type="button" class="sim-btn sim-gold btn-xs" data-hud-sim="drop_jackpot">💎 Jackpot</button>
          <button type="button" class="sim-btn sim-crimson btn-xs" data-hud-sim="whisper_scam">🚨 Scam</button>
        </div>
      </div>
    `;
  }

  window.CopilotView = {
    init,
    describeZone,
  };
})();
