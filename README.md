# RosModV2UI

Standalone iOS `arm64` Metal + Dear ImGui overlay `.dylib` (`RosModV2UI.dylib`).

- Self-contained standalone UI overlay module
- Bundled textures and fonts compiled directly into the dylib (`src/BrandAssetsData.cpp`) with optional disk override in `assets/`
- Automatic window attachment via `RyomenXAttachOverlayToKeyWindow()` (`ROSMODV2_DISABLE_AUTO_ATTACH` disables constructor auto-attach)
- Optional host hook integration via `IosUIBridge::IHostBackend` (`include/IosUIBridge.h`)

## GitHub Actions Cloud Build

Push to `main` (or run **Actions -> Build iOS UI Dylib -> Run workflow**) on `macos-latest` to compile `RosModV2UI.dylib` (`iphoneos` / `arm64`) and download it from the workflow artifacts.

## Embedded game payload

Edit `payload/RosPayload.py`, then run `python tools/embed_payload.py` before building. `src/RosPayloadData.cpp` is generated from that source. Run `python tools/smoke_reload.py` for the ammo/reload controller smoke check.

Unlimited Ammo uses owned methods on the selected local magazine: each shot reduces the local count; the game's reload sequence calls `addBulletToMagazine` to transfer rounds at its native time. The transfer honors per-shell counts and magazine capacity. It maintains a virtual reserve while replacing the native inventory-consuming transfer; there is no timeout refill and no camera or reload-speed change. Hooks and the virtual reserve are restored when disabled, switched, or leaving a match. Local behavior does not establish server acceptance. `ammo_status.txt` exposes counts and state; `ros_feature_diag.txt` records selected magazine fields and methods. Run `python tools/smoke_local_ammo_cycle.py` for 30-, 5-, and 1-round regression cases.
Healer Aim aligns the camera toward visible teammates when the healer gun is equipped, independently of enemy Aim Assist. It prioritizes downed, injured, then healthy teammates within the camera view and aim range, aiming at the chest. Healer shots use native firing; enemy ray redirection is disabled while healer assistance is active. Torso visibility is queried at the actual chest aim point when native geometry queries are available. Target selection retains an eligible equal-priority teammate through small screen movements and releases it for obstruction, range, or a higher-priority target. Status reports selected targets and camera rotation.

Fast Parachute scans in the background while disabled and remembers the original target and adjacent marker. When enabled during a match, it validates the cached address and marker before patching; if validation fails, it stays enabled and retries every two seconds. It reports active only after a patch applies.

## Aim modes

Camera Aim supports Always, Scoped, Hip Firing (firing with scope closed), and Scoped or Firing (either action). Trigger detection includes the equipped gun rail. Camera target selection remains within the configured FOV/range and uses smoothing independent of update frequency. Silent Aim and 360 Silent Aim run independently of camera aiming, share those trigger rules, and use their own Silent Aim Distance. 360 takes priority if both silent switches are on. Healer assistance retains native projectiles and bypasses enemy ray redirection.

Aim Silent 360 Target overrides both global silent switches while enabled. Its picker lists enemies currently loaded by the game, including off-screen enemies, and distinguishes duplicate names by entity ID. Only the selected entity receives Silent 360, subject to the existing trigger, visibility, knocked/bot filters and Silent Aim Distance. Camera Aim resumes whenever that entity is unavailable or ineligible; enabling this mode also enables Master Aim for that fallback. The selection is bound to a runtime match token and is cleared on leaving/changing matches. Only the mode preference is saved, never the player selection. Healer assistance still uses native projectiles. Run `python tools/smoke_silent_target.py` to verify selection, mode precedence, fallback and match isolation.

Aim Line draws a thin green line and crosshair dot to the current camera, silent or healer target's actual aim point. It has an independent saved toggle under Aim, works without ESP, and uses a screen-edge endpoint for off-screen 360 targets. Aim Line Mode offers Always (while targeting), Firing Only (including scoped firing), and Firing or Scoped (either action). This display condition does not change the aiming trigger or select another target. Target data expires after 300 ms without a fresh game frame. Run `python tools/smoke_aim_line.py` for projection, display-mode truth tables, toggle isolation and stale-target checks.

No Recoil scans writable malloc regions for the Smooth dylib's paired double values (`1.0` and `30000000.0` within 512 bytes), then scales the matched factor (zero at Strong). It rechecks active patches and scans for new weapon allocations every two seconds. The controller restores verified patches on disable and skips addresses whose marker or last written value has changed. This numerical signature does not prove that every match belongs to recoil; device behavior and stability still require testing.

No Recoil Strength offers Low, Normal and Strong. Low writes 50% of the saved original factor, Normal writes 25%, and Strong writes zero (the existing full reduction). Preset changes update validated tracked allocations without compounding earlier reductions, and disabling restores the saved original factor from any preset. Strength preference is saved; No Recoil itself still starts disabled. These are factor settings; their perceived effect should be checked in game.

Regression checks: `python tools/smoke_aim.py`, `python tools/smoke_silent_aim.py`, `python tools/smoke_healer_aim.py`, and `python tools/smoke_local_ammo_cycle.py`. Device behavior and server acceptance require in-game verification.

Silent/360 reliability: ray hooks preserve native list, tuple, namedtuple and iterator behavior, redirect close endpoints, and periodically discover additional loaded evaluator classes. A target expires after 0.3 seconds on a monotonic clock and is invalidated by a local player/weapon change. Run `python tools/smoke_silent_aim.py` for ray-shape cases. Run the guarded recoil check with `c++ -std=c++17 -O2 -pthread -Iinclude src/MachMemory.cpp src/GuardedRecoil.cpp tools/smoke_guarded_recoil.cpp -o guarded_recoil_checks && ./guarded_recoil_checks` on macOS.
