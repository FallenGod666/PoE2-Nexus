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

  async function ensureTreeReady() {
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
      for (const n of (data.nodes || [])) {
        // [id, x, y, name, type_code, asc_name, stats]
        state.treeNodeMap.set(Number(n[0]), {
          id: Number(n[0]),
          x: Number(n[1]),
          y: Number(n[2]),
          name: String(n[3] || ''),
          type: Number(n[4]) || 0,
          asc: String(n[5] || ''),
          stats: Array.isArray(n[6]) ? n[6] : [],
        });
      }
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
    ctx.clearRect(0, 0, w, h);

    const cam = state.treeCam;
    const sc = cam.scale;
    const curAsc = (state.snapshot && state.snapshot.character && state.snapshot.character.ascendancy_name) || '';

    // 1. Ascendancy background circles
    const ascCenters = state.treeGraph.asc_centers || {};
    ctx.save();
    for (const [ascName, c] of Object.entries(ascCenters)) {
      const [sx, sy] = worldToScreen(c.x, c.y, w, h);
      const r = (c.r || 1200) * sc;
      if (sx + r < -40 || sx - r > w + 40 || sy + r < -40 || sy - r > h + 40) continue;
      const isMine = curAsc && ascName.toLowerCase() === curAsc.toLowerCase();
      ctx.beginPath();
      ctx.arc(sx, sy, Math.max(12, r), 0, Math.PI * 2);
      ctx.fillStyle = isMine ? 'rgba(56, 189, 248, 0.08)' : 'rgba(15, 23, 42, 0.45)';
      ctx.fill();
      ctx.lineWidth = isMine ? 2 : 1;
      ctx.strokeStyle = isMine ? 'rgba(56, 189, 248, 0.55)' : 'rgba(71, 85, 105, 0.35)';
      ctx.stroke();
      if (r > 26) {
        ctx.fillStyle = isMine ? '#7dd3fc' : '#64748b';
        ctx.font = `700 ${Math.min(13, Math.max(9, r * 0.14))}px Segoe UI, sans-serif`;
        ctx.textAlign = 'center';
        ctx.fillText(ascName.toUpperCase(), sx, sy + r + 13);
      }
    }
    ctx.restore();

    // 2. Edges (Unallocated pass, then Glowing Allocated pass)
    const edges = state.treeGraph.edges || [];
    ctx.beginPath();
    ctx.strokeStyle = '#1d2940';
    ctx.lineWidth = Math.max(0.75, 18 * sc);
    for (let i = 0; i < edges.length; i++) {
      const a = state.treeNodeMap.get(edges[i][0]);
      const b = state.treeNodeMap.get(edges[i][1]);
      if (!a || !b) continue;
      if (state.treeAllocSet.has(a.id) && state.treeAllocSet.has(b.id)) continue;
      const [ax, ay] = worldToScreen(a.x, a.y, w, h);
      const [bx, by] = worldToScreen(b.x, b.y, w, h);
      if ((ax < -60 && bx < -60) || (ax > w + 60 && bx > w + 60) || (ay < -60 && by < -60) || (ay > h + 60 && by > h + 60)) continue;
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
    }
    ctx.stroke();

    ctx.beginPath();
    ctx.strokeStyle = '#f59e0b';
    ctx.lineWidth = Math.max(1.8, 36 * sc);
    for (let i = 0; i < edges.length; i++) {
      const a = state.treeNodeMap.get(edges[i][0]);
      const b = state.treeNodeMap.get(edges[i][1]);
      if (!a || !b) continue;
      if (!(state.treeAllocSet.has(a.id) && state.treeAllocSet.has(b.id))) continue;
      const [ax, ay] = worldToScreen(a.x, a.y, w, h);
      const [bx, by] = worldToScreen(b.x, b.y, w, h);
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
    }
    ctx.stroke();

    // 3. Nodes
    const radiusByType = [22, 42, 62, 46, 70, 52];
    for (const n of state.treeNodeMap.values()) {
      const [sx, sy] = worldToScreen(n.x, n.y, w, h);
      if (sx < -30 || sx > w + 30 || sy < -30 || sy > h + 30) continue;
      const alloc = state.treeAllocSet.has(n.id);
      const hovered = state.treeHoverId === n.id;
      const hit = state.treeSearchHits.has(n.id);
      const baseR = (radiusByType[n.type] || 22) * sc;
      const r = Math.max(n.type === 0 ? 1.8 : 3.2, baseR);

      // Node Power Aura
      if (state.treePowerActive && state.treePowerMap && !alloc) {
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

      // Search Match Ring
      if (hit) {
        ctx.beginPath();
        ctx.arc(sx, sy, r + 5, 0, Math.PI * 2);
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 2.2;
        ctx.stroke();
      }

      ctx.beginPath();
      if (n.type === 3) {
        // Diamond for Jewel Socket
        ctx.moveTo(sx, sy - r);
        ctx.lineTo(sx + r, sy);
        ctx.lineTo(sx, sy + r);
        ctx.lineTo(sx - r, sy);
        ctx.closePath();
      } else {
        ctx.arc(sx, sy, r, 0, Math.PI * 2);
      }

      if (alloc) {
        if (n.type === 3) ctx.fillStyle = '#22d3ee';
        else if (n.type === 2) ctx.fillStyle = '#f97316';
        else if (n.type === 1) ctx.fillStyle = '#f59e0b';
        else ctx.fillStyle = '#fde047';
        ctx.fill();
        ctx.lineWidth = hovered ? 2.5 : 1.2;
        ctx.strokeStyle = hovered ? '#ffffff' : '#fef3c7';
        ctx.stroke();
      } else {
        if (n.type === 3) {
          ctx.fillStyle = '#0c1c2c';
          ctx.strokeStyle = '#0284c7';
        } else if (n.type === 2) {
          ctx.fillStyle = '#23162b';
          ctx.strokeStyle = '#c2410c';
        } else if (n.type === 1) {
          ctx.fillStyle = '#182134';
          ctx.strokeStyle = '#9a7b3a';
        } else {
          ctx.fillStyle = '#111827';
          ctx.strokeStyle = '#334155';
        }
        ctx.fill();
        ctx.lineWidth = hovered ? 2.2 : 1;
        if (hovered) ctx.strokeStyle = '#ffffff';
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
    const maxWorldDist = Math.max(95, 14 / state.treeCam.scale);
    let best = null;
    let bestD2 = maxWorldDist * maxWorldDist;
    for (const n of state.treeNodeMap.values()) {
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
      state.treeCam.scale = Math.min(0.24, state.treeCam.scale * 1.25);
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
        state.treeCam.scale = Math.min(0.24, Math.max(0.015, state.treeCam.scale * factor));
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
