# 0xposeidon Extracted Source & UI Build

Extracted from `Payload/client.app/Frameworks/0xposeidon.dylib` (ROS Hariki iOS v155).

## Directory Layout

- `python/0xposeidon_hariki.py` — **Original 1,994-line Python source** decrypted directly from the embedded `0xposeidon_hariki.py.rsc` (AES-256-CBC + HMAC-SHA256 + zlib):
  - BigWorld entity loop, W2S projection, bone/skeleton mapping
  - Camera Aimbot (`_pb_aim`, `_pb_rotate_camera`)
  - Silent Aim & bullet ray redirection (`_pb_silent`, `_pb_wray`, `_pb_silgen`)
  - No Recoil / No Spread (`_pb_nrs_install`, `_pb_nrs_tick`)
  - X-Ray / Chams (`_PbXRayController`, `_pb_xray_sync`)
  - Visibility, team/squad, knocked, bot, and weapon detection
  - IPC output to `Caches/0xposeidon/.surface_data.bin` & `.surface_stat.bin`, config input from `aim_cfg.txt`
- `python/manifest.json` — Original embedded support manifest (`schema: 3`, `build_id: 20261213T163337665429Z`)
- `src/` — Clean, license-free Objective-C++ / C++ reconstruction of the native dylib & Dear ImGui/Metal UI:
  - `CheatConfig.h` — All 4 tabs' settings + `aim_cfg.txt` 100-float serializer + `EspSnapshot` structs
  - `PythonBridge.h/.mm` — Python 2.7 C-API resolver (exact v155 `client` offsets + `dlsym` fallback), `poseidon_runtime_mod` bootstrap, `aim_cfg.txt` writer, `.surface_data.bin` reader
  - `MemoryCheats.h/.mm` — Mach VM (`vm_read_overwrite` / `vm_protect` / `vm_write`) patcher/restorer for Speed (`1.4x`), Fast Parachute (`60`), and Auto Scope (`Red Dot` / `X4`)
  - `ESPRenderer.h/.mm` — ImGui DrawList renderer (2D/Corner Box, ESP Lines with 4 origins + Floating Bar height, Health Bar, Player Name, Distance, Edge Arrows, Enemy Count, Crosshair, FOV Circle)
  - `MenuUI.h/.mm` — `ROS HARIKI | 0xposeidon PRO` 4-tab ImGui UI (`ESP`, `Aim`, `Memory`, `Settings`) with glass card layout, pill toggles, dropdowns, and sliders
  - `MetalOverlay.h/.mm` — `MTKSurfaceCompositorView` (`MTKView` + `UIVisualEffectView` blur + capture protection + touch passthrough + 3-finger tap toggle + `__attribute__((constructor))` bootstrap)
- `Makefile` — iOS `arm64` dylib build file (Xcode iPhoneOS SDK / Theos)
- `reference_decompiled/` — Raw Ghidra pseudocode of the original binary's core functions (for cross-referencing exact VM scan signatures in `FUN_00046318.c` and native Python C-API bindings in `FUN_00062154.c`)

## Building

1. Download Dear ImGui (v1.90+) into `third_party/imgui/`.
2. Run `make` on macOS (Xcode iPhoneOS SDK) or with Theos to produce `0xposeidon.dylib`.
3. Copy `python/0xposeidon_hariki.py` into `Payload/client.app/0xposeidon_hariki.py` (or `Caches/0xposeidon/0xposeidon_hariki.py`), inject `0xposeidon.dylib`, and re-sign the IPA.
