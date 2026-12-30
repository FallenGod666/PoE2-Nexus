# SPEC — `poe2_workbench` (Nexus Character Workbench v1.0)

> **Single Source of Truth** para o módulo isolado `poe2_workbench/` (porta dedicada `127.0.0.1:8795`).
> Construído em paralelo — **zero alteração** em `execution/app_gui.py`, `poe2_farm_hub/`, `poe2_v3_lab/`, `poe2_build_architect/` ou `nexus_public/` até aprovação do usuário.

---

## 1. Objetivo do Produto
Entregar uma interface 60 FPS dark-luxury inspirada no fluxo do **Solved Exile** rodando **100% local e offline (~50ms por recálculo)** sobre o motor de cálculo headless do **Path of Building Community (PoE2) — Licença MIT**, permitindo ao jogador inspecionar e manipular seu personagem (itens, gemas, configurações de combate e impacto de DPS/EHP por slot) sem precisar abrir a janela desktop do PoB2.

## 2. Contrato Estrito de Produção (Verificado pelo QA Gate Pipeline)
- ACTIVE_UI_TABS: home, tree, items, skills, config, optimizer
- REQUIRED_FILES: SPEC.md, engine_manager.py, icon_resolver.py, workbench_bridge.lua, workbench_engine.py, workbench_optimizer.py, server.py, run_workbench.py, test_workbench.py, web/index.html, web/styles.css, web/app.js
- **Zero Demo Tabs / Zero Demo Routes:** Nenhuma aba `demo`, `/demo`, `sandbox`, `debug` ou itens fictícios em produção.
- **Zero CDN:** 100% dos assets (`index.html`, `styles.css`, `app.js`) locais; nenhuma URL de CDN em HTML/CSS.
- **100% GGG ToS-Safe:** Zero leitura de memória, zero automação de gameplay, zero spoofing de OAuth de terceiros.
- **Atribuição MIT:** Rodapé discreto exibindo `Motor de cálculo: Path of Building Community (PoE2) — Licença MIT`.

## 3. Arquitetura de Arquivos (`poe2_workbench/`)
1. `engine_manager.py` — Detecta PoB2 local automaticamente **ou** baixa/descompacta o runtime portátil oficial do PoB2 Community (MIT) em `%APPDATA%\PoE2-Nexus\engine\` com progresso em tempo real (1-clique `"Baixar Motor de Cálculo"`). Lista builds `.xml` locais, importa código PoB / link `pobb.in` e monitora `mtime` para auto-reload.
2. `icon_resolver.py` — Resolvedor local com cache permanente em disco (`%APPDATA%\PoE2-Nexus\icon_cache\`) para ícones oficiais de equipamentos, joias, runas/soul cores, skills e gemas de suporte.
3. `workbench_bridge.lua` — Extensão standalone do bridge LuaJIT (`HeadlessWrapper`) expondo:
   - `wb_load_build_xml(xml, name)` / `wb_get_snapshot()` (sidebar completo + Gear Set I/II + Runes + Allocated Jewels + Skill Groups + Gem Colors + Notables + `allocated_node_ids` + Config Toggles)
   - `wb_toggle_node(node_id)` (aloca/desaloca nós da Passive Tree ao vivo com pathfinding automático no PoB2 LuaJIT)
   - `wb_compute_node_power(max_nodes)` (calcula `+DPS%` e `+EHP%` dos Notables/Keystones alcançáveis)
   - `wb_set_main_skill(group_idx)` / `wb_toggle_skill_group(...)` / `wb_update_gem(...)`
   - `wb_set_config(key, value)`
   - `wb_preview_item(slot_name, raw_item_text)` / `wb_equip_item(...)` / `wb_unequip_slot(...)`
   - `wb_export_xml()` (serializa XML atualizado para salvar atomicamente em disco)
4. `workbench_engine.py` — Wrapper Python thread-safe (`WorkbenchEngine`) sobre `lua51.dll` + `workbench_bridge.lua` com cache de Node Power e salvamento atômico (`tmp -> os.replace`).
5. `server.py` — Servidor HTTP stdlib `127.0.0.1:8795` com todas as rotas REST:
   - `GET  /api/health`
   - `GET  /api/engine/status`
   - `POST /api/engine/install`
   - `GET  /api/builds`
   - `POST /api/builds/load`
   - `POST /api/builds/import`
   - `POST /api/builds/save`
   - `GET  /api/snapshot`
   - `POST /api/character/level`
   - `GET  /api/tree/graph`
   - `POST /api/tree/toggle`
   - `POST /api/tree/node-power`
   - `GET  /api/skills/catalog`
   - `POST /api/skills/main`
   - `POST /api/skills/group`
   - `POST /api/skills/group/add`
   - `POST /api/skills/group/remove`
   - `POST /api/skills/gem`
   - `POST /api/skills/gem/add`
   - `POST /api/skills/gem/replace`
   - `POST /api/skills/gem/remove`
   - `POST /api/config/set`
   - `POST /api/items/preview`
   - `POST /api/items/equip`
   - `POST /api/items/unequip`
   - `POST /api/optimizer/audit`
   - `POST /api/optimizer/run`
   - `GET  /api/optimizer/job`
   - `POST /api/optimizer/open-item`
   - `POST /api/trade/open-slot`
   - `GET  /api/icon`
6. `run_workbench.py` — Launcher standalone (`--port 8795`, `--no-browser`) abrindo janela Edge/Chrome `--app` sem barras.
7. `web/index.html`, `web/styles.css`, `web/app.js` — Cockpit 3 colunas estilo Solved Exile (Sidebar fixa de stats à esquerda, 6 abas no centro — Home, Tree 60 FPS, Items, Skills, Config, Otimizar Build — e Inspector de item dark-fantasy à direita).

## 4. Fora do Escopo Atual (Explicitado no Release Packet)
- Sincronização OAuth direta com conta GGG (aguardando GGG reabrir registros OAuth).
- Comparador lado-a-lado de 2 builds distintas (planejado para etapa futura).
