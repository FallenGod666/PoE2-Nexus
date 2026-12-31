/* PoE2 Nexus Unified Suite Shell — Kept-Alive Module Navigator & SSE Controller */
(function () {
  'use strict';

  const MODULE_LABELS = {
    workbench: 'Character Workbench',
    upgrades: 'Procurar Itens & Upgrades',
    farm_hub: 'Farm Hub',
    vaal_temple: 'Templo Vaal 9×9',
    build_architect: 'Build Architect',
    copilot: 'Co-Piloto',
  };

  const state = {
    activeModule: 'workbench',
    profile: '',
    build: '',
    frames: new Map(),
    frameUrls: new Map(),
    pendingLoadToken: 0,
  };

  const $ = (id) => document.getElementById(id);

  function updateProfileChip() {
    const chip = $('suite-profile-chip');
    if (!chip) return;
    if (state.profile) {
      chip.textContent = `👤 ${state.profile}`;
      chip.classList.remove('hidden');
    } else {
      chip.classList.add('hidden');
    }
  }

  function setNavActive(mod) {
    document.querySelectorAll('.nav-pill').forEach((btn) => {
      const isAct = btn.dataset.tab === mod;
      btn.classList.toggle('active', isAct);
      btn.setAttribute('aria-selected', isAct ? 'true' : 'false');
    });
    document.title = `PoE2 Nexus Suite — ${MODULE_LABELS[mod] || mod}`;
  }

  function showLoader(mod, show) {
    const el = $('suite-loader');
    if (!el) return;
    if (show) {
      if ($('loader-title')) $('loader-title').textContent = `⏳ Abrindo ${MODULE_LABELS[mod] || mod}...`;
      el.classList.remove('hidden');
      $('suite-error')?.classList.add('hidden');
    } else {
      el.classList.add('hidden');
    }
  }

  function showError(msg) {
    $('suite-loader')?.classList.add('hidden');
    const el = $('suite-error');
    if (!el) return;
    if ($('error-msg')) $('error-msg').textContent = String(msg || 'Erro desconhecido.');
    el.classList.remove('hidden');
  }

  async function activateModule(mod, opts = {}) {
    const targetMod = MODULE_LABELS[mod] ? mod : 'workbench';
    if (opts.profile !== undefined && opts.profile) state.profile = String(opts.profile);
    if (opts.build !== undefined && opts.build) state.build = String(opts.build);
    state.activeModule = targetMod;
    updateProfileChip();
    setNavActive(targetMod);

    const token = ++state.pendingLoadToken;
    const forceReload = Boolean(opts.forceReload);
    const frameKey = targetMod === 'upgrades' ? 'workbench' : targetMod;

    // Show kept-alive frame immediately if already mounted and context hasn't changed
    const existing = state.frames.get(frameKey);
    if (existing && !forceReload && !opts.contextChanged) {
      state.frames.forEach((f, k) => f.classList.toggle('active', k === frameKey));
      if (frameKey === 'workbench' && existing.contentWindow) {
        try {
          existing.contentWindow.postMessage(
            { type: 'nexus-workbench-tab', tab: targetMod === 'upgrades' ? 'upgrades' : 'home' },
            '*',
          );
        } catch (_) {}
      }
      showLoader(targetMod, false);
      $('suite-error')?.classList.add('hidden');
      return;
    }

    showLoader(targetMod, true);
    try {
      const resp = await fetch('/api/shell/ensure-module', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          module: targetMod,
          profile: state.profile,
          build: state.build,
        }),
      });
      const data = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
      if (token !== state.pendingLoadToken) return;
      if (!resp.ok || !data.ok || !data.url) {
        showError(data.error || `Falha HTTP ${resp.status}`);
        return;
      }

      let frame = state.frames.get(frameKey);
      const prevUrl = state.frameUrls.get(frameKey) || '';
      if (!frame) {
        frame = document.createElement('iframe');
        frame.className = 'module-frame';
        frame.setAttribute('data-module-frame', frameKey);
        frame.setAttribute('title', MODULE_LABELS[targetMod] || targetMod);
        frame.addEventListener('load', () => {
          const activeKey = state.activeModule === 'upgrades' ? 'workbench' : state.activeModule;
          if (activeKey === frameKey) {
            showLoader(state.activeModule, false);
          }
        });
        $('suite-stage')?.appendChild(frame);
        state.frames.set(frameKey, frame);
      }

      if (forceReload || prevUrl !== data.url) {
        state.frameUrls.set(frameKey, data.url);
        frame.src = data.url;
      } else {
        if (frameKey === 'workbench' && frame.contentWindow) {
          try {
            frame.contentWindow.postMessage(
              { type: 'nexus-workbench-tab', tab: targetMod === 'upgrades' ? 'upgrades' : 'home' },
              '*',
            );
          } catch (_) {}
        }
        showLoader(targetMod, false);
      }

      state.frames.forEach((f, k) => f.classList.toggle('active', k === frameKey));
    } catch (err) {
      if (token === state.pendingLoadToken) {
        showError(err.message || String(err));
      }
    }
  }

  function connectShellEvents() {
    if (typeof EventSource === 'undefined') return;
    let es = null;
    const openStream = () => {
      try {
        es = new EventSource('/api/shell/events');
        es.addEventListener('navigate', (ev) => {
          try {
            const d = JSON.parse(ev.data || '{}');
            const profChanged = Boolean(d.profile && d.profile !== state.profile);
            const buildChanged = Boolean(d.build && d.build !== state.build);
            activateModule(d.module || state.activeModule, {
              profile: d.profile || state.profile,
              build: d.build || state.build,
              contextChanged: profChanged || buildChanged,
            });
          } catch (_) {}
        });
        es.onerror = () => {
          try { es.close(); } catch (_) {}
          setTimeout(openStream, 2000);
        };
      } catch (_) {}
    };
    openStream();
  }

  function boot() {
    const qs = new URLSearchParams(window.location.search);
    const initMod = qs.get('module') || 'workbench';
    state.profile = qs.get('profile') || '';
    state.build = qs.get('build') || '';
    updateProfileChip();

    document.querySelectorAll('.nav-pill').forEach((btn) => {
      btn.addEventListener('click', () => activateModule(btn.dataset.tab));
    });

    $('btn-reload-active')?.addEventListener('click', () => {
      activateModule(state.activeModule, { forceReload: true });
    });

    $('btn-retry-module')?.addEventListener('click', () => {
      activateModule(state.activeModule, { forceReload: true });
    });

    connectShellEvents();
    activateModule(initMod);
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
