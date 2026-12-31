# SPEC — `poe2_nexus_shell` (PoE2 Nexus Unified Suite Shell v1.0)

> **Single Source of Truth** para o shell unificado `poe2_nexus_shell/` (porta dedicada `127.0.0.1:8760`).
> Consolida **Character Workbench**, **Farm Hub**, **Templo Vaal 9×9**, **Build Architect** e **Co-Piloto** em **1 única janela desktop 60 FPS** com navegação instantânea sem recarregar estado e inicialização lazy sob demanda.

## 1. Contrato Estrito de Produção (Verificado pelo QA Gate Pipeline)
- ACTIVE_UI_TABS: workbench, upgrades, farm_hub, vaal_temple, build_architect, copilot
- REQUIRED_FILES: SPEC.md, __init__.py, server.py, test_shell.py, web/index.html, web/styles.css, web/app.js
- **Zero Demo Tabs / Zero Demo Routes:** Nenhuma aba ou rota de demo/sandbox em produção.
- **Zero CDN:** 100% dos assets locais; nenhuma URL de CDN em HTML/CSS.
- **100% GGG ToS-Safe:** Zero leitura de memória, zero automação de gameplay, apenas orquestração HTTP loopback (`127.0.0.1`).

## 2. Rotas HTTP/REST & SSE (`server.py`)
- `GET  /api/health`
- `GET  /api/shell/state`
- `POST /api/shell/ensure-module`
- `POST /api/shell/navigate`
- `GET  /api/shell/events`
