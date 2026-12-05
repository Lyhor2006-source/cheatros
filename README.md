# 0xposeidon

Dev@lyhor123

The Poseidon control deck uses a left sidebar (Radar, Targeting, Powers, Loot,
Console), a vector trident, ocean colors, and short switch/navigation transitions.
ESP styles are now Abyss and Tide; Visual Gun is Loot radar; the player-count hub
is Encounter counter. Saved settings and native feature identifiers remain compatible.
The existing `RosModV2UI.dylib` artifact name remains stable for IPA loading.

Animations run in the existing ImGui/Metal pass only while their controls render.
No extra animation timer, image downloads, particles, or live menu blur is used.
Run `python tools/smoke_poseidon_ui.py --imgui <imgui-1.85> --output-dir <output>`
to check five pages at three viewport sizes, tab/close input, and produce PPM previews.
The reported headless CPU timing excludes Metal, the game, and physical-device GPU cost.

Standalone iOS `arm64` Metal + Dear ImGui overlay `.dylib` (`RosModV2UI.dylib`).

- Self-contained standalone UI overlay module
- Bundled textures and fonts compiled directly into the dylib (`src/BrandAssetsData.cpp`) with optional disk override in `assets/`
- Automatic window attachment via `RyomenXAttachOverlayToKeyWindow()` (`ROSMODV2_DISABLE_AUTO_ATTACH` disables constructor auto-attach)
- Optional host hook integration via `IosUIBridge::IHostBackend` (`include/IosUIBridge.h`)

## Device ID Spoofer (Unban)

The Device ID Spoofer is now **auto-enabled** on first launch and swizzles `UIDevice.identifierForVendor` to return a randomized UUID, bypassing device-based bans. The spoofed ID persists across launches using `NSUserDefaults`.

**UI Controls (Settings Tab)**:

- **Enable Device Spoofer** checkbox: Toggle spoofer on/off (requires restart)
- **Generate New Device ID** button: Creates a fresh random UUID for unban (requires restart)
- **Current Device ID**: Shows the detected/original device IDFV
- **Status**: Reports whether the spoofer is active this launch

**How It Works**:

1. On first launch, the spoofer auto-enables and generates a random UUID
2. Swizzles `UIDevice.identifierForVendor` via method replacement
3. All game server requests see the spoofed UUID instead of your real device ID
4. The spoofed ID persists until you generate a new one or disable the feature

**Limitations**:

- Only spoofs iOS IDFV (Identifier for Vendor)
- Some games may use additional hardware identifiers (UDID, MAC address, etc.)
- Changes require an app restart to take effect
- Server-side ban validation is not verified

**Usage**:

- **If banned**: Click "Generate New Device ID" and restart the app
- **To disable**: Uncheck "Enable Device Spoofer" and restart the app
- **To verify**: Check the status message shows "IDFV override active"

## GitHub Actions Cloud Build

Push to `main` (or run **Actions -> Build iOS UI Dylib -> Run workflow**) on `macos-latest` to compile `RosModV2UI.dylib` (`iphoneos` / `arm64`) and download it from the workflow artifacts.

## Embedded game payload

Edit `payload/RosPayload.py`, set `RYOMENX_PAYLOAD_KEY` to the existing authorization server key, then run `python tools/embed_payload.py` before building. The script refuses missing keys so a rebuild cannot silently disable all Python features. `src/RosPayloadData.cpp` is generated from that source. Run `python tools/smoke_reload.py` for the ammo/reload controller smoke check.

Unlimited Ammo uses owned methods on the selected local magazine: each shot reduces the local count; the game's reload sequence calls `addBulletToMagazine` to transfer rounds at its native time. The transfer honors per-shell counts and magazine capacity. It maintains a virtual reserve while replacing the native inventory-consuming transfer; there is no timeout refill and no camera or reload-speed change. Hooks and the virtual reserve are restored when disabled, switched, or leaving a match. Local behavior does not establish server acceptance. `ammo_status.txt` exposes counts and state; `ros_feature_diag.txt` records selected magazine fields and methods. Run `python tools/smoke_local_ammo_cycle.py` for 30-, 5-, and 1-round regression cases.
On-device ROS Hariki diagnostics confirm the base healer weapon/rail ID as 90050 in slot 2. This ID is recognized even when the native weapon record has no name/model; other variants still require native name/model evidence.

