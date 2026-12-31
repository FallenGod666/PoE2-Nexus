/* PoE2 Nexus Character Workbench — 60 FPS Vanilla ES6 Controller (Zero CDN) */
(function () {
  'use strict';

  const state = {
    engineReady: false,
    builds: [],
    activeTab: 'home',
    weaponSet: 'set1',
    notablesExpanded: true,
    snapshot: null,
    selectedSlot: 'Weapon 1',
    installPollTimer: null,
    // Interactive 60 FPS Passive Tree state
    treeGraph: null,
    treeNodeMap: new Map(),
    treeAllocSet: new Set(),
    treeSearchQuery: '',
    treeSearchHits: new Set(),
    treePowerMap: null,
    treePowerActive: false,
    treeCam: { x: 0, y: 0, scale: 0.045, centered: false },
    treeHoverId: null,
    // Integrated Upgrade Finder state (PoB2 + Trade2 Anti-429)
    upgMeta: null,
    upgObjective: 'dps',
    upgReqOpen: false,
    upgReqSlots: [null, null, null, null],
    upgPickerSlotIdx: -1,
    upgJobId: null,
    upgPollTimer: null,
    upgResult: null,
    upgSelectedIdx: 0,
    upgQuotaTimer: null,
    gemCatalogLoaded: false,
  };

  function iconUrl(kind, params = {}) {
    const q = new URLSearchParams({ kind });
    if (params.name) q.set('name', params.name);
    if (params.base) q.set('base', params.base);
    if (params.rarity) q.set('rarity', params.rarity);
    if (params.slot) q.set('slot', params.slot);
    if (params.color) q.set('color', params.color);
    return `/api/icon?${q.toString()}`;
  }

  function gemColorClass(color) {
    if (color === 'str' || color === 'dex' || color === 'int') return `gem-${color}`;
    return 'gem-white';
  }

  const $ = (id) => document.getElementById(id);

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtInt(v) {
    return Math.round(Number(v) || 0).toLocaleString('en-US');
  }

  function fmtDec(v, d = 1) {
    return (Number(v) || 0).toLocaleString('en-US', {
      minimumFractionDigits: d,
      maximumFractionDigits: d,
    });
  }

  function toast(msg, kind = 'info') {
    const root = $('toast-root');
    if (!root) return;
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  async function api(path, opts = {}) {
    const init = {
      method: opts.method || 'GET',
      headers: { 'Content-Type': 'application/json' },
    };
    if (opts.body !== undefined) {
      init.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, init);
    const data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
    if (!res.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  /* ------------------------------------------------------------------------
     Engine Status & Silent 1-Click Installer
     ------------------------------------------------------------------------ */
  async function checkEngineStatus() {
    try {
      const st = await api('/api/engine/status');
      state.engineReady = Boolean(st.ready);
      const pill = $('engine-pill');
      const btnTop = $('btn-install-engine');
      const banner = $('engine-setup-banner');

      if (st.ready) {
        if (pill) {
          pill.textContent = '🟢 Motor Local Pronto';
          pill.className = 'pill pill-ok';
        }
        if (btnTop) btnTop.classList.add('hidden');
        if (banner) banner.classList.add('hidden');
        if (state.installPollTimer) {
          clearInterval(state.installPollTimer);
          state.installPollTimer = null;
        }
        return true;
      }

      if (pill) {
        pill.textContent = '⚠️ Motor Ausente';
        pill.className = 'pill pill-warn';
      }
      if (btnTop) btnTop.classList.remove('hidden');
      if (banner) banner.classList.remove('hidden');

      const inst = st.install || {};
      const progWrap = $('engine-progress-wrap');
      if (inst.running) {
        if (progWrap) progWrap.classList.remove('hidden');
        if ($('engine-progress-fill')) $('engine-progress-fill').style.width = `${inst.progress_pct || 0}%`;
        if ($('engine-progress-text')) $('engine-progress-text').textContent = `${inst.progress_pct || 0}%`;
        if ($('engine-setup-msg')) $('engine-setup-msg').textContent = inst.stage || 'Baixando...';
      } else if (inst.error) {
        if ($('engine-setup-msg')) $('engine-setup-msg').textContent = `Erro: ${inst.error}`;
      }
      return false;
    } catch (err) {
      toast(`Erro ao verificar motor: ${err.message}`, 'err');
      return false;
    }
  }

  async function triggerSilentInstall() {
    try {
      await api('/api/engine/install', { method: 'POST', body: {} });
      toast('⬇️ Baixando motor de cálculo em segundo plano...', 'info');
      if (!state.installPollTimer) {
        state.installPollTimer = setInterval(async () => {
          const ready = await checkEngineStatus();
          if (ready) {
            toast('✅ Motor de cálculo instalado e pronto!', 'ok');
            await loadBuildsList(true);
          }
        }, 1200);
      }
    } catch (err) {
      toast(`Falha ao iniciar download: ${err.message}`, 'err');
    }
  }

  /* ------------------------------------------------------------------------
     Build Discovery, Loading, Import & Save
     ------------------------------------------------------------------------ */
  async function loadBuildsList(autoLoadFirst = false) {
    try {
      const data = await api('/api/builds');
      state.builds = Array.isArray(data.builds) ? data.builds : [];
      const sel = $('build-select');
      if (sel) {
        if (!state.builds.length) {
          sel.innerHTML = '<option value="">Nenhuma build XML local — clique em Importar</option>';
        } else {
          sel.innerHTML = state.builds
            .map((b) => `<option value="${esc(b.path)}">📄 ${esc(b.name)}</option>`)
            .join('');
        }
      }
      if (autoLoadFirst && state.engineReady) {
        const qsBuild = new URLSearchParams(window.location.search).get('build') || '';
        const matched = qsBuild
          ? state.builds.find((b) => b.path.toLowerCase() === qsBuild.toLowerCase() || b.name.toLowerCase() === qsBuild.toLowerCase())
          : null;
        if (matched) {
          await loadBuildPath(matched.path);
        } else if (qsBuild) {
          await loadBuildPath(qsBuild);
        } else if (state.builds.length) {
          await loadBuildPath(state.builds[0].path);
        }
      }
    } catch (err) {
      toast(`Erro ao listar builds: ${err.message}`, 'err');
    }
  }

  async function loadBuildPath(path) {
    if (!path) return;
    try {
      const snap = await api('/api/builds/load', { method: 'POST', body: { path } });
      state.treePowerMap = null;
      state.treePowerActive = false;
      state.treeCam.centered = false;
      state.upgResult = null;
      state.upgSelectedIdx = 0;
      applySnapshot(snap);
      if (snap.character) {
        const lvl = Math.max(1, Math.min(100, Math.round(Number(snap.character.level) || 1)));
        if ($('upg-max-level')) $('upg-max-level').value = String(lvl);
        const defCurr = lvl < 65 ? 'exalted' : 'divine';
        if ($('upg-currency')) $('upg-currency').value = defCurr;
        if ($('upg-price')) $('upg-price').value = lvl < 65 ? '5' : '2';
      }
      loadUpgradesMeta(true);
      if ($('build-select')) $('build-select').value = path;
      toast(`✅ Build '${snap.character?.name || 'Build'}' carregada!`, 'ok');
    } catch (err) {
      toast(`Erro ao carregar build: ${err.message}`, 'err');
    }
  }

  async function saveCurrentBuild() {
    try {
      const res = await api('/api/builds/save', { method: 'POST', body: {} });
      if (state.snapshot && state.snapshot.meta) {
        state.snapshot.meta.dirty = false;
      }
      renderDirtyBadge();
      toast(`💾 Build '${res.build_name}' salva no disco!`, 'ok');
    } catch (err) {
      toast(`Erro ao salvar build: ${err.message}`, 'err');
    }
  }

  /* ------------------------------------------------------------------------
     Snapshot Rendering (All 3 Columns)
     ------------------------------------------------------------------------ */
  function applySnapshot(snap) {
    state.snapshot = snap;
    state.treeAllocSet = new Set((snap.allocated_node_ids || []).map(Number));
    renderSidebar(snap);
    renderHomeTab(snap);
    renderItemsTab(snap);
    renderSkillsTab(snap);
    renderConfigTab(snap);
    renderDirtyBadge();
    updateTreeHud(snap);
    if (!state.gemCatalogLoaded) {
      loadGemCatalog();
    }
    if (state.activeTab === 'tree') {
      ensureTreeReady().then(() => drawTreeCanvas());
    } else if (state.activeTab === 'upgrades') {
      loadUpgradesMeta(false, true);
    }
  }

  async function loadGemCatalog() {
    try {
      const cat = await api('/api/skills/catalog');
      const allList = $('gem-catalog-all');
      const supList = $('gem-catalog-support');
      const active = Array.isArray(cat.active) ? cat.active : [];
      const support = Array.isArray(cat.support) ? cat.support : [];
      if (allList) {
        allList.innerHTML = [...active, ...support]
          .map((g) => `<option value="${esc(g.name)}"></option>`)
          .join('');
      }
      if (supList) {
        supList.innerHTML = support
          .map((g) => `<option value="${esc(g.name)}"></option>`)
          .join('');
      }
      state.gemCatalogLoaded = true;
    } catch (_) {
      // Non-fatal; catalog loads once build is initialized
    }
  }

  function renderDirtyBadge() {
    const dirty = Boolean(state.snapshot?.meta?.dirty);
    const badge = $('badge-dirty');
    const saveBtn = $('btn-save-build');
    if (badge) badge.classList.toggle('hidden', !dirty);
    if (saveBtn) saveBtn.disabled = !state.snapshot;
  }

  function renderSidebar(snap) {
    const st = snap.stats || {};
    const ch = snap.character || {};
    const dpsVal = st.full_dps > 0 ? st.full_dps : (st.combined_dps || st.total_dps || 0);

    $('stat-full-dps').textContent = fmtInt(dpsVal);
    $('stat-life').textContent = fmtInt(st.life);
    $('stat-es').textContent = fmtInt(st.energy_shield);
    $('stat-ward').textContent = fmtInt(st.ward);
    $('stat-mana').textContent = fmtInt(st.mana);
    $('stat-spirit').textContent = `${fmtInt(st.spirit_unreserved)} / ${fmtInt(st.spirit_total)}`;
    $('stat-ehp').textContent = fmtInt(st.total_ehp);

    // Main Skill Selector
    const msSel = $('main-skill-select');
    const skills = Array.isArray(snap.skills) ? snap.skills : [];
    if (msSel) {
      msSel.innerHTML = skills
        .map((s) => `<option value="${s.index}" ${s.is_main ? 'selected' : ''}>${esc(s.label)}</option>`)
        .join('');
    }

    // Offense Breakdown
    const offRows = [
      ['Average damage', fmtDec(st.avg_damage, 1)],
      ['Attack/Cast rate', fmtDec(st.speed, 2)],
      ['Crit chance', `${fmtDec(st.crit_chance, 2)}%`],
      ['Crit multiplier', `${fmtInt(st.crit_multi)}%`],
      ['Hit chance', `${fmtInt(st.hit_chance)}%`],
      ['Hit DPS', fmtDec(st.hit_dps, 1)],
      ['Ignite DPS', fmtDec(st.ignite_dps, 1)],
      ['Mana cost', fmtInt(st.mana_cost)],
    ];
    $('offense-kv').innerHTML = offRows
      .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`)
      .join('');

    // Resistances Strip
    const resDefs = [
      ['Fire', st.fire_res, 'res-fire', 75],
      ['Cold', st.cold_res, 'res-cold', 75],
      ['Light', st.lightning_res, 'res-light', 75],
      ['Chaos', st.chaos_res, 'res-chaos', 0],
    ];
    $('res-strip').innerHTML = resDefs
      .map(([lbl, val, cls, cap]) => {
        const low = Number(val) < cap ? 'res-low' : '';
        return `<div class="res-pill ${cls} ${low}" title="${lbl} Resistance">${lbl}<br/>${fmtInt(val)}%</div>`;
      })
      .join('');

    const defRows = [
      ['Armour', fmtInt(st.armour)],
      ['Evasion', fmtInt(st.evasion)],
      ['Block chance', `${fmtInt(st.block_chance)}%`],
      ['Phys Max Hit', fmtInt(st.phys_max_hit)],
      ['Ele Max Hit', fmtInt(Math.min(st.fire_max_hit || 0, st.cold_max_hit || 0, st.lightning_max_hit || 0))],
    ];
    $('defence-kv').innerHTML = defRows
      .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`)
      .join('');

    $('attr-strip').innerHTML = [
      ['STR', st.str],
      ['DEX', st.dex],
      ['INT', st.int],
    ]
      .map(([k, v]) => `<div class="attr-pill">${k}<br/>${fmtInt(v)}</div>`)
      .join('');

    // Banner
    $('char-name').textContent = ch.name || 'Character';
    const lvl = Math.max(1, Math.min(100, Math.round(Number(ch.level) || 1)));
    if ($('char-level-input') && document.activeElement !== $('char-level-input')) {
      $('char-level-input').value = String(lvl);
    }
    if ($('opt-max-level') && document.activeElement !== $('opt-max-level')) {
      $('opt-max-level').value = String(lvl);
    }
    const jewOpt = $('opt-scope-jewellery');
    if (jewOpt) {
      jewOpt.textContent = ch.has_ring3 ? '💍 Joias (Amuleto + 3 Anéis)' : '💍 Joias (Amuleto + 2 Anéis)';
    }
    $('char-sub').textContent = `${ch.ascendancy_name || ch.class_name || ''} • Main Skill: ${ch.main_skill_name || '—'}`;
    $('badge-passives').textContent = `🌳 ${fmtInt(ch.allocated_passives)} passivas`;
  }

  function findSlotEntry(slotName) {
    if (!state.snapshot) return null;
    const gear = state.snapshot.gear || [];
    const jewels = state.snapshot.jewels || [];
    return gear.find((g) => g.slot === slotName) || jewels.find((j) => j.slot === slotName) || null;
  }

  function renderRuneOverlay(it, slotName) {
    if (!it) return '';
    const runes = Array.isArray(it.socketed_runes) ? it.socketed_runes : [];
    const sockCount = Math.max(Number(it.socket_count) || 0, runes.length);
    if (sockCount <= 0) return '';
    // Only show socket overlay on main gear pieces (weapons/armour/helm/gloves/boots)
    if (slotName.includes('Ring') || slotName === 'Amulet' || slotName === 'Belt') return '';
    const cols = sockCount >= 3 ? 'cols-2' : 'cols-1';
    const cells = [];
    for (let i = 0; i < sockCount; i++) {
      const rName = runes[i];
      if (rName) {
        const src = iconUrl('rune', { name: rName });
        cells.push(`<span class="rune-box" title="${esc(rName)}"><img src="${esc(src)}" alt="${esc(rName)}" loading="lazy" /></span>`);
      } else {
        cells.push('<span class="rune-box empty-sock" title="Socket vazio"></span>');
      }
    }
    return `<div class="rune-overlay"><div class="rune-grid ${cols}">${cells.join('')}</div></div>`;
  }

  function renderSlotTile(entry, posClass, shortEmptyLabel) {
    const it = entry.item;
    const rar = it ? `rarity-${it.rarity}` : 'empty';
    const sel = state.selectedSlot === entry.slot ? 'selected' : '';
    const tip = it
      ? `${entry.label}: ${it.name}${it.base_name && it.base_name !== it.name ? ` (${it.base_name})` : ''}`
      : `${entry.label}: Vazio (clique para colar item)`;
    const artHtml = it
      ? `<img class="pd-art" src="${esc(iconUrl('item', { name: it.name, base: it.base_name, rarity: it.rarity, slot: entry.slot }))}" alt="${esc(it.name)}" loading="lazy" />${renderRuneOverlay(it, entry.slot)}`
      : `<span class="pd-empty-lbl">${esc(shortEmptyLabel || entry.label)}</span>`;
    return `<button type="button" class="pd-slot ${posClass} ${rar} ${sel}" data-select-slot="${esc(entry.slot)}" title="${esc(tip)}">${artHtml}</button>`;
  }

  function renderHomeTab(snap) {
    const gear = snap.gear || [];
    const jewels = snap.jewels || [];
    const notables = Array.isArray(snap.notables) ? snap.notables : [];
    const ch = snap.character || {};
    const bySlot = Object.fromEntries(gear.map((g) => [g.slot, g]));

    const w1 = state.weaponSet === 'set2' ? 'Weapon 1 Swap' : 'Weapon 1';
    const w2 = state.weaponSet === 'set2' ? 'Weapon 2 Swap' : 'Weapon 2';
    const dollLayout = [
      [w1, 'pd-w1', 'Main Hand'],
      ['Helmet', 'pd-helm', 'Helmet'],
      [w2, 'pd-w2', 'Off Hand'],
      ['Ring 1', 'pd-ring1', 'Ring'],
      ['Body Armour', 'pd-body', 'Body'],
      ['Amulet', 'pd-amulet', 'Amulet'],
      ['Ring 2', 'pd-ring2', 'Ring'],
      ['Gloves', 'pd-gloves', 'Gloves'],
      ['Belt', 'pd-belt', 'Belt'],
      ['Boots', 'pd-boots', 'Boots'],
    ];

    $('paper-doll').innerHTML = dollLayout
      .map(([sName, posCls, emptyLbl]) => {
        const entry = bySlot[sName] || { slot: sName, label: sName, empty: true, item: null };
        return renderSlotTile(entry, posCls, emptyLbl);
      })
      .join('');

    // Flasks (2 tall) + Charms (3 square)
    const flasks = ['Flask 1', 'Flask 2'].map((s) => bySlot[s] || { slot: s, label: s, empty: true, item: null });
    const charms = ['Charm 1', 'Charm 2', 'Charm 3'].map((s) => bySlot[s] || { slot: s, label: s, empty: true, item: null });
    const fcEl = $('flasks-charms-row');
    if (fcEl) {
      fcEl.innerHTML = `
        <div class="flasks-group">
          ${flasks.map((f, i) => renderSlotTile(f, 'pd-flask', `F${i + 1}`)).join('')}
        </div>
        <div class="charms-group">
          ${charms.map((c, i) => renderSlotTile(c, 'pd-charm', `C${i + 1}`)).join('')}
        </div>`;
    }

    // Allocated Jewels (centered squares)
    $('jewels-row').innerHTML = jewels.length
      ? jewels.map((j, i) => renderSlotTile(j, 'pd-jewel', `J${i + 1}`)).join('')
      : '<span class="muted-sm">Nenhum Jewel Socket alocado</span>';

    // Passives & Notables medallions
    if ($('passives-allocated-label')) {
      $('passives-allocated-label').textContent = `${fmtInt(ch.allocated_passives)} allocated`;
    }
    if ($('notables-count')) {
      $('notables-count').textContent = String(notables.length);
    }
    const notablesEl = $('notables-grid');
    if (notablesEl) {
      notablesEl.classList.toggle('collapsed', !state.notablesExpanded);
      notablesEl.innerHTML = notables.length
        ? notables
            .map((n, idx) => {
              const cls = n.is_ascendancy ? 'is-asc' : (n.type === 'Keystone' ? 'is-keystone' : '');
              const color = n.is_ascendancy ? 'int' : (n.type === 'Keystone' ? 'str' : 'dex');
              const src = iconUrl('notable', { name: n.name, color });
              return `<div class="notable-orb ${cls}" data-notable-idx="${idx}" aria-label="${esc(n.name)}"><img src="${esc(src)}" alt="${esc(n.name)}" loading="lazy" /></div>`;
            })
            .join('')
        : '<span class="muted-sm">Nenhum Notable alocado nesta árvore.</span>';
    }

    // Right Column: 2-column Solved-Exile-style Skills with real gem art & vertical rail
    const skills = snap.skills || [];
    $('home-skills-grid').innerHTML = skills
      .map((grp) => {
        const gems = Array.isArray(grp.gems) ? grp.gems : [];
        const activeGem = gems.find((g) => !g.is_support) || gems[0] || { name: grp.label, color: grp.color || 'white', level: 20, quality: 0 };
        const supports = gems.filter((g) => g !== activeGem);
        const activeColor = gemColorClass(activeGem.color || grp.color);
        const activeIcon = iconUrl('skill', { name: activeGem.name, color: activeGem.color || grp.color || 'white' });
        const dpsHtml = grp.dps > 0 ? `<div class="solved-skill-dps tabular">${fmtInt(grp.dps)} DPS</div>` : '';

        const supportsHtml = supports.length
          ? `<div class="solved-supports">
              ${supports
                .map((g) => {
                  const sIcon = iconUrl(g.is_support ? 'support' : 'skill', { name: g.name, color: g.color || 'int' });
                  const sCol = gemColorClass(g.color);
                  return `
                    <div class="solved-support-row" title="${esc(g.name)} — Level ${g.level} / Quality ${g.quality}%">
                      <span class="support-icon-box"><img src="${esc(sIcon)}" alt="${esc(g.name)}" loading="lazy" /></span>
                      <span class="solved-support-name ${sCol}">${esc(g.name)}</span>
                    </div>`;
                })
                .join('')}
            </div>`
          : '';

        return `
          <div class="solved-skill-card ${grp.is_main ? 'is-main' : ''} ${grp.enabled ? '' : 'disabled'}">
            <div class="solved-skill-head">
              <div class="solved-skill-main" title="${esc(activeGem.name)} — Level ${activeGem.level || 20} / Quality ${activeGem.quality || 0}%">
                <span class="skill-icon-box"><img src="${esc(activeIcon)}" alt="${esc(activeGem.name)}" loading="lazy" /></span>
                <div class="solved-skill-meta">
                  <div class="solved-skill-name ${activeColor}">${esc(grp.label)}</div>
                  ${dpsHtml}
                </div>
              </div>
              <button type="button" class="star-btn ${grp.is_main ? 'active' : ''}" data-set-main="${grp.index}" title="Definir como Main Skill">★</button>
            </div>
            ${supportsHtml}
          </div>`;
      })
      .join('');
  }

  function renderItemsTab(snap) {
    const allSlots = [...(snap.gear || []), ...(snap.jewels || [])];
    $('items-equipped-list').innerHTML = allSlots
      .map((entry) => {
        const it = entry.item;
        const sel = state.selectedSlot === entry.slot ? 'selected' : '';
        const thumb = it
          ? `<span class="item-thumb"><img src="${esc(iconUrl('item', { name: it.name, base: it.base_name, rarity: it.rarity, slot: entry.slot }))}" alt="" loading="lazy" /></span>`
          : '<span class="item-thumb"><span class="muted-sm">—</span></span>';
        return `
          <div class="eq-row ${sel}" data-select-slot="${esc(entry.slot)}">
            <div class="eq-row-main">
              ${thumb}
              <div class="eq-left">
                <span class="eq-slot">${esc(entry.label)}</span>
                <span class="eq-name ${it ? `rarity-text-${it.rarity}` : ''}">${esc(it ? `${it.name}${it.base_name && it.base_name !== it.name ? ` — ${it.base_name}` : ''}` : 'Vazio')}</span>
              </div>
            </div>
            <span class="muted-sm">${it ? `iLvl ${it.ilvl}` : '—'}</span>
          </div>`;
      })
      .join('');

    const pasteSel = $('paste-slot-select');
    if (pasteSel) {
      pasteSel.innerHTML = allSlots
        .map((e) => `<option value="${esc(e.slot)}" ${e.slot === state.selectedSlot ? 'selected' : ''}>${esc(e.label)}</option>`)
        .join('');
    }
  }

  function renderSkillsTab(snap) {
    const skills = snap.skills || [];
    $('skills-editor-grid').innerHTML = skills
      .map((grp) => {
        const gems = Array.isArray(grp.gems) ? grp.gems : [];
        const hasActive = gems.some((g) => !g.is_support);
        const addListId = hasActive ? 'gem-catalog-support' : 'gem-catalog-all';
        const addPlaceholder = hasActive ? '+ Adicionar Suporte ou Gema...' : '+ Adicionar Skill Ativa...';
        const gemsRows = gems
          .map((g) => {
            const gIcon = iconUrl(g.is_support ? 'support' : 'skill', { name: g.name, color: g.color || 'white' });
            const gCol = gemColorClass(g.color);
            return `
              <div class="gem-edit-row">
                <input type="checkbox" ${g.enabled ? 'checked' : ''} data-gem-toggle="${grp.index}:${g.index}" title="Ativar/Desativar gema" />
                <img class="gem-edit-icon" src="${esc(gIcon)}" alt="" loading="lazy" />
                <input type="text" class="gem-name-input ${gCol}" list="gem-catalog-all" value="${esc(g.name)}" data-gem-replace="${grp.index}:${g.index}" data-orig-name="${esc(g.name)}" title="Digite ou selecione outra gema e pressione Enter para trocar" />
                <input type="number" class="num-mini" min="1" max="40" value="${g.level}" data-gem-lvl="${grp.index}:${g.index}" title="Level" />
                <input type="number" class="num-mini" min="0" max="30" value="${g.quality}" data-gem-qual="${grp.index}:${g.index}" title="Quality %" />
                <button type="button" class="gem-del-btn" data-gem-remove="${grp.index}:${g.index}" title="Remover gema">✕</button>
              </div>`;
          })
          .join('');
        const grpIcon = iconUrl('skill', { name: grp.label, color: grp.color || 'white' });
        return `
          <div class="solved-skill-card ${grp.is_main ? 'is-main' : ''} ${grp.enabled ? '' : 'disabled'}">
            <div class="solved-skill-head">
              <div class="solved-skill-main">
                <span class="skill-icon-box"><img src="${esc(grpIcon)}" alt="" loading="lazy" /></span>
                <div class="solved-skill-meta">
                  <div class="solved-skill-name ${gemColorClass(grp.color)}">${esc(grp.label)}</div>
                  <div class="muted-sm tabular">${grp.dps > 0 ? `${fmtInt(grp.dps)} DPS` : 'Buff / Utilidade'}</div>
                </div>
              </div>
              <div class="btn-row">
                <button type="button" class="star-btn ${grp.is_main ? 'active' : ''}" data-set-main="${grp.index}" title="Definir como Main Skill">★</button>
                <label class="muted-sm"><input type="checkbox" ${grp.enabled ? 'checked' : ''} data-grp-en="${grp.index}" /> Ativa</label>
                <label class="muted-sm"><input type="checkbox" ${grp.include_full_dps ? 'checked' : ''} data-grp-fdps="${grp.index}" /> Full DPS</label>
                <button type="button" class="gem-del-btn" data-grp-remove="${grp.index}" title="Remover Skill Group">🗑</button>
              </div>
            </div>
            ${gemsRows || '<div class="muted-sm" style="padding:4px 0">Grupo vazio — adicione uma skill abaixo.</div>'}
            <div class="gem-add-bar">
              <input type="text" class="gem-add-input" list="${addListId}" id="gem-add-input-${grp.index}" placeholder="${addPlaceholder}" data-gem-add-enter="${grp.index}" />
              <button type="button" class="btn btn-indigo btn-xs" data-gem-add-btn="${grp.index}">+ Add</button>
            </div>
          </div>`;
      })
      .join('');
  }

  function renderConfigTab(snap) {
    const cfg = snap.config || {};
    const generalHtml = `
      <div class="cfg-row">
        <span>Penalidade de Resistências</span>
        <select class="select-ctrl" data-cfg-num="resistancePenalty">
          <option value="0" ${cfg.resistancePenalty === 0 ? 'selected' : ''}>Ato 1 (0%)</option>
          <option value="-30" ${cfg.resistancePenalty === -30 ? 'selected' : ''}>Campanha (-30%)</option>
          <option value="-60" ${cfg.resistancePenalty === -60 ? 'selected' : ''}>Endgame (-60%)</option>
        </select>
      </div>
      <div class="cfg-row">
        <span>Tipo de Inimigo</span>
        <select class="select-ctrl" data-cfg-str="enemyIsBoss">
          <option value="None" ${cfg.enemyIsBoss === 'None' ? 'selected' : ''}>Normal / Map Pack</option>
          <option value="Boss" ${cfg.enemyIsBoss === 'Boss' ? 'selected' : ''}>Map Boss</option>
          <option value="Pinnacle" ${cfg.enemyIsBoss === 'Pinnacle' ? 'selected' : ''}>Pinnacle Boss</option>
        </select>
      </div>`;
    $('config-general-rows').innerHTML = generalHtml;

    const toggles = [
      ['conditionFullLife', 'Sempre com Full Life?'],
      ['conditionLowLife', 'Em Low Life?'],
      ['usePowerCharges', 'Power Charges ativas?'],
      ['useFrenzyCharges', 'Frenzy Charges ativas?'],
      ['useEnduranceCharges', 'Endurance Charges ativas?'],
      ['conditionEnemyShocked', 'Inimigo com Shock?'],
      ['conditionEnemyArmourBroken', 'Inimigo com Armour Broken?'],
      ['conditionEnemyIgnited', 'Inimigo com Ignite?'],
      ['conditionEnemyFrozen', 'Inimigo Congelado (Frozen)?'],
    ];
    $('config-combat-rows').innerHTML = toggles
      .map(([k, label]) => `
        <label class="cfg-row">
          <span>${esc(label)}</span>
          <input type="checkbox" ${cfg[k] ? 'checked' : ''} data-cfg-bool="${esc(k)}" />
        </label>`)
      .join('');

    if ($('config-custom-mods')) {
      $('config-custom-mods').value = cfg.customMods || '';
    }
  }

  function buildItemTooltipHtml(entry) {
    if (!entry || !entry.item) return '';
    const it = entry.item;
    const modBlock = (arr, cls) => (arr && arr.length)
      ? `<div class="poe-tt-sec">${arr.map((m) => `<div class="${cls}">${esc(m)}</div>`).join('')}</div>`
      : '';
    const artSrc = iconUrl('item', { name: it.name, base: it.base_name, rarity: it.rarity, slot: entry.slot });
    return `
      <div class="poe-tooltip">
        <div class="poe-tt-head rarity-${esc(it.rarity)}">
          <div class="poe-tt-name">${esc(it.name)}</div>
          <div class="poe-tt-base">${esc(it.base_name)}</div>
        </div>
        <div class="insp-art-wrap">
          <img src="${esc(artSrc)}" alt="${esc(it.name)}" />
        </div>
        <div class="poe-tt-sec poe-meta">
          Item Level: ${fmtInt(it.ilvl)}${it.quality ? ` • Quality: +${fmtInt(it.quality)}%` : ''}${it.sockets ? ` • Sockets: ${esc(it.sockets)}` : ''}
        </div>
        ${modBlock(it.enchant_mods, 'poe-mod-implicit')}
        ${modBlock(it.rune_mods, 'poe-mod-rune')}
        ${modBlock(it.implicit_mods, 'poe-mod-implicit')}
        ${modBlock(it.explicit_mods, 'poe-mod-explicit')}
        ${it.corrupted ? '<div class="poe-tt-sec poe-mod-corrupt">Corrupted</div>' : ''}
      </div>`;
  }

  /* ------------------------------------------------------------------------
     TAB 2: 60 FPS INTERACTIVE PASSIVE SKILL TREE (HTML5 CANVAS)
     ------------------------------------------------------------------------ */
  function updateTreeHud(snap) {
    const ch = (snap && snap.character) || {};
    if ($('tree-hud-lvl')) $('tree-hud-lvl').textContent = fmtInt(ch.level);
    if ($('tree-hud-pts')) $('tree-hud-pts').textContent = fmtInt(ch.allocated_passives);
    if ($('tree-hud-asc')) $('tree-hud-asc').textContent = `${fmtInt(ch.allocated_ascendancy)} / 8`;
  }

  const _treeAssets = {
    started: false,
    manifest: null,
    ascImg: null,
    actImg: null,
    disImg: null,
  };

  function ensureTreeAssetsLoaded() {
    if (_treeAssets.started) return;
    _treeAssets.started = true;
    fetch('/api/tree/assets/manifest.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((mf) => {
        if (!mf || !mf.ok) return;
        _treeAssets.manifest = mf;
        const loadImg = (url, key) => {
          const im = new Image();
          im.decoding = 'async';
          im.onload = () => {
            _treeAssets[key] = im;
            scheduleTreeDraw();
          };
          im.src = url;
        };
        loadImg('/api/tree/assets/ascendancies.webp', 'ascImg');
        loadImg('/api/tree/assets/skills_active.webp', 'actImg');
        loadImg('/api/tree/assets/skills_disabled.webp', 'disImg');
        scheduleTreeDraw();
      })
      .catch(() => {});
  }

  function _computeShortArcAngles(ax, ay, bx, by, cx, cy) {
    const a1 = Math.atan2(ay - cy, ax - cx);
    const a2 = Math.atan2(by - cy, bx - cx);
    let diff = a2 - a1;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    return { a1, a2, ccw: diff < 0 };
  }

  function _buildClassArcGroups(ascCenters, curAscLow) {
    const byClass = new Map();
    for (const [ascName, c] of Object.entries(ascCenters || {})) {
      const low = ascName.toLowerCase();
      if (low === 'abyssal lich' && curAscLow !== 'abyssal lich') continue;
      if (low === 'lich' && curAscLow === 'abyssal lich') continue;
      const cls = c.cls || '';
      if (!cls) continue;
      const ang = Math.atan2(c.y, c.x);
      const dist = Math.hypot(c.x, c.y);
      if (!byClass.has(cls)) byClass.set(cls, []);
      byClass.get(cls).push({ ang, dist, r: c.r || 1500 });
    }
    const groups = [];
    for (const [cls, list] of byClass.entries()) {
      if (!list.length) continue;
      // Unwrap angles cleanly around mean vector (handles +-PI wrap on left side!)
      let sx = 0, sy = 0, rSum = 0;
      for (const it of list) {
        sx += Math.cos(it.ang);
        sy += Math.sin(it.ang);
        rSum += it.dist + it.r + 380;
      }
      const meanAng = Math.atan2(sy, sx);
      let minRel = Infinity, maxRel = -Infinity;
      for (const it of list) {
        let d = it.ang - meanAng;
        while (d > Math.PI) d -= Math.PI * 2;
        while (d < -Math.PI) d += Math.PI * 2;
        if (d < minRel) minRel = d;
        if (d > maxRel) maxRel = d;
      }
      const pad = 0.085;
      groups.push({
        cls: cls.toUpperCase(),
        outerR: rSum / list.length,
        startAng: meanAng + minRel - pad,
        endAng: meanAng + maxRel + pad,
        midAng: meanAng + (minRel + maxRel) * 0.5,
      });
    }
    return groups;
  }

  async function ensureTreeReady() {
    ensureTreeAssetsLoaded();
    if (state.treeGraph) {
      if (!state.treeCam.centered) centerTreeOnBuild();
      return;
    }
    const badge = $('tree-loading-badge');
    if (badge) badge.classList.remove('hidden');
    try {
      const data = await api('/api/tree/graph');
      state.treeGraph = data;
      state.treeNodeMap = new Map();
      const iconTable = Array.isArray(data.icons) ? data.icons : [];
      const nodeIcons = Array.isArray(data.node_icons) ? data.node_icons : [];
      const rawNodes = data.nodes || [];
      for (let i = 0; i < rawNodes.length; i++) {
        const n = rawNodes[i];
        const icIdx = i < nodeIcons.length ? Number(nodeIcons[i]) : -1;
        state.treeNodeMap.set(Number(n[0]), {
          id: Number(n[0]),
          x: Number(n[1]),
          y: Number(n[2]),
          name: String(n[3] || ''),
          type: Number(n[4]) || 0,
          asc: String(n[5] || ''),
          stats: Array.isArray(n[6]) ? n[6] : [],
          icon: icIdx >= 0 && icIdx < iconTable.length ? iconTable[icIdx] : '',
        });
      }
      // Pre-resolve edges + curved arcs for 60 FPS rendering
      const arcByIdx = new Map();
      for (const ar of (data.edge_arcs || [])) {
        if (Array.isArray(ar) && ar.length >= 4) {
          arcByIdx.set(Number(ar[0]), { cx: Number(ar[1]), cy: Number(ar[2]), r: Number(ar[3]) });
        }
      }
      const resolvedEdges = [];
      const rawEdges = data.edges || [];
      for (let i = 0; i < rawEdges.length; i++) {
        const a = state.treeNodeMap.get(Number(rawEdges[i][0]));
        const b = state.treeNodeMap.get(Number(rawEdges[i][1]));
        if (!a || !b) continue;
        const arcRaw = arcByIdx.get(i);
        let arc = null;
        if (arcRaw && arcRaw.r > 0) {
          const ang = _computeShortArcAngles(a.x, a.y, b.x, b.y, arcRaw.cx, arcRaw.cy);
          arc = { cx: arcRaw.cx, cy: arcRaw.cy, r: arcRaw.r, a1: ang.a1, a2: ang.a2, ccw: ang.ccw };
        }
        resolvedEdges.push({
          a,
          b,
          arc,
          asc: a.asc || b.asc || '',
          minX: Math.min(a.x, b.x) - (arc ? arc.r * 0.35 : 0),
          maxX: Math.max(a.x, b.x) + (arc ? arc.r * 0.35 : 0),
          minY: Math.min(a.y, b.y) - (arc ? arc.r * 0.35 : 0),
          maxY: Math.max(a.y, b.y) + (arc ? arc.r * 0.35 : 0),
        });
      }
      state.treeResolvedEdges = resolvedEdges;
      centerTreeOnBuild();
      drawTreeCanvas();
    } catch (err) {
      toast(`Erro ao carregar Passive Tree: ${err.message}`, 'err');
    } finally {
      if (badge) badge.classList.add('hidden');
    }
  }

  function centerTreeOnBuild() {
    const canvas = $('tree-canvas');
    if (!canvas || !state.treeGraph) return;
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(300, rect.width);
    const h = Math.max(300, rect.height);

    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    let count = 0;
    for (const id of state.treeAllocSet) {
      const n = state.treeNodeMap.get(id);
      if (!n || n.asc) continue;
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
      count++;
    }
    if (count < 2) {
      const b = state.treeGraph.bounds || { min_x: -10000, max_x: 10000, min_y: -10000, max_y: 10000 };
      minX = b.min_x; maxX = b.max_x; minY = b.min_y; maxY = b.max_y;
    }
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const spanX = Math.max(2200, (maxX - minX) * 1.35);
    const spanY = Math.max(2200, (maxY - minY) * 1.35);
    const scale = Math.min(0.14, Math.max(0.022, Math.min(w / spanX, h / spanY)));
    state.treeCam = { x: cx, y: cy, scale, centered: true };
    drawTreeCanvas();
  }

  let _treeRaf = 0;
  function scheduleTreeDraw() {
    if (_treeRaf) return;
    _treeRaf = requestAnimationFrame(() => {
      _treeRaf = 0;
      drawTreeCanvas();
    });
  }

  function worldToScreen(wx, wy, w, h) {
    return [
      (wx - state.treeCam.x) * state.treeCam.scale + w / 2,
      (wy - state.treeCam.y) * state.treeCam.scale + h / 2,
    ];
  }

  function screenToWorld(sx, sy, w, h) {
    return [
      (sx - w / 2) / state.treeCam.scale + state.treeCam.x,
      (sy - h / 2) / state.treeCam.scale + state.treeCam.y,
    ];
  }

  function _drawOctagonPath(ctx, cx, cy, r) {
    ctx.beginPath();
    for (let i = 0; i < 8; i++) {
      const ang = (Math.PI * 2 * i) / 8 + Math.PI / 8;
      const px = cx + Math.cos(ang) * r;
      const py = cy + Math.sin(ang) * r;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
  }

  function _drawDiamondPath(ctx, cx, cy, r) {
    ctx.beginPath();
    ctx.moveTo(cx, cy - r * 1.12);
    ctx.lineTo(cx + r * 1.12, cy);
    ctx.lineTo(cx, cy + r * 1.12);
    ctx.lineTo(cx - r * 1.12, cy);
    ctx.closePath();
  }

  function _traceEdgeList(ctx, list, w, h, sc) {
    ctx.beginPath();
    for (let i = 0; i < list.length; i++) {
      const e = list[i];
      if (e.arc) {
        const [scx, scy] = worldToScreen(e.arc.cx, e.arc.cy, w, h);
        const sr = e.arc.r * sc;
        const sx = scx + Math.cos(e.arc.a1) * sr;
        const sy = scy + Math.sin(e.arc.a1) * sr;
        ctx.moveTo(sx, sy);
        ctx.arc(scx, scy, sr, e.arc.a1, e.arc.a2, e.arc.ccw);
      } else {
        const [ax, ay] = worldToScreen(e.a.x, e.a.y, w, h);
        const [bx, by] = worldToScreen(e.b.x, e.b.y, w, h);
        ctx.moveTo(ax, ay);
        ctx.lineTo(bx, by);
      }
    }
  }

  function drawTreeCanvas() {
    const canvas = $('tree-canvas');
    const wrap = $('tree-canvas-wrap');
    if (!canvas || !wrap || !state.treeGraph) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.max(200, Math.floor(wrap.clientWidth));
    const h = Math.max(200, Math.floor(wrap.clientHeight));
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Rich dark obsidian background with soft radial atmosphere (Solved Exile aesthetic)
    ctx.fillStyle = '#07090f';
    ctx.fillRect(0, 0, w, h);
    const bgGrad = ctx.createRadialGradient(w * 0.5, h * 0.5, 20, w * 0.5, h * 0.5, Math.max(w, h) * 0.7);
    bgGrad.addColorStop(0, 'rgba(18, 25, 42, 0.42)');
    bgGrad.addColorStop(1, 'rgba(5, 7, 12, 0)');
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, w, h);

    const cam = state.treeCam;
    const sc = cam.scale;
    const curAsc = (state.snapshot && state.snapshot.character && state.snapshot.character.ascendancy_name) || '';
    const curAscLow = curAsc.toLowerCase();
    const mf = _treeAssets.manifest;
    const ascImg = _treeAssets.ascImg;
    const actImg = _treeAssets.actImg;
    const disImg = _treeAssets.disImg;

    // World frustum for fast culling
    const padW = 450 / Math.max(sc, 0.01);
    const visMinX = cam.x - (w * 0.5) / sc - padW;
    const visMaxX = cam.x + (w * 0.5) / sc + padW;
    const visMinY = cam.y - (h * 0.5) / sc - padW;
    const visMaxY = cam.y + (h * 0.5) / sc + padW;

    // 0. Outer Class Arcs & Curved Labels (WITCH, SHADOW, MONK, DRUID, etc.)
    const ascCenters = state.treeGraph.asc_centers || {};
    const classArcs = _buildClassArcGroups(ascCenters, curAscLow);
    const [originX, originY] = worldToScreen(0, 0, w, h);
    ctx.save();
    for (const grp of classArcs) {
      const outerR = grp.outerR * sc;
      if (outerR < 60) continue;
      const fontSize = Math.min(13, Math.max(8.5, outerR * 0.019));
      ctx.font = `600 ${fontSize.toFixed(1)}px "Cinzel", "Georgia", "Segoe UI", serif`;
      const textW = ctx.measureText(grp.cls).width + 24;
      const gapAng = Math.min((grp.endAng - grp.startAng) * 0.42, textW / Math.max(outerR, 1));

      ctx.strokeStyle = 'rgba(148, 163, 184, 0.30)';
      ctx.lineWidth = 1.1;
      if (grp.midAng - gapAng * 0.5 > grp.startAng) {
        ctx.beginPath();
        ctx.arc(originX, originY, outerR, grp.startAng, grp.midAng - gapAng * 0.5, false);
        ctx.stroke();
      }
      if (grp.endAng > grp.midAng + gapAng * 0.5) {
        ctx.beginPath();
        ctx.arc(originX, originY, outerR, grp.midAng + gapAng * 0.5, grp.endAng, false);
        ctx.stroke();
      }

      // Draw class label tangentially on the outer arc
      const tx = originX + Math.cos(grp.midAng) * outerR;
      const ty = originY + Math.sin(grp.midAng) * outerR;
      if (tx >= -80 && tx <= w + 80 && ty >= -80 && ty <= h + 80) {
        ctx.save();
        ctx.translate(tx, ty);
        let rot = grp.midAng + Math.PI * 0.5;
        // Keep text upright on the bottom half of the circle
        if (grp.midAng > 0 && grp.midAng < Math.PI) {
          rot -= Math.PI;
        }
        ctx.rotate(rot);
        ctx.fillStyle = 'rgba(186, 198, 218, 0.62)';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(grp.cls, 0, 0);
        ctx.restore();
      }
    }
    ctx.restore();

    // 1. Ascendancy Official Artwork Medallions (zero Lich/Abyssal Lich overlap!)
    ctx.save();
    for (const [ascName, c] of Object.entries(ascCenters)) {
      const low = ascName.toLowerCase();
      if (low === 'abyssal lich' && curAscLow !== 'abyssal lich') continue;
      if (low === 'lich' && curAscLow === 'abyssal lich') continue;

      const [sx, sy] = worldToScreen(c.x, c.y, w, h);
      const r = (c.r || 1500) * sc;
      if (sx + r < -50 || sx - r > w + 50 || sy + r < -50 || sy - r > h + 50) continue;
      const isMine = curAscLow && low === curAscLow;
      const drawR = Math.max(14, r);

      // Official PoB2 circular portrait artwork
      const tile = mf && mf.ascendancies ? mf.ascendancies[ascName] : null;
      if (ascImg && tile && mf.asc_tile) {
        ctx.save();
        ctx.beginPath();
        ctx.arc(sx, sy, drawR, 0, Math.PI * 2);
        ctx.clip();
        ctx.globalAlpha = isMine ? 0.96 : 0.72;
        ctx.drawImage(
          ascImg,
          tile[0] * mf.asc_tile,
          tile[1] * mf.asc_tile,
          mf.asc_tile,
          mf.asc_tile,
          sx - drawR,
          sy - drawR,
          drawR * 2,
          drawR * 2
        );
        // Subtle dark radial vignette so passive nodes & gold paths stand out clearly
        const vig = ctx.createRadialGradient(sx, sy, drawR * 0.25, sx, sy, drawR);
        vig.addColorStop(0, isMine ? 'rgba(6, 9, 16, 0.14)' : 'rgba(6, 9, 16, 0.30)');
        vig.addColorStop(0.75, isMine ? 'rgba(6, 9, 16, 0.34)' : 'rgba(6, 9, 16, 0.56)');
        vig.addColorStop(1, 'rgba(4, 6, 12, 0.85)');
        ctx.fillStyle = vig;
        ctx.fillRect(sx - drawR, sy - drawR, drawR * 2, drawR * 2);
        ctx.restore();
      } else {
        ctx.beginPath();
        ctx.arc(sx, sy, drawR, 0, Math.PI * 2);
        ctx.fillStyle = isMine ? 'rgba(30, 41, 68, 0.55)' : 'rgba(13, 18, 30, 0.65)';
        ctx.fill();
      }

      // Metallic border ring
      ctx.beginPath();
      ctx.arc(sx, sy, drawR, 0, Math.PI * 2);
      ctx.lineWidth = isMine ? 2.4 : 1.1;
      ctx.strokeStyle = isMine ? 'rgba(245, 196, 81, 0.88)' : 'rgba(148, 163, 184, 0.28)';
      ctx.stroke();

      if (drawR > 24) {
        const fs = Math.min(13.5, Math.max(8.5, drawR * 0.135));
        ctx.font = `700 ${fs.toFixed(1)}px "Cinzel", "Georgia", "Segoe UI", serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.fillStyle = isMine ? '#fde68a' : '#94a3b8';
        ctx.fillText(ascName.toUpperCase(), sx, sy + drawR + 7);
      }
    }
    ctx.restore();

    // 2. Curved & Straight Edges (Unallocated pass, then Glowing 2-Layer Allocated Gold pass)
    const edges = state.treeResolvedEdges || [];
    const unallocEdges = [];
    const allocEdges = [];
    for (let i = 0; i < edges.length; i++) {
      const e = edges[i];
      if (e.maxX < visMinX || e.minX > visMaxX || e.maxY < visMinY || e.minY > visMaxY) continue;
      if (e.asc) {
        const ascLow = e.asc.toLowerCase();
        if (ascLow === 'abyssal lich' && curAscLow !== 'abyssal lich') continue;
        if (ascLow === 'lich' && curAscLow === 'abyssal lich') continue;
      }
      if (state.treeAllocSet.has(e.a.id) && state.treeAllocSet.has(e.b.id)) {
        allocEdges.push(e);
      } else {
        unallocEdges.push(e);
      }
    }

    if (unallocEdges.length) {
      _traceEdgeList(ctx, unallocEdges, w, h, sc);
      ctx.strokeStyle = 'rgba(116, 134, 160, 0.36)';
      ctx.lineWidth = Math.max(0.85, 19 * sc);
      ctx.lineCap = 'round';
      ctx.stroke();
    }

    if (allocEdges.length) {
      // Soft golden outer bloom
      _traceEdgeList(ctx, allocEdges, w, h, sc);
      ctx.strokeStyle = 'rgba(245, 178, 52, 0.32)';
      ctx.lineWidth = Math.max(4.2, 74 * sc);
      ctx.lineCap = 'round';
      ctx.stroke();

      // Crisp warm gold core
      _traceEdgeList(ctx, allocEdges, w, h, sc);
      ctx.strokeStyle = '#f6c453';
      ctx.lineWidth = Math.max(1.9, 34 * sc);
      ctx.lineCap = 'round';
      ctx.stroke();
    }

    // 3. Nodes (Official PoE2 Sprite Icons + Ornate Frames, with clean LOD at far zoom)
    const radiusByType = [26, 48, 72, 50, 74, 54];
    const iconTile = mf ? mf.icon_tile : 48;
    const iconMap = mf ? mf.icons : null;
    const useIcons = Boolean(iconMap && actImg && disImg);

    // Draw unallocated nodes first, then allocated/hovered on top
    const topNodes = [];
    for (const n of state.treeNodeMap.values()) {
      if (n.x < visMinX || n.x > visMaxX || n.y < visMinY || n.y > visMaxY) continue;
      if (n.asc) {
        const ascLow = n.asc.toLowerCase();
        if (ascLow === 'abyssal lich' && curAscLow !== 'abyssal lich') continue;
        if (ascLow === 'lich' && curAscLow === 'abyssal lich') continue;
      }
      const alloc = state.treeAllocSet.has(n.id);
      const hovered = state.treeHoverId === n.id;
      const hit = state.treeSearchHits.has(n.id);
      if (alloc || hovered || hit) {
        topNodes.push(n);
        continue;
      }
      const [sx, sy] = worldToScreen(n.x, n.y, w, h);
      const baseR = (radiusByType[n.type] || 26) * sc;
      const r = Math.max(n.type === 0 ? 1.8 : 3.2, baseR);

      // Node Power Aura
      if (state.treePowerActive && state.treePowerMap) {
        const pw = state.treePowerMap[String(n.id)];
        if (pw && (pw.dps_pct > 0.3 || pw.ehp_pct > 0.3)) {
          const isDps = pw.dps_pct >= pw.ehp_pct;
          const intensity = Math.min(1, Math.max(pw.dps_pct, pw.ehp_pct) / 8);
          ctx.beginPath();
          ctx.arc(sx, sy, r * 2.1, 0, Math.PI * 2);
          ctx.fillStyle = isDps
            ? `rgba(239, 68, 68, ${0.22 + intensity * 0.45})`
            : `rgba(56, 189, 248, ${0.22 + intensity * 0.45})`;
          ctx.fill();
        }
      }

      // Dark socket backdrop
      if (n.type === 3) _drawDiamondPath(ctx, sx, sy, r);
      else if (n.type === 2) _drawOctagonPath(ctx, sx, sy, r * 1.08);
      else { ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); }
      ctx.fillStyle = n.type === 3 ? '#0a1624' : '#0f1522';
      ctx.fill();

      // Official icon sprite (dimmed) when large enough to be crisp
      const icCoord = (useIcons && n.icon && r >= 3.2) ? iconMap[n.icon] : null;
      if (icCoord) {
        const ir = r * 0.90;
        ctx.drawImage(
          disImg,
          icCoord[0] * iconTile,
          icCoord[1] * iconTile,
          iconTile,
          iconTile,
          sx - ir,
          sy - ir,
          ir * 2,
          ir * 2
        );
      }

      // Metallic frame
      if (n.type === 3) _drawDiamondPath(ctx, sx, sy, r);
      else if (n.type === 2) _drawOctagonPath(ctx, sx, sy, r * 1.08);
      else { ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); }
      if (n.type === 3) {
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = Math.max(1.0, r * 0.14);
      } else if (n.type === 2) {
        ctx.strokeStyle = '#b97a45';
        ctx.lineWidth = Math.max(1.2, r * 0.13);
      } else if (n.type === 1) {
        ctx.strokeStyle = '#8b7346';
        ctx.lineWidth = Math.max(1.0, r * 0.14);
      } else {
        ctx.strokeStyle = '#475569';
        ctx.lineWidth = Math.max(0.75, r * 0.14);
      }
      ctx.stroke();
    }

    // Pass 2: Allocated, Search-matched & Hovered Nodes on top with glowing ornate frames!
    for (let i = 0; i < topNodes.length; i++) {
      const n = topNodes[i];
      const [sx, sy] = worldToScreen(n.x, n.y, w, h);
      const alloc = state.treeAllocSet.has(n.id);
      const hovered = state.treeHoverId === n.id;
      const hit = state.treeSearchHits.has(n.id);
      const baseR = (radiusByType[n.type] || 26) * sc;
      const r = Math.max(n.type === 0 ? 2.4 : 4.2, baseR * (hovered ? 1.16 : 1.0));

      if (hit) {
        ctx.beginPath();
        ctx.arc(sx, sy, r + 5.5, 0, Math.PI * 2);
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 2.4;
        ctx.stroke();
      }

      if (alloc) {
        // Subtle warm glow behind allocated nodes
        const glowR = r * (n.type >= 1 ? 1.65 : 1.45);
        const g = ctx.createRadialGradient(sx, sy, r * 0.4, sx, sy, glowR);
        if (n.type === 3) {
          g.addColorStop(0, 'rgba(168, 85, 247, 0.55)');
          g.addColorStop(1, 'rgba(168, 85, 247, 0)');
        } else {
          g.addColorStop(0, 'rgba(245, 185, 66, 0.55)');
          g.addColorStop(1, 'rgba(245, 185, 66, 0)');
        }
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(sx, sy, glowR, 0, Math.PI * 2);
        ctx.fill();
      }

      // Socket fill
      if (n.type === 3) _drawDiamondPath(ctx, sx, sy, r);
      else if (n.type === 2) _drawOctagonPath(ctx, sx, sy, r * 1.10);
      else { ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); }
      ctx.fillStyle = alloc
        ? (n.type === 3 ? '#3b1c63' : '#2a1c0a')
        : '#162033';
      ctx.fill();

      // Official crisp active/inactive icon sprite
      const icCoord = (useIcons && n.icon && r >= 2.8) ? iconMap[n.icon] : null;
      if (icCoord) {
        const ir = r * 0.92;
        ctx.drawImage(
          alloc ? actImg : disImg,
          icCoord[0] * iconTile,
          icCoord[1] * iconTile,
          iconTile,
          iconTile,
          sx - ir,
          sy - ir,
          ir * 2,
          ir * 2
        );
      } else if (alloc) {
        ctx.fillStyle = n.type === 3 ? '#c084fc' : '#f6c453';
        ctx.fill();
      }

      // Crisp ornate outer ring
      if (n.type === 3) _drawDiamondPath(ctx, sx, sy, r);
      else if (n.type === 2) _drawOctagonPath(ctx, sx, sy, r * 1.10);
      else { ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); }
      ctx.lineWidth = hovered ? 2.6 : Math.max(1.3, r * 0.16);
      ctx.strokeStyle = hovered
        ? '#ffffff'
        : (alloc
          ? (n.type === 3 ? '#c084fc' : (n.type === 2 ? '#fb923c' : '#fde047'))
          : '#cbd5e1');
      ctx.stroke();

      // Extra inner accent ring on allocated Notables & Keystones
      if (alloc && (n.type === 1 || n.type === 2) && r >= 6) {
        ctx.beginPath();
        ctx.arc(sx, sy, r * 1.14, 0, Math.PI * 2);
        ctx.lineWidth = 1;
        ctx.strokeStyle = 'rgba(253, 224, 71, 0.50)';
        ctx.stroke();
      }
    }
  }

  function findNodeAtScreen(sx, sy) {
    const canvas = $('tree-canvas');
    if (!canvas || !state.treeGraph) return null;
    const rect = canvas.getBoundingClientRect();
    const w = rect.width;
    const h = rect.height;
    const [wx, wy] = screenToWorld(sx, sy, w, h);
    const curAscLow = ((state.snapshot && state.snapshot.character && state.snapshot.character.ascendancy_name) || '').toLowerCase();
    const maxWorldDist = Math.max(95, 14 / state.treeCam.scale);
    let best = null;
    let bestD2 = maxWorldDist * maxWorldDist;
    for (const n of state.treeNodeMap.values()) {
      if (n.asc) {
        const ascLow = n.asc.toLowerCase();
        if (ascLow === 'abyssal lich' && curAscLow !== 'abyssal lich') continue;
        if (ascLow === 'lich' && curAscLow === 'abyssal lich') continue;
      }
      const dx = n.x - wx;
      const dy = n.y - wy;
      const d2 = dx * dx + dy * dy;
      if (d2 < bestD2) {
        bestD2 = d2;
        best = n;
      }
    }
    return best;
  }

  function updateTreeSearch(query) {
    const q = (query || '').trim().toLowerCase();
    state.treeSearchQuery = q;
    state.treeSearchHits.clear();
    if (q && state.treeGraph) {
      for (const n of state.treeNodeMap.values()) {
        if (
          n.name.toLowerCase().includes(q) ||
          n.stats.some((s) => s.toLowerCase().includes(q))
        ) {
          state.treeSearchHits.add(n.id);
        }
      }
    }
    if ($('tree-search-count')) {
      $('tree-search-count').textContent = q ? `${state.treeSearchHits.size} nós` : '';
    }
    scheduleTreeDraw();
  }

  /* ------------------------------------------------------------------------
     TAB 6: INTEGRATED PROCURAR UPGRADES (POB2 + TRADE2 ANTI-429)
     ------------------------------------------------------------------------ */
  function renderQuotaPill(quota) {
    const pill = $('upg-quota-pill');
    if (!pill || !quota) return;
    const cd = Math.ceil(Number(quota.cooldown_sec || 0));
    const rem = Number(quota.remaining ?? 0);
    const lim = Number(quota.limit || 11);
    if (cd > 0) {
      const mins = Math.floor(cd / 60);
      const secs = cd % 60;
      const fmt = mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;
      pill.textContent = `⏳ Cota GGG: aguarde ${fmt}`;
      pill.className = 'pill pill-warn tabular';
      if (!state.upgQuotaTimer) {
        state.upgQuotaTimer = setInterval(() => {
          if (state.activeTab === 'upgrades') loadUpgradesMeta(false, true);
        }, 4000);
      }
    } else {
      if (state.upgQuotaTimer) {
        clearInterval(state.upgQuotaTimer);
        state.upgQuotaTimer = null;
      }
      pill.textContent = `🟢 Cota GGG: ${rem}/${lim} livres`;
      pill.className = rem <= 2 ? 'pill pill-warn tabular' : 'pill pill-ok tabular';
    }
  }

  function showUpgradeBanner(msg, isErr = false) {
    const el = $('upg-status-banner');
    if (!el) return;
    if (!msg) {
      el.classList.add('hidden');
      el.textContent = '';
      return;
    }
    el.textContent = msg;
    el.className = isErr ? 'upg-status-banner err' : 'upg-status-banner';
  }

  async function loadUpgradesMeta(forceSlots = false, quotaOnly = false) {
    try {
      const league = $('upg-league')?.value || '';
      const qs = league ? `?league=${encodeURIComponent(league)}` : '';
      const meta = await api(`/api/upgrades/meta${qs}`);
      renderQuotaPill(meta.quota);
      if (quotaOnly) return;
      state.upgMeta = meta;

      const prevSlot = $('upg-slot')?.value || '';
      const selSlot = $('upg-slot');
      if (selSlot && (forceSlots || !selSlot.options.length)) {
        selSlot.innerHTML = (meta.slots || [])
          .map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`)
          .join('');
        if (prevSlot && (meta.slots || []).some((s) => s.key === prevSlot)) {
          selSlot.value = prevSlot;
        } else if ((meta.slots || []).some((s) => s.key === 'Ring 1')) {
          selSlot.value = 'Ring 1';
        }
      }

      const selLeague = $('upg-league');
      if (selLeague && !selLeague.options.length) {
        selLeague.innerHTML = (meta.leagues || [])
          .map((l) => `<option value="${esc(l)}">${esc(l)}</option>`)
          .join('');
        if (meta.league) selLeague.value = meta.league;
      }

      const fillSel = (id, opts) => {
        const el = $(id);
        if (!el || el.options.length) return;
        el.innerHTML = (opts || []).map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join('');
      };
      fillSel('upg-armour-base', meta.armour_bases);
      fillSel('upg-rarity', meta.rarity_modes);
      fillSel('upg-corrupted', meta.corrupted_modes);

      syncUpgradeSlotControls();
      renderReqModSlots();
    } catch (err) {
      if (!quotaOnly) toast(`Erro ao carregar filtros: ${err.message}`, 'err');
    }
  }

  function syncUpgradeSlotControls() {
    const meta = state.upgMeta;
    if (!meta) return;
    const slotKey = $('upg-slot')?.value || 'Ring 1';
    const spec = (meta.slots || []).find((s) => s.key === slotKey) || {};

    const armSel = $('upg-armour-base');
    if (armSel) {
      const canArm = Boolean(spec.is_armour || spec.detected_weapon_category === 'armour.shield');
      armSel.disabled = !canArm;
      if (!canArm) armSel.value = '';
    }

    const wLbl = $('upg-weapon-lbl');
    const wSel = $('upg-weapon-cat');
    if (wSel) {
      if (spec.is_jewel) {
        if (wLbl) wLbl.textContent = 'TIPO DE JOIA';
        wSel.disabled = false;
        wSel.innerHTML = (meta.jewel_types || [])
          .map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`)
          .join('');
      } else if (spec.is_weapon) {
        if (wLbl) wLbl.textContent = 'TIPO DE ARMA / OFFHAND';
        wSel.disabled = false;
        wSel.innerHTML = (meta.weapon_categories || [])
          .map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`)
          .join('');
      } else {
        if (wLbl) wLbl.textContent = 'TIPO DE ARMA / OFFHAND';
        wSel.disabled = true;
        wSel.innerHTML = '<option value="">Auto (da build)</option>';
      }
    }
  }

  function renderReqModSlots() {
    const box = $('upg-req-slots');
    const toggleTxt = $('upg-req-toggle-txt');
    const totalOpts = state.upgMeta?.required_mod_count || 80;
    const activeCount = state.upgReqSlots.filter(Boolean).length;
    if (toggleTxt) {
      const arrow = state.upgReqOpen ? '▾' : '▸';
      toggleTxt.textContent = `${arrow} ${state.upgReqOpen ? 'Recolher' : 'Atributos'} Obrigatórios (${activeCount}/4 ativos • ${totalOpts} opções)`;
    }
    if (!box) return;
    box.classList.toggle('hidden', !state.upgReqOpen);
    box.innerHTML = state.upgReqSlots
      .map((item, idx) => {
        const lbl = item ? `${item.label} ▾` : `+ Exigir Atributo ${idx + 1}`;
        const minVal = item ? item.min : '';
        return `
          <div class="upg-req-slot">
            <button type="button" class="upg-req-pick ${item ? 'has-val' : ''}" data-req-pick="${idx}" title="${esc(lbl)}">${esc(lbl)}</button>
            <span class="upg-req-ge">≥</span>
            <input type="number" min="1" class="input-ctrl tabular" data-req-min="${idx}" value="${esc(minVal)}" placeholder="mín" ${item ? '' : 'disabled'} />
            <button type="button" class="btn btn-ghost btn-xs" data-req-clear="${idx}" title="Limpar filtro">✕</button>
          </div>`;
      })
      .join('');
  }

  function openReqModPicker(slotIdx) {
    state.upgPickerSlotIdx = slotIdx;
    const modal = $('req-mod-modal');
    const search = $('req-mod-search');
    if (search) search.value = '';
    renderReqModModalGroups('');
    if (modal) modal.classList.remove('hidden');
    if (search) setTimeout(() => search.focus(), 30);
  }

  function renderReqModModalGroups(filterText) {
    const body = $('req-mod-groups-body');
    const groups = state.upgMeta?.required_mod_groups || [];
    if (!body) return;
    const q = (filterText || '').trim().toLowerCase();
    const html = groups
      .map((g, gi) => {
        const mods = (g.mods || []).filter((m) => !q || m.label.toLowerCase().includes(q) || g.group.toLowerCase().includes(q));
        if (!mods.length) return '';
        return `
          <div class="req-grp-block">
            <div class="req-grp-title">${esc(g.group)}</div>
            <div class="req-grp-grid">
              ${mods
                .map((m) => {
                  const origIdx = g.mods.indexOf(m);
                  return `<button type="button" class="req-mod-btn" data-pick-mod="${gi}:${origIdx}">${esc(m.label)}</button>`;
                })
                .join('')}
            </div>
          </div>`;
      })
      .filter(Boolean)
      .join('');
    body.innerHTML = html || '<div class="empty-msg">Nenhum atributo encontrado para esse filtro.</div>';
  }

  async function setCharacterLevel(newLevel) {
    if (!state.snapshot) return;
    const lvl = Math.max(1, Math.min(100, Math.round(Number(newLevel) || 1)));
    try {
      const snap = await api('/api/character/level', { method: 'POST', body: { level: lvl } });
      state.treePowerMap = null;
      applySnapshot(snap);
      if ($('upg-max-level')) $('upg-max-level').value = String(lvl);
      toast(`✅ Nível do personagem atualizado para ${lvl}!`, 'ok');
    } catch (err) {
      toast(`Erro ao alterar nível: ${err.message}`, 'err');
    }
  }

  async function runUpgradeSearch() {
    if (!state.snapshot) {
      toast('Carregue uma build primeiro.', 'err');
      return;
    }
    const respectLvl = Boolean($('upg-respect-lvl')?.checked);
    const maxLevel = respectLvl
      ? Math.max(1, Math.min(100, Number($('upg-max-level')?.value || state.snapshot.character?.level || 100)))
      : null;

    const reqMods = [];
    state.upgReqSlots.forEach((r, idx) => {
      if (!r) return;
      const n = Number(r.min);
      const safeMin = Number.isFinite(n) && n >= 1 ? n : 1;
      r.min = safeMin;
      const inp = document.querySelector(`[data-req-min="${idx}"]`);
      if (inp && inp.value.trim() !== String(safeMin)) inp.value = String(safeMin);
      reqMods.push({ id: r.id, label: r.label, min: safeMin });
    });

    const payload = {
      slot_key: $('upg-slot')?.value || 'Ring 1',
      league: $('upg-league')?.value || 'Conquerors of Wraeclast',
      objective: state.upgObjective || 'dps',
      currency: $('upg-currency')?.value || 'exalted',
      max_price: Math.max(0.5, Number($('upg-price')?.value || 5)),
      max_level: maxLevel,
      instant_buyout: Boolean($('upg-instant-buyout')?.checked),
      weapon_category: $('upg-weapon-cat')?.disabled ? '' : ($('upg-weapon-cat')?.value || ''),
      armour_base_type: $('upg-armour-base')?.disabled ? '' : ($('upg-armour-base')?.value || ''),
      rarity_mode: $('upg-rarity')?.value || 'all',
      corrupted_mode: $('upg-corrupted')?.value || 'any',
      min_ilvl: $('upg-min-ilvl')?.value ? Number($('upg-min-ilvl').value) : null,
      min_sockets: $('upg-min-sockets')?.value ? Number($('upg-min-sockets').value) : null,
      required_mods: reqMods,
    };

    const btn = $('btn-upg-search');
    const pbox = $('upg-progress-box');
    showUpgradeBanner('');
    if (btn) {
      btn.disabled = true;
      btn.textContent = '⏳ Buscando...';
    }
    if (pbox) pbox.classList.remove('hidden');
    if ($('upg-progress-stage')) $('upg-progress-stage').textContent = `Calculando pesos para ${payload.slot_key} no PoB2...`;
    if ($('upg-progress-pct')) $('upg-progress-pct').textContent = '10%';
    if ($('upg-progress-fill')) $('upg-progress-fill').style.width = '10%';

    try {
      const res = await api('/api/upgrades/search', { method: 'POST', body: payload });
      state.upgJobId = res.job_id;
      if (state.upgPollTimer) clearInterval(state.upgPollTimer);
      state.upgPollTimer = setInterval(pollUpgradeSearchJob, 400);
    } catch (err) {
      if (btn) {
        btn.disabled = false;
        btn.textContent = '⚡ Buscar Melhor Upgrade';
      }
      if (pbox) pbox.classList.add('hidden');
      showUpgradeBanner(err.message, true);
      toast(`Erro ao buscar: ${err.message}`, 'err');
    }
  }

  async function pollUpgradeSearchJob() {
    if (!state.upgJobId) return;
    try {
      const st = await api(`/api/upgrades/job?id=${encodeURIComponent(state.upgJobId)}`);
      if (st.quota) renderQuotaPill(st.quota);
      const pct = Math.max(0, Math.min(100, Number(st.progress_pct) || 0));
      if ($('upg-progress-pct')) $('upg-progress-pct').textContent = `${pct}%`;
      if ($('upg-progress-fill')) $('upg-progress-fill').style.width = `${pct}%`;
      if ($('upg-progress-stage') && st.stage) $('upg-progress-stage').textContent = st.stage;

      if (st.status === 'done' || st.status === 'error') {
        clearInterval(state.upgPollTimer);
        state.upgPollTimer = null;
        const btn = $('btn-upg-search');
        if (btn) {
          btn.disabled = false;
          btn.textContent = '⚡ Buscar Melhor Upgrade';
        }
        $('upg-progress-box')?.classList.add('hidden');

        if (st.status === 'error') {
          showUpgradeBanner(`⏳ ${st.error || 'Falha na busca.'}`, true);
          toast(st.error || 'Falha na busca.', 'err');
          return;
        }

        state.upgResult = st.result || null;
        state.upgSelectedIdx = 0;
        const openSearchBtn = $('btn-upg-open-search');
        if (openSearchBtn) openSearchBtn.disabled = !(state.upgResult && state.upgResult.trade_url);
        if (state.upgResult && state.upgResult.partial_rate_limit) {
          showUpgradeBanner(`⚠️ Cota parcial atingida — aguarde ${state.upgResult.partial_rate_limit} antes de nova busca.`, false);
        }
        renderUpgradeResults();
        toast(`✅ ${state.upgResult?.evaluated_count || 0} itens avaliados no PoB2!`, 'ok');
      }
    } catch (err) {
      clearInterval(state.upgPollTimer);
      state.upgPollTimer = null;
      const btn = $('btn-upg-search');
      if (btn) {
        btn.disabled = false;
        btn.textContent = '⚡ Buscar Melhor Upgrade';
      }
      $('upg-progress-box')?.classList.add('hidden');
      toast(`Erro acompanhando busca: ${err.message}`, 'err');
    }
  }

  function renderUpgradeResults() {
    const res = state.upgResult;
    const listEl = $('upg-results-list');
    const metaEl = $('upg-list-meta');
    if (!res || !listEl) return;

    const items = Array.isArray(res.upgrades) ? res.upgrades : [];
    if (metaEl) {
      metaEl.textContent = `${items.length} avaliados (${fmtInt(res.total_matched || 0)} no Trade2) • ${res.elapsed_ms || 0}ms`;
    }
    if (!items.length) {
      listEl.innerHTML = '<div class="empty-msg">Nenhum item encontrado com esses filtros. Tente aumentar o orçamento ou relaxar algum atributo obrigatório.</div>';
      if ($('upg-detail-body')) {
        $('upg-detail-body').innerHTML = '<div class="empty-msg">Nenhum item selecionado.</div>';
      }
      return;
    }

    listEl.innerHTML = items
      .map((it, idx) => {
        const dCls = (it.dps_pct || 0) >= 0 ? 'delta-pos' : 'delta-neg';
        const eCls = (it.ehp_pct || 0) >= 0 ? 'delta-pos' : 'delta-neg';
        const thumb = iconUrl('item', { name: it.name, base: it.base_type, rarity: it.rarity, slot: res.slot_key });
        return `
          <div class="upg-row ${idx === state.upgSelectedIdx ? 'selected' : ''}" data-upg-select="${idx}">
            <div class="upg-row-left">
              <span class="upg-rank-badge tabular">#${it.rank || (idx + 1)}</span>
              <span class="item-thumb"><img src="${esc(thumb)}" alt="" loading="lazy" /></span>
              <div class="eq-left">
                <span class="eq-name rarity-text-${esc(it.rarity || 'RARE')}">${esc(it.display_name || it.name)}</span>
                <span class="muted-sm">${esc(it.seller || '—')}${it.age ? ` • ${esc(it.age)}` : ''}${it.req_level ? ` • Lvl ${it.req_level}` : ''}</span>
              </div>
            </div>
            <div class="upg-row-right tabular">
              <span class="cart-item-price">${esc(it.price_display || '—')}</span>
              <span class="muted-sm">
                <span class="${dCls}">DPS ${it.dps_pct >= 0 ? '+' : ''}${fmtDec(it.dps_pct, 1)}%</span>
                • <span class="${eCls}">EHP ${it.ehp_pct >= 0 ? '+' : ''}${fmtDec(it.ehp_pct, 1)}%</span>
              </span>
            </div>
          </div>`;
      })
      .join('');

    renderUpgradeDetail(state.upgSelectedIdx);
  }

  const POB_COLOR_MAP = {
    '^0': '#94a3b8',
    '^1': '#ff3b3b',
    '^2': '#33ff77',
    '^3': '#38bdf8',
    '^4': '#facc15',
    '^5': '#f472b6',
    '^6': '#fb923c',
    '^7': '#f8fafc',
    '^8': '#94a3b8',
    '^9': '#d97706',
  };

  function renderPobColoredLine(rawText) {
    const text = String(rawText || '');
    const parts = text.split(/(\^x[0-9a-fA-F]{6}|\^[0-9])/g);
    let color = '';
    let html = '';
    for (const part of parts) {
      if (!part) continue;
      if (part.startsWith('^x') && part.length === 8) {
        color = '#' + part.slice(2).toLowerCase();
      } else if (POB_COLOR_MAP[part]) {
        color = POB_COLOR_MAP[part];
      } else {
        const safe = esc(part);
        html += color ? `<span style="color:${color}">${safe}</span>` : safe;
      }
    }
    return html;
  }

  function renderUpgradeTooltipHtml(it) {
    const blocks = [];
    const rawLines = Array.isArray(it.tooltip_lines) ? it.tooltip_lines : [];

    const pushPobText = (rawText) => {
      for (const subline of String(rawText || '').split('\n')) {
        const plain = subline.replace(/\^x[0-9a-fA-F]{6}|\^[0-9]/g, '').trim();
        if (!plain) continue;
        const hasColor = /\^x[0-9a-fA-F]{6}|\^[0-9]/.test(subline);
        let cls = 'upg-tt-info';
        if (!hasColor) {
          if (plain.startsWith('+')) cls = 'upg-tt-pos';
          else if (plain.startsWith('-')) cls = 'upg-tt-neg';
        }
        blocks.push(`<div class="${cls}">${renderPobColoredLine(subline)}</div>`);
      }
    };

    for (const entry of rawLines) {
      if (entry && typeof entry === 'object') {
        if (entry.separator) {
          if (blocks.length && !blocks[blocks.length - 1].includes('upg-tt-sep')) {
            blocks.push('<div class="upg-tt-sep"></div>');
          }
          continue;
        }
        if (entry.text != null) {
          pushPobText(entry.text);
        }
      } else if (typeof entry === 'string') {
        pushPobText(entry);
      }
    }

    const itemText = String(it.item_text || '').trim();
    if (itemText) {
      const rawSections = itemText.split(/\r?\n-{4,}\r?\n/);
      const modSections = rawSections
        .map((sec, idx) => {
          const lines = sec
            .split(/\r?\n/)
            .map((l) => l.trim())
            .filter(Boolean);
          if (idx === 0 && lines.some((l) => l.startsWith('Item Class:') || l.startsWith('Rarity:'))) {
            return [];
          }
          return lines;
        })
        .filter((lines) => lines.length > 0);

      if (modSections.length) {
        blocks.push('<div class="upg-tt-section">─── PROPRIEDADES &amp; MODIFICADORES DO ITEM ───</div>');
        modSections.forEach((lines, sIdx) => {
          if (sIdx > 0) blocks.push('<div class="upg-tt-sep"></div>');
          for (const ln of lines) {
            let cls = 'upg-tt-mod';
            if (ln === 'Corrupted') cls = 'upg-tt-corrupted';
            else if (/\((implicit|enchant|rune)\)$/i.test(ln)) cls = 'upg-tt-implicit';
            else if (/\(fractured\)$/i.test(ln)) cls = 'upg-tt-fractured';
            else if (/\((crafted|desecrated)\)$/i.test(ln)) cls = 'upg-tt-crafted';
            else if (ln === 'Requirements:' || /^[A-Za-z][A-Za-z0-9 ]+:\s/.test(ln)) cls = 'upg-tt-prop';
            blocks.push(`<div class="${cls}">${esc(ln)}</div>`);
          }
        });
      }
    }

    return blocks.join('');
  }

  function renderUpgradeDetail(idx) {
    const res = state.upgResult;
    const body = $('upg-detail-body');
    if (!res || !body) return;
    const items = res.upgrades || [];
    const it = items[idx];
    if (!it) return;

    const dCls = (it.dps_pct || 0) >= 0 ? 'delta-pos' : 'delta-neg';
    const eCls = (it.ehp_pct || 0) >= 0 ? 'delta-pos' : 'delta-neg';
    const ttHtml = renderUpgradeTooltipHtml(it);

    body.innerHTML = `
      <div class="upg-detail-head">
        <div class="upg-detail-title rarity-text-${esc(it.rarity || 'RARE')}">#${it.rank || (idx + 1)} ${esc(it.display_name || it.name)}</div>
        <div class="upg-detail-meta tabular">
          Preço: <strong>${esc(it.price_display || '—')}</strong> •
          EHP: <span class="${eCls}">${it.ehp_pct >= 0 ? '+' : ''}${fmtDec(it.ehp_pct, 1)}%</span> •
          DPS: <span class="${dCls}">${it.dps_pct >= 0 ? '+' : ''}${fmtDec(it.dps_pct, 1)}%</span> •
          Vendedor: ${esc(it.seller || '—')}${it.ilvl ? ` • iLvl ${it.ilvl}` : ''}
        </div>
      </div>

      <div class="upg-pob-box">${ttHtml || '<div class="muted-sm">Sem detalhes adicionais do PoB2.</div>'}</div>

      <div class="upg-detail-actions">
        <button type="button" class="btn btn-emerald full-w" id="btn-upg-open-direct" data-upg-open-item="${idx}">
          🛒 Abrir Este Item no Trade2 (Ir para Hideout)
        </button>
        <div class="upg-detail-actions-sub">
          <button type="button" class="btn btn-indigo btn-sm" data-upg-equip-item="${idx}">✅ Equipar na Build</button>
          <button type="button" class="btn btn-ghost btn-sm" data-upg-copy-whisper="${idx}">📋 Copiar Whisper</button>
          <button type="button" class="btn btn-ghost btn-sm" data-upg-copy-pob="${idx}">📄 Copiar Item (PoB2)</button>
        </div>
      </div>`;
  }

  /* ------------------------------------------------------------------------
     Event Wiring
     ------------------------------------------------------------------------ */
  function switchTab(tabName) {
    state.activeTab = tabName;
    document.querySelectorAll('.tab-btn').forEach((b) => {
      const active = b.dataset.tab === tabName;
      b.classList.toggle('active', active);
      b.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    document.querySelectorAll('.tab-panel').forEach((p) => {
      p.classList.toggle('active', p.dataset.panel === tabName);
    });
    if (tabName === 'tree') {
      ensureTreeReady().then(() => drawTreeCanvas());
    } else if (tabName === 'upgrades') {
      loadUpgradesMeta(false);
    }
  }

  function wireEvents() {
    document.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    });

    $('btn-install-engine')?.addEventListener('click', triggerSilentInstall);
    $('btn-banner-install')?.addEventListener('click', triggerSilentInstall);

    $('build-select')?.addEventListener('change', (e) => loadBuildPath(e.target.value));
    $('btn-reload-build')?.addEventListener('click', () => {
      const cur = $('build-select')?.value;
      if (cur) loadBuildPath(cur);
    });
    $('btn-save-build')?.addEventListener('click', saveCurrentBuild);

    $('main-skill-select')?.addEventListener('change', async (e) => {
      try {
        const snap = await api('/api/skills/main', { method: 'POST', body: { group_index: Number(e.target.value) } });
        state.treePowerMap = null;
        applySnapshot(snap);
      } catch (err) { toast(err.message, 'err'); }
    });

    // Weapon Set I / II toggle
    $('weapon-set-toggle')?.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-wset]');
      if (!btn) return;
      state.weaponSet = btn.dataset.wset;
      $('weapon-set-toggle').querySelectorAll('.seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
      if (state.snapshot) renderHomeTab(state.snapshot);
    });

    // Collapsible Notables toggle + floating hover tooltip
    $('btn-toggle-notables')?.addEventListener('click', () => {
      state.notablesExpanded = !state.notablesExpanded;
      const btn = $('btn-toggle-notables');
      if (btn) btn.setAttribute('aria-expanded', state.notablesExpanded ? 'true' : 'false');
      $('notables-grid')?.classList.toggle('collapsed', !state.notablesExpanded);
    });

    let popoverEl = null;
    function hideNotablePopover() {
      if (popoverEl) {
        popoverEl.remove();
        popoverEl = null;
      }
    }
    document.addEventListener('mouseover', (e) => {
      const orb = e.target.closest('[data-notable-idx]');
      if (!orb || !state.snapshot) return;
      const n = (state.snapshot.notables || [])[Number(orb.dataset.notableIdx)];
      if (!n) return;
      hideNotablePopover();
      popoverEl = document.createElement('div');
      popoverEl.className = 'notable-popover';
      const typeLbl = n.is_ascendancy ? 'Ascendancy Notable' : (n.type || 'Notable');
      const statsHtml = (n.stats || []).map((s) => `<div class="notable-popover-stat">${esc(s)}</div>`).join('');
      popoverEl.innerHTML = `
        <div class="notable-popover-name">${esc(n.name)}</div>
        <div class="notable-popover-type">${esc(typeLbl)}</div>
        ${statsHtml || '<div class="muted-sm">Sem descrição adicional</div>'}`;
      document.body.appendChild(popoverEl);
      const rect = orb.getBoundingClientRect();
      const top = Math.max(10, rect.top - popoverEl.offsetHeight - 8);
      const left = Math.min(window.innerWidth - popoverEl.offsetWidth - 12, Math.max(10, rect.left - 20));
      popoverEl.style.top = `${top}px`;
      popoverEl.style.left = `${left}px`;
    });
    document.addEventListener('mouseout', (e) => {
      if (e.target.closest('[data-notable-idx]')) hideNotablePopover();
    });

    // Floating PoE 2 Item Tooltip on Paper Doll hover (replaces permanent right sidebar!)
    let itemTipEl = null;
    function hideItemTip() {
      if (itemTipEl) {
        itemTipEl.remove();
        itemTipEl = null;
      }
    }
    document.addEventListener('mouseover', (e) => {
      const slotEl = e.target.closest('.pd-slot[data-select-slot]');
      if (!slotEl || !state.snapshot) return;
      const entry = findSlotEntry(slotEl.dataset.selectSlot);
      if (!entry || !entry.item) return;
      hideItemTip();
      itemTipEl = document.createElement('div');
      itemTipEl.className = 'item-hover-popover';
      itemTipEl.innerHTML = buildItemTooltipHtml(entry);
      document.body.appendChild(itemTipEl);
      const rect = slotEl.getBoundingClientRect();
      const left = (rect.right + 12 + itemTipEl.offsetWidth < window.innerWidth)
        ? rect.right + 12
        : Math.max(10, rect.left - itemTipEl.offsetWidth - 12);
      const top = Math.min(window.innerHeight - itemTipEl.offsetHeight - 12, Math.max(12, rect.top - 10));
      itemTipEl.style.left = `${left}px`;
      itemTipEl.style.top = `${top}px`;
    });
    document.addEventListener('mouseout', (e) => {
      if (e.target.closest('.pd-slot[data-select-slot]')) hideItemTip();
    });

    // Delegated clicks (slot selection, main skill star, gem add/remove, trade2 search)
    document.addEventListener('click', async (e) => {
      const slotBtn = e.target.closest('[data-select-slot]');
      if (slotBtn) {
        state.selectedSlot = slotBtn.dataset.selectSlot;
        if (state.snapshot) {
          renderHomeTab(state.snapshot);
          renderItemsTab(state.snapshot);
        }
        return;
      }

      const addGemBtn = e.target.closest('[data-gem-add-btn]');
      if (addGemBtn) {
        const gIdx = Number(addGemBtn.dataset.gemAddBtn);
        const inp = $(`gem-add-input-${gIdx}`);
        const gName = (inp?.value || '').trim();
        if (!gName) { toast('Digite ou escolha o nome da gema.', 'err'); return; }
        try {
          const snap = await api('/api/skills/gem/add', { method: 'POST', body: { group_index: gIdx, gem_name: gName } });
          state.treePowerMap = null;
          applySnapshot(snap);
          toast(`💎 Gema '${gName}' adicionada!`, 'ok');
        } catch (err) { toast(err.message, 'err'); }
        return;
      }

      const remGemBtn = e.target.closest('[data-gem-remove]');
      if (remGemBtn) {
        const [gIdx, mIdx] = remGemBtn.dataset.gemRemove.split(':').map(Number);
        try {
          const snap = await api('/api/skills/gem/remove', { method: 'POST', body: { group_index: gIdx, gem_index: mIdx } });
          state.treePowerMap = null;
          applySnapshot(snap);
          toast('Gema removida.', 'info');
        } catch (err) { toast(err.message, 'err'); }
        return;
      }

      const remGrpBtn = e.target.closest('[data-grp-remove]');
      if (remGrpBtn) {
        const gIdx = Number(remGrpBtn.dataset.grpRemove);
        try {
          const snap = await api('/api/skills/group/remove', { method: 'POST', body: { group_index: gIdx } });
          state.treePowerMap = null;
          applySnapshot(snap);
          toast('Skill Group removida.', 'info');
        } catch (err) { toast(err.message, 'err'); }
        return;
      }

      const star = e.target.closest('[data-set-main]');
      if (star) {
        try {
          const snap = await api('/api/skills/main', { method: 'POST', body: { group_index: Number(star.dataset.setMain) } });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
        return;
      }

      const tradeBtn = e.target.closest('[data-open-trade-slot]');
      if (tradeBtn) {
        openTradeSlot(tradeBtn.dataset.openTradeSlot);
      }
    });

    $('btn-add-skill-group')?.addEventListener('click', async () => {
      if (!state.snapshot) return;
      try {
        const snap = await api('/api/skills/group/add', { method: 'POST', body: { label: '' } });
        state.treePowerMap = null;
        applySnapshot(snap);
        toast('✅ Nova Skill Group criada! Adicione suas gemas abaixo.', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && e.target.dataset && e.target.dataset.gemAddEnter) {
        const gIdx = e.target.dataset.gemAddEnter;
        document.querySelector(`[data-gem-add-btn="${gIdx}"]`)?.click();
      }
    });

    // Delegated change events (skills editor & config)
    document.addEventListener('change', async (e) => {
      const t = e.target;
      if (t.dataset.grpEn) {
        try {
          const snap = await api('/api/skills/group', { method: 'POST', body: { group_index: Number(t.dataset.grpEn), enabled: t.checked } });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
      } else if (t.dataset.grpFdps) {
        try {
          const snap = await api('/api/skills/group', { method: 'POST', body: { group_index: Number(t.dataset.grpFdps), include_full_dps: t.checked } });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
      } else if (t.dataset.gemReplace) {
        const newName = (t.value || '').trim();
        const orig = t.dataset.origName || '';
        if (!newName || newName === orig) return;
        const [gIdx, mIdx] = t.dataset.gemReplace.split(':').map(Number);
        try {
          const snap = await api('/api/skills/gem/replace', {
            method: 'POST',
            body: { group_index: gIdx, gem_index: mIdx, gem_name: newName },
          });
          state.treePowerMap = null;
          applySnapshot(snap);
          toast(`💎 Gema trocada para '${newName}'!`, 'ok');
        } catch (err) {
          t.value = orig;
          toast(err.message, 'err');
        }
      } else if (t.dataset.gemToggle || t.dataset.gemLvl || t.dataset.gemQual) {
        const spec = t.dataset.gemToggle || t.dataset.gemLvl || t.dataset.gemQual;
        const [gIdx, mIdx] = spec.split(':').map(Number);
        const body = { group_index: gIdx, gem_index: mIdx };
        if (t.dataset.gemToggle) body.enabled = t.checked;
        if (t.dataset.gemLvl) body.level = Number(t.value);
        if (t.dataset.gemQual) body.quality = Number(t.value);
        try {
          const snap = await api('/api/skills/gem', { method: 'POST', body });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
      } else if (t.dataset.cfgBool) {
        try {
          const snap = await api('/api/config/set', { method: 'POST', body: { key: t.dataset.cfgBool, value: t.checked } });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
      } else if (t.dataset.cfgNum) {
        try {
          const snap = await api('/api/config/set', { method: 'POST', body: { key: t.dataset.cfgNum, value: Number(t.value) } });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
      } else if (t.dataset.cfgStr) {
        try {
          const snap = await api('/api/config/set', { method: 'POST', body: { key: t.dataset.cfgStr, value: t.value } });
          state.treePowerMap = null;
          applySnapshot(snap);
        } catch (err) { toast(err.message, 'err'); }
      }
    });

    $('btn-apply-custom-mods')?.addEventListener('click', async () => {
      try {
        const snap = await api('/api/config/set', {
          method: 'POST',
          body: { key: 'customMods', value: $('config-custom-mods').value },
        });
        state.treePowerMap = null;
        applySnapshot(snap);
        toast('✅ Custom Modifiers aplicados!', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    });

    // Item Paste / Preview / Equip / Unequip
    $('btn-preview-item')?.addEventListener('click', async () => {
      const slot = $('paste-slot-select')?.value || state.selectedSlot;
      const raw = $('paste-item-text')?.value || '';
      try {
        const r = await api('/api/items/preview', { method: 'POST', body: { slot, raw_text: raw } });
        const box = $('preview-result-box');
        box.classList.remove('hidden');
        const clsD = r.dps_pct >= 0 ? 'delta-pos' : 'delta-neg';
        const clsE = r.ehp_pct >= 0 ? 'delta-pos' : 'delta-neg';
        box.innerHTML = `
          <div><strong>Simulação em ${esc(r.slot)}:</strong> ${esc(r.item?.name || '')} (${esc(r.item?.base_name || '')})</div>
          <div class="tabular">Full DPS: <span class="${clsD}">${r.dps_pct >= 0 ? '+' : ''}${fmtDec(r.dps_pct, 1)}% (${r.dps_diff >= 0 ? '+' : ''}${fmtInt(r.dps_diff)})</span></div>
          <div class="tabular">Total EHP: <span class="${clsE}">${r.ehp_pct >= 0 ? '+' : ''}${fmtDec(r.ehp_pct, 1)}% (${r.ehp_diff >= 0 ? '+' : ''}${fmtInt(r.ehp_diff)})</span></div>
          <div class="muted-sm tabular">Life: ${r.life_diff >= 0 ? '+' : ''}${fmtInt(r.life_diff)} • ES: ${r.es_diff >= 0 ? '+' : ''}${fmtInt(r.es_diff)} • Res (F/C/L/Ch): ${fmtInt(r.fire_res_diff)}/${fmtInt(r.cold_res_diff)}/${fmtInt(r.light_res_diff)}/${fmtInt(r.chaos_res_diff)}</div>`;
      } catch (err) { toast(err.message, 'err'); }
    });

    $('btn-equip-item')?.addEventListener('click', async () => {
      const slot = $('paste-slot-select')?.value || state.selectedSlot;
      const raw = $('paste-item-text')?.value || '';
      try {
        const snap = await api('/api/items/equip', { method: 'POST', body: { slot, raw_text: raw } });
        state.treePowerMap = null;
        if (snap.equipped_slot) state.selectedSlot = snap.equipped_slot;
        applySnapshot(snap);
        toast(`✅ Item equipado em ${state.selectedSlot}! Clique em Salvar XML para gravar.`, 'ok');
      } catch (err) { toast(err.message, 'err'); }
    });

    $('btn-clear-paste')?.addEventListener('click', () => {
      if ($('paste-item-text')) $('paste-item-text').value = '';
      $('preview-result-box')?.classList.add('hidden');
    });

    $('btn-unequip-slot')?.addEventListener('click', async () => {
      const slot = $('paste-slot-select')?.value || state.selectedSlot;
      if (!slot || !state.snapshot) return;
      try {
        const snap = await api('/api/items/unequip', { method: 'POST', body: { slot } });
        state.treePowerMap = null;
        applySnapshot(snap);
        toast(`Slot ${slot} desequipado.`, 'info');
      } catch (err) { toast(err.message, 'err'); }
    });

    // Manual Character Level controls in Home banner
    $('btn-lvl-dec')?.addEventListener('click', () => {
      const cur = Number($('char-level-input')?.value || state.snapshot?.character?.level || 1);
      if (cur > 1) setCharacterLevel(cur - 1);
    });
    $('btn-lvl-inc')?.addEventListener('click', () => {
      const cur = Number($('char-level-input')?.value || state.snapshot?.character?.level || 1);
      if (cur < 100) setCharacterLevel(cur + 1);
    });
    $('char-level-input')?.addEventListener('change', (e) => {
      setCharacterLevel(e.target.value);
    });

    // Integrated Upgrade Finder Controls
    $('upg-slot')?.addEventListener('change', syncUpgradeSlotControls);
    $('btn-upg-search')?.addEventListener('click', runUpgradeSearch);
    $('btn-upg-open-search')?.addEventListener('click', async () => {
      const url = state.upgResult?.trade_url;
      if (!url) return;
      const btn = $('btn-upg-open-search');
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        await api('/api/upgrades/open-search', { method: 'POST', body: { url } });
        toast('🌐 Busca completa aberta no navegador!', 'ok');
      } catch (err) {
        toast(err.message, 'err');
      } finally {
        setTimeout(() => { btn.disabled = false; }, 1600);
      }
    });

    $('upg-objective-group')?.addEventListener('click', (e) => {
      const b = e.target.closest('[data-upg-obj]');
      if (!b) return;
      state.upgObjective = b.dataset.upgObj;
      $('upg-objective-group').querySelectorAll('.upg-prio-btn').forEach((el) => el.classList.toggle('active', el === b));
    });

    $('btn-upg-req-toggle')?.addEventListener('click', () => {
      state.upgReqOpen = !state.upgReqOpen;
      renderReqModSlots();
    });
    $('btn-upg-req-clear')?.addEventListener('click', () => {
      state.upgReqSlots = [null, null, null, null];
      renderReqModSlots();
    });
    $('btn-req-mod-close')?.addEventListener('click', () => $('req-mod-modal')?.classList.add('hidden'));
    $('req-mod-search')?.addEventListener('input', (e) => renderReqModModalGroups(e.target.value));

    function enforceReqMinValue(minInp) {
      if (!minInp) return;
      const idx = Number(minInp.dataset.reqMin);
      const slot = state.upgReqSlots[idx];
      if (!slot) {
        minInp.value = '';
        return;
      }
      const raw = String(minInp.value || '').trim();
      const parsed = Number(raw);
      if (!raw || !Number.isFinite(parsed) || parsed < 1) {
        slot.min = 1;
        minInp.value = '1';
      } else {
        slot.min = parsed;
      }
    }

    document.addEventListener('input', (e) => {
      const minInp = e.target.closest('[data-req-min]');
      if (minInp) {
        const idx = Number(minInp.dataset.reqMin);
        const slot = state.upgReqSlots[idx];
        if (slot) {
          const raw = String(minInp.value || '').trim();
          const parsed = Number(raw);
          slot.min = (raw && Number.isFinite(parsed) && parsed >= 1) ? parsed : 1;
        }
      }
    });

    document.addEventListener('focusout', (e) => {
      const minInp = e.target.closest('[data-req-min]');
      if (minInp) enforceReqMinValue(minInp);
    });

    document.addEventListener('change', (e) => {
      const minInp = e.target.closest('[data-req-min]');
      if (minInp) enforceReqMinValue(minInp);
    });

    document.addEventListener('click', async (e) => {
      const reqPick = e.target.closest('[data-req-pick]');
      if (reqPick) {
        openReqModPicker(Number(reqPick.dataset.reqPick));
        return;
      }
      const reqClr = e.target.closest('[data-req-clear]');
      if (reqClr) {
        state.upgReqSlots[Number(reqClr.dataset.reqClear)] = null;
        renderReqModSlots();
        return;
      }
      const pickMod = e.target.closest('[data-pick-mod]');
      if (pickMod && state.upgPickerSlotIdx >= 0) {
        const [gi, mi] = pickMod.dataset.pickMod.split(':').map(Number);
        const mod = state.upgMeta?.required_mod_groups?.[gi]?.mods?.[mi];
        if (mod) {
          state.upgReqSlots[state.upgPickerSlotIdx] = {
            id: mod.id,
            label: mod.label,
            min: mod.default_min,
          };
          state.upgReqOpen = true;
          renderReqModSlots();
        }
        $('req-mod-modal')?.classList.add('hidden');
        return;
      }

      const rowSel = e.target.closest('[data-upg-select]');
      if (rowSel && state.upgResult) {
        state.upgSelectedIdx = Number(rowSel.dataset.upgSelect);
        renderUpgradeResults();
        return;
      }

      const openBtn = e.target.closest('[data-upg-open-item]');
      if (openBtn && state.upgResult) {
        if (openBtn.disabled) return;
        const it = (state.upgResult.upgrades || [])[Number(openBtn.dataset.upgOpenItem)];
        if (it) {
          const origHtml = openBtn.innerHTML;
          openBtn.disabled = true;
          openBtn.textContent = '⏳ Abrindo Trade2...';
          try {
            const res = await api('/api/upgrades/open-item', {
              method: 'POST',
              body: {
                league: state.upgResult.league || $('upg-league')?.value || 'Conquerors of Wraeclast',
                item: it,
                fallback_url: state.upgResult.trade_url || '',
              },
            });
            openBtn.textContent = res.deduped ? '✅ Já aberto' : '✅ Aberto no navegador';
            if (!res.deduped) toast(`🌐 ${it.display_name || it.name} aberto no Trade2 (0 API calls)!`, 'ok');
          } catch (err) {
            toast(err.message, 'err');
          } finally {
            setTimeout(() => {
              openBtn.disabled = false;
              openBtn.innerHTML = origHtml;
            }, 1800);
          }
        }
        return;
      }

      const equipBtn = e.target.closest('[data-upg-equip-item]');
      if (equipBtn && state.upgResult) {
        const it = (state.upgResult.upgrades || [])[Number(equipBtn.dataset.upgEquipItem)];
        if (it && it.item_text) {
          const slotMeta = (state.upgMeta?.slots || []).find((s) => s.key === state.upgResult.slot_key);
          const targetSlot = slotMeta?.pob_slot || state.upgResult.slot_key || '';
          try {
            const snap = await api('/api/items/equip', {
              method: 'POST',
              body: { slot: targetSlot, raw_text: it.item_text },
            });
            state.treePowerMap = null;
            applySnapshot(snap);
            toast(`✅ ${it.display_name || it.name} equipado em ${targetSlot}! Clique em Salvar XML para gravar.`, 'ok');
          } catch (err) {
            toast(err.message, 'err');
          }
        }
        return;
      }

      const copyW = e.target.closest('[data-upg-copy-whisper]');
      if (copyW && state.upgResult) {
        const it = (state.upgResult.upgrades || [])[Number(copyW.dataset.upgCopyWhisper)];
        if (it && it.whisper && navigator.clipboard) {
          navigator.clipboard.writeText(it.whisper).then(
            () => toast('📋 Whisper copiado!', 'ok'),
            () => toast('Não foi possível copiar o whisper.', 'err'),
          );
        } else {
          toast('Este item está em Compra Instantânea (use Ir para Hideout).', 'info');
        }
        return;
      }

      const copyP = e.target.closest('[data-upg-copy-pob]');
      if (copyP && state.upgResult) {
        const it = (state.upgResult.upgrades || [])[Number(copyP.dataset.upgCopyPob)];
        if (it && it.item_text && navigator.clipboard) {
          navigator.clipboard.writeText(it.item_text).then(
            () => toast('📄 Texto do item copiado (compatível com PoB2)!', 'ok'),
            () => toast('Não foi possível copiar o item.', 'err'),
          );
        }
      }
    });

    // Passive Tree Canvas Controls (Pan, Zoom, Hover Tooltip, Live Click Toggle, Search & Node Power)
    $('tree-search-input')?.addEventListener('input', (e) => updateTreeSearch(e.target.value));
    $('btn-tree-center')?.addEventListener('click', centerTreeOnBuild);
    $('btn-tree-zoom-in')?.addEventListener('click', () => {
      state.treeCam.scale = Math.min(0.38, state.treeCam.scale * 1.25);
      scheduleTreeDraw();
    });
    $('btn-tree-zoom-out')?.addEventListener('click', () => {
      state.treeCam.scale = Math.max(0.015, state.treeCam.scale / 1.25);
      scheduleTreeDraw();
    });
    $('btn-tree-power')?.addEventListener('click', async () => {
      if (!state.snapshot) return;
      if (state.treePowerActive) {
        state.treePowerActive = false;
        $('btn-tree-power').classList.remove('btn-gold');
        $('btn-tree-power').classList.add('btn-indigo');
        scheduleTreeDraw();
        return;
      }
      const badge = $('tree-loading-badge');
      if (badge) {
        badge.textContent = '⚡ Calculando Node Power no LuaJIT...';
        badge.classList.remove('hidden');
      }
      try {
        const res = await api('/api/tree/node-power', { method: 'POST', body: { max_nodes: 55 } });
        state.treePowerMap = res.powers || {};
        state.treePowerActive = true;
        $('btn-tree-power').classList.remove('btn-indigo');
        $('btn-tree-power').classList.add('btn-gold');
        toast(`⚡ Node Power calculado para ${res.evaluated || 0} Notables próximos!`, 'ok');
        scheduleTreeDraw();
      } catch (err) {
        toast(`Erro no Node Power: ${err.message}`, 'err');
      } finally {
        if (badge) {
          badge.classList.add('hidden');
          badge.textContent = '⏳ Carregando Passive Tree...';
        }
      }
    });

    const treeCanvas = $('tree-canvas');
    if (treeCanvas) {
      let dragging = false;
      let movedPx = 0;
      let lastX = 0;
      let lastY = 0;
      let treeTipEl = null;

      const hideTreeTip = () => {
        if (treeTipEl) { treeTipEl.remove(); treeTipEl = null; }
      };

      const showTreeTip = (node, clientX, clientY) => {
        hideTreeTip();
        if (!node) return;
        treeTipEl = document.createElement('div');
        treeTipEl.className = 'notable-popover';
        const typeNames = ['Passive', 'Notable', 'Keystone', 'Jewel Socket', 'Class Start', 'Ascendancy Start'];
        const alloc = state.treeAllocSet.has(node.id);
        const pw = state.treePowerMap ? state.treePowerMap[String(node.id)] : null;
        const pwHtml = pw
          ? `<div class="notable-popover-stat" style="margin-top:5px;color:#4ade80;font-weight:700">⚡ Node Power: DPS ${pw.dps_pct >= 0 ? '+' : ''}${fmtDec(pw.dps_pct, 1)}% • EHP ${pw.ehp_pct >= 0 ? '+' : ''}${fmtDec(pw.ehp_pct, 1)}% (${pw.path_len} pts)</div>`
          : '';
        treeTipEl.innerHTML = `
          <div class="notable-popover-name">${esc(node.name || `Node #${node.id}`)}</div>
          <div class="notable-popover-type">${esc(node.asc ? `${node.asc} • ` : '')}${esc(typeNames[node.type] || 'Passive')} • ${alloc ? '✅ Alocado' : 'Clique para alocar'}</div>
          ${(node.stats || []).map((s) => `<div class="notable-popover-stat">${esc(s)}</div>`).join('')}
          ${pwHtml}`;
        document.body.appendChild(treeTipEl);
        const left = Math.min(window.innerWidth - treeTipEl.offsetWidth - 14, clientX + 14);
        const top = Math.min(window.innerHeight - treeTipEl.offsetHeight - 14, Math.max(12, clientY - 12));
        treeTipEl.style.left = `${left}px`;
        treeTipEl.style.top = `${top}px`;
      };

      treeCanvas.addEventListener('mousedown', (e) => {
        dragging = true;
        movedPx = 0;
        lastX = e.clientX;
        lastY = e.clientY;
      });
      window.addEventListener('mousemove', (e) => {
        if (!dragging) return;
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        movedPx += Math.abs(dx) + Math.abs(dy);
        lastX = e.clientX;
        lastY = e.clientY;
        state.treeCam.x -= dx / state.treeCam.scale;
        state.treeCam.y -= dy / state.treeCam.scale;
        hideTreeTip();
        scheduleTreeDraw();
      });
      window.addEventListener('mouseup', () => { dragging = false; });

      treeCanvas.addEventListener('mousemove', (e) => {
        if (dragging) return;
        const rect = treeCanvas.getBoundingClientRect();
        const node = findNodeAtScreen(e.clientX - rect.left, e.clientY - rect.top);
        const nextId = node ? node.id : null;
        if (nextId !== state.treeHoverId) {
          state.treeHoverId = nextId;
          treeCanvas.style.cursor = node ? 'pointer' : 'grab';
          scheduleTreeDraw();
        }
        if (node) showTreeTip(node, e.clientX, e.clientY);
        else hideTreeTip();
      });
      treeCanvas.addEventListener('mouseleave', () => {
        state.treeHoverId = null;
        hideTreeTip();
        scheduleTreeDraw();
      });

      treeCanvas.addEventListener('wheel', (e) => {
        e.preventDefault();
        const rect = treeCanvas.getBoundingClientRect();
        const sx = e.clientX - rect.left;
        const sy = e.clientY - rect.top;
        const [wxBefore, wyBefore] = screenToWorld(sx, sy, rect.width, rect.height);
        const factor = e.deltaY < 0 ? 1.18 : 0.85;
        state.treeCam.scale = Math.min(0.38, Math.max(0.015, state.treeCam.scale * factor));
        const [wxAfter, wyAfter] = screenToWorld(sx, sy, rect.width, rect.height);
        state.treeCam.x += (wxBefore - wxAfter);
        state.treeCam.y += (wyBefore - wyAfter);
        scheduleTreeDraw();
      }, { passive: false });

      treeCanvas.addEventListener('click', async (e) => {
        if (movedPx > 6 || !state.snapshot) return;
        const rect = treeCanvas.getBoundingClientRect();
        const node = findNodeAtScreen(e.clientX - rect.left, e.clientY - rect.top);
        if (!node) return;
        try {
          const snap = await api('/api/tree/toggle', { method: 'POST', body: { node_id: node.id } });
          state.treePowerMap = null;
          applySnapshot(snap);
          toast(`${snap.tree_action === 'allocated' ? '✨ Nó alocado' : '↩️ Nó removido'}: ${node.name || `#${node.id}`}`, 'ok');
        } catch (err) {
          toast(err.message, 'err');
        }
      });

      window.addEventListener('resize', () => {
        if (state.activeTab === 'tree') scheduleTreeDraw();
      });
    }

    // Import Modal
    const toggleModal = (show) => $('import-modal')?.classList.toggle('hidden', !show);
    $('btn-import-open')?.addEventListener('click', () => toggleModal(true));
    $('btn-import-close')?.addEventListener('click', () => toggleModal(false));
    $('btn-import-cancel')?.addEventListener('click', () => toggleModal(false));
    $('btn-import-submit')?.addEventListener('click', async () => {
      const name = $('import-name')?.value.trim() || 'Imported_Build';
      const code = $('import-code')?.value.trim() || '';
      try {
        const snap = await api('/api/builds/import', { method: 'POST', body: { name, code } });
        toggleModal(false);
        await loadBuildsList(false);
        if (snap.saved_path && $('build-select')) $('build-select').value = snap.saved_path;
        state.treePowerMap = null;
        applySnapshot(snap);
        toast('✅ Build importada e carregada com sucesso!', 'ok');
      } catch (err) { toast(err.message, 'err'); }
    });
  }

  async function openTradeSlot(slot) {
    if (!slot) return;
    try {
      await api('/api/trade/open-slot', { method: 'POST', body: { slot } });
      toast(`🌐 Abrindo busca no Trade2 para ${slot}...`, 'info');
    } catch (err) { toast(err.message, 'err'); }
  }

  async function boot() {
    wireEvents();
    const qsTab = new URLSearchParams(window.location.search).get('tab');
    if (qsTab && ['home', 'tree', 'items', 'skills', 'config', 'upgrades'].includes(qsTab)) {
      switchTab(qsTab);
    }
    window.addEventListener('message', (ev) => {
      const msg = ev.data;
      if (msg && msg.type === 'nexus-workbench-tab' && msg.tab) {
        if (['home', 'tree', 'items', 'skills', 'config', 'upgrades'].includes(msg.tab)) {
          switchTab(msg.tab);
        }
      }
    });
    const ready = await checkEngineStatus();
    await loadBuildsList(ready);
    await loadUpgradesMeta(true);
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
