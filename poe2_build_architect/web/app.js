/* ==========================================================================
   PoE 2 Build Architect (Lvl 1 -> 100) — Frontend Application Controller
   Zero-CDN | 60 FPS Canvas Integration | Guided 3-Step Discovery & Studio
   ========================================================================== */

(function () {
  'use strict';

  const MILESTONE_LEVELS = [15, 30, 50, 70, 85, 100];

  const CLASS_META = {
    Druid:      { icon: '🌿', subPt: 'Shapeshift • Elemental • Rage', isDruid: true },
    Shadow:     { icon: '🗡️', subPt: 'Crit • Veneno • Emboscada' },
    Sorceress:  { icon: '⚡', subPt: 'Elemental • Archmage • Tempo' },
    Ranger:     { icon: '🏹', subPt: 'Projéteis • Velocidade • Caos' },
    Warrior:    { icon: '🔨', subPt: 'Slams • Armadura • Stun' },
    Witch:      { icon: '🔥', subPt: 'Fogo • Minions • Sangue' },
    Monk:       { icon: '❄️', subPt: 'Quarterstaff • Shatter • Caos' },
    Huntress:   { icon: '🔱', subPt: 'Lanças • Crit • Ritual' },
    Mercenary:  { icon: '🔫', subPt: 'Crossbow • Atributos • Granadas' },
    Duelist:    { icon: '⚔️', subPt: 'Mestre de Armas • Bloqueio' },
    Templar:    { icon: '🛡️', subPt: 'Sagrado • Elemental • Aura' },
    Marauder:   { icon: '🪓', subPt: 'Força Bruta • Fúria • Vida' },
  };

  const ASC_META = {
    Shaman:                  { icon: '⚡', descPt: 'Rage infinito sem decaimento (Furious Wellspring), Spell Damage escalado por Rage, Exposure em Presence e burst elemental de Apocalypse.' },
    Oracle:                  { icon: '🔮', descPt: 'Críticos inevitáveis (Forced Outcome), caminhos ocultos exclusivos na árvore (The Unseen Path) e escalonamento absurdo contra Pinnacle Bosses.' },
    Assassin:                { icon: '☠️', descPt: 'Multiplicador massivo de Crítico, veneno letal e velocidade de limpeza cirúrgica.' },
    Infiltrator:             { icon: '🌑', descPt: 'Ataques de emboscada, armadilhas táticas e burst concentrado contra chefes.' },
    Stormweaver:             { icon: '🌩️', descPt: 'Tempestades elementais, choque duplo, Arcane Surge potencializado e Archmage scaling.' },
    Chronomancer:            { icon: '⏳', descPt: 'Controle do tempo, congelamento de tela inteira, reset de cooldowns e combos de Comet.' },
    'Disciple of Varashta':  { icon: '✨', descPt: 'Magia arcana ancestral com sinergias elementais e defesa mística.' },
    Deadeye:                 { icon: '🎯', descPt: 'Tailwind permanente, projéteis extras e velocidade máxima em mapas T15/T16.' },
    Pathfinder:              { icon: '🧪', descPt: 'Sustentação contínua de frascos, proliferação de veneno e mobilidade consistente.' },
    Titan:                   { icon: '🏔️', descPt: 'Hulking Form (+50% efeito de passivas menores), slams colossais e resistência brutal.' },
    Warbringer:              { icon: '📯', descPt: 'Gritos de guerra explosivos, quebra de armadura e totens ancestrais.' },
    'Smith of Kitava':       { icon: '🌋', descPt: 'Forja vulcânica, mitigação de fogo e armas imbuídas em dano elemental.' },
    Infernalist:             { icon: '😈', descPt: 'Demon Form para poder mágico extremo, chamas infernais e exército de Arsonists.' },
    'Blood Mage':            { icon: '🩸', descPt: 'Crítico escalado por Vida, esferas de sangue e sustain contínuo em combate.' },
    Lich:                    { icon: '💀', descPt: 'Necromancia profana, maldições amplificadas e Energy Shield robusto.' },
    'Abyssal Lich':          { icon: '🕳️', descPt: 'Poderes abissais de caos e escalonamento sombrio de endgame.' },
    Invoker:                 { icon: '🧊', descPt: 'Combo elemental Gelo/Raio, Herald of Ice explosivo e Spirit escalado por Evasion/ES.' },
    'Acolyte of Chayula':    { icon: '🌀', descPt: 'Dano de Caos puro, Darkness defensivo e leech de Energy Shield em mapas densos.' },
    'Martial Artist':        { icon: '🥋', descPt: 'Precisão marcial, ataques ultrarrápidos e fluidez de combos corpo a corpo.' },
    Amazon:                  { icon: '⚡', descPt: 'Acurácia convertida em Crítico letal com lanças elétricas e precisão em bosses.' },
    'Spirit Walker':         { icon: '🐺', descPt: 'Canalização espiritual, companheiros selvagens e utilidade híbrida.' },
    Ritualist:               { icon: '💍', descPt: 'Slot de anel extra, multiplicação de joias e poder absorvido de rituais.' },
    'Gemling Legionnaire':   { icon: '💎', descPt: 'Attribute-stacking supremo, +qualidade/nível de gemas e resistências máximas elevadas.' },
    Witchhunter:             { icon: '🔥', descPt: 'Decimação de chefes, explosões em massa e barreira anti-elemental (Sorcery Ward).' },
    Tactician:               { icon: '🎖️', descPt: 'Controle tático de campo, banners e precisão coordenada com munições.' },
    'Master at Arms':        { icon: '⚔️', descPt: 'Domínio absoluto de armas marciais e consistência no topo do ladder da liga.' },
    Knight:                  { icon: '🛡️', descPt: 'Defesa impenetrável com bloqueio ativo, contra-ataques e escalonamento seguro.' },
  };

  // Curated fallback Top 10 league pulse (overridden immediately if API sends live meta data)
  const DEFAULT_TOP10_META = {
    'Master at Arms':     { percentage: 22.65, trend: -1 },
    'Acolyte of Chayula': { percentage: 13.28, trend: -1 },
    Knight:               { percentage: 7.89,  trend: 1 },
    Infiltrator:          { percentage: 7.53,  trend: -1 },
    Infernalist:          { percentage: 5.57,  trend: 1 },
    'Gemling Legionnaire':{ percentage: 5.31,  trend: -1 },
    Deadeye:              { percentage: 5.09,  trend: -1 },
    Ritualist:            { percentage: 4.73,  trend: 1 },
    Assassin:             { percentage: 4.61,  trend: 1 },
    Titan:                { percentage: 4.50,  trend: -1 },
  };

  const SKILL_ICON_RULES = [
    [/flame|fire|ignite|arsonist|volcano|infernal/i, '🔥'],
    [/wyvern|wing|wind|tailwind|tempest/i, '💨'],
    [/rend|maul|slam|stampede|hammer|bear/i, '🦅'],
    [/devour|blood|bleed|leech/i, '🩸'],
    [/spark|lightning|shock|conduit|galvanic|spear/i, '⚡'],
    [/ice|frost|comet|freeze|shatter|cold/i, '❄️'],
    [/poison|chaos|blade|night|ambush|trap/i, '☠️'],
    [/rage|apocalypse|crit|pinnacle|boss/i, '💥'],
    [/shapeshift|druid|nature/i, '🌿'],
  ];

  /* ========================================================================
     APPLICATION STATE
     ======================================================================== */
  const state = {
    view: 'discovery', // 'discovery' | 'detail'
    profile: 'default',
    profileStates: {},
    health: null,
    economy: null,
    metaPulse: null,
    top10Map: Object.assign({}, DEFAULT_TOP10_META),

    classes: [],
    allBuilds: [],
    selectedClass: '', // Neutral by default (zero forced class pre-selection)
    selectedAsc: '',
    metaFilter: 'all', // 'all' | 'meta' | 'offmeta' | 'custom'
    buildSearch: '',

    activeBuild: null,
    activeTab: 'tree', // 'tree' | 'roadmap' | 'gems' | 'gear' | 'pob'
    currentLevel: 100,
    checkedKeys: new Set(),
    gearPhaseFilter: 'all',
    activeTwinkArchetype: 'caster',

    // Tree graph & canvas
    treeGraph: null,
    treeGraphPromise: null,
    treeCanvas: null,
    searchMatches: [],
    searchMatchIdx: 0,

    // PoB2 Local Builds & Compare Diff
    localPobDir: '',
    localPobBuilds: [],
    selectedLocalPobPath: '',
    modalSelectedPobPath: '',
    activeDiff: null,
    compareModeActive: false,

    progressSaveTimer: null,
  };

  /* ========================================================================
     DOM REFERENCES & HELPERS
     ======================================================================== */
  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(n) {
    const v = Number(n);
    if (!Number.isFinite(v)) return '0';
    return v.toLocaleString('pt-BR');
  }

  function formatDiv(val) {
    const v = Number(val);
    if (!Number.isFinite(v) || v <= 0) return 'Budget';
    if (v < 1) return v.toFixed(1).replace(/\.0$/, '') + ' Div';
    if (v >= 10) return Math.round(v) + ' Div';
    return v.toFixed(1).replace(/\.0$/, '') + ' Div';
  }

  function skillIcon(name) {
    const s = String(name || '');
    for (let i = 0; i < SKILL_ICON_RULES.length; i++) {
      if (SKILL_ICON_RULES[i][0].test(s)) return SKILL_ICON_RULES[i][1];
    }
    return '✨';
  }

  function tierClass(tier) {
    const t = String(tier || 'A').toUpperCase().trim();
    if (t === 'S+') return 'tier-splus';
    if (t === 'S') return 'tier-s';
    if (t === 'S-') return 'tier-sminus';
    if (t === 'A' || t === 'A+') return 'tier-a';
    return 'tier-b';
  }

  function renderDifficultyPips(score) {
    const s = Math.max(1, Math.min(5, Math.round(Number(score) || 3)));
    const cls = s >= 4 ? 'on-emerald' : (s === 3 ? 'on-gold' : 'on-crimson');
    let html = '<span class="diff-pips" aria-label="Nota ' + s + ' de 5">';
    for (let i = 1; i <= 5; i++) {
      html += '<span class="diff-pip' + (i <= s ? ' ' + cls : '') + '"></span>';
    }
    html += '</span>';
    return html;
  }

  function showToast(message, type) {
    const root = $('toast-root');
    if (!root) return;
    const el = document.createElement('div');
    const kind = type || 'info';
    const ico = kind === 'success' ? '✅' : (kind === 'error' ? '⚠️' : 'ℹ️');
    el.className = 'toast toast-' + kind;
    el.innerHTML = '<span>' + ico + '</span><span>' + escapeHtml(message) + '</span>';
    root.appendChild(el);
    window.setTimeout(() => {
      el.style.opacity = '0';
      el.style.transition = 'opacity 0.25s ease';
      window.setTimeout(() => el.remove(), 260);
    }, 3400);
  }

  async function apiJson(url, opts) {
    const res = await fetch(url, Object.assign({ cache: 'no-store' }, opts || {}));
    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      throw new Error('Resposta inválida do servidor (' + res.status + ')');
    }
    if (!res.ok || (data && data.ok === false)) {
      throw new Error((data && data.error) || ('Erro HTTP ' + res.status));
    }
    return data;
  }

  /* ========================================================================
     INITIALIZATION & DATA LOADING
     ======================================================================== */
  async function init() {
    const urlParams = new URLSearchParams(window.location.search);
    const profParam = (urlParams.get('profile') || '').trim();
    const classParam = (urlParams.get('class') || '').trim();
    const buildParam = (urlParams.get('build') || '').trim();
    state.profile = profParam || 'default';

    bindGlobalEvents();
    initTreeCanvas();

    // Prefetch 5,000+ node official graph in background immediately!
    ensureTreeGraphLoaded();

    try {
      const [healthRes, classesRes, buildsRes, progressRes] = await Promise.all([
        apiJson('/api/health'),
        apiJson('/api/classes'),
        apiJson('/api/builds'),
        apiJson('/api/progress').catch(() => ({ state: {} })),
      ]);

      state.health = healthRes;
      state.economy = classesRes.economy || buildsRes.economy || null;
      state.metaPulse = classesRes.meta || buildsRes.meta || healthRes.meta || null;
      state.classes = Array.isArray(classesRes.classes) ? classesRes.classes : [];
      state.allBuilds = Array.isArray(buildsRes.builds) ? buildsRes.builds : [];

      const progState = (progressRes && progressRes.state) || {};
      state.profileStates = (progState.profile_states && typeof progState.profile_states === 'object')
        ? progState.profile_states
        : {};

      ingestTop10Meta(classesRes, buildsRes);
      updateTopBarTelemetry();

      const savedProf = state.profileStates[state.profile] || null;

      // Priority 1: explicit ?build=<id>
      if (buildParam && state.allBuilds.some((b) => b.id === buildParam)) {
        state.selectedClass = '';
        state.selectedAsc = '';
        renderDiscoveryView();
        await openBuildDetail(buildParam);
        return;
      }

      // Priority 2: explicit ?class=<ClassName>
      if (classParam && state.classes.some((c) => c.name.toLowerCase() === classParam.toLowerCase())) {
        const matched = state.classes.find((c) => c.name.toLowerCase() === classParam.toLowerCase());
        state.selectedClass = matched.name;
        state.selectedAsc = '';
        renderDiscoveryView();
        return;
      }

      // Priority 3: saved per-profile build & level/tab!
      if (savedProf && savedProf.build_id && state.allBuilds.some((b) => b.id === savedProf.build_id)) {
        state.selectedClass = savedProf.selected_class || '';
        state.selectedAsc = savedProf.selected_asc || '';
        renderDiscoveryView();
        await openBuildDetail(savedProf.build_id, {
          level: savedProf.current_level,
          tab: savedProf.active_tab || 'tree',
          skipPersist: true,
        });
        return;
      }

      // Priority 4: saved per-profile class/asc filter, or clean neutral Discovery Home
      state.selectedClass = (savedProf && savedProf.selected_class) || '';
      state.selectedAsc = (savedProf && savedProf.selected_asc) || '';
      renderDiscoveryView();
    } catch (err) {
      showToast('Erro ao carregar catálogo: ' + err.message, 'error');
      const cg = $('class-grid');
      if (cg) {
        cg.innerHTML = '<div class="empty-state"><span class="empty-icon">⚠️</span><h3>Não foi possível conectar ao servidor local</h3><p>' + escapeHtml(err.message) + '</p></div>';
      }
    }
  }

  function ingestTop10Meta(classesRes, buildsRes) {
    const candidates = [
      classesRes && classesRes.meta && classesRes.meta.top10,
      classesRes && classesRes.top10_ascendancies,
      buildsRes && buildsRes.meta && buildsRes.meta.top10,
      state.economy && state.economy.top10,
    ];
    for (let i = 0; i < candidates.length; i++) {
      const list = candidates[i];
      if (Array.isArray(list) && list.length > 0) {
        const nextMap = {};
        list.forEach((row) => {
          const name = row.class || row.ascendancy || row.name;
          if (name) {
            nextMap[name] = {
              percentage: Number(row.percentage != null ? row.percentage : row.share_pct) || 0,
              trend: Number(row.trend) || 0,
            };
          }
        });
        if (Object.keys(nextMap).length > 0) {
          state.top10Map = nextMap;
          break;
        }
      }
    }
  }

  function updateTopBarTelemetry() {
    const eco = state.economy || {};
    const h = state.health || {};
    const league = eco.league || (state.metaPulse && state.metaPulse.league) || 'Conquerors of Wraeclast';
    const divChaos = Number(eco.divine_to_chaos);
    const divEx = Number(eco.divine_to_exalted);
    const ladderChars = Number(
      (state.metaPulse && (state.metaPulse.indexed_ladder_characters || state.metaPulse.total_characters)) ||
      eco.indexed_ladder_characters ||
      124034
    );

    const charsLabel = ladderChars >= 1000
      ? Math.floor(ladderChars / 1000) + 'k+ personagens na liga'
      : formatNumber(ladderChars) + ' personagens';

    let rateLabel = '';
    if (Number.isFinite(divChaos) && divChaos > 0) {
      rateLabel = ' • 1 Div = ' + Math.round(divChaos) + 'c';
      if (Number.isFinite(divEx) && divEx > 0) {
        rateLabel += ' / ' + Math.round(divEx) + ' Ex';
      }
    } else {
      rateLabel = ' • Economia local ativa';
    }

    const pulseEl = $('ladder-pulse-text');
    if (pulseEl) {
      const profPrefix = state.profile && state.profile.toLowerCase() !== 'default'
        ? 'Perfil: ' + state.profile + ' • '
        : '';
      pulseEl.textContent = profPrefix + league + ' • ' + charsLabel + rateLabel;
    }

    const tvEl = $('tree-version-pill');
    if (tvEl) {
      const ver = h.tree_version || (state.treeGraph && state.treeGraph.tree_version) || '1_0';
      const src = h.tree_source === 'bundled_fallback' ? ' (Fallback)' : '';
      tvEl.textContent = 'Tree ' + ver + src;
    }

    const totalBuildsEl = $('stat-total-builds');
    if (totalBuildsEl) {
      totalBuildsEl.textContent = state.allBuilds.length + ' Builds';
    }
  }

  function initTreeCanvas() {
    const canvasEl = $('passive-tree-canvas');
    const tooltipEl = $('tree-tooltip');
    if (!canvasEl || typeof window.PassiveTreeCanvas !== 'function') return;

    state.treeCanvas = new window.PassiveTreeCanvas(canvasEl, tooltipEl, {
      onNodeClick: (node) => {
        if (node && node.name) {
          showToast('Nó selecionado: ' + node.name + (node.asc ? ' (' + node.asc + ')' : ''), 'info');
        }
      },
    });
  }

  function ensureTreeGraphLoaded() {
    if (state.treeGraph) {
      return Promise.resolve(state.treeGraph);
    }
    if (!state.treeGraphPromise) {
      state.treeGraphPromise = apiJson('/api/tree/graph')
        .then((graph) => {
          state.treeGraph = graph;
          if (state.treeCanvas) {
            state.treeCanvas.setGraph(graph);
          }
          const overlay = $('tree-loading-overlay');
          if (overlay) overlay.classList.add('hidden');
          const nodesStat = $('stat-tree-nodes');
          if (nodesStat && Array.isArray(graph.nodes)) {
            nodesStat.textContent = formatNumber(graph.nodes.length) + ' nós';
          }
          updateTopBarTelemetry();
          return graph;
        })
        .catch((err) => {
          state.treeGraphPromise = null;
          showToast('Falha ao carregar Passive Tree: ' + err.message, 'error');
          throw err;
        });
    }
    return state.treeGraphPromise;
  }

  /* ========================================================================
     VIEW 1: GUIDED 3-STEP DISCOVERY (Classe -> Ascendencia -> Builds)
     ======================================================================== */
  function renderDiscoveryView() {
    renderClassGrid();
    renderAscendancyGrid();
    renderBuildsGrid();
  }

  function renderClassGrid() {
    const grid = $('class-grid');
    if (!grid) return;

    if (!state.classes.length) {
      grid.innerHTML = '<div class="empty-state">Nenhuma classe retornada pelo catálogo.</div>';
      return;
    }

    const ordered = state.classes.slice();

    grid.innerHTML = ordered.map((cls) => {
      const meta = CLASS_META[cls.name] || { icon: '⚔️', subPt: 'Path of Exile 2' };
      const isActive = state.selectedClass === cls.name;
      const count = countBuildsForClass(cls.name);

      return (
        '<button type="button" class="class-card' +
          (isActive ? ' active' : '') +
          '" data-class="' + escapeHtml(cls.name) + '" role="listitem">' +
          '<div class="class-card-top">' +
            '<span class="class-icon" aria-hidden="true">' + meta.icon + '</span>' +
            '<span class="class-count-badge">' + count + (count === 1 ? ' build' : ' builds') + '</span>' +
          '</div>' +
          '<div class="class-name">' + escapeHtml(cls.name) + '</div>' +
          '<div class="class-sub">' + escapeHtml(meta.subPt) + '</div>' +
        '</button>'
      );
    }).join('');
  }

  function countBuildsForClass(className) {
    let c = 0;
    for (let i = 0; i < state.allBuilds.length; i++) {
      if (state.allBuilds[i].class_name === className) c++;
    }
    return c;
  }

  function renderAscendancyGrid() {
    const section = $('ascendancy-section');
    const grid = $('ascendancy-grid');
    const title = $('step2-heading');
    const hint = $('step2-hint');
    const legend = $('ascendancy-top10-legend');
    if (!section || !grid) return;

    if (!state.selectedClass) {
      section.classList.add('hidden');
      return;
    }

    section.classList.remove('hidden');
    const clsObj = state.classes.find((c) => c.name === state.selectedClass);
    const ascs = clsObj && Array.isArray(clsObj.ascendancies) ? clsObj.ascendancies : [];
    const clsMeta = CLASS_META[state.selectedClass] || { icon: '⚔️' };

    if (title) {
      title.textContent = 'Ascendências de ' + clsMeta.icon + ' ' + state.selectedClass;
    }
    if (hint) {
      hint.textContent = 'Escolha o arquétipo ou visualize todas as builds da classe';
    }

    let hasAnyTop10 = false;
    const totalClassBuilds = countBuildsForClass(state.selectedClass);

    const allCardHtml =
      '<button type="button" class="asc-card' + (state.selectedAsc === '' ? ' active' : '') + '" data-asc="">' +
        '<div class="asc-card-hdr">' +
          '<div class="asc-title-row">' +
            '<span class="asc-icon" aria-hidden="true">🌟</span>' +
            '<span class="asc-name">Todas de ' + escapeHtml(state.selectedClass) + '</span>' +
          '</div>' +
          '<span class="count-pill count-pill-xs">' + totalClassBuilds + '</span>' +
        '</div>' +
        '<p class="asc-desc">Exibe todas as builds disponíveis para ' + escapeHtml(state.selectedClass) + ', incluindo META, Off-Meta e seus PoB2 importados.</p>' +
        '<div class="asc-ftr"><span>Filtro completo da classe</span><span>Clique para ver todas</span></div>' +
      '</button>';

    const cardsHtml = ascs.map((asc) => {
      const aName = typeof asc === 'string' ? asc : asc.name;
      const aMeta = ASC_META[aName] || { icon: '✨', descPt: 'Especialização de ascendência de ' + state.selectedClass + '.' };
      const desc = (asc && asc.identity_pt) || (asc && asc.summary_pt) || aMeta.descPt;
      const bCount = state.allBuilds.filter((b) => b.class_name === state.selectedClass && b.ascendancy === aName).length;
      const topTier = (asc && asc.top_tier) || '';
      const pop = state.top10Map[aName] || (asc && asc.poe_ninja_share_pct ? { percentage: asc.poe_ninja_share_pct, trend: 0 } : null);
      if (pop && pop.percentage > 0) hasAnyTop10 = true;

      const trendArrow = pop && pop.trend > 0 ? ' ↗' : (pop && pop.trend < 0 ? ' ↘' : '');
      const popHtml = pop && pop.percentage > 0
        ? '<span class="pop-badge" title="Popularidade ao vivo no poe.ninja Top 10">📈 ' + pop.percentage.toFixed(1) + '%' + trendArrow + '</span>'
        : '';

      const tierHtml = topTier
        ? '<span class="tier-badge ' + tierClass(topTier) + '">' + escapeHtml(topTier) + '</span>'
        : '';

      return (
        '<button type="button" class="asc-card' + (state.selectedAsc === aName ? ' active' : '') + '" data-asc="' + escapeHtml(aName) + '" role="listitem">' +
          '<div class="asc-card-hdr">' +
            '<div class="asc-title-row">' +
              '<span class="asc-icon" aria-hidden="true">' + aMeta.icon + '</span>' +
              '<span class="asc-name">' + escapeHtml(aName) + '</span>' +
            '</div>' +
            '<div class="asc-badges">' + tierHtml + popHtml + '</div>' +
          '</div>' +
          '<p class="asc-desc">' + escapeHtml(desc) + '</p>' +
          '<div class="asc-ftr">' +
            '<span>' + bCount + (bCount === 1 ? ' build disponível' : ' builds disponíveis') + '</span>' +
            '<span>Filtrar builds →</span>' +
          '</div>' +
        '</button>'
      );
    }).join('');

    if (legend) {
      legend.classList.toggle('hidden', !hasAnyTop10);
    }

    grid.innerHTML = allCardHtml + cardsHtml;
  }

  function getFilteredBuilds() {
    const q = state.buildSearch.trim().toLowerCase();
    return state.allBuilds.filter((b) => {
      if (state.selectedClass && b.class_name !== state.selectedClass) return false;
      if (state.selectedAsc && b.ascendancy !== state.selectedAsc) return false;

      const tag = String(b.meta_tag || 'META').toUpperCase();
      if (state.metaFilter === 'meta' && tag !== 'META') return false;
      if (state.metaFilter === 'offmeta' && tag === 'META') return false;
      if (state.metaFilter === 'custom' && !b.is_custom) return false;

      if (q) {
        const hay = [
          b.title,
          b.class_name,
          b.ascendancy,
          b.summary_pt,
          (b.playstyle_tags || []).join(' '),
          (b.core_skills || []).join(' '),
        ].join(' ').toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function renderBuildsGrid() {
    const grid = $('builds-grid');
    const heading = $('step3-heading');
    const countPill = $('builds-count-pill');
    if (!grid) return;

    const list = getFilteredBuilds();
    if (heading) {
      if (state.selectedAsc) {
        heading.textContent = 'Builds de ' + state.selectedAsc + ' (' + state.selectedClass + ')';
      } else if (state.selectedClass) {
        heading.textContent = 'Builds de ' + state.selectedClass;
      } else {
        heading.textContent = 'Todas as Builds Verificadas (PoE 2)';
      }
    }
    if (countPill) {
      countPill.textContent = list.length + (list.length === 1 ? ' build' : ' builds');
    }

    if (!list.length) {
      grid.innerHTML =
        '<div class="empty-state">' +
          '<span class="empty-icon">🧭</span>' +
          '<h3>Nenhuma build encontrada com esses filtros</h3>' +
          '<p>Limpe a busca, troque o filtro META/OFF-META ou importe sua própria build direto do PoB2.</p>' +
          '<div style="display:flex;gap:8px;margin-top:6px;">' +
            '<button type="button" class="btn btn-surface btn-sm" id="btn-reset-discovery-filters">Mostrar Todas as Builds</button>' +
            '<button type="button" class="btn btn-gold btn-sm" id="btn-empty-import-pob">📥 Importar PoB2</button>' +
          '</div>' +
        '</div>';

      const resetBtn = $('btn-reset-discovery-filters');
      if (resetBtn) {
        resetBtn.addEventListener('click', () => {
          state.selectedClass = '';
          state.selectedAsc = '';
          state.metaFilter = 'all';
          state.buildSearch = '';
          const si = $('input-build-search');
          if (si) si.value = '';
          syncMetaFilterPills();
          renderDiscoveryView();
        });
      }
      const impBtn = $('btn-empty-import-pob');
      if (impBtn) impBtn.addEventListener('click', openImportModal);
      return;
    }

    grid.innerHTML = list.map((b) => renderBuildCardHtml(b)).join('');
  }

  function renderBuildCardHtml(b) {
    const tier = String(b.tier || 'S').toUpperCase();
    const isMeta = String(b.meta_tag || 'META').toUpperCase() === 'META';
    const metaBadge = isMeta
      ? '<span class="badge-pill badge-meta">🔥 META</span>'
      : '<span class="badge-pill badge-offmeta">🧪 OFF-META</span>';

    const customBadge = b.is_custom
      ? '<span class="badge-pill badge-custom">✨ PoB2 Importado</span>'
      : '';

    const t15 = b.difficulty_t15 || { score: 4, label: 'Consistente' };
    const pin = b.difficulty_pinnacle || { score: 4, label: 'Consistente' };
    const cost = b.estimated_cost_div || { starter: 2, endgame: 25 };

    const coreSkills = (Array.isArray(b.core_skills) && b.core_skills.length > 0)
      ? b.core_skills
      : (Array.isArray(b.playstyle_tags) ? b.playstyle_tags.slice(0, 4) : []);

    const skillsHtml = coreSkills.map((sk) =>
      '<span class="skill-pill">' + skillIcon(sk) + ' ' + escapeHtml(sk) + '</span>'
    ).join('');

    const shareHtml = Number(b.poe_ninja_share_pct) > 0
      ? '<span class="muted-xs mono" title="Participação estimada no meta">📊 ' + Number(b.poe_ninja_share_pct).toFixed(1) + '%</span>'
      : '';

    return (
      '<article class="build-card">' +
        '<div class="build-card-top">' +
          '<div class="badge-row">' +
            '<span class="tier-badge ' + tierClass(tier) + '">Tier ' + escapeHtml(tier) + '</span>' +
            metaBadge +
            customBadge +
          '</div>' +
          shareHtml +
        '</div>' +

        '<div>' +
          '<div class="build-card-class">' + escapeHtml(b.class_name) + ' • ' + escapeHtml(b.ascendancy) + '</div>' +
          '<h3 class="build-card-title">' + escapeHtml(b.title) + '</h3>' +
        '</div>' +

        '<p class="build-card-summary">' + escapeHtml(b.summary_pt || '') + '</p>' +

        '<div class="build-metrics-grid">' +
          '<div class="metric-cell">' +
            '<span class="metric-lbl">Endgame T15 / T16</span>' +
            '<div class="metric-val-row">' +
              '<span>' + escapeHtml(t15.label || 'Consistente') + '</span>' +
              renderDifficultyPips(t15.score) +
            '</div>' +
          '</div>' +
          '<div class="metric-cell">' +
            '<span class="metric-lbl">Pinnacle Bosses</span>' +
            '<div class="metric-val-row">' +
              '<span>' + escapeHtml(pin.label || 'Consistente') + '</span>' +
              renderDifficultyPips(pin.score) +
            '</div>' +
          '</div>' +
        '</div>' +

        '<div class="cost-strip">' +
          '<span class="cost-chip">🌱 Starter: ' + escapeHtml(formatDiv(cost.starter)) + '</span>' +
          '<span class="cost-chip">👑 Endgame: ' + escapeHtml(formatDiv(cost.endgame)) + '</span>' +
          (Number(cost.minmax) > 0 ? '<span class="muted-xs">Min-Max: ' + escapeHtml(formatDiv(cost.minmax)) + '</span>' : '') +
        '</div>' +

        (skillsHtml ? '<div class="skills-pills">' + skillsHtml + '</div>' : '') +

        '<div class="card-cta-row">' +
          '<button type="button" class="btn btn-gold btn-open-build" data-build-id="' + escapeHtml(b.id) + '">' +
            '🚀 Abrir Roadmap Lvl 1 → 100' +
          '</button>' +
        '</div>' +
      '</article>'
    );
  }

  /* ========================================================================
     VIEW 2: FULL BUILD DEEP-DIVE STUDIO
     ======================================================================== */
  async function openBuildDetail(buildId, opts) {
    const options = opts || {};
    try {
      const [detailRes] = await Promise.all([
        apiJson('/api/build/' + encodeURIComponent(buildId)),
        ensureTreeGraphLoaded(),
      ]);

      state.activeBuild = detailRes.build;
      const prog = detailRes.progress || {};
      state.checkedKeys = new Set(Array.isArray(prog.checked) ? prog.checked : []);
      const desiredLevel = Number(options.level) || Number(prog.current_level) || 100;
      if (MILESTONE_LEVELS.indexOf(desiredLevel) !== -1) {
        state.currentLevel = desiredLevel;
      } else {
        state.currentLevel = 100;
      }

      // Reset compare state when opening a different build
      state.activeDiff = null;
      state.compareModeActive = false;
      state.gearPhaseFilter = 'all';
      state.activeTwinkArchetype = (state.activeBuild && state.activeBuild.twink_archetype) || 'caster';
      const gearFiltersEl = $('gear-phase-filters');
      if (gearFiltersEl) {
        gearFiltersEl.querySelectorAll('.filter-pill').forEach((p) => {
          p.classList.toggle('active', p.getAttribute('data-gear-phase') === 'all');
        });
      }

      const targetTab = (options.tab && ['tree', 'roadmap', 'gems', 'gear', 'pob'].indexOf(options.tab) !== -1)
        ? options.tab
        : 'tree';

      switchView('detail');
      renderBuildHeader();
      switchDetailTab(targetTab, false);

      renderTreeTabControls();
      renderRoadmapTab();
      renderGemsAndSynergyTab();
      renderGearTab();
      renderPobDiffEmpty();
      loadLocalPobBuilds();

      // Persist active build selection per profile non-blockingly
      if (!options.skipPersist) {
        saveProgress({
          active_build_id: state.activeBuild.id,
          profile_build_id: state.activeBuild.id,
          current_level: state.currentLevel,
          active_tab: targetTab,
          selected_class: state.activeBuild.class_name || state.selectedClass || '',
          selected_asc: state.activeBuild.ascendancy || state.selectedAsc || '',
        });
      }

      // Smoothly focus camera onto the active build on canvas
      window.requestAnimationFrame(() => {
        if (state.treeCanvas) {
          state.treeCanvas.resize();
          syncTreeCanvasToState();
          state.treeCanvas.focusBuild(false);
        }
      });
    } catch (err) {
      showToast('Erro ao abrir build: ' + err.message, 'error');
    }
  }

  function switchView(viewName) {
    state.view = viewName;
    const vDisc = $('view-discovery');
    const vDet = $('view-detail');
    const backBtn = $('btn-back-classes');

    if (viewName === 'detail') {
      if (vDisc) vDisc.classList.add('hidden');
      if (vDet) vDet.classList.remove('hidden');
      if (backBtn) backBtn.classList.remove('hidden');
      window.scrollTo({ top: 0, behavior: 'auto' });
    } else {
      if (vDet) vDet.classList.add('hidden');
      if (vDisc) vDisc.classList.remove('hidden');
      if (backBtn) backBtn.classList.add('hidden');
      window.scrollTo({ top: 0, behavior: 'auto' });
    }
  }

  function renderBuildHeader() {
    const b = state.activeBuild;
    if (!b) return;

    const badgesEl = $('detail-hdr-badges');
    const titleEl = $('detail-hdr-title');
    const metaEl = $('detail-hdr-meta');

    const tier = String(b.tier || 'S').toUpperCase();
    const isMeta = String(b.meta_tag || 'META').toUpperCase() === 'META';
    const cost = b.estimated_cost_div || { starter: 2, endgame: 25 };
    const t15 = b.difficulty_t15 || { score: 4, label: 'Consistente' };
    const pin = b.difficulty_pinnacle || { score: 4, label: 'Consistente' };

    if (badgesEl) {
      badgesEl.innerHTML =
        '<span class="badge-pill badge-teal">' + escapeHtml(b.class_name) + ' • ' + escapeHtml(b.ascendancy) + '</span>' +
        '<span class="tier-badge ' + tierClass(tier) + '">Tier ' + escapeHtml(tier) + '</span>' +
        (isMeta
          ? '<span class="badge-pill badge-meta">🔥 META</span>'
          : '<span class="badge-pill badge-offmeta">🧪 OFF-META</span>') +
        (b.is_custom ? '<span class="badge-pill badge-custom">✨ Custom PoB2</span>' : '');
    }

    if (titleEl) {
      titleEl.textContent = b.title || 'Build PoE 2';
    }

    if (metaEl) {
      metaEl.innerHTML =
        '<span>⚔️ T15/T16: <strong>' + escapeHtml(t15.label) + '</strong></span>' +
        '<span>👑 Pinnacles: <strong>' + escapeHtml(pin.label) + '</strong></span>' +
        '<span>💰 Custo: <strong class="mono">' + escapeHtml(formatDiv(cost.starter)) + ' → ' + escapeHtml(formatDiv(cost.endgame)) + '</strong></span>';
    }

    const mobBtn = $('btn-open-mobalytics');
    if (mobBtn) {
      mobBtn.setAttribute('href', b.mobalytics_url || 'https://mobalytics.gg/poe-2/builds');
      mobBtn.setAttribute('title', 'Ver guias de ' + (b.ascendancy || b.class_name || 'PoE 2') + ' no Mobalytics (abre no seu navegador padrão)');
    }
    const maxBtn = $('btn-open-maxroll');
    if (maxBtn) {
      maxBtn.setAttribute('href', b.maxroll_url || 'https://maxroll.gg/poe2/build-guides');
    }
    const ninjaBtn = $('btn-open-poeninja');
    if (ninjaBtn) {
      ninjaBtn.setAttribute('href', 'https://poe.ninja/poe2/builds');
    }
  }

  function switchDetailTab(tabName, shouldPersist) {
    state.activeTab = tabName;
    const tabBtns = document.querySelectorAll('#detail-tabs .tab-pill');
    tabBtns.forEach((btn) => {
      const active = btn.getAttribute('data-tab') === tabName;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    ['tree', 'roadmap', 'gems', 'gear', 'pob'].forEach((t) => {
      const panel = $('tab-' + t);
      if (!panel) return;
      const isShow = t === tabName;
      panel.classList.toggle('hidden', !isShow);
      panel.classList.toggle('active', isShow);
    });

    if (shouldPersist !== false && state.activeBuild) {
      saveProgress({ active_tab: tabName, profile_build_id: state.activeBuild.id });
    }

    if (tabName === 'tree' && state.treeCanvas) {
      window.requestAnimationFrame(() => {
        state.treeCanvas.resize();
        state.treeCanvas.requestRender();
      });
    }
  }

  /* ========================================================================
     TAB 1: PASSIVE TREE INTERACTIVE (Lvl 1 -> 100) + SIDE INSPECTOR
     ======================================================================== */
  function getMilestoneObj(level) {
    const b = state.activeBuild;
    if (!b || !b.milestones) return null;
    return b.milestones[String(level)] || b.milestones[level] || null;
  }

  function computeNodeFirstMilestoneMap() {
    const map = new Map();
    for (let i = 0; i < MILESTONE_LEVELS.length; i++) {
      const lvl = MILESTONE_LEVELS[i];
      const ms = getMilestoneObj(lvl);
      if (!ms) continue;
      const ids = (ms.node_ids || []).concat(ms.ascendancy_node_ids || []);
      for (let j = 0; j < ids.length; j++) {
        const nid = Number(ids[j]);
        if (!map.has(nid)) {
          map.set(nid, lvl);
        }
      }
    }
    return map;
  }

  function setMilestoneLevel(level, persist) {
    if (MILESTONE_LEVELS.indexOf(level) === -1) return;
    state.currentLevel = level;
    // If user moves level slider while in compare mode, switch back to milestone view cleanly
    if (state.compareModeActive) {
      state.compareModeActive = false;
      updateCompareBannerAndLegend();
    }
    renderTreeTabControls();
    renderGemsAndSynergyTab();
    syncTreeCanvasToState();
    if (persist) {
      debouncedSaveProgress({ current_level: level });
    }
  }

  function renderTreeTabControls() {
    const lvl = state.currentLevel;
    const lvlIdx = Math.max(0, MILESTONE_LEVELS.indexOf(lvl));

    const slider = $('level-range-slider');
    if (slider) slider.value = String(lvlIdx);

    const pills = document.querySelectorAll('#level-step-pills .lvl-pill');
    pills.forEach((btn) => {
      const bLvl = Number(btn.getAttribute('data-level'));
      btn.classList.toggle('active', bLvl === lvl);
      btn.classList.toggle('passed', bLvl < lvl);
    });

    const ms = getMilestoneObj(lvl);
    const mainPts = ms ? (ms.point_count != null ? ms.point_count : Math.max(0, (ms.node_ids || []).length - 1)) : 0;
    const ascPts = ms ? (ms.asc_point_count != null ? ms.asc_point_count : Math.max(0, (ms.ascendancy_node_ids || []).length - 1)) : 0;

    const mainEl = $('lbl-points-main');
    const ascEl = $('lbl-points-asc');
    if (mainEl) mainEl.textContent = mainPts + ' / 123';
    if (ascEl) ascEl.textContent = Math.min(8, ascPts) + ' / 8';

    const titleEl = $('lbl-stage-title');
    const tipEl = $('lbl-stage-tip');
    if (titleEl) {
      titleEl.textContent = (ms && ms.title_pt) || ('Marco Lvl ' + lvl);
    }
    if (tipEl) {
      const tip = (ms && ms.gear_tip_pt) || (ms && Array.isArray(ms.checklist) && ms.checklist[0]) || '';
      tipEl.textContent = tip ? '💡 Foco: ' + tip : '';
    }

    renderSideAscendancyOrder(ascPts);
    renderSideNotables(ms);
    updateCompareBannerAndLegend();
  }

  function syncTreeCanvasToState() {
    if (!state.treeCanvas || !state.activeBuild) return;
    const b = state.activeBuild;
    const msByNode = computeNodeFirstMilestoneMap();

    if (state.compareModeActive && state.activeDiff) {
      const d = state.activeDiff;
      state.treeCanvas.setCompareState({
        matchedIds: (d.allocated_matched || []).concat(d.asc_matched || []),
        nextIds: (d.next_points || []).concat(d.asc_next || []),
        futureIds: d.future || [],
        extraIds: (d.extra_off_guide || []).concat(d.asc_extra || []),
        milestoneByNodeId: msByNode,
        classStartId: b.class_start_id,
        ascStartId: b.asc_start_id,
        ascName: b.ascendancy,
      });
      return;
    }

    const lvl = state.currentLevel;
    const msCur = getMilestoneObj(lvl);
    const ms100 = getMilestoneObj(100);
    const lvlIdx = MILESTONE_LEVELS.indexOf(lvl);
    const msPrev = lvlIdx > 0 ? getMilestoneObj(MILESTONE_LEVELS[lvlIdx - 1]) : null;

    const curAll = new Set(
      ((msCur && msCur.node_ids) || []).concat((msCur && msCur.ascendancy_node_ids) || []).map(Number)
    );

    const newIds = new Set(
      ((msCur && msCur.new_node_ids) || []).concat((msCur && msCur.new_asc_node_ids) || []).map(Number)
    );

    // If backend didn't populate new_node_ids for Lvl 15, derive cleanly from prev milestone
    if (newIds.size === 0 && curAll.size > 0) {
      const prevAll = new Set(
        ((msPrev && msPrev.node_ids) || []).concat((msPrev && msPrev.ascendancy_node_ids) || []).map(Number)
      );
      curAll.forEach((id) => {
        if (!prevAll.has(id) && id !== Number(b.class_start_id)) {
          newIds.add(id);
        }
      });
    }

    const earlierIds = [];
    curAll.forEach((id) => {
      if (!newIds.has(id)) earlierIds.push(id);
    });

    const futureIds = [];
    const all100 = ((ms100 && ms100.node_ids) || []).concat((ms100 && ms100.ascendancy_node_ids) || []);
    for (let i = 0; i < all100.length; i++) {
      const id = Number(all100[i]);
      if (!curAll.has(id)) futureIds.push(id);
    }

    state.treeCanvas.setMilestoneState({
      earlierIds: earlierIds,
      newIds: Array.from(newIds),
      futureIds: futureIds,
      milestoneByNodeId: msByNode,
      classStartId: b.class_start_id,
      ascStartId: b.asc_start_id,
      ascName: b.ascendancy,
    });
  }

  function updateCompareBannerAndLegend() {
    const banner = $('tree-compare-banner');
    const summary = $('tree-compare-summary');
    const legend = $('tree-legend');

    if (state.compareModeActive && state.activeDiff) {
      const d = state.activeDiff;
      if (banner) banner.classList.remove('hidden');
      if (summary) {
        const missingCount = (d.next_points || []).length + (d.asc_next || []).length;
        const extraCount = (d.extra_off_guide || []).length + (d.asc_extra || []).length;
        summary.textContent =
          (d.user_name || 'Seu PoB2') + ' (Lvl ' + (d.user_level || '?') + ') • ' +
          Number(d.match_pct || 0).toFixed(1) + '% aderência • Faltam ' + missingCount + ' próximos nós • ' + extraCount + ' extras';
      }
      if (legend) {
        legend.innerHTML =
          '<span class="leg-item"><i class="leg-dot leg-emerald"></i> Já no seu PoB2</span>' +
          '<span class="leg-item"><i class="leg-dot leg-gold"></i> Falta alocar (Próximo)</span>' +
          '<span class="leg-item"><i class="leg-dot leg-violet"></i> Extra no seu PoB2</span>' +
          '<span class="leg-item"><i class="leg-dot leg-blue"></i> Futuro do Guia</span>';
      }
    } else {
      if (banner) banner.classList.add('hidden');
      if (legend) {
        legend.innerHTML =
          '<span class="leg-item"><i class="leg-dot leg-emerald"></i> Alocado (Lvls anteriores)</span>' +
          '<span class="leg-item"><i class="leg-dot leg-gold"></i> Novo no Lvl ' + state.currentLevel + '</span>' +
          '<span class="leg-item"><i class="leg-dot leg-blue"></i> Planejado até Lvl 100</span>' +
          '<span class="leg-item"><i class="leg-dot leg-cyan"></i> Busca</span>';
      }
    }
  }

  function renderSideAscendancyOrder(currentAscPts) {
    const container = $('tree-ascendancy-list');
    if (!container || !state.activeBuild) return;

    const order = Array.isArray(state.activeBuild.ascendancy_order) ? state.activeBuild.ascendancy_order : [];
    if (!order.length) {
      container.innerHTML = '<div class="muted-xs">Ordem de ascendência não especificada para esta build.</div>';
      return;
    }

    container.innerHTML = order.map((item, idx) => {
      const trialNum = Number(item.trial) || (idx + 1);
      const ptsReq = trialNum * 2;
      const unlocked = currentAscPts >= ptsReq;
      const nodeName = item.node_name || item.name || ('Trial ' + trialNum);

      return (
        '<button type="button" class="asc-order-item' + (unlocked ? ' unlocked' : '') + '" data-asc-node-name="' + escapeHtml(nodeName) + '">' +
          '<div class="asc-order-top">' +
            '<span class="asc-order-name">' + (unlocked ? '✓ ' : '') + escapeHtml(nodeName) + '</span>' +
            '<span class="asc-order-pts">' + ptsReq + ' pts (Trial ' + trialNum + ')</span>' +
          '</div>' +
          '<div class="asc-order-reason">' + escapeHtml(item.reason_pt || '') + '</div>' +
        '</button>'
      );
    }).join('');
  }

  function renderSideNotables(ms) {
    const container = $('tree-notables-list');
    const countEl = $('side-notables-count');
    if (!container) return;

    const items = [];
    const seen = new Set();

    // Extract actual notables/keystones from new_node_ids using loaded graph for exact IDs
    if (ms && state.treeCanvas && state.treeCanvas.nodeMap.size > 0) {
      const ids = (ms.new_node_ids || []).concat(ms.new_asc_node_ids || []);
      for (let i = 0; i < ids.length; i++) {
        const n = state.treeCanvas.nodeMap.get(Number(ids[i]));
        if (!n || !n.name) continue;
        if (n.type === 1 || n.type === 2 || n.type === 3) {
          if (!seen.has(n.id)) {
            seen.add(n.id);
            items.push({ id: n.id, name: n.name, type: n.type, asc: n.asc });
          }
        }
      }
    }

    // Fallback to resolved_notables strings if graph hasn't matched or new_node_ids was empty
    if (items.length === 0 && ms && Array.isArray(ms.resolved_notables)) {
      ms.resolved_notables.forEach((name) => {
        const found = findNodeByName(name);
        items.push({
          id: found ? found.id : null,
          name: name,
          type: found ? found.type : 1,
          asc: found ? found.asc : '',
        });
      });
    }

    if (countEl) countEl.textContent = String(items.length);

    if (!items.length) {
      container.innerHTML = '<div class="muted-xs">Apenas nós de viagem / atributos nesta faixa.</div>';
      return;
    }

    container.innerHTML = items.map((it) => {
      const isKeystone = it.type === 2;
      const badge = isKeystone ? 'KEYSTONE' : (it.type === 3 ? 'JEWEL' : (it.asc ? 'ASC' : 'NOTABLE'));
      return (
        '<button type="button" class="notable-btn' + (isKeystone ? ' is-keystone' : '') + '" ' +
          (it.id != null ? 'data-focus-node-id="' + it.id + '"' : 'data-focus-node-name="' + escapeHtml(it.name) + '"') + '>' +
          '<span>' + (isKeystone ? '💠 ' : '⭐ ') + escapeHtml(it.name) + '</span>' +
          '<span class="muted-xs mono">' + badge + '</span>' +
        '</button>'
      );
    }).join('');
  }

  function findNodeByName(name, preferAsc) {
    if (!state.treeCanvas || !state.treeCanvas.nodes.length) return null;
    const target = String(name || '').trim().toLowerCase();
    if (!target) return null;
    let partial = null;
    const nodes = state.treeCanvas.nodes;
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      const low = n.name.toLowerCase();
      if (low === target) {
        if (!preferAsc || n.asc === preferAsc) return n;
        partial = n;
      } else if (!partial && low.indexOf(target) !== -1) {
        partial = n;
      }
    }
    return partial;
  }

  /* ========================================================================
     TAB 2: ROADMAP LVL 1 -> 100 (Saved Checkboxes)
     ======================================================================== */
  function renderRoadmapTab() {
    const timeline = $('roadmap-timeline');
    if (!timeline || !state.activeBuild) return;

    const stageLabels = {
      15:  'Ato 1 (Lvl 1–15)',
      30:  'Ato 2–3 (Lvl 15–35)',
      50:  'Campanha Final (Lvl 35–65)',
      70:  'Mapas Iniciais (Lvl 65–80)',
      85:  'Endgame T15/T16 (Lvl 80–95)',
      100: 'Min-Max & Pinnacles (Lvl 95–100)',
    };

    const html = MILESTONE_LEVELS.map((lvl) => {
      const ms = getMilestoneObj(lvl);
      if (!ms) return '';

      const checklist = Array.isArray(ms.checklist) && ms.checklist.length > 0
        ? ms.checklist
        : ['Alocar os ' + (ms.point_count || 0) + ' pontos recomendados na Passive Tree até o Lvl ' + lvl];

      let doneInStage = 0;
      const checksHtml = checklist.map((stepText, idx) => {
        const key = lvl + ':' + idx;
        const isChecked = state.checkedKeys.has(key);
        if (isChecked) doneInStage++;
        return (
          '<label class="check-row' + (isChecked ? ' checked' : '') + '">' +
            '<input type="checkbox" data-check-key="' + escapeHtml(key) + '"' + (isChecked ? ' checked' : '') + ' />' +
            '<span class="check-text">' + escapeHtml(stepText) + '</span>' +
          '</label>'
        );
      }).join('');

      const allDone = checklist.length > 0 && doneInStage === checklist.length;
      const notables = Array.isArray(ms.resolved_notables) && ms.resolved_notables.length > 0
        ? '<div class="muted-xs">⭐ Notáveis-chave: ' + escapeHtml(ms.resolved_notables.slice(0, 5).join(', ')) + '</div>'
        : '';

      return (
        '<article class="roadmap-stage-card' + (allDone ? ' is-complete' : '') + '">' +
          '<div class="stage-card-hdr">' +
            '<div>' +
              '<span class="stage-lvl-tag">' + escapeHtml(stageLabels[lvl] || ('Lvl ' + lvl)) + ' • ' + (ms.point_count || 0) + ' pts</span>' +
              '<h3 class="stage-card-title">' + escapeHtml(ms.title_pt || stageLabels[lvl]) + '</h3>' +
            '</div>' +
            '<button type="button" class="btn btn-surface btn-xs btn-jump-tree-lvl" data-jump-lvl="' + lvl + '">' +
              '🌳 Ver Árvore' +
            '</button>' +
          '</div>' +
          '<div class="checklist-items">' + checksHtml + '</div>' +
          notables +
          (ms.gear_tip_pt
            ? '<div class="stage-gear-tip"><strong>🛡️ Dica de Gear:</strong> ' + escapeHtml(ms.gear_tip_pt) + '</div>'
            : '') +
        '</article>'
      );
    }).join('');

    timeline.innerHTML = html;
    updateRoadmapProgressBar();
  }

  function updateRoadmapProgressBar() {
    if (!state.activeBuild) return;
    let total = 0;
    let done = 0;
    MILESTONE_LEVELS.forEach((lvl) => {
      const ms = getMilestoneObj(lvl);
      if (!ms) return;
      const list = Array.isArray(ms.checklist) && ms.checklist.length > 0 ? ms.checklist : ['default'];
      list.forEach((_, idx) => {
        total++;
        if (state.checkedKeys.has(lvl + ':' + idx)) done++;
      });
    });
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;
    const lbl = $('roadmap-pct-label');
    const fill = $('roadmap-pct-fill');
    if (lbl) lbl.textContent = pct + '% (' + done + '/' + total + ')';
    if (fill) fill.style.width = pct + '%';
  }

  /* ========================================================================
     TAB 3: GEMAS & COMO TUDO FUNCIONA (PROGRESSÃO POR LEVEL + SINERGIAS)
     ======================================================================== */
  function getGemStageObj(level) {
    const b = state.activeBuild;
    if (!b || !b.gem_progression) return null;
    return b.gem_progression[String(level)] || b.gem_progression[level] || null;
  }

  function renderGemsAndSynergyTab() {
    const b = state.activeBuild;
    if (!b) return;

    const lvl = state.currentLevel || 100;
    const stageObj = getGemStageObj(lvl);

    // Sync Gems level pills
    const pillsWrap = $('gems-level-pills');
    if (pillsWrap) {
      pillsWrap.querySelectorAll('.lvl-pill').forEach((btn) => {
        const blvl = Number(btn.getAttribute('data-gem-level'));
        btn.classList.toggle('active', blvl === lvl);
      });
    }

    const stageGuideEl = $('gems-stage-guide');
    if (stageGuideEl) {
      if (stageObj) {
        const steps = Array.isArray(stageObj.step_by_step_pt) ? stageObj.step_by_step_pt : [];
        const stepsHtml = steps.map((txt, idx) => {
          const ck = 'gem_' + lvl + ':' + idx;
          const isChecked = state.checkedKeys.has(ck);
          return (
            '<label class="check-row' + (isChecked ? ' checked' : '') + '">' +
              '<input type="checkbox" data-gem-check-key="' + escapeHtml(ck) + '"' + (isChecked ? ' checked' : '') + ' />' +
              '<span>' + escapeHtml(txt) + '</span>' +
            '</label>'
          );
        }).join('');

        const spTotal = Number(stageObj.total_spirit_reserved || 0);
        const spCap = Number(stageObj.stage_spirit_cap || 0);
        const spBadgeHtml = spTotal > 0
          ? '<span class="badge-pill badge-spirit">🔮 Spirit: ' + spTotal + (spCap > 0 && spCap < 900 ? ' / ' + spCap + ' (Campanha)' : ' Spirit') + '</span>'
          : '';

        stageGuideEl.innerHTML =
          '<div class="gems-stage-card">' +
            '<div class="gems-stage-hdr">' +
              '<span class="badge-pill badge-gold">' + escapeHtml(stageObj.stage_badge_pt || ('Lvl ' + lvl)) + '</span>' +
              spBadgeHtml +
              '<h3 class="gems-stage-title">' + escapeHtml(stageObj.title_pt || 'Progressão de Gemas') + '</h3>' +
            '</div>' +
            (stageObj.summary_pt ? '<p class="gems-stage-summary">' + escapeHtml(stageObj.summary_pt) + '</p>' : '') +
            (stepsHtml ? '<div class="roadmap-checks">' + stepsHtml + '</div>' : '') +
            '<div class="gems-stage-tips-grid">' +
              (stageObj.spirit_tip_pt
                ? '<div class="gems-tip-box gems-tip-spirit"><strong>🔮 Spirit Gems nesta Faixa</strong><p>' + escapeHtml(stageObj.spirit_tip_pt) + '</p></div>'
                : '') +
              (stageObj.rotation_pt
                ? '<div class="gems-tip-box gems-tip-rot"><strong>🎮 Rotação nesta Faixa</strong><p>' + escapeHtml(stageObj.rotation_pt) + '</p></div>'
                : '') +
            '</div>' +
          '</div>';
      } else {
        stageGuideEl.innerHTML = '';
      }
    }

    const headingEl = $('gems-section-heading');
    if (headingEl) {
      headingEl.textContent = stageObj
        ? ('💎 Links de Gemas — Lvl ' + lvl + ' (' + (stageObj.links ? stageObj.links.length : 0) + ' grupos)')
        : '💎 Links de Gemas & Suportes';
    }

    const gemsEl = $('gems-list');
    const synEl = $('synergy-deep-dive');
    const pcEl = $('detail-pros-cons');

    const gems = (stageObj && Array.isArray(stageObj.links) && stageObj.links.length)
      ? stageObj.links
      : (Array.isArray(b.skill_gems) ? b.skill_gems : []);
    const gemMetaMap = (b && b.gem_metadata && typeof b.gem_metadata === 'object') ? b.gem_metadata : {};

    if (gemsEl) {
      if (!gems.length) {
        gemsEl.innerHTML = '<div class="empty-state">Nenhuma cadeia de gemas registrada para esta build.</div>';
      } else {
        gemsEl.innerHTML = gems.map((g) => {
          const supports = Array.isArray(g.supports) ? g.supports : [];
          const isSpirit = Boolean(g.is_spirit);
          const sockCount = supports.length + 1;
          const activeCls = isSpirit ? 'gem-active-pill gem-spirit-pill gem-pill-hoverable' : 'gem-active-pill gem-pill-hoverable';
          const chainHtml =
            '<span class="' + activeCls + '" data-gem-name="' + escapeHtml(g.active_gem || '') + '">' +
              (isSpirit ? '🔮 ' : skillIcon(g.active_gem) + ' ') + escapeHtml(g.active_gem || 'Skill') +
            '</span>' +
            supports.map((sup) => {
              const sm = gemMetaMap[sup] || {};
              const isLineage = sm.kind === 'lineage';
              const supCls = isLineage
                ? 'gem-support-pill gem-lineage-pill gem-pill-hoverable'
                : 'gem-support-pill gem-pill-hoverable';
              return (
                '<span class="gem-link-arrow">→</span>' +
                '<span class="' + supCls + '" data-gem-name="' + escapeHtml(sup) + '">' +
                  (isLineage ? '👑 ' : '') + escapeHtml(sup) +
                  (isLineage ? ' <span class="gem-lineage-tag">Lineage</span>' : '') +
                '</span>'
              );
            }).join('');

          const linAlts = Array.isArray(g.lineage_alternatives) ? g.lineage_alternatives : [];
          const lineageAltHtml = linAlts.length
            ? '<div class="gem-lineage-alt-box">' + linAlts.map((entry) => {
                const alts = Array.isArray(entry.alternatives) ? entry.alternatives : [];
                const altPills = alts.map((aname) => {
                  const am = gemMetaMap[aname] || {};
                  const tBadge = am.tier ? (' <span class="gem-alt-tier">T' + am.tier + '</span>') : '';
                  return '<span class="gem-alt-pill gem-pill-hoverable" data-gem-name="' + escapeHtml(aname) + '">' + escapeHtml(aname) + tBadge + '</span>';
                }).join('<span class="gem-alt-or">ou</span>');
                return (
                  '<div class="gem-lineage-alt-row">' +
                    '<div class="gem-lineage-alt-hdr">' +
                      '<span class="gem-alt-label">♻️ Alternativa antes da Lineage (' + escapeHtml(entry.lineage_gem || '') + '):</span>' +
                      '<span class="gem-alt-pills">' + altPills + '</span>' +
                    '</div>' +
                    (entry.reason_pt ? '<p class="gem-alt-reason">' + escapeHtml(entry.reason_pt) + '</p>' : '') +
                  '</div>'
                );
              }).join('') + '</div>'
            : '';

          const spCost = Number(g.spirit_cost || 0);
          const badgesHtml =
            '<div class="gem-hdr-badges">' +
              (isSpirit
                ? '<span class="badge-pill badge-spirit">✨ ' + (spCost > 0 ? (spCost + ' SPIRIT') : 'SPIRIT') + '</span>'
                : '<span class="badge-pill badge-gold">' + sockCount + 'L</span>') +
              (g.gem_tier_hint ? '<span class="gem-tier-chip mono">' + escapeHtml(g.gem_tier_hint) + '</span>' : '') +
            '</div>';

          return (
            '<div class="gem-group-card' + (isSpirit ? ' gem-group-spirit' : '') + '">' +
              '<div class="gem-group-hdr">' +
                '<span class="gem-role-lbl">' + escapeHtml(g.group || 'Skill Link') + '</span>' +
                badgesHtml +
              '</div>' +
              '<div class="gem-chain">' + chainHtml + '</div>' +
              lineageAltHtml +
              (g.notes_pt ? '<p class="gem-notes">' + escapeHtml(g.notes_pt) + '</p>' : '') +
            '</div>'
          );
        }).join('');
      }
    }

    if (synEl) {
      const syn = b.synergy_deep_dive || {};
      const pillars = Array.isArray(syn.pillars) ? syn.pillars : [];
      let html = '';
      if (syn.headline_pt) {
        html += '<div class="synergy-headline">' + escapeHtml(syn.headline_pt) + '</div>';
      }
      if (pillars.length) {
        html += pillars.map((p) =>
          '<div class="synergy-pillar">' +
            '<h3>' + escapeHtml(p.title_pt || p.title || 'Sinergia') + '</h3>' +
            '<p>' + escapeHtml(p.explanation_pt || p.explanation || '') + '</p>' +
          '</div>'
        ).join('');
      } else {
        html += '<div class="synergy-pillar"><h3>Visão Geral da Sinergia</h3><p>' + escapeHtml(b.summary_pt || 'Build otimizada para escala de dano e sobrevivência no endgame de PoE 2.') + '</p></div>';
      }
      if (syn.rotation_pt) {
        html +=
          '<div class="rotation-box">' +
            '<strong>🎮 Rotação na Prática (Mapas &amp; Bosses)</strong>' +
            '<p>' + escapeHtml(syn.rotation_pt) + '</p>' +
          '</div>';
      }
      synEl.innerHTML = html;
    }

    if (pcEl) {
      const pros = Array.isArray(b.pros) && b.pros.length ? b.pros : ['Árvore passiva 100% conectada do Lvl 1 ao 100'];
      const cons = Array.isArray(b.cons) && b.cons.length ? b.cons : ['Requer ajuste de resistências e Spirit na transição de mapas'];
      pcEl.innerHTML =
        '<div class="pc-box pc-box-pros">' +
          '<h3>✅ Pontos Fortes</h3>' +
          '<ul>' + pros.map((p) => '<li>' + escapeHtml(p) + '</li>').join('') + '</ul>' +
        '</div>' +
        '<div class="pc-box pc-box-cons">' +
          '<h3>⚠️ Pontos de Atenção</h3>' +
          '<ul>' + cons.map((c) => '<li>' + escapeHtml(c) + '</li>').join('') + '</ul>' +
        '</div>';
    }

    renderLineageAcquisitionSection(b, gemMetaMap);
  }

  function lineageRarityClass(tier) {
    const t = String(tier || '').toLowerCase();
    if (t.indexOf('pinnacle') !== -1 || t.indexOf('chase') !== -1) return 'lineage-rarity-pinnacle';
    if (t.indexOf('acess') !== -1 || t.indexOf('barat') !== -1) return 'lineage-rarity-accessible';
    return 'lineage-rarity-rare';
  }

  function renderLineageAcquisitionSection(b, gemMetaMap) {
    const sectionEl = $('lineage-acquisition-section');
    const listEl = $('lineage-acquisition-list');
    const countEl = $('lineage-acq-count');
    if (!sectionEl || !listEl) return;

    const entries = (b && b.minmax_blueprint && Array.isArray(b.minmax_blueprint.lineage_acquisition))
      ? b.minmax_blueprint.lineage_acquisition
      : [];

    if (!entries.length) {
      sectionEl.classList.add('hidden');
      listEl.innerHTML = '';
      if (countEl) countEl.textContent = '0';
      return;
    }

    sectionEl.classList.remove('hidden');
    if (countEl) countEl.textContent = String(entries.length);

    listEl.innerHTML = entries.map((entry) => {
      const name = String(entry.name || 'Lineage Support');
      const rarity = String(entry.rarity_tier || 'Rara');
      const inLinks = Boolean(entry.in_build_links);
      const usageText = String(entry.usage_badge_pt || (inLinks ? 'Equipada nos links' : 'Upgrade Min-Max'));
      const alts = Array.isArray(entry.budget_alternatives) ? entry.budget_alternatives : [];

      const altPillsHtml = alts.length
        ? alts.map((aname) => {
            const am = (gemMetaMap && gemMetaMap[aname]) ? gemMetaMap[aname] : {};
            const tBadge = am.tier ? (' <span class="gem-alt-tier">T' + escapeHtml(am.tier) + '</span>') : '';
            return '<span class="gem-alt-pill gem-pill-hoverable" data-gem-name="' + escapeHtml(aname) + '">' + escapeHtml(aname) + tBadge + '</span>';
          }).join('<span class="gem-alt-or">ou</span>')
        : '<span class="muted-xs">Suporte Tier 3–5 equivalente compatível com a skill</span>';

      return (
        '<article class="lineage-acq-card' + (inLinks ? ' is-equipped' : ' is-upgrade') + '">' +
          '<div class="lineage-acq-card-top">' +
            '<span class="gem-support-pill gem-lineage-pill gem-pill-hoverable" data-gem-name="' + escapeHtml(name) + '">' +
              '👑 ' + escapeHtml(name) + ' <span class="gem-lineage-tag">Lineage</span>' +
            '</span>' +
            '<div class="lineage-acq-badges">' +
              '<span class="lineage-rarity-badge ' + lineageRarityClass(rarity) + '">' + escapeHtml(rarity) + '</span>' +
              '<span class="lineage-usage-badge ' + (inLinks ? 'lineage-usage-equipped' : 'lineage-usage-upgrade') + '">' +
                (inLinks ? '✓ ' : '⚡ ') + escapeHtml(usageText) +
              '</span>' +
            '</div>' +
          '</div>' +
          '<div class="lineage-acq-details">' +
            (entry.drop_source_pt
              ? '<div class="lineage-info-row"><span class="lineage-info-lbl">📍 Onde Dropa:</span><span class="lineage-info-val">' + escapeHtml(entry.drop_source_pt) + '</span></div>'
              : '') +
            (entry.farm_tip_pt
              ? '<div class="lineage-info-row"><span class="lineage-info-lbl">🧭 Como Farmar / Conseguir:</span><span class="lineage-info-val">' + escapeHtml(entry.farm_tip_pt) + '</span></div>'
              : '') +
            (entry.power_note_pt
              ? '<div class="lineage-info-row lineage-info-power"><span class="lineage-info-lbl">⚡ Por que é OP:</span><span class="lineage-info-val">' + escapeHtml(entry.power_note_pt) + '</span></div>'
              : '') +
          '</div>' +
          '<div class="lineage-acq-budget">' +
            '<div class="gem-lineage-alt-hdr">' +
              '<span class="gem-alt-label">♻️ Alternativa Barata:</span>' +
              '<span class="gem-alt-pills">' + altPillsHtml + '</span>' +
            '</div>' +
            (entry.budget_reason_pt ? '<p class="gem-alt-reason">' + escapeHtml(entry.budget_reason_pt) + '</p>' : '') +
          '</div>' +
        '</article>'
      );
    }).join('');
  }

  /* ========================================================================
     TAB 4: ITENS DE SINERGIA (Leveling -> Transição -> Endgame BiS)
     ======================================================================== */
  function classifyGearPhase(item) {
    const raw = String(item.phase || item.stage || '').toLowerCase();
    if (raw.indexOf('level') !== -1 || raw.indexOf('ato') !== -1 || raw.indexOf('campanha') !== -1) {
      return 'leveling';
    }
    if (raw.indexOf('transi') !== -1 || raw.indexOf('mid') !== -1 || raw.indexOf('early') !== -1 || raw.indexOf('inicia') !== -1) {
      return 'transition';
    }
    if (raw.indexOf('end') !== -1 || raw.indexOf('bis') !== -1 || raw.indexOf('min') !== -1) {
      return 'endgame';
    }
    // Clean deterministic bucketing when explicit phase is omitted
    const div = Number(item.live_price_div != null ? item.live_price_div : item.estimated_div) || 0;
    const prio = String(item.priority || '').toLowerCase();
    if (prio.indexOf('level') !== -1 || (div > 0 && div <= 0.5)) return 'leveling';
    if (prio.indexOf('lux') !== -1 || prio.indexOf('bis') !== -1 || div >= 6) return 'endgame';
    return 'transition';
  }

  function priorityMeta(priority) {
    const p = String(priority || 'Recomendado').toLowerCase();
    if (p.indexOf('core') !== -1 || p.indexOf('obrig') !== -1 || p.indexOf('mandat') !== -1) {
      return { label: 'Obrigatório', cls: 'prio-core' };
    }
    if (p.indexOf('lux') !== -1 || p.indexOf('minmax') !== -1 || p.indexOf('bis') !== -1) {
      return { label: 'Luxury / BiS', cls: 'prio-lux' };
    }
    return { label: 'Recomendado', cls: 'prio-rec' };
  }

  function renderTwinkSectionHtml(b) {
    const sets = b && b.twink_sets ? b.twink_sets : null;
    if (!sets) return '';

    const recommendedArch = b.twink_archetype || 'caster';
    const archKeys = ['caster', 'archer', 'melee'].filter((k) => Boolean(sets[k]));
    if (!archKeys.length) return '';

    const activeArch = sets[state.activeTwinkArchetype] ? state.activeTwinkArchetype : (sets[recommendedArch] ? recommendedArch : archKeys[0]);
    const activeSet = sets[activeArch];
    const twinkItems = Array.isArray(activeSet.items) ? activeSet.items : [];

    const switcherHtml = archKeys.map((k) => {
      const s = sets[k];
      const isAct = k === activeArch;
      const isRec = k === recommendedArch;
      return (
        '<button type="button" class="twink-arch-btn' + (isAct ? ' active' : '') + '" data-twink-select="' + escapeHtml(k) + '">' +
          '<span>' + escapeHtml(s.short_label || k) + '</span>' +
          (isRec ? '<span class="twink-rec-tag">✓ Ideal p/ esta Build</span>' : '') +
        '</button>'
      );
    }).join('');

    const cardsHtml = twinkItems.map((it, idx) => {
      const mods = Array.isArray(it.key_mods) ? it.key_mods : [];
      let priceText = 'Barato (~1–5c)';
      if (it.live_price_div != null && Number(it.live_price_div) > 0) {
        priceText = '🟢 Live: ~' + formatDiv(it.live_price_div);
      } else if (it.live_price_chaos != null && Number(it.live_price_chaos) > 0) {
        priceText = '🟢 Live: ~' + Math.round(Number(it.live_price_chaos)) + 'c';
      } else if (it.estimated_div != null && Number(it.estimated_div) > 0) {
        priceText = 'Est.: ~' + formatDiv(it.estimated_div);
      }
      const tradeUrl = it.trade_url || 'https://www.pathofexile.com/trade2/search/poe2';
      return (
        '<article class="gear-card rarity-unique twink-card">' +
          '<div class="gear-card-top">' +
            '<span class="slot-pill">' + escapeHtml(it.slot || 'Slot') + '</span>' +
            '<span class="priority-pill prio-twink">⚡ Req Lvl ' + escapeHtml(it.req_lvl || 1) + '</span>' +
          '</div>' +
          '<div class="twink-item-head">' +
            '<h4 class="gear-name">' + escapeHtml(it.name || 'Unique') + '</h4>' +
            (it.base_type ? '<span class="muted-xs">' + escapeHtml(it.base_type) + '</span>' : '') +
          '</div>' +
          (mods.length
            ? '<ul class="gear-mods">' + mods.map((m) => '<li>• ' + escapeHtml(m) + '</li>').join('') + '</ul>'
            : '') +
          (it.synergy_note_pt
            ? '<p class="gear-synergy-note"><strong>💡 Sinergia:</strong> ' + escapeHtml(it.synergy_note_pt) + '</p>'
            : '') +
          (it.replace_when_pt
            ? '<p class="twink-replace-note"><strong>🔄 Troca Ato 3/4:</strong> ' + escapeHtml(it.replace_when_pt) + '</p>'
            : '') +
          (it.alt_option_pt
            ? '<p class="twink-alt-note"><strong>✨ Alternativa:</strong> ' + escapeHtml(it.alt_option_pt) + '</p>'
            : '') +
          '<div class="gear-card-ftr">' +
            '<span class="gear-price mono">' + escapeHtml(priceText) + '</span>' +
            '<a class="btn btn-gold btn-xs btn-open-external" data-twink-arch="' + escapeHtml(activeArch) + '" data-twink-idx="' + idx + '" href="' + escapeHtml(tradeUrl) + '" target="_blank" rel="noopener noreferrer">🛒 Buscar no Trade2</a>' +
          '</div>' +
        '</article>'
      );
    }).join('');

    return (
      '<section class="gear-phase-section twink-showcase">' +
        '<div class="twink-showcase-hdr">' +
          '<div>' +
            '<div class="twink-title-row">' +
              '<h3>⚡ ' + escapeHtml(activeSet.name_pt || 'Set Twink Leveling') + '</h3>' +
              '<span class="badge-pill badge-gold">' + escapeHtml(activeSet.level_range || 'Atos 1–3/4') + '</span>' +
              '<span class="count-pill count-pill-xs">' + twinkItems.length + ' slots</span>' +
            '</div>' +
            '<p class="muted-xs" style="margin-top:4px;"><strong>Indicado para:</strong> ' + escapeHtml(activeSet.recommended_for_pt || '') + '</p>' +
          '</div>' +
          '<div class="twink-arch-switcher" role="group" aria-label="Escolher Set Twink">' + switcherHtml + '</div>' +
        '</div>' +

        '<div class="twink-guidance-grid">' +
          '<div class="twink-guide-box">' +
            '<strong>🚀 Por que este Set Twink carrega os Atos 1–3</strong>' +
            '<p>' + escapeHtml(activeSet.combo_summary_pt || '') + '</p>' +
          '</div>' +
          '<div class="twink-guide-box twink-guide-swap">' +
            '<strong>🔄 Regra de Substituição no Ato 3/4 (Sem quebrar a build!)</strong>' +
            '<p>' + escapeHtml(activeSet.transition_rule_pt || '') + '</p>' +
            (activeSet.socket_runes_pt ? '<p class="twink-runes-line"><strong>🪨 Runas:</strong> ' + escapeHtml(activeSet.socket_runes_pt) + '</p>' : '') +
          '</div>' +
        '</div>' +

        '<div class="gear-cards-grid">' + cardsHtml + '</div>' +
      '</section>'
    );
  }

  function copyTextToClipboard(text, successMsg) {
    const val = String(text || '');
    if (!val) return;
    const onDone = () => showToast(successMsg || 'Copiado para a área de transferência!', 'success');
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      navigator.clipboard.writeText(val).then(onDone).catch(() => {
        fallbackCopyText(val);
        onDone();
      });
    } else {
      fallbackCopyText(val);
      onDone();
    }
  }

  function fallbackCopyText(val) {
    const ta = document.createElement('textarea');
    ta.value = val;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (_) {}
    ta.remove();
  }

  function renderLevelingRegexSectionHtml(b, extraLevelingItems) {
    const lg = b && b.leveling_guide ? b.leveling_guide : null;
    if (!lg || !lg.vendor_regex) return '';

    const regexStr = String(lg.vendor_regex || '');
    const regexLen = regexStr.length;
    const maxChars = Number(lg.regex_max_chars || 250);
    const salvageStr = String(lg.salvage_regex || '');
    const highlights = Array.isArray(lg.highlights_pt) ? lg.highlights_pt : [];
    const steps = Array.isArray(lg.how_to_use_pt) ? lg.how_to_use_pt : [];
    const ssfSlots = Array.isArray(lg.ssf_slots) ? lg.ssf_slots : [];

    const highlightsHtml = highlights.map((h) =>
      '<span class="regex-chip">' + escapeHtml(h) + '</span>'
    ).join('');

    const stepsHtml = steps.map((s, idx) =>
      '<li><span class="regex-step-num">' + (idx + 1) + '</span><span>' + escapeHtml(s) + '</span></li>'
    ).join('');

    const ssfCardsHtml = ssfSlots.map((sl) => {
      const prios = Array.isArray(sl.priorities) ? sl.priorities : [];
      return (
        '<article class="gear-card ssf-slot-card">' +
          '<div class="gear-card-top">' +
            '<span class="slot-pill">' + escapeHtml(sl.slot || 'Slot') + '</span>' +
            '<span class="priority-pill prio-ssf">🌱 SSF / League Start</span>' +
          '</div>' +
          '<h4 class="gear-name">' + escapeHtml(sl.title || 'Prioridade') + '</h4>' +
          (prios.length
            ? '<ul class="gear-mods">' + prios.map((m) => '<li>• ' + escapeHtml(m) + '</li>').join('') + '</ul>'
            : '') +
          (sl.tip_pt
            ? '<p class="gear-synergy-note"><strong>💡 Dica de Campanha:</strong> ' + escapeHtml(sl.tip_pt) + '</p>'
            : '') +
        '</article>'
      );
    }).join('');

    const extraCardsHtml = (Array.isArray(extraLevelingItems) && extraLevelingItems.length)
      ? extraLevelingItems.map((it) => renderGearCardHtml(it)).join('')
      : '';

    return (
      '<section class="gear-phase-section regex-showcase">' +
        '<div class="regex-showcase-hdr">' +
          '<div>' +
            '<div class="twink-title-row">' +
              '<h3>🌱 Leveling League Start / SSF / Hardcore — Regex de Vendedor</h3>' +
              '<span class="badge-pill badge-emerald">' + escapeHtml(lg.label_pt || 'PoE 2 1.0') + '</span>' +
            '</div>' +
            '<p class="muted-xs" style="margin-top:4px;">Sem itens Twink ainda? Cole este <strong>Regex personalizado</strong> na barra de pesquisa dos vendedores da cidade para acender automaticamente os melhores upgrades a cada Level Up!</p>' +
          '</div>' +
          '<button type="button" class="btn btn-gold btn-xs" data-jump-gear-phase="twink">⚡ Ou ver Set Twink (Uniques Lvl 1→16)</button>' +
        '</div>' +

        '<div class="regex-box-card">' +
          '<div class="regex-box-top">' +
            '<span class="regex-box-lbl">🔍 Regex para Barra de Pesquisa dos Vendedores (Ctrl+V no jogo)</span>' +
            '<div class="regex-box-actions">' +
              '<span class="mono muted-xs regex-len-pill">' + regexLen + ' / ' + maxChars + ' chars ✓</span>' +
              '<button type="button" class="btn btn-emerald btn-xs" data-copy-regex="vendor">📋 Copiar Regex</button>' +
            '</div>' +
          '</div>' +
          '<code class="regex-code mono" id="vendor-regex-code">' + escapeHtml(regexStr) + '</code>' +
          (highlightsHtml
            ? '<div class="regex-chips-wrap"><span class="muted-xs" style="font-weight:700;">O que acende no vendedor:</span>' + highlightsHtml + '</div>'
            : '') +
        '</div>' +

        '<div class="regex-info-grid">' +
          '<div class="twink-guide-box">' +
            '<strong>📖 Como usar no jogo (Atos 1 → 4)</strong>' +
            '<ol class="regex-steps-list">' + stepsHtml + '</ol>' +
          '</div>' +
          '<div class="twink-guide-box twink-guide-swap">' +
            '<strong>🪨 Regex Bônus — Farmar Artificer\'s Orbs &amp; Quality (Salvage)</strong>' +
            '<p>' + escapeHtml(lg.salvage_explanation_pt || '') + '</p>' +
            '<div class="salvage-copy-row">' +
              '<code class="salvage-code mono">' + escapeHtml(salvageStr) + '</code>' +
              '<button type="button" class="btn btn-surface btn-xs" data-copy-regex="salvage">📋 Copiar Salvage</button>' +
            '</div>' +
          '</div>' +
        '</div>' +

        '<div class="gear-phase-hdr" style="margin-top:6px;">' +
          '<h3>🛠️ Metas de Gear Raro na Campanha (Atos 1–4 — Sem Twink)</h3>' +
          '<span class="count-pill count-pill-xs">' + (ssfSlots.length + (extraLevelingItems ? extraLevelingItems.length : 0)) + '</span>' +
        '</div>' +
        '<div class="gear-cards-grid">' + ssfCardsHtml + extraCardsHtml + '</div>' +
      '</section>'
    );
  }

  function renderGearTab() {
    const container = $('gear-groups-container');
    const b = state.activeBuild;
    if (!container || !b) return;

    const filter = state.gearPhaseFilter;
    const twinkHtml = (filter === 'all' || filter === 'twink') ? renderTwinkSectionHtml(b) : '';

    const items = Array.isArray(b.gear_items) ? b.gear_items : [];
    const buckets = {
      leveling: [],
      transition: [],
      endgame: [],
    };
    items.forEach((it) => {
      buckets[classifyGearPhase(it)].push(it);
    });

    const levelingRegexHtml = (filter === 'all' || filter === 'leveling')
      ? renderLevelingRegexSectionHtml(b, buckets.leveling)
      : '';

    // Player-Eye UX Guarantee: NEVER leave Transição or Endgame tabs empty on any build!
    const transitionItems = buckets.transition.length
      ? buckets.transition
      : items.filter((it) => String(it.priority || '').toLowerCase() === 'core').slice(0, 3);
    const endgameItems = buckets.endgame.length
      ? buckets.endgame
      : items.slice(0, 3);

    const transitionChecklistHtml = (filter === 'transition')
      ? '<div class="twink-guide-box twink-guide-swap" style="margin-bottom:12px;">' +
          '<strong>⚔️ Checklist de Transição (Ato 4 → Mapas T1–T14 • Lvl 65–85)</strong>' +
          '<p>1) Trave <strong>75% Fire / Cold / Lightning Res</strong> (use Artificer\'s Orbs + Runas nos sockets) e busque Chaos Res positiva • ' +
          '2) Substitua as últimas peças do Set Twink / campanha pelos itens <strong>Core</strong> abaixo (priorize primeiro a <strong>Arma</strong> e depois <strong>Body Armour / Spirit</strong>) • ' +
          '3) Use o <strong>Procurar Itens &amp; Upgrades</strong> do PoE2 Nexus para simular upgrades reais no seu PoB2!</p>' +
        '</div>'
      : '';

    const endgameChecklistHtml = (filter === 'endgame')
      ? '<div class="twink-guide-box" style="margin-bottom:12px;">' +
          '<strong>👑 Checklist Min-Max Endgame (Mapas T15/T16 &amp; Pinnacle Bosses • Lvl 85–100)</strong>' +
          '<p>1) Feche <strong>20% Quality</strong> nas gemas principais e <strong>6-Link (Perfect Jeweller\'s Orb)</strong> • ' +
          '2) Aplique <strong>Anoint</strong> no Amuleto (Delirium Distilled Emotions) • ' +
          '3) Otimize Joias e itens <strong>Endgame BiS</strong> abaixo comparando cada compra no PoB2!</p>' +
        '</div>'
      : '';

    const sectionsMeta = [
      {
        key: 'transition',
        items: (filter === 'transition') ? transitionItems : buckets.transition,
        extraHtml: transitionChecklistHtml,
        title: '⚔️ Transição & Mapas Iniciais (Lvl 65–85)',
        desc: 'Upgrades de alto custo-benefício para substituir o gear de campanha/Twink e entrar em T1–T14.',
      },
      {
        key: 'endgame',
        items: (filter === 'endgame') ? endgameItems : buckets.endgame,
        extraHtml: endgameChecklistHtml,
        title: '👑 Endgame BiS & Pinnacles (Lvl 85–100)',
        desc: 'Itens-chave que destravam o teto máximo da build.',
      },
    ];

    const gearHtml = (filter === 'twink' || filter === 'leveling')
      ? ''
      : sectionsMeta
          .filter((sec) => (filter === 'all' || filter === sec.key) && (sec.items.length > 0 || sec.extraHtml))
          .map((sec) => {
            const cards = sec.items.map((it) => renderGearCardHtml(it)).join('');
            return (
              '<section class="gear-phase-section">' +
                '<div class="gear-phase-hdr">' +
                  '<h3>' + sec.title + '</h3>' +
                  '<span class="count-pill count-pill-xs">' + sec.items.length + '</span>' +
                  '<span class="muted-xs">' + sec.desc + '</span>' +
                '</div>' +
                (sec.extraHtml || '') +
                (cards ? '<div class="gear-cards-grid">' + cards + '</div>' : '') +
              '</section>'
            );
          }).join('');

    const minmaxHtml = (b.minmax_blueprint && (filter === 'all' || filter === 'endgame'))
      ? (renderMinMaxApexSectionHtml(b.minmax_blueprint) + renderCraftingGuidesSectionHtml(b.minmax_blueprint))
      : '';

    const combined = (filter === 'leveling')
      ? levelingRegexHtml
      : (twinkHtml + levelingRegexHtml + gearHtml + minmaxHtml);
    container.innerHTML = combined || '<div class="empty-state">Nenhum item nesta fase. Selecione "Todos" acima.</div>';
  }

  function renderMinMaxApexSectionHtml(bp) {
    if (!bp || typeof bp !== 'object') return '';

    const statTargets = Array.isArray(bp.stat_targets) ? bp.stat_targets : [];
    const chaseUniques = Array.isArray(bp.chase_uniques) ? bp.chase_uniques : [];

    const statsHtml = statTargets.length
      ? '<div class="minmax-subblock">' +
          '<div class="minmax-subblock-hdr"><h4>🎯 Metas de Stats no Ápice</h4></div>' +
          '<div class="minmax-stats-grid">' +
            statTargets.map((st) =>
              '<div class="minmax-stat-chip">' +
                '<span class="minmax-stat-lbl">' + escapeHtml(st.label || 'Stat') + '</span>' +
                '<strong class="minmax-stat-val mono">' + escapeHtml(st.target || '--') + '</strong>' +
              '</div>'
            ).join('') +
          '</div>' +
        '</div>'
      : '';

    const anointHtml = bp.anoint_pt
      ? '<div class="minmax-anoint-banner">' +
          '<span class="minmax-anoint-ico" aria-hidden="true">🔮</span>' +
          '<div class="minmax-anoint-body">' +
            '<strong>Anoint de Amuleto (Delirium Distilled Emotions):</strong> ' +
            '<span>' + escapeHtml(bp.anoint_pt) + '</span>' +
          '</div>' +
        '</div>'
      : '';

    const chaseHtml = chaseUniques.length
      ? '<div class="minmax-subblock">' +
          '<div class="minmax-subblock-hdr">' +
            '<h4>💎 Únicos Chase do Ápice</h4>' +
            '<span class="count-pill count-pill-xs">' + chaseUniques.length + '</span>' +
          '</div>' +
          '<div class="minmax-chase-grid">' +
            chaseUniques.map((u) =>
              '<article class="minmax-chase-card">' +
                '<div class="gear-card-top">' +
                  '<span class="slot-pill">' + escapeHtml(u.slot || 'Unique') + '</span>' +
                  '<span class="chase-unique-badge">💎 ÚNICO CHASE</span>' +
                '</div>' +
                '<h5 class="minmax-chase-name">' + escapeHtml(u.name || 'Unique') + '</h5>' +
                (u.why_pt ? '<p class="minmax-chase-why">' + escapeHtml(u.why_pt) + '</p>' : '') +
              '</article>'
            ).join('') +
          '</div>' +
        '</div>'
      : '';

    return (
      '<section class="gear-phase-section minmax-apex-showcase">' +
        '<div class="minmax-apex-hdr">' +
          '<div class="minmax-apex-title-col">' +
            '<span class="minmax-kicker">🏆 MIN-MAX — ÁPICE DE PODER (ENDGAME T15/T16 &amp; UBER BOSSES)</span>' +
            '<h3 class="minmax-apex-headline">' + escapeHtml(bp.apex_headline_pt || 'Ápice Min-Max Endgame') + '</h3>' +
          '</div>' +
          '<span class="badge-pill badge-gold">PoE 2 1.0 • Verificado PoB2</span>' +
        '</div>' +
        (bp.apex_synergy_pt
          ? '<div class="minmax-synergy-box"><p>' + escapeHtml(bp.apex_synergy_pt) + '</p></div>'
          : '') +
        statsHtml +
        anointHtml +
        chaseHtml +
      '</section>'
    );
  }

  function renderCraftingGuidesSectionHtml(bp) {
    if (!bp || !Array.isArray(bp.crafting_guides) || !bp.crafting_guides.length) return '';

    const guides = bp.crafting_guides;
    const cardsHtml = guides.map((cg) => {
      const steps = Array.isArray(cg.steps_pt) ? cg.steps_pt : [];
      const stepsHtml = steps.map((rawStep, idx) => {
        const cleanText = String(rawStep || '').replace(/^\s*\d+[.)]\s*/, '');
        return (
          '<li>' +
            '<span class="craft-step-num mono">' + (idx + 1) + '</span>' +
            '<span class="craft-step-text">' + escapeHtml(cleanText) + '</span>' +
          '</li>'
        );
      }).join('');

      return (
        '<article class="crafting-card">' +
          '<div class="crafting-card-hdr">' +
            '<div class="crafting-card-top">' +
              '<span class="craft-slot-badge">' + escapeHtml(cg.slot || 'Item') + '</span>' +
              (cg.base_ilvl ? '<span class="craft-ilvl-chip mono">' + escapeHtml(cg.base_ilvl) + '</span>' : '') +
            '</div>' +
            '<h4 class="craft-item-goal">🎯 ' + escapeHtml(cg.item_goal || 'Craft Endgame') + '</h4>' +
          '</div>' +
          (stepsHtml ? '<ol class="craft-steps-list">' + stepsHtml + '</ol>' : '') +
          (cg.finish_pt
            ? '<div class="craft-finish-bar">' +
                '<span class="craft-finish-lbl">✨ Finalização (Catalysts / Runes / Soul Cores / Vaal):</span> ' +
                '<span class="craft-finish-val">' + escapeHtml(cg.finish_pt) + '</span>' +
              '</div>'
            : '') +
        '</article>'
      );
    }).join('');

    return (
      '<section class="gear-phase-section crafting-guides-showcase">' +
        '<div class="gear-phase-hdr crafting-phase-hdr">' +
          '<h3>⚒️ Guia de Crafting Passo-a-Passo (PoE 2 1.0)</h3>' +
          '<span class="count-pill count-pill-xs">' + guides.length + '</span>' +
          '<span class="muted-xs">Essences • Fracturing Orb • Ritual Omens • Abyssal Bones • Catalysts &amp; Soul Cores</span>' +
        '</div>' +
        '<div class="crafting-cards-grid">' + cardsHtml + '</div>' +
      '</section>'
    );
  }

  function renderGearCardHtml(it) {
    const isUnique = String(it.rarity || '').toLowerCase() === 'unique';
    const prio = priorityMeta(it.priority);
    const mods = Array.isArray(it.key_mods) ? it.key_mods : [];

    let priceText = 'Self-Found / Barato';
    if (it.live_price_div != null && Number(it.live_price_div) > 0) {
      priceText = '🟢 Live: ~' + formatDiv(it.live_price_div);
    } else if (it.estimated_div != null && Number(it.estimated_div) > 0) {
      priceText = 'Est.: ~' + formatDiv(it.estimated_div);
    }

    const tradeUrl = it.trade_url || ('https://www.pathofexile.com/trade2/search/poe2');
    const gearIdx = state.activeBuild && Array.isArray(state.activeBuild.gear_items)
      ? state.activeBuild.gear_items.indexOf(it)
      : -1;

    return (
      '<article class="gear-card' + (isUnique ? ' rarity-unique' : '') + '">' +
        '<div class="gear-card-top">' +
          '<span class="slot-pill">' + escapeHtml(it.slot || 'Slot') + '</span>' +
          '<span class="priority-pill ' + prio.cls + '">' + prio.label + '</span>' +
        '</div>' +
        '<h4 class="gear-name">' + escapeHtml(it.name || 'Item') + '</h4>' +
        (mods.length
          ? '<ul class="gear-mods">' + mods.map((m) => '<li>• ' + escapeHtml(m) + '</li>').join('') + '</ul>'
          : '') +
        (it.synergy_note_pt
          ? '<p class="gear-synergy-note"><strong>💡 Por que funciona:</strong> ' + escapeHtml(it.synergy_note_pt) + '</p>'
          : '') +
        '<div class="gear-card-ftr">' +
          '<span class="gear-price mono">' + escapeHtml(priceText) + '</span>' +
          '<a class="btn btn-gold btn-xs btn-open-external" data-gear-idx="' + gearIdx + '" href="' + escapeHtml(tradeUrl) + '" target="_blank" rel="noopener noreferrer">🛒 Buscar no Trade2</a>' +
        '</div>' +
      '</article>'
    );
  }

  /* ========================================================================
     TAB 5 & MODAL: PoB2 LOCAL DISCOVERY, COMPARE DIFF & CUSTOM IMPORT
     ======================================================================== */
  async function loadLocalPobBuilds() {
    try {
      const data = await apiJson('/api/pob/local-builds');
      state.localPobDir = data.builds_dir || '';
      state.localPobBuilds = Array.isArray(data.builds) ? data.builds : [];

      const dirEl = $('pob-dir-path');
      if (dirEl) {
        dirEl.textContent = state.localPobDir
          ? '📁 Pasta PoB2: ' + state.localPobDir
          : '📁 Pasta do Path of Building 2 não detectada automaticamente — você ainda pode colar qualquer XML abaixo.';
      }

      const onSelectTabPob = (path) => {
        state.selectedLocalPobPath = path;
        updateLocalPobButtons();
        renderLocalPobList($('local-pob-list'), state.selectedLocalPobPath, onSelectTabPob);
      };

      const onSelectModalPob = (path) => {
        state.modalSelectedPobPath = path;
        renderLocalPobList($('modal-pob-list'), state.modalSelectedPobPath, onSelectModalPob);
      };

      renderLocalPobList($('local-pob-list'), state.selectedLocalPobPath, onSelectTabPob);
      renderLocalPobList($('modal-pob-list'), state.modalSelectedPobPath, onSelectModalPob);

      updateLocalPobButtons();
    } catch (err) {
      const listEl = $('local-pob-list');
      if (listEl) {
        listEl.innerHTML = '<div class="muted-xs">Não foi possível listar builds locais: ' + escapeHtml(err.message) + '</div>';
      }
    }
  }

  function renderLocalPobList(container, selectedPath, onSelect) {
    if (!container) return;
    if (!state.localPobBuilds.length) {
      container.innerHTML = '<div class="muted-xs" style="padding:10px;">Nenhum arquivo .xml encontrado na pasta do PoB2. Use a opção "Colar XML" abaixo!</div>';
      return;
    }

    container.innerHTML = state.localPobBuilds.map((item) => {
      const isSel = selectedPath === item.path;
      const dt = item.mtime ? new Date(item.mtime * 1000).toLocaleDateString('pt-BR') : '';
      return (
        '<button type="button" class="pob-file-item' + (isSel ? ' selected' : '') + '" data-pob-path="' + escapeHtml(item.path) + '">' +
          '<div>' +
            '<div class="pob-file-name">📄 ' + escapeHtml(item.label || item.path) + '</div>' +
            '<div class="pob-file-meta mono">' + escapeHtml(dt) + '</div>' +
          '</div>' +
          '<span class="muted-xs">' + (isSel ? '✓ Selecionado' : 'Selecionar') + '</span>' +
        '</button>'
      );
    }).join('');

    container.querySelectorAll('.pob-file-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        const path = btn.getAttribute('data-pob-path') || '';
        if (typeof onSelect === 'function') onSelect(path);
      });
    });
  }

  function updateLocalPobButtons() {
    const hasSel = Boolean(state.selectedLocalPobPath);
    const cmpBtn = $('btn-run-compare-selected');
    const impBtn = $('btn-import-selected-as-guide');
    if (cmpBtn) cmpBtn.disabled = !hasSel;
    if (impBtn) impBtn.disabled = !hasSel;
  }

  async function runComparePob(payload) {
    if (!state.activeBuild) return;
    const selLvl = $('select-compare-level');
    const targetLevel = selLvl && selLvl.value !== 'auto' ? Number(selLvl.value) : null;

    const body = Object.assign({ build_id: state.activeBuild.id }, payload);
    if (targetLevel) body.target_level = targetLevel;

    try {
      const res = await apiJson('/api/pob/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      state.activeDiff = res.diff;
      state.compareModeActive = true;

      renderPobDiffResult(res.diff);
      syncTreeCanvasToState();
      updateCompareBannerAndLegend();

      showToast('Comparação concluída: ' + Number(res.diff.match_pct || 0).toFixed(1) + '% de aderência!', 'success');
    } catch (err) {
      showToast('Falha ao comparar PoB2: ' + err.message, 'error');
    }
  }

  function renderPobDiffEmpty() {
    const el = $('pob-diff-result');
    const btn = $('btn-view-diff-on-tree');
    if (btn) btn.classList.add('hidden');
    if (el) {
      el.innerHTML =
        '<div class="empty-state">' +
          '<span class="empty-icon">🆚</span>' +
          '<h3>Selecione um arquivo .xml do seu PoB2</h3>' +
          '<p>Mostraremos a porcentagem exata de aderência, os próximos notáveis recomendados e acenderemos o diff ao vivo na Passive Tree interativa.</p>' +
        '</div>';
    }
  }

  function renderPobDiffResult(diff) {
    const el = $('pob-diff-result');
    const viewBtn = $('btn-view-diff-on-tree');
    if (viewBtn) viewBtn.classList.remove('hidden');
    if (!el || !diff) return;

    const matchedCnt = (diff.allocated_matched || []).length + (diff.asc_matched || []).length;
    const nextIds = (diff.next_points || []).concat(diff.asc_next || []);
    const extraIds = (diff.extra_off_guide || []).concat(diff.asc_extra || []);

    const resolveNames = (ids, onlyMajor) => {
      const out = [];
      const nm = state.treeCanvas ? state.treeCanvas.nodeMap : null;
      for (let i = 0; i < ids.length; i++) {
        const id = Number(ids[i]);
        const n = nm ? nm.get(id) : null;
        if (n && n.name) {
          if (!onlyMajor || n.type === 1 || n.type === 2 || n.type === 3 || n.asc) {
            out.push({ id: id, name: n.name });
          }
        }
      }
      if (out.length === 0 && ids.length > 0 && nm) {
        for (let i = 0; i < Math.min(12, ids.length); i++) {
          const n = nm.get(Number(ids[i]));
          out.push({ id: Number(ids[i]), name: n ? (n.name || ('Nó #' + ids[i])) : ('Nó #' + ids[i]) });
        }
      }
      return out.slice(0, 18);
    };

    const nextNodes = resolveNames(nextIds, true);
    const extraNodes = resolveNames(extraIds, true);

    el.innerHTML =
      '<div class="diff-summary-header">' +
        '<div>' +
          '<h3 style="font-size:16px;font-weight:850;">' + escapeHtml(diff.user_name || 'Seu Personagem') + '</h3>' +
          '<div class="muted-xs">' +
            escapeHtml((diff.user_class || '') + (diff.user_ascendancy ? ' • ' + diff.user_ascendancy : '')) +
            ' • Lvl ' + escapeHtml(diff.user_level || '?') +
            ' → Comparado com Marco Lvl ' + escapeHtml(diff.target_milestone_level || 100) +
          '</div>' +
          (diff.summary_pt ? '<p style="margin-top:6px;font-size:12.5px;color:var(--text-secondary);">' + escapeHtml(diff.summary_pt) + '</p>' : '') +
        '</div>' +
        '<div class="match-ring">' +
          '<strong class="mono">' + Number(diff.match_pct || 0).toFixed(0) + '%</strong>' +
          '<span>Aderência</span>' +
        '</div>' +
      '</div>' +

      '<div class="diff-kpi-grid">' +
        '<div class="diff-kpi diff-kpi-emerald"><strong class="mono">' + matchedCnt + '</strong><span>Já Alocados (Corretos)</span></div>' +
        '<div class="diff-kpi diff-kpi-gold"><strong class="mono">' + nextIds.length + '</strong><span>Faltam (Próximos)</span></div>' +
        '<div class="diff-kpi diff-kpi-violet"><strong class="mono">' + extraIds.length + '</strong><span>Extras (Respec)</span></div>' +
      '</div>' +

      '<div class="diff-nodes-block">' +
        '<h3>⭐ Próximos Nós Recomendados (clique para dar zoom na árvore)</h3>' +
        '<div class="diff-chip-list">' +
          (nextNodes.length
            ? nextNodes.map((n) => '<button type="button" class="diff-node-chip chip-gold" data-jump-node-id="' + n.id + '">★ ' + escapeHtml(n.name) + '</button>').join('')
            : '<span class="muted-xs">Parabéns! Todos os nós deste marco já estão alocados.</span>') +
        '</div>' +
      '</div>' +

      (extraNodes.length
        ? '<div class="diff-nodes-block">' +
            '<h3>🟣 Nós Extras no Seu PoB2 (Candidatos a Respec)</h3>' +
            '<div class="diff-chip-list">' +
              extraNodes.map((n) => '<button type="button" class="diff-node-chip chip-violet" data-jump-node-id="' + n.id + '">⚠ ' + escapeHtml(n.name) + '</button>').join('') +
            '</div>' +
          '</div>'
        : '');
  }

  async function importPobAsGuide(payload) {
    try {
      const res = await apiJson('/api/pob/import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const newBuild = res.build;
      if (!newBuild || !newBuild.id) {
        throw new Error('Build importada sem identificador válido.');
      }

      // Refresh catalog list so the new custom build appears in Discovery too
      try {
        const buildsRes = await apiJson('/api/builds');
        state.allBuilds = Array.isArray(buildsRes.builds) ? buildsRes.builds : state.allBuilds;
        updateTopBarTelemetry();
      } catch (_) {}

      closeImportModal();
      showToast('Build "' + newBuild.title + '" importada com árvore 100% conectada!', 'success');
      await openBuildDetail(newBuild.id);
    } catch (err) {
      showToast('Erro ao importar PoB2 XML: ' + err.message, 'error');
    }
  }

  function openImportModal() {
    const modal = $('modal-pob-import');
    if (!modal) return;
    modal.classList.remove('hidden');
    loadLocalPobBuilds();
  }

  function closeImportModal() {
    const modal = $('modal-pob-import');
    if (modal) modal.classList.add('hidden');
  }

  /* ========================================================================
     PERSISTENCE (POST /api/progress)
     ======================================================================== */
  function saveProgress(patch) {
    const payload = Object.assign({ profile: state.profile || 'default' }, patch || {});
    return apiJson('/api/progress', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).catch(() => {});
  }

  function debouncedSaveProgress(patch) {
    if (state.progressSaveTimer) {
      window.clearTimeout(state.progressSaveTimer);
    }
    state.progressSaveTimer = window.setTimeout(() => {
      state.progressSaveTimer = null;
      saveProgress(patch);
    }, 320);
  }

  function syncMetaFilterPills() {
    document.querySelectorAll('[data-meta-filter]').forEach((btn) => {
      btn.classList.toggle('active', btn.getAttribute('data-meta-filter') === state.metaFilter);
    });
  }

  /* ========================================================================
     EVENT BINDINGS
     ======================================================================== */
  function bindGlobalEvents() {
    // Top bar navigation
    const brandBtn = $('btn-brand-home');
    const backBtn = $('btn-back-classes');
    const goHome = () => {
      switchView('discovery');
      renderDiscoveryView();
      saveProgress({ profile_build_id: '' });
    };
    if (brandBtn) brandBtn.addEventListener('click', goHome);
    if (backBtn) backBtn.addEventListener('click', goHome);

    // Import modal triggers
    const openImp = $('btn-open-import-modal');
    if (openImp) openImp.addEventListener('click', openImportModal);
    const closeImp = $('btn-close-import-modal');
    if (closeImp) closeImp.addEventListener('click', closeImportModal);
    const cancelImp = $('btn-cancel-import-modal');
    if (cancelImp) cancelImp.addEventListener('click', closeImportModal);

    const modalOverlay = $('modal-pob-import');
    if (modalOverlay) {
      modalOverlay.addEventListener('click', (e) => {
        if (e.target === modalOverlay) closeImportModal();
      });
    }

    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') closeImportModal();
    });

    // Open Trade2 & external build guides (Mobalytics/Maxroll) in the user's real default browser
    document.addEventListener('click', (e) => {
      const link = e.target.closest('a.btn-open-external, a[href^="https://www.pathofexile.com/trade2"], a[href^="https://pathofexile.com/trade2"]');
      if (!link) return;
      const href = link.getAttribute('href');
      if (!href) return;
      e.preventDefault();

      const payload = { url: href };
      const gIdxRaw = link.getAttribute('data-gear-idx');
      const twArch = link.getAttribute('data-twink-arch');
      const twIdxRaw = link.getAttribute('data-twink-idx');

      if (twArch && twIdxRaw != null && state.activeBuild && state.activeBuild.twink_sets && state.activeBuild.twink_sets[twArch]) {
        const twIdx = Number(twIdxRaw);
        const twItems = state.activeBuild.twink_sets[twArch].items || [];
        const twObj = Number.isInteger(twIdx) && twIdx >= 0 ? twItems[twIdx] : null;
        if (twObj && twObj.trade_query) {
          payload.trade_query = twObj.trade_query;
          payload.league = twObj.trade_league || (state.economy && state.economy.league) || 'Conquerors of Wraeclast';
        }
      } else if (gIdxRaw != null && state.activeBuild && Array.isArray(state.activeBuild.gear_items)) {
        const gIdx = Number(gIdxRaw);
        const gearObj = Number.isInteger(gIdx) && gIdx >= 0 ? state.activeBuild.gear_items[gIdx] : null;
        if (gearObj && gearObj.trade_query) {
          payload.trade_query = gearObj.trade_query;
          payload.league = gearObj.trade_league || (state.economy && state.economy.league) || 'Conquerors of Wraeclast';
        }
      }

      const isTrade = href.indexOf('pathofexile.com/trade2') !== -1;
      showToast(isTrade ? '🌐 Abrindo Trade2 no seu navegador padrão...' : '📖 Abrindo guia no seu navegador padrão...', 'info');
      apiJson('/api/open-external', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }).catch(() => {
        window.open(href, '_blank', 'noopener,noreferrer');
      });
    });

    const modalRefresh = $('btn-modal-refresh-pob');
    if (modalRefresh) modalRefresh.addEventListener('click', loadLocalPobBuilds);

    const confirmImport = $('btn-confirm-import-modal');
    if (confirmImport) {
      confirmImport.addEventListener('click', () => {
        const title = ($('modal-custom-title') && $('modal-custom-title').value.trim()) || undefined;
        const rawXml = ($('modal-xml-textarea') && $('modal-xml-textarea').value.trim()) || '';
        if (rawXml) {
          importPobAsGuide({ xml_text: rawXml, title: title });
        } else if (state.modalSelectedPobPath) {
          importPobAsGuide({ xml_path: state.modalSelectedPobPath, title: title });
        } else {
          showToast('Selecione um arquivo .xml do PoB2 ou cole o XML na caixa abaixo.', 'error');
        }
      });
    }

    // Discovery Step 1: Show all classes
    const allClsBtn = $('btn-show-all-classes');
    if (allClsBtn) {
      allClsBtn.addEventListener('click', () => {
        state.selectedClass = '';
        state.selectedAsc = '';
        renderDiscoveryView();
        saveProgress({ selected_class: '', selected_asc: '', profile_build_id: '' });
      });
    }

    // Delegated clicks: Step 1 Class Cards
    const classGrid = $('class-grid');
    if (classGrid) {
      classGrid.addEventListener('click', (e) => {
        const card = e.target.closest('.class-card');
        if (!card) return;
        const cname = card.getAttribute('data-class') || '';
        state.selectedClass = cname;
        state.selectedAsc = '';
        renderDiscoveryView();
        saveProgress({ selected_class: cname, selected_asc: '', profile_build_id: '' });
      });
    }

    // Delegated clicks: Step 2 Ascendancy Cards
    const ascGrid = $('ascendancy-grid');
    if (ascGrid) {
      ascGrid.addEventListener('click', (e) => {
        const card = e.target.closest('.asc-card');
        if (!card) return;
        state.selectedAsc = card.getAttribute('data-asc') || '';
        renderAscendancyGrid();
        renderBuildsGrid();
        saveProgress({ selected_class: state.selectedClass || '', selected_asc: state.selectedAsc || '' });
      });
    }

    // Step 3 Filter pills & search
    document.querySelectorAll('[data-meta-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.metaFilter = btn.getAttribute('data-meta-filter') || 'all';
        syncMetaFilterPills();
        renderBuildsGrid();
      });
    });

    const buildSearchInput = $('input-build-search');
    if (buildSearchInput) {
      buildSearchInput.addEventListener('input', (e) => {
        state.buildSearch = e.target.value || '';
        renderBuildsGrid();
      });
    }

    // Delegated clicks: Open Build CTA
    const buildsGrid = $('builds-grid');
    if (buildsGrid) {
      buildsGrid.addEventListener('click', (e) => {
        const btn = e.target.closest('.btn-open-build');
        if (!btn) return;
        const bid = btn.getAttribute('data-build-id');
        if (bid) openBuildDetail(bid);
      });
    }

    // Detail Header Actions
    const exportBtn = $('btn-export-pob-xml');
    if (exportBtn) {
      exportBtn.addEventListener('click', () => {
        if (!state.activeBuild) return;
        const url = '/api/build/' + encodeURIComponent(state.activeBuild.id) + '/export-xml?level=' + state.currentLevel;
        const a = document.createElement('a');
        a.href = url;
        a.download = state.activeBuild.id + '_lvl' + state.currentLevel + '.xml';
        document.body.appendChild(a);
        a.click();
        a.remove();
        showToast('Exportando PoB2 .xml (Lvl ' + state.currentLevel + ')...', 'success');
      });
    }

    const quickCmpBtn = $('btn-quick-compare-pob');
    if (quickCmpBtn) {
      quickCmpBtn.addEventListener('click', () => {
        switchDetailTab('pob');
        loadLocalPobBuilds();
      });
    }

    // 5 Detail Tabs
    const detailTabs = $('detail-tabs');
    if (detailTabs) {
      detailTabs.addEventListener('click', (e) => {
        const btn = e.target.closest('.tab-pill');
        if (!btn) return;
        const tab = btn.getAttribute('data-tab');
        if (tab) switchDetailTab(tab);
      });
    }

    // Tab 1: Level step pills & range slider
    const stepPills = $('level-step-pills');
    if (stepPills) {
      stepPills.addEventListener('click', (e) => {
        const btn = e.target.closest('.lvl-pill');
        if (!btn) return;
        setMilestoneLevel(Number(btn.getAttribute('data-level')), true);
      });
    }

    const slider = $('level-range-slider');
    if (slider) {
      slider.addEventListener('input', (e) => {
        const idx = Number(e.target.value);
        if (idx >= 0 && idx < MILESTONE_LEVELS.length) {
          setMilestoneLevel(MILESTONE_LEVELS[idx], true);
        }
      });
    }

    // Tab 1: Canvas Toolbar Buttons
    const btnFocusBuild = $('btn-focus-build');
    if (btnFocusBuild) btnFocusBuild.addEventListener('click', () => state.treeCanvas && state.treeCanvas.focusBuild(true));

    const btnFocusAsc = $('btn-focus-asc');
    if (btnFocusAsc) {
      btnFocusAsc.addEventListener('click', () => {
        if (state.treeCanvas && state.activeBuild) {
          state.treeCanvas.focusAscendancy(state.activeBuild.ascendancy, true);
        }
      });
    }

    const btnFocusFull = $('btn-focus-full');
    if (btnFocusFull) btnFocusFull.addEventListener('click', () => state.treeCanvas && state.treeCanvas.focusFullTree(true));

    const btnZoomIn = $('btn-zoom-in');
    if (btnZoomIn) btnZoomIn.addEventListener('click', () => state.treeCanvas && state.treeCanvas.zoomBy(1.38));

    const btnZoomOut = $('btn-zoom-out');
    if (btnZoomOut) btnZoomOut.addEventListener('click', () => state.treeCanvas && state.treeCanvas.zoomBy(0.72));

    // Tab 1: Node Search
    const nodeSearchInput = $('input-node-search');
    const nodeSearchCount = $('node-search-count');
    const nodeSearchNext = $('btn-node-search-next');

    const jumpToNextSearchMatch = () => {
      if (!state.treeCanvas || !state.searchMatches.length) return;
      const target = state.searchMatches[state.searchMatchIdx % state.searchMatches.length];
      state.searchMatchIdx = (state.searchMatchIdx + 1) % state.searchMatches.length;
      if (target) state.treeCanvas.focusNode(target.id, true);
    };

    if (nodeSearchInput) {
      nodeSearchInput.addEventListener('input', (e) => {
        if (!state.treeCanvas) return;
        const q = e.target.value || '';
        const res = state.treeCanvas.setSearchQuery(q);
        state.searchMatches = res.matches || [];
        state.searchMatchIdx = 0;

        if (q.trim().length >= 2) {
          if (nodeSearchCount) {
            nodeSearchCount.textContent = res.count + (res.count === 1 ? ' nó' : ' nós');
            nodeSearchCount.classList.remove('hidden');
          }
          if (nodeSearchNext) {
            nodeSearchNext.classList.toggle('hidden', res.count === 0);
          }
        } else {
          if (nodeSearchCount) nodeSearchCount.classList.add('hidden');
          if (nodeSearchNext) nodeSearchNext.classList.add('hidden');
        }
      });

      nodeSearchInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          jumpToNextSearchMatch();
        }
      });
    }

    if (nodeSearchNext) nodeSearchNext.addEventListener('click', jumpToNextSearchMatch);

    // Tab 1: Compare Banner Actions
    const gotoDiffBtn = $('btn-goto-diff-tab');
    if (gotoDiffBtn) gotoDiffBtn.addEventListener('click', () => switchDetailTab('pob'));

    const exitCmpBtn = $('btn-exit-compare');
    if (exitCmpBtn) {
      exitCmpBtn.addEventListener('click', () => {
        state.compareModeActive = false;
        syncTreeCanvasToState();
        updateCompareBannerAndLegend();
      });
    }

    // Tab 1: Side Panel Clicks (Ascendancy Order + Notables focus on canvas)
    const ascOrderList = $('tree-ascendancy-list');
    if (ascOrderList) {
      ascOrderList.addEventListener('click', (e) => {
        const btn = e.target.closest('.asc-order-item');
        if (!btn || !state.treeCanvas) return;
        const name = btn.getAttribute('data-asc-node-name');
        const found = findNodeByName(name, state.activeBuild && state.activeBuild.ascendancy);
        if (found) {
          state.treeCanvas.focusNode(found.id, true);
        } else if (state.activeBuild) {
          state.treeCanvas.focusAscendancy(state.activeBuild.ascendancy, true);
        }
      });
    }

    const notablesList = $('tree-notables-list');
    if (notablesList) {
      notablesList.addEventListener('click', (e) => {
        const btn = e.target.closest('.notable-btn');
        if (!btn || !state.treeCanvas) return;
        const nid = btn.getAttribute('data-focus-node-id');
        if (nid) {
          state.treeCanvas.focusNode(Number(nid), true);
        } else {
          const found = findNodeByName(btn.getAttribute('data-focus-node-name'));
          if (found) state.treeCanvas.focusNode(found.id, true);
        }
      });
    }

    // Tab 2: Roadmap Checkboxes & Jump-to-Tree Level buttons
    const roadmapEl = $('roadmap-timeline');
    if (roadmapEl) {
      roadmapEl.addEventListener('change', (e) => {
        const cb = e.target;
        if (!cb || cb.type !== 'checkbox') return;
        const key = cb.getAttribute('data-check-key');
        if (!key || !state.activeBuild) return;

        if (cb.checked) state.checkedKeys.add(key);
        else state.checkedKeys.delete(key);

        const row = cb.closest('.check-row');
        if (row) row.classList.toggle('checked', cb.checked);

        updateRoadmapProgressBar();
        saveProgress({
          build_id: state.activeBuild.id,
          checked_keys: Array.from(state.checkedKeys),
        });
      });

      roadmapEl.addEventListener('click', (e) => {
        const jumpBtn = e.target.closest('.btn-jump-tree-lvl');
        if (!jumpBtn) return;
        const lvl = Number(jumpBtn.getAttribute('data-jump-lvl'));
        switchDetailTab('tree');
        setMilestoneLevel(lvl, true);
        if (state.treeCanvas) state.treeCanvas.focusBuild(true);
      });
    }

    // Tab 3: Gems Level Progression Pills, Checkboxes & Jump to Tree
    const gemsLevelPills = $('gems-level-pills');
    if (gemsLevelPills) {
      gemsLevelPills.addEventListener('click', (e) => {
        const btn = e.target.closest('.lvl-pill');
        if (!btn) return;
        const lvl = Number(btn.getAttribute('data-gem-level'));
        if (lvl) setMilestoneLevel(lvl, true);
      });
    }

    const gemsJumpTreeBtn = $('btn-gems-jump-tree');
    if (gemsJumpTreeBtn) {
      gemsJumpTreeBtn.addEventListener('click', () => {
        switchDetailTab('tree');
        if (state.treeCanvas) state.treeCanvas.focusBuild(true);
      });
    }

    const gemsStageGuide = $('gems-stage-guide');
    if (gemsStageGuide) {
      gemsStageGuide.addEventListener('change', (e) => {
        const cb = e.target;
        if (!cb || cb.type !== 'checkbox') return;
        const key = cb.getAttribute('data-gem-check-key');
        if (!key || !state.activeBuild) return;
        if (cb.checked) state.checkedKeys.add(key);
        else state.checkedKeys.delete(key);
        const row = cb.closest('.check-row');
        if (row) row.classList.toggle('checked', cb.checked);
        saveProgress({
          build_id: state.activeBuild.id,
          checked_keys: Array.from(state.checkedKeys),
        });
      });
    }

    // Tab 4: Gear Phase Filter Pills & Twink Archetype Switcher
    const gearFilters = $('gear-phase-filters');
    if (gearFilters) {
      gearFilters.addEventListener('click', (e) => {
        const btn = e.target.closest('.filter-pill');
        if (!btn) return;
        state.gearPhaseFilter = btn.getAttribute('data-gear-phase') || 'all';
        gearFilters.querySelectorAll('.filter-pill').forEach((p) => {
          p.classList.toggle('active', p === btn);
        });
        renderGearTab();
      });
    }

    const gearGroupsEl = $('gear-groups-container');
    if (gearGroupsEl) {
      gearGroupsEl.addEventListener('click', (e) => {
        const copyBtn = e.target.closest('[data-copy-regex]');
        if (copyBtn && state.activeBuild && state.activeBuild.leveling_guide) {
          const kind = copyBtn.getAttribute('data-copy-regex');
          const lg = state.activeBuild.leveling_guide;
          if (kind === 'salvage') {
            copyTextToClipboard(lg.salvage_regex, '🪨 Regex de Salvage copiado! Cole (Ctrl+V) nos vendedores.');
          } else {
            copyTextToClipboard(lg.vendor_regex, '📋 Vendor Regex copiado! Cole (Ctrl+V) na pesquisa dos vendedores.');
          }
          return;
        }

        const jumpBtn = e.target.closest('[data-jump-gear-phase]');
        if (jumpBtn) {
          const targetPhase = jumpBtn.getAttribute('data-jump-gear-phase') || 'twink';
          state.gearPhaseFilter = targetPhase;
          if (gearFilters) {
            gearFilters.querySelectorAll('.filter-pill').forEach((p) => {
              p.classList.toggle('active', p.getAttribute('data-gear-phase') === targetPhase);
            });
          }
          renderGearTab();
          return;
        }

        const btn = e.target.closest('[data-twink-select]');
        if (!btn) return;
        const arch = btn.getAttribute('data-twink-select');
        if (!arch || arch === state.activeTwinkArchetype) return;
        state.activeTwinkArchetype = arch;
        renderGearTab();
      });
    }

    // Tab 5: PoB2 Studio Actions
    const refreshPobBtn = $('btn-refresh-local-pob');
    if (refreshPobBtn) refreshPobBtn.addEventListener('click', loadLocalPobBuilds);

    const runCmpBtn = $('btn-run-compare-selected');
    if (runCmpBtn) {
      runCmpBtn.addEventListener('click', () => {
        if (!state.selectedLocalPobPath) return;
        runComparePob({ xml_path: state.selectedLocalPobPath });
      });
    }

    const impSelBtn = $('btn-import-selected-as-guide');
    if (impSelBtn) {
      impSelBtn.addEventListener('click', () => {
        if (!state.selectedLocalPobPath) return;
        importPobAsGuide({ xml_path: state.selectedLocalPobPath });
      });
    }

    const cmpPasteBtn = $('btn-compare-pasted-xml');
    if (cmpPasteBtn) {
      cmpPasteBtn.addEventListener('click', () => {
        const txt = ($('textarea-paste-xml') && $('textarea-paste-xml').value.trim()) || '';
        if (!txt) {
          showToast('Cole o conteúdo XML do PoB2 primeiro.', 'error');
          return;
        }
        runComparePob({ xml_text: txt });
      });
    }

    const impPasteBtn = $('btn-import-pasted-xml');
    if (impPasteBtn) {
      impPasteBtn.addEventListener('click', () => {
        const txt = ($('textarea-paste-xml') && $('textarea-paste-xml').value.trim()) || '';
        const title = ($('input-paste-title') && $('input-paste-title').value.trim()) || undefined;
        if (!txt) {
          showToast('Cole o conteúdo XML do PoB2 primeiro.', 'error');
          return;
        }
        importPobAsGuide({ xml_text: txt, title: title });
      });
    }

    const viewDiffTreeBtn = $('btn-view-diff-on-tree');
    if (viewDiffTreeBtn) {
      viewDiffTreeBtn.addEventListener('click', () => {
        state.compareModeActive = true;
        switchDetailTab('tree');
        syncTreeCanvasToState();
        updateCompareBannerAndLegend();
        if (state.treeCanvas) state.treeCanvas.focusBuild(true);
      });
    }

    // Clickable diff node chips jump straight to node on canvas
    const diffResEl = $('pob-diff-result');
    if (diffResEl) {
      diffResEl.addEventListener('click', (e) => {
        const chip = e.target.closest('.diff-node-chip');
        if (!chip) return;
        const nid = Number(chip.getAttribute('data-jump-node-id'));
        if (!nid) return;
        state.compareModeActive = true;
        switchDetailTab('tree');
        syncTreeCanvasToState();
        updateCompareBannerAndLegend();
        window.requestAnimationFrame(() => {
          if (state.treeCanvas) {
            state.treeCanvas.resize();
            state.treeCanvas.focusNode(nid, true);
          }
        });
      });
    }

    initGemHoverTooltips();
  }

  function initGemHoverTooltips() {
    let tipEl = document.getElementById('gem-hover-tooltip');
    if (!tipEl) {
      tipEl = document.createElement('div');
      tipEl.id = 'gem-hover-tooltip';
      tipEl.className = 'gem-hover-tooltip hidden';
      document.body.appendChild(tipEl);
    }

    let currentGem = '';

    function attrColorClass(attrStr) {
      const a = String(attrStr || '').toLowerCase();
      if (a === 'str') return 'gem-attr-str';
      if (a === 'dex') return 'gem-attr-dex';
      if (a === 'int') return 'gem-attr-int';
      return 'gem-attr-hybrid';
    }

    function positionTooltip(clientX, clientY) {
      const pad = 14;
      const vw = window.innerWidth || 1280;
      const vh = window.innerHeight || 720;
      const rect = tipEl.getBoundingClientRect();
      let left = clientX + 16;
      let top = clientY + 16;
      if (left + rect.width + pad > vw) {
        left = Math.max(pad, clientX - rect.width - 16);
      }
      if (top + rect.height + pad > vh) {
        top = Math.max(pad, clientY - rect.height - 16);
      }
      tipEl.style.left = left + 'px';
      tipEl.style.top = top + 'px';
    }

    function showGemTooltip(gemName, clientX, clientY) {
      const b = state.activeBuild;
      const map = (b && b.gem_metadata && typeof b.gem_metadata === 'object') ? b.gem_metadata : {};
      let m = map[gemName];
      if (!m && b && b.minmax_blueprint && Array.isArray(b.minmax_blueprint.lineage_acquisition)) {
        const foundLin = b.minmax_blueprint.lineage_acquisition.find((e) => e && e.name === gemName);
        if (foundLin) {
          m = {
            kind: 'lineage',
            uncut_label: '👑 Lineage Support • Endgame (Lvl 65+)',
            family: foundLin.rarity_tier || 'Lineage',
            desc: foundLin.gem_desc || foundLin.power_note_pt || '',
            budget_alternatives: Array.isArray(foundLin.budget_alternatives) ? foundLin.budget_alternatives : [],
          };
        }
      }
      if (!m) {
        tipEl.classList.add('hidden');
        currentGem = '';
        return;
      }
      if (currentGem !== gemName) {
        currentGem = gemName;
        const kind = m.kind || 'support';
        const kindIcon = kind === 'lineage' ? '👑' : (kind === 'spirit' ? '🔮' : (kind === 'active' ? '✨' : '💎'));
        const attrHtml = m.attr
          ? '<span class="gem-tt-attr ' + attrColorClass(m.attr) + '">' + escapeHtml(m.attr) + '</span>'
          : '';
        const metaLines = [];
        if (m.family) metaLines.push('Categoria: ' + escapeHtml(m.family));
        if (m.tags) metaLines.push('Tags: ' + escapeHtml(m.tags));
        const budgetAlts = Array.isArray(m.budget_alternatives) ? m.budget_alternatives : [];
        const budgetHtml = (kind === 'lineage' && budgetAlts.length)
          ? '<div class="gem-tt-budget"><strong>♻️ Alternativa barata:</strong> ' +
              budgetAlts.map((an) => {
                const am = map[an] || {};
                return escapeHtml(an) + (am.tier ? (' (Tier ' + am.tier + ')') : '');
              }).join(' ou ') +
            '</div>'
          : '';

        tipEl.className = 'gem-hover-tooltip gem-tt-kind-' + kind;
        tipEl.innerHTML =
          '<div class="gem-tt-hdr">' +
            '<span class="gem-tt-name">' + kindIcon + ' ' + escapeHtml(gemName) + '</span>' +
            attrHtml +
          '</div>' +
          '<div class="gem-tt-uncut">' + escapeHtml(m.uncut_label || '') + '</div>' +
          (metaLines.length ? '<div class="gem-tt-meta">' + metaLines.join(' • ') + '</div>' : '') +
          (m.desc ? '<p class="gem-tt-desc">' + escapeHtml(m.desc) + '</p>' : '') +
          budgetHtml;
      } else {
        tipEl.classList.remove('hidden');
      }
      positionTooltip(clientX, clientY);
    }

    document.addEventListener('mouseover', (e) => {
      const pill = e.target && e.target.closest ? e.target.closest('[data-gem-name]') : null;
      if (!pill) return;
      const gname = pill.getAttribute('data-gem-name') || '';
      if (gname) showGemTooltip(gname, e.clientX, e.clientY);
    });

    document.addEventListener('mousemove', (e) => {
      if (!currentGem || tipEl.classList.contains('hidden')) return;
      const pill = e.target && e.target.closest ? e.target.closest('[data-gem-name]') : null;
      if (!pill) {
        tipEl.classList.add('hidden');
        currentGem = '';
        return;
      }
      positionTooltip(e.clientX, e.clientY);
    });

    document.addEventListener('mouseout', (e) => {
      const pill = e.target && e.target.closest ? e.target.closest('[data-gem-name]') : null;
      if (!pill) return;
      const related = e.relatedTarget && e.relatedTarget.closest ? e.relatedTarget.closest('[data-gem-name]') : null;
      if (!related) {
        tipEl.classList.add('hidden');
        currentGem = '';
      }
    });
  }

  document.addEventListener('DOMContentLoaded', init);
})();