A positively identified healer gun never uses enemy camera aim, enemy silent/360 targeting or enemy Aim Lines, even when Healer Aim is off or its rail is transitioning. Ordinary guns retain their normal enemy modes.

Healer Aim uses teammate-only camera aimlock at 100% correction whenever the confirmed healer gun is equipped. It is independent of Master Aim, enemy Aim Assist percentage, enemy Silent Aim/360 and selected-enemy modes. It prioritizes downed, injured, then healthy visible teammates inside the on-screen FOV and existing healer distance limit, and locks to the chest. Aim Line uses the same selected chest point. Healer does not create silent snapshots or redirect native rays/projectiles; legacy healer snapshots are rejected. Normal guns retain their existing aim settings. Status reports Aimlock 100%, camera rotation and target ID.

Fast Parachute scans in the background while disabled and remembers the original target and adjacent marker. When enabled during a match, it validates the cached address and marker before patching; if validation fails, it stays enabled and retries every two seconds. It reports active only after a patch applies.

## Aim modes

Visual Gun is a separate fifth-tab layout page between Memory and Settings. Its master toggle and Gun/Ammo/Component category toggles draw only explicitly selected ground-item IDs; an empty selection draws nothing. A compact Guns/Ammo/Components category selector opens a scrollable list with 44-point tap rows and explicit selection marks; swipe gestures suppress accidental selection. Choices, categories and range persist across launches. Healer Gun and Healer Ammo are logical family choices (UI keys 99999901/99999902), distinct from native item IDs. Gun identity comes from native item names/models; item 1011 is no longer assumed to be healer or relabeled over MP7. Existing saved 1011 healer selections migrate once to the logical gun filter. Healer Ammo resolves through the loaded native dts_utils.getDtsGunBullet API only for positively identified healer guns; known ammo families shared with ordinary catalog guns are excluded. No ammo ID is guessed and no inventory command is issued. If that resolver is unavailable, its selection cannot display unverified ammo pickups. The catalog discovers loaded ground pickups and keeps their names/IDs for the current scene, using the native property records and symbolic category enums instead of assuming rail IDs equal bag-item IDs. The user-supplied rail table conflicts with the observed AWM rail 20006, so it is not hardcoded. Unsupported/unknown pickup layouts are skipped. Labels include stack count and distance, work independently of player ESP, and expire if the runtime stops updating. Local collector/protocol tests and the iOS build validate the implementation; actual v146 ground-entity layouts and labels still need phone verification.

AWM is always available as a logical gun-family selection, including before a pickup is loaded. Native gun types and shipped AWM base/skin model paths identify matching ground items; native ammunition and attachment types are excluded. The family key is a UI filter, never a rail or bag-item ID. Snaplines and bones use contrasting outlines, and edge arrows keep their pointer outside the distance badge with corrected camera-relative directions.

Snaplines include enemies outside the screen and behind the camera, ending at the corresponding screen edge independently of the Edge Arrows toggle. World-space camera depth rejects mirrored rear projections; missing or nonfinite projected coordinates retain the player's world position for direction indicators. The payload identifies projection units using a point along the view ray and declares that coordinate space once per frame, so normalized points beyond the viewport cannot be mistaken for tiny pixel coordinates. Edge Arrows must be enabled in ESP settings. These displays require a loaded native player entity and honor ESP range and bot filters. Run `python tools/smoke_esp_offscreen.py --imgui /path/to/imgui --output-dir /tmp/esp_offscreen_checks` for the production collector-to-parser-to-ImGui regression cases. Phone rendering of a newly installed build still requires verification.

