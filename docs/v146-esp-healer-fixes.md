# v146 ESP and healer corrections

The source no longer treats item 1011 as a healer gun or every BattleGround
class as a player. Healer filters use logical UI keys and native item names or
models. Ammo resolution starts only from positively identified healer guns;
known ordinary-gun ammo overlaps are excluded. The old saved healer selection
migrates once, while future MP7 selections retain their native ID and label.

Player collection rejects vehicle classes, inherited vehicle identities and
native vehicle flags. Local rider wrappers are excluded using native identities
before team/visibility/aim collection. Other players sharing a nickname or
vehicle remain eligible. Healer collection retains teammates, while selection rejects targets outside the on-screen FOV.

Healer Aim now owns an independent teammate-only, FOV-limited silent snapshot and never rotates the
camera. Slot, rail and weapon ID changes invalidate it, including same-slot
replacement and swaps during native lazy ray iteration. Its independent mode
takes precedence over enemy silent switches and selected-enemy targeting.

## Artifact evidence and limits

REA inspected the original v146 IPA, SHA-256
`b74cdfb5a238bcee0eb6b6cf3e6fe263cf2c8d6bbb20f37b1490bf3b1bdaffe2`.
Evidence: `ev_759f54baf8fd69c6baebcdbf9028eb986d332a4faa6a109b327bab37ca4c05ba`.
Separate `wep_mp7.fsb` and `wp_healer.fsb` assets establish distinct weapons,
but do not establish item or rail IDs. Native client string inspection found
`getBattleGroundPropData`, `isVehicle`, `vehicleEnt` and `vehicleEntID`.
These establish field names, not their runtime values or class behavior.

The existing `analysis_v146/scripts/npkdump-*` files remain encoded. The user-device capture now confirms the base healer as weaponID 90050, railID 90050, slot 2, with a one-round native magazine. Its unnamed weapon record previously produced held=0, which explains the enemy-aim fallback and missing teammate line. This confirmed ID is recognized without requiring an English model/name. Other skin IDs, MP7 numeric identity, localized metadata, exact vehicle subclasses and rider aliases remain unverified on a phone; no other numeric healer mapping is invented. A healer gun must be
identified in the scene or local weapon data before unknown ammo can be mapped.
Server acceptance of redirected healer shots remains unverified.

## Verification

`tools/smoke_visual_gun.py` exercises native MP7 labels, exact versus logical
selection, exclusive healer ammo, shared-ammo rejection and ammo after gun pickup.
`tools/smoke_rostopia.py` runs actual ESP collection with vehicle and rider aliases.
`tools/smoke_healer_aim.py` exercises FOV entry/exit, matching teammate aim/lines, no camera
rotation, disabled enemy toggles, priority/visibility/range, and immediate,
same-slot and lazy-iterator swap invalidation. Existing enemy aim, line, weapon,
ammo, reload and consumable probe checks remain part of the workflow.

The native loot protocol check can run with a C++17 compiler. Building the iOS
dylib requires macOS, Xcode's iOS SDK and Dear ImGui v1.85 as documented in the
README and GitHub Actions workflow. Windows checks do not establish an iOS build
or live game behavior.
