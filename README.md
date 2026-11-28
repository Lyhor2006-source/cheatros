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

No Recoil now uses owned current-weapon/camera objects. It suppresses supported recoil getter return values (fresh zero vectors/identity quaternions) and typed recoil factors/scales. Original getter execution is preserved. Instance bindings and owned coefficient values are restored on disable, weapon/player/camera changes, and match exit. Unrecognized controls report waiting and are left unchanged. The numerical heap scan remains removed; there are no recoil-related raw address writes. Native compatibility still requires a device test.

Regression checks: `python tools/smoke_aim.py`, `python tools/smoke_silent_aim.py`, `python tools/smoke_healer_aim.py`, and `python tools/smoke_local_ammo_cycle.py`. Device behavior and server acceptance require in-game verification.

Silent/360 reliability: ray hooks preserve native list, tuple, namedtuple and iterator behavior, redirect close endpoints, and periodically discover additional loaded evaluator classes. A target expires after 0.3 seconds on a monotonic clock and is invalidated by a local player/weapon change. Run `python tools/smoke_silent_aim.py` and `python tools/smoke_owned_recoil.py` for ray-shape and owned-recoil lifecycle cases.
