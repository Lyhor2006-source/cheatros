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

Healer Aim now uses 100% teammate camera aimlock inside the shared FOV. It remains independent of enemy master/strength/silent/360/selected-target settings. The matching Aim Line points to its selected chest point. Native healer rays and projectiles pass through unchanged, including rejection of legacy healer silent snapshots. Switching away restores the ordinary weapon modes.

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
Native healer projectile behavior and camera locking still require phone verification.

## Verification

`tools/smoke_visual_gun.py` exercises native MP7 labels, exact versus logical
selection, exclusive healer ammo, shared-ammo rejection and ammo after gun pickup.
`tools/smoke_rostopia.py` runs actual ESP collection with vehicle and rider aliases.
`tools/smoke_healer_aim.py` exercises full camera correction independent of normal strength, FOV boundaries, matching teammate lines, priority/visibility/range, native projectile identity, legacy silent rejection and weapon transitions. Existing enemy aim, line, weapon,
ammo, reload and consumable probe checks remain part of the workflow.

The native loot protocol check can run with a C++17 compiler. Building the iOS
dylib requires macOS, Xcode's iOS SDK and Dear ImGui v1.85 as documented in the
README and GitHub Actions workflow. Windows checks do not establish an iOS build
or live game behavior.