Camera Aim supports Always, Scoped, Hip Firing (firing with scope closed), and Scoped or Firing (either action). Trigger detection includes the equipped gun rail. Camera target selection remains within the configured FOV/range. Aim Assist percentage is the only strength multiplier; the Smoothness setting and multiplier were removed, including any effect from previously saved values. Dynamic Crosshair chooses the nearest projected head/chest/pelvis point for camera and silent aim. Fixed bone options remain available. Silent Aim and 360 Silent Aim share the trigger rules and use their own Silent Aim Distance. 360 takes priority if both silent switches are on. Healer assistance uses its independent teammate-only Silent 360 path with chest targeting.

Aim Silent 360 Target overrides both global silent switches while enabled. Its picker lists enemies currently loaded by the game, including off-screen enemies, and distinguishes duplicate names by entity ID. Only the selected entity receives Silent 360, subject to the existing trigger, visibility, knocked/bot filters and Silent Aim Distance. Camera Aim resumes whenever that entity is unavailable or ineligible; enabling this mode also enables Master Aim for that fallback. The selection is bound to a runtime match token and is cleared on leaving/changing matches. Only the mode preference is saved, never the player selection. Healer assistance overrides selected-enemy targeting with its independent teammate-only Silent 360 path. Run `python tools/smoke_silent_target.py` to verify selection, mode precedence, fallback and match isolation.

Aim Line draws a thin green line and crosshair dot to the current camera, silent or healer aim point. Its saved toggle works without ESP and uses a screen-edge endpoint for off-screen 360 targets. Always previews an eligible target before firing/scoping; this preview does not rotate the camera, redirect shots or change locks. Firing Only includes scoped shooting; Firing or Scoped accepts either action. Range, FOV, team, bot, visibility and selected-player restrictions still apply. Target data expires after 300 ms without a fresh game frame. Run `python tools/smoke_aim_line.py` for idle preview and display-mode checks, and `python tools/smoke_dynamic_bone.py` for bone selection.

Increase Ammo has been removed from the UI, runtime controller, and configuration dispatch. The ammo report button is hidden; its report API and implementation remain available.

The [shipped v146 NPK catalog](docs/consumables-v146.txt) records all 29 support items, with [raw evidence](docs/consumables-v146-evidence.json) and a [CSV](docs/consumables-v146.csv). Of these, 25 are avatar medicine and 4 are vehicle repair items. The two relic currency IDs in `MEDICINE_CODE` are excluded by native type. Packaged names and numeric effects do not establish runtime overrides or actual healing.

Unlimited Consumables is diagnostic-only in controller version 4. The supplied December 1 report confirms that the version 2 zero-quantity timed-start experiment still consumed a Sports Drink (2 -> 1). Deletion occurred before the finish callback. The unverified version 3 late-zero/local-retention approach could hide local depletion and violate the native deletion return contract; it is no longer installed.

Version 4 records a supported medicine cast before `startPropSing`, forwards every native quantity and return value unchanged, and observes deletion and finish callbacks. Missing finishes expire after the cast duration plus eight seconds. Nested synchronous completion retains its observation phase. Old controller hooks migrate through owned-hook restoration. No verified unlimited-use implementation is available: the remote timed-start/use handlers are absent from the supplied client artifact. This mode does not preserve inventory, heal the player, retry requests, or send extra requests.

The report button records immutable counts before the start, immediate after-start state, the actual server finish quantity, and state before/after finish. Delayed samples occur 1, 3 and 8 seconds after the original finish callback returns. Cancellation, missing finish, stopped observation and ambiguous same-item history remain explicit. Unicode-safe reports preserve nested boost values and count omitted history under the 56 KB JSON cap. The read-only native catalog retains its cooperative 2 ms/256-entry scan budget every 250 ms; native calls cannot be preempted. Run `python tools/smoke_consumables_catalog.py`, `python tools/smoke_consumables_controller.py`, and `python tools/smoke_consumables_probe.py`. The controller check can also execute the exact extracted source on a Python2.7 interpreter with `--python2 /path/to/python2 --output-dir /tmp/consumables_py2_checks`.

