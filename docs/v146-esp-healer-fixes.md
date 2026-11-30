# v146 ESP and healer corrections

The source no longer treats item 1011 as a healer gun or every BattleGround
class as a player. Healer filters use logical UI keys and native item names or
models. Ammo resolution starts only from positively identified healer guns;
known ordinary-gun ammo overlaps are excluded. The old saved healer selection
migrates once, while future MP7 selections retain their native ID and label.

Ground-item ESP now scans the complete loaded entity collection instead of
stopping after 4,096 entities or retaining the first 512 unfiltered pickups.
The 512-label output budget applies after selection, current distance,
ownership and projection checks, with the nearest eligible items first.
Changing Display Distance applies on the next collector frame without waiting
for the metadata refresh. A loaded pickup at 1,000 meters is eligible at the
1,000-meter setting. This setting filters available client data; it does not
extend the game's streaming radius or create positions for unloaded pickups.

Cached pickups are checked for live ownership before every emitted label.
Owner/carrier aliases are checked independently, so an unset `ownerID` cannot
mask a populated carrier field. Carried, equipped, picked-up, inventory and
destroyed markers also suppress the row. A world model pointing to its own
pickup remains valid, and holding one healer does not hide another ground
healer with the same item ID. These transitions are covered by local regression
checks; which ownership fields the v146 phone exposes still needs live validation.

ESP labels use compact 13-point player badges and 14-point pickup badges,
slimmer boxes and category colors. A short border highlight travels using one
shared frame clock; target positions remain current. The draw path reuses label
scratch buffers, reads pickup rows by reference, and clips text on the CPU so
each name does not introduce another GPU clip/draw command. No blur, glow
layers, timers or per-item trigonometry are added. A headless Dear ImGui 1.85
check covers all box styles, animation wrap, finite geometry and indices, and
128-player/512-pickup steady-state rendering. This is CPU draw-list validation,
not a measurement of iOS GPU frame rate.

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

The original script archive has now been decoded offline for the consumable investigation. The user-device capture now confirms the base healer as weaponID 90050, railID 90050, slot 2, with a one-round native magazine. Its unnamed weapon record previously produced held=0, which explains the enemy-aim fallback and missing teammate line. This confirmed ID is recognized without requiring an English model/name. Other skin IDs, MP7 numeric identity, localized metadata, exact vehicle subclasses and rider aliases remain unverified on a phone; no other numeric healer mapping is invented. A healer gun must be
identified in the scene or local weapon data before unknown ammo can be mapped.
Native healer projectile behavior and camera locking still require phone verification.

## Verification

`tools/smoke_visual_gun.py` exercises native MP7 labels, exact versus logical
selection, exclusive healer ammo, shared-ammo rejection, ammo after gun pickup,
1,000-meter loaded pickups beyond the former discovery cutoffs, nearest eligible
output limiting, and immediate pickup/ownership/drop transitions between scans.
`tools/smoke_rostopia.py` runs actual ESP collection with vehicle and rider aliases.
`tools/smoke_healer_aim.py` exercises full camera correction independent of normal strength, FOV boundaries, matching teammate lines, priority/visibility/range, native projectile identity, legacy silent rejection and weapon transitions. Existing enemy aim, line, weapon,
ammo, reload and consumable probe checks remain part of the workflow.

The native loot protocol check can run with a C++17 compiler. Building the iOS
dylib requires macOS, Xcode's iOS SDK and Dear ImGui v1.85 as documented in the
README and GitHub Actions workflow. Windows checks do not establish an iOS build
or live game behavior.

## Current release scope

Increase Ammo is removed. The unverified consumable controller is excluded from this release. The shipped game sends consumable requests through its native item proxy; server-side inventory changes cannot be validated by preserving a local counter. The read-only consumable probe remains available.

## Visibility and AWM follow-up

Snaplines now have a nearly opaque color stroke and a dark outline. Skeletons
use bright white strokes with the same contrasting outline. Badge sizes remain
compact. Edge arrows convert camera-relative yaw into the correct screen axis,
keep the entire pointer outside the distance badge, and retain an inset from
the viewport. Valid projected exits above or below the viewport use their screen
direction; rejected projections retain the world-bearing fallback.

AWM is a permanent logical family selection (`99999903`), available before a
pickup loads. It resolves actual ground items through native `PropTypeGun` or
`PropTypeWildModeGun` metadata and verified whole-gun AWM model paths, including
skins. The native `weapon/component/jjq/jjq/` directory is a whole-gun resource
root, so its word `component` does not make an AWM an attachment. Known native
non-gun types veto the family match, including localized AWM ammunition. Exact
native item selections remain independent. Rail 20006 is not used as a bag ID.

Local regression checks cover AWM selector availability, base/skin models,
localized ammunition and attachment rejection, and carrier transitions. The renderer harness covers four cardinal arrow directions,
rasterized exposed pointer tips with wide labels, all bearings, viewport bounds,
and arrow toggle/range/bot filtering. Phone behavior still requires verification.
