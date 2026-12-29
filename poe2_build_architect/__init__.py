"""
PoE 2 Build Architect — Standalone Build Planner, 60 FPS Official Passive Tree
Visualizer & Path of Building 2 XML Studio.

Strictly isolated standalone package running on `127.0.0.1:8790` (isolated from
Farm Hub on `8765` and v3.0 Lab on `8780`). 100% ToS-safe: zero game memory
reading, zero DLL injection, zero gameplay macros.
"""

__all__ = [
    "SERVICE_NAME",
    "DEFAULT_PORT",
    "__version__",
]

SERVICE_NAME = "poe2-build-architect"
DEFAULT_PORT = 8790
__version__ = "1.0.0"