For phone verification, enable the test before starting a fresh use, take damage so healing can be measured, use one medicine or drink, wait at least eight seconds after its animation ends, then copy the report. Count preservation at full HP does not establish healing. A second controlled use and later inventory synchronization are needed to assess repeatability.

The shared Python runtime admits Rostopia Play/Edit avatars through world/camera/weapon capabilities as well as the legacy BattleGround classes. ESP, aim, teammate diagnostics and outlines use a shared combat-entity filter that requires player/training identity and body/health capabilities. Class hierarchy and native vehicle markers reject cars, bicycles and other vehicles before player collection. Local entity and player/role/account identities are excluded independently of team checks, including duplicate rider wrappers; matching nicknames or riding the same vehicle never excludes another passenger. Editor scenes without a gun can run non-weapon features; weapon features still need their native controllers. Neutral objects are not treated as enemies unless the native entity explicitly marks them hostile/training targets, and team filters still apply. Missing native controllers, unsupported features and server restrictions are not overridden by admitting a scene. Phone validation is still required for each mode. Run `python tools/smoke_rostopia.py` for scene and action-dispatch regressions.

No Recoil scans writable malloc regions for the Smooth dylib's paired double values (`1.0` and `30000000.0` within 512 bytes), then scales the matched factor (zero at Strong). It rechecks active patches and scans for new weapon allocations every two seconds. The controller restores verified patches on disable and skips addresses whose marker or last written value has changed. This numerical signature does not prove that every match belongs to recoil; device behavior and stability still require testing.

No Recoil Strength offers Low, Normal and Strong. Low writes 50% of the saved original factor, Normal writes 25%, and Strong writes zero (the existing full reduction). Preset changes update validated tracked allocations without compounding earlier reductions, and disabling restores the saved original factor from any preset. Strength preference is saved; No Recoil itself still starts disabled. These are factor settings; their perceived effect should be checked in game.

Regression checks: `python tools/smoke_aim.py`, `python tools/smoke_silent_aim.py`, `python tools/smoke_healer_aim.py`, and `python tools/smoke_local_ammo_cycle.py`. Device behavior and server acceptance require in-game verification.

Silent/360 reliability: ray hooks preserve native list, tuple, namedtuple and iterator behavior, redirect close endpoints, and periodically discover additional loaded evaluator classes. A target expires after 0.3 seconds on a monotonic clock and is invalidated by a local player/weapon change. Run `python tools/smoke_silent_aim.py` for ray-shape cases. Run the guarded recoil check with `c++ -std=c++17 -O2 -pthread -Iinclude src/MachMemory.cpp src/GuardedRecoil.cpp tools/smoke_guarded_recoil.cpp -o guarded_recoil_checks && ./guarded_recoil_checks` on macOS.

Single-shot Silent Aim also prepares an eligible target between shots. The actual ray still checks the live trigger, player, weapon and selected-target session before redirecting. This covers a firing flag becoming active between target-update frames; it does not prove that every sniper miss has that cause. `python tools/smoke_silent_target.py` exercises the timing case and invalidation paths. Device verification is pending.

Fly is under Memory -> Movement and starts off. Set vertical speed from 1 to 10 (default 3), close the menu, and hold the floating UP or DOWN control; release to hover. While Fly is active, the movement controller excludes the terrain collision bit so DOWN can pass below ground. The controller writes the native physics body's position directly, preserving X/Z and avoiding the entity setter's capsule-offset conversion. Rejected body writes restore gravity and appear in Fly status. OFF restores native gravity and the owned collision filter. Touch cancellation and opening the menu release vertical input; leaving the foreground disables Fly. Horizontal movement remains under native game control. Server movement correction and on-device behavior are unverified. Run `python tools/smoke_fly.py` and `python tools/smoke_pass_through.py`.
