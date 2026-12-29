# PoE2 Nexus Lab — Engineering Skills & Standards

## Golden Rules (Standalone Sandbox)
1. **100% Isolated:** ALL new files MUST live strictly inside `c:\Users\glenn\Desktop\dev\PoE2 Nexus\poe2_v3_lab\`.
2. **ZERO Edits to v2.6.0:** Treat `execution/`, `poe2_farm_hub/`, `vaal_temple_builder/`, and `PoE2 Nexus.spec` as **READ-ONLY**.
3. **100% ToS-Safe:** Zero memory reading, zero game-client injection, zero gameplay macros. Uses only read-only PoB2 XML builds, public Trade2 search/instant-buyout URLs, live `poe.ninja` exchange rates, clipboard text, and passive `Client.txt` log tailing.
4. **60 FPS & Zero Clipping:** Pure Python stdlib server (`ThreadingHTTPServer` + SSE) + Vanilla HTML5/CSS3/ES6 (`--app` native window), zero CDN dependencies, natural vertical scrolling on 1280×720 / 1366×768 / 1080p@150% DPI.
5. **Instant Testability:** Both Pilar 1 (Multi-Slot Optimizer) and Pilar 2 (`Client.txt` Co-Pilot) MUST support BOTH real live data (real PoB2 XML + live Trade2 + real PoE 2 `Client.txt`) AND a 1-click **Modo Simulação / Demo** so the user can test every feature immediately without even opening PoE 2!
