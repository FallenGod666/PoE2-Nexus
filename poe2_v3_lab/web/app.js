/* ==========================================================================
   PoE2-Bot v3.0 Lab — Global App Shell, Top Bar Telemetry & Shared Utilities
   Pure Vanilla ES6 · Zero CDN · 60 FPS
   ========================================================================== */
(function () {
  'use strict';

  const TAB_STORAGE_KEY = 'poe2_v3_lab_active_tab';

  /* ------------------------------------------------------------------------
     Shared Utilities (window.PoE2Lab)
     ------------------------------------------------------------------------ */
  function escapeHtml(value) {
    if (value == null) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(val, decimals = 0) {
    const n = Number(val);
    if (!Number.isFinite(n)) return '0';
    return n.toLocaleString('pt-BR', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function formatDiv(val) {
    const n = Number(val);
    if (!Number.isFinite(n)) return '0.00 Div';
    return `${n.toFixed(2)} Div`;
  }

  function formatTime(totalSeconds) {
    const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0));
    const hrs = Math.floor(sec / 3600);
    const mins = Math.floor((sec % 3600) / 60);
    const rem = sec % 60;
    const mm = String(mins).padStart(2, '0');
    const ss = String(rem).padStart(2, '0');
    if (hrs > 0) {
      return `${String(hrs).padStart(2, '0')}:${mm}:${ss}`;
    }
    return `${mm}:${ss}`;
  }

  async function apiFetch(url, options = {}) {
    const headers = Object.assign(
      { Accept: 'application/json' },
      options.body ? { 'Content-Type': 'application/json' } : {},
      options.headers || {}
    );
    const res = await fetch(url, Object.assign({}, options, { headers, cache: 'no-store' }));
    let data = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    if (!res.ok) {
      const msg = (data && data.error) || `HTTP ${res.status}`;
      throw new Error(msg);
    }
    return data;
  }

  async function copyText(text) {
    if (!text) return false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch {
      // Fallback below
    }
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return Boolean(ok);
    } catch {
      return false;
    }
  }

  function toast(message, kind = 'info', duration = 3500) {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateY(6px)';
      el.style.transition = 'opacity 180ms ease, transform 180ms ease';
      setTimeout(() => {
        if (el.parentNode) el.parentNode.removeChild(el);
      }, 200);
    }, duration);
  }

  window.PoE2Lab = {
    escapeHtml,
    formatNumber,
    formatDiv,
    formatTime,
    apiFetch,
    copyText,
    toast,
  };

  /* ------------------------------------------------------------------------
     Global App Shell & Navigation
     ------------------------------------------------------------------------ */
  let currentTab = 'optimizer';

  function isPopoutMode() {
    const params = new URLSearchParams(window.location.search);
    return params.get('popout') === 'copilot';
  }

  function switchTab(tabName) {
    const target = tabName === 'copilot' ? 'copilot' : 'optimizer';
    currentTab = target;

    const tabOpt = document.getElementById('tab-optimizer');
    const tabCop = document.getElementById('tab-copilot');
    const viewOpt = document.getElementById('view-optimizer');
    const viewCop = document.getElementById('view-copilot');

    if (tabOpt) {
      const active = target === 'optimizer';
      tabOpt.classList.toggle('active', active);
      tabOpt.setAttribute('aria-selected', String(active));
    }
    if (tabCop) {
      const active = target === 'copilot';
      tabCop.classList.toggle('active', active);
      tabCop.setAttribute('aria-selected', String(active));
    }
    if (viewOpt) viewOpt.classList.toggle('active', target === 'optimizer');
    if (viewCop) viewCop.classList.toggle('active', target === 'copilot');

    if (target === 'copilot') {
      const dot = document.getElementById('copilot-alert-dot');
      if (dot) dot.classList.add('hidden');
    }

    try {
      sessionStorage.setItem(TAB_STORAGE_KEY, target);
    } catch {
      // ignore storage restriction
    }
  }

  function updateTopBarFromCopilotState(st) {
    if (!st) return;

    // 1. Live Zone Status Pill
    const zonePill = document.getElementById('topbar-zone-pill');
    const zoneText = document.getElementById('topbar-zone-text');
    if (zonePill && zoneText && window.CopilotView) {
      const info = window.CopilotView.describeZone(st.watcher || {});
      zonePill.className = `status-pill ${info.cls}`;
      zoneText.textContent = info.short;
      zonePill.title = `${info.headline} — ${info.sub}`;
    }

    // 2. Live Economy 1 Div = Xc Pill
    const econText = document.getElementById('topbar-econ-text');
    const econDot = document.getElementById('topbar-econ-dot');
    const econPill = document.getElementById('topbar-econ-pill');
    if (st.economy && econText) {
      const d2c = Number(st.economy.divine_to_chaos);
      const status = st.economy.status || 'baseline';
      econText.textContent = Number.isFinite(d2c) && d2c > 0 ? `1 Div = ${Math.round(d2c)}c` : '1 Div = --c';
      if (econDot) econDot.className = `econ-dot ${status}`;
      if (econPill) {
        econPill.title = `Liga: ${st.economy.league || 'PoE 2'} · Fonte: ${status}`;
      }
    }

    // 3. Subtle Alert Dot on Pilar 2 Tab if user is currently on Pilar 1 and a Scam/Reroll exists
    if (currentTab !== 'copilot') {
      const hasScam = Array.isArray(st.whisper_alerts) && st.whisper_alerts.some((w) => w.verdict === 'SCAM_ALERT');
      const hasReroll = st.last_waystone && st.last_waystone.verdict === 'REROLL';
      const dot = document.getElementById('copilot-alert-dot');
      if (dot) dot.classList.toggle('hidden', !(hasScam || hasReroll));
    }
  }

  async function checkHealth() {
    try {
      await apiFetch('/api/health');
    } catch {
      toast('⚠️ Servidor PoE2 Nexus Lab offline ou iniciando...', 'warn');
    }
  }

  function bootstrap() {
    const popout = isPopoutMode();

    if (popout) {
      document.body.classList.add('popout-mode');
      document.title = 'PoE2 Co-Piloto Mini-HUD';
      if (window.CopilotView) {
        window.CopilotView.init({ isPopout: true });
      }
      return;
    }

    // Wire Module Switcher Tabs
    document.querySelectorAll('.pillar-pill[data-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        switchTab(btn.dataset.tab);
      });
    });

    // Clicking Top Bar Zone Pill jumps straight to Pilar 2
    const topZonePill = document.getElementById('topbar-zone-pill');
    if (topZonePill) {
      topZonePill.style.cursor = 'pointer';
      topZonePill.addEventListener('click', () => switchTab('copilot'));
    }

    // Wire Pop-Out Mini-HUD Button
    const popoutBtn = document.getElementById('btn-popout-hud');
    if (popoutBtn) {
      popoutBtn.addEventListener('click', () => {
        window.open('/?popout=copilot', 'PoE2CopilotHUD', 'width=410,height=560');
      });
    }

    // Resolve initial tab: ?only=copilot hides legacy Pilar 1 Optimizer completely!
    const qsParams = new URLSearchParams(window.location.search);
    const onlyCopilot = (qsParams.get('only') || '').trim().toLowerCase() === 'copilot';
    const urlTab = (qsParams.get('tab') || '').trim().toLowerCase();
    const hashTab = (window.location.hash || '').replace(/^#/, '').trim().toLowerCase();

    if (onlyCopilot) {
      const tabOpt = document.getElementById('tab-optimizer');
      const viewOpt = document.getElementById('view-optimizer');
      const tabCop = document.getElementById('tab-copilot');
      if (tabOpt) tabOpt.classList.add('hidden');
      if (viewOpt) viewOpt.classList.add('hidden');
      if (tabCop) {
        const txtEl = tabCop.querySelector('.pill-text');
        if (txtEl) txtEl.textContent = 'Co-Piloto de Mapa & Caixa-Preta';
      }
      switchTab('copilot');
      checkHealth();
      if (window.CopilotView) {
        window.CopilotView.init({
          isPopout: false,
          onStateUpdate: updateTopBarFromCopilotState,
        });
      }
      return;
    }

    let savedTab = 'optimizer';
    if (urlTab === 'copilot' || urlTab === 'optimizer') {
      savedTab = urlTab;
    } else if (hashTab === 'copilot' || hashTab === 'optimizer') {
      savedTab = hashTab;
    } else {
      try {
        const s = sessionStorage.getItem(TAB_STORAGE_KEY);
        if (s === 'copilot' || s === 'optimizer') savedTab = s;
      } catch {
        // ignore
      }
    }
    switchTab(savedTab);

    checkHealth();

    // Initialize both pillars (Pilar 2 SSE stays live in background for topbar telemetry!)
    if (window.OptimizerView) {
      window.OptimizerView.init();
    }
    if (window.CopilotView) {
      window.CopilotView.init({
        isPopout: false,
        onStateUpdate: updateTopBarFromCopilotState,
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrap);
  } else {
    bootstrap();
  }
})();
